#!/usr/bin/env python3
import hashlib
import http.client
import ipaddress
import json
import os
import re
import time
import urllib.request
from datetime import UTC, datetime

OUTPUT_DIR = "blocklists"
WHITELIST_FILE = "whitelist.txt"
SUMMARY_FILE = "build_summary.md"
CATEGORY_ALIASES = {"malware_extra": "malware"}
SOURCE_FETCH_ATTEMPTS = 3
SOURCE_FETCH_TIMEOUT = 60

# Pre-compiled strict domain matcher
DOMAIN_REGEX = re.compile(
    r'^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$'
)

DEFAULT_WHITELIST = {
    "localhost",
    "clients3.google.com",
    "s.youtube.com"
}


def get_version() -> str:
    """Retrieves version from BLOCKLIST_VERSION env var, or defaults to current UTC date tag."""
    return os.getenv("BLOCKLIST_VERSION", datetime.now(UTC).strftime("v%Y.%m.%d"))


def sanitize_domain_entry(line: str) -> str | None:
    """
    Strips inline comments, protocol prefixes, trailing slashes,
    and adblock-style formatting rules to return a clean domain string.
    """
    line = line.strip()

    # Skip empty lines or full-line comments
    if not line or line.startswith(('#', '!', '//')):
        return None

    # Remove inline comments
    line = line.split('#')[0].split('!')[0].strip()

    # Strip protocols and common adblock rule prefixes/suffixes
    line = line.lower()
    line = re.sub(r'^https?://', '', line)
    line = line.removeprefix('||').removesuffix('^')

    # Remove paths, query parameters and port numbers
    line = line.split('/')[0].split(':')[0]

    # Ignore wildcard entries or invalid characters
    if '*' in line or not line:
        return None

    return line if DOMAIN_REGEX.match(line) else None


def load_whitelist() -> set[str]:
    """
    Tidies whitelist.txt (header comments kept; domains cleaned, sorted and listed once) and
    returns its domains with the built-in ones.
    """
    if not os.path.exists(WHITELIST_FILE):
        print(f"[!] Warning: Whitelist file '{WHITELIST_FILE}' not found. Creating a new one.")
        header, domains = ["# Community Whitelist"], set(DEFAULT_WHITELIST)
    else:
        print(f"[+] Sanitizing and deduplicating whitelist file: {WHITELIST_FILE}")
        header, domains = [], set()
        with open(WHITELIST_FILE, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith(('#', '!')) and not domains:
                    header.append(stripped)
                elif domain := sanitize_domain_entry(line):
                    domains.add(domain)

    with open(WHITELIST_FILE, "w", encoding="utf-8") as f:
        if header:
            f.writelines(f"{comment}\n" for comment in header)
            f.write("\n")
        f.writelines(f"{domain}\n" for domain in sorted(domains))

    whitelist = domains | DEFAULT_WHITELIST
    print(f"[+] Total Active Whitelist Count: {len(whitelist):,} domains\n")
    return whitelist


def extract_domains(line: str) -> set[str]:
    """Extract domains from hosts files and common adblock rule formats."""
    line = line.strip()

    if not line or line.startswith(('#', '!', '//')):
        return set()

    line = line.split('#', 1)[0].strip()
    if not line:
        return set()

    parts = line.split()
    try:
        ipaddress.ip_address(parts[0])
        candidates = parts[1:]
    except ValueError:
        candidates = parts

    domains = set()
    for candidate in candidates:
        candidate = candidate.split('^$', 1)[0].removeprefix('||').removesuffix('^').lower()
        if not any(char in candidate for char in '/*:') and DOMAIN_REGEX.fullmatch(candidate):
            domains.add(candidate)

    return domains


def fetch_domains_by_category(
    categories: dict[str, list[str]], whitelist: set[str]
) -> dict[str, set[str]]:
    """Streams data line-by-line to keep RAM usage minimal."""
    domains_by_category = {category: set() for category in categories}
    successful_sources = 0
    headers = {'User-Agent': 'Mozilla/5.0 (BlocklistCompiler/6.0)'}

    for category, urls in categories.items():
        for url in urls:
            print(f"  --> Fetching: {url}")
            req = urllib.request.Request(url, headers=headers)
            for attempt in range(SOURCE_FETCH_ATTEMPTS):
                source_domains = set()
                try:
                    with urllib.request.urlopen(
                        req, timeout=SOURCE_FETCH_TIMEOUT
                    ) as response:
                        for line_bytes in response:
                            line = line_bytes.decode('utf-8', errors='ignore')
                            source_domains.update(extract_domains(line) - whitelist)
                    domains_by_category[category].update(source_domains)
                    successful_sources += 1
                    break
                except (http.client.HTTPException, OSError) as e:
                    status = getattr(e, "code", None)  # only HTTP errors have one
                    if status in (404, 410):
                        print(
                            f"  [!] Skipping unavailable source (HTTP {status}): {url}"
                        )
                        break
                    can_retry = status is None or status == 429 or 500 <= status < 600
                    if not can_retry or attempt + 1 == SOURCE_FETCH_ATTEMPTS:
                        raise RuntimeError(f"Failed to fetch source {url}: {e}") from e
                    time.sleep(2**attempt)
                except Exception as e:
                    raise RuntimeError(f"Failed to fetch source {url}: {e}") from e

    if successful_sources == 0:
        raise RuntimeError("No sources could be fetched.")

    # An empty category means its sources moved or broke. Stop the build, so nothing is
    # published and the last good lists stay in place.
    empty = [category for category, urls in categories.items() if urls and not domains_by_category[category]]
    if empty:
        raise RuntimeError(f"No domains found for: {', '.join(empty)}. Check their sources in sources.json.")

    return domains_by_category


def add_category_domains(
    all_category_domains: dict[str, set[str]],
    new_domains_by_category: dict[str, set[str]],
) -> set[str]:
    """Adds fetched domains to their category lists and returns this tier's domains."""
    tier_domains: set[str] = set()
    for category, domains in new_domains_by_category.items():
        output_category = CATEGORY_ALIASES.get(category, category)
        all_category_domains.setdefault(output_category, set()).update(domains)
        tier_domains.update(domains)
    return tier_domains


def read_hosts_file(filepath: str) -> set[str] | None:
    """The domains of a list written earlier, or None when there is no such file."""
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        return {line.split()[1] for line in f if line.startswith("0.0.0.0 ")}


def write_tier_file(filename: str, domains: set[str], tier_name: str):
    """Outputs standard hosts file format with version header."""
    filepath = os.path.join(OUTPUT_DIR, filename)

    if read_hosts_file(filepath) == domains:
        print(f"[+] No domain changes for {tier_name} Tier; keeping existing file.\n")
        return

    version = get_version()
    updated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"# Blocklist Tier: {tier_name}\n")
        f.write(f"# Version: {version}\n")
        f.write(f"# Updated: {updated_at}\n")
        f.write(f"# Total Unique Domains: {len(domains):,}\n\n")
        f.writelines(f"0.0.0.0 {domain}\n" for domain in sorted(domains))
    print(f"[+] Saved {tier_name} Tier ({len(domains):,} domains) -> {filepath}\n")


def write_category_file(category: str, domains: set[str]):
    """Outputs one source-backed category in hosts file format."""
    filename = f"{category}.txt"
    filepath = os.path.join(OUTPUT_DIR, filename)

    if read_hosts_file(filepath) == domains:
        print(f"[+] No domain changes for {category} Category; keeping existing file.")
        return

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"# Category: {category}\n")
        f.write(f"# Total Unique Entries: {len(domains):,}\n")
        f.writelines(f"0.0.0.0 {domain}\n" for domain in sorted(domains))
    print(f"[+] Saved {category} Category ({len(domains):,} domains) -> {filepath}")


def generate_checksums():
    """Generates sha256sums.txt for compiled blocklist assets."""
    checksum_file = os.path.join(OUTPUT_DIR, "sha256sums.txt")
    files_to_hash = ["basic.txt", "balanced.txt", "ultimate.txt"]

    with open(checksum_file, "w", encoding="utf-8") as out:
        for fname in files_to_hash:
            fpath = os.path.join(OUTPUT_DIR, fname)
            if os.path.exists(fpath):
                with open(fpath, "rb") as f:
                    digest = hashlib.sha256(f.read()).hexdigest()
                out.write(f"{digest}  {fname}\n")

    print(f"[+] Generated SHA256 checksums -> {checksum_file}\n")


def read_checksums() -> dict[str, str]:
    """Reads sha256sums.txt (written by generate_checksums) as {file name: digest}."""
    checksums: dict[str, str] = {}
    checksum_file = os.path.join(OUTPUT_DIR, "sha256sums.txt")
    if os.path.exists(checksum_file):
        with open(checksum_file, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 2:
                    checksums[parts[1]] = parts[0]
    return checksums


def generate_summary(counts: dict[str, int]):
    """
    Writes the release notes' header in the same layout as the other projects' releases: title,
    how to use the release, then the files with their domain counts and SHA-256. The workflow
    appends the changes since the previous release.
    """
    version = get_version()
    checksums = read_checksums()
    tiers = [("Basic", "basic.txt"), ("Balanced", "balanced.txt"), ("Ultimate", "ultimate.txt")]
    with open(SUMMARY_FILE, "w", encoding="utf-8") as f:
        f.write(f"## Pi-hole Blocklists {version}\n\n")
        f.write(
            "Automated build of network protection tiers compiled from verified threat feeds and filtered "
            "against the built-in false-positive whitelist. Install or switch tiers with `setup.sh`, which "
            "verifies the download against `sha256sums.txt`. See the "
            "[installation guide](https://github.com/hemiipatu/PiHoleBlocklists/blob/master/docs/INSTALLATION_GUIDE.md).\n\n"
        )
        f.write("### Files\n\n")
        f.write("| Protection Tier | File | Total Domains | SHA-256 |\n")
        f.write("| :--- | :--- | :--- | :--- |\n")
        for tier, file_name in tiers:
            digest = checksums.get(file_name, "")
            f.write(f"| **{tier}** | `{file_name}` | `{counts.get(tier, 0):,}` | `{digest}` |\n")
        f.write("\n")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    whitelist = load_whitelist()

    with open("sources.json", "r", encoding="utf-8") as f:
        sources_by_tier = json.load(f)

    category_domains: dict[str, set[str]] = {}

    # 1. Gather Basic Tier
    print("=== Processing Basic Tier ===")
    basic_by_category = fetch_domains_by_category(sources_by_tier.get("basic", {}), whitelist)
    basic_domains = add_category_domains(category_domains, basic_by_category)
    write_tier_file("basic.txt", basic_domains, "Basic")

    # 2. Gather Balanced Tier (Basic + Balanced)
    print("=== Processing Balanced Tier ===")
    balanced_by_category = fetch_domains_by_category(sources_by_tier.get("balanced", {}), whitelist)
    balanced_domains = basic_domains.union(
        add_category_domains(category_domains, balanced_by_category)
    )
    write_tier_file("balanced.txt", balanced_domains, "Balanced")

    # 3. Gather Ultimate Tier (Balanced + Ultimate)
    print("=== Processing Ultimate Tier ===")
    ultimate_by_category = fetch_domains_by_category(sources_by_tier.get("ultimate", {}), whitelist)
    ultimate_domains = balanced_domains.union(
        add_category_domains(category_domains, ultimate_by_category)
    )
    write_tier_file("ultimate.txt", ultimate_domains, "Ultimate")

    # Category files are maintained for convenience but are not release assets.
    for category, domains in sorted(category_domains.items()):
        write_category_file(category, domains)

    # 4. Generate Checksums
    generate_checksums()

    # 5. Generate Release Summary
    counts = {
        "Basic": len(basic_domains),
        "Balanced": len(balanced_domains),
        "Ultimate": len(ultimate_domains)
    }
    generate_summary(counts)


if __name__ == "__main__":
    main()
