"""Writes the lists in every format, their checksums and the release notes."""
import hashlib
from pathlib import Path

from .rating import TIERS

POPULAR_SITES = 10_000  # newly blocking one of the most visited sites is pointed out
# The lists by category that other projects download from the old repository's addresses
CATEGORY_FILES = {
    "advertisement": {"ads"}, "malware": {"malware", "mixed"}, "phishing": {"phishing"}, "fraudulent": {"fraud"},
    "scam": {"scams"}, "pornography": {"adult"},
}


def parents(name: str) -> list[str]:
    """a.b.example.com: b.example.com and example.com."""
    labels = name.split(".")
    return [".".join(labels[start:]) for start in range(1, len(labels) - 1)]


def adblock_rules(names: dict[str, int], covering: int, never: set[str]) -> list[str]:
    """
    Names as Adblock rules. "||example.com^" also blocks every subdomain, so it is only used when a source
    that means it that way lists the name (covering: those sources' bits), and nothing under it is in never.
    Other names are written plainly, which blocks just that name. Names a rule already covers are left out.
    """
    kept_open = {parent for name in never for parent in parents(name)}
    wide = {name for name, bits in names.items() if bits & covering and name not in kept_open}
    return [
        f"||{name}^" if name in wide else name
        for name in sorted(names) if wide.isdisjoint(parents(name))
    ]


def write(path: Path, comment: str, title: str, version: str, lines: list[str]):
    header = (f"Title: PiHoleBlocklists - {title}", f"Version: {version}", f"Number of entries: {len(lines):,}",
              "Homepage: https://github.com/hemiipatu/PiHoleBlocklists", "Licence: GPL-3.0")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{comment} {line}\n" for line in header)
        f.writelines(f"{line}\n" for line in lines)


def write_lists(folder: Path, published: dict[str, tuple[str, int]], covering: int, never: set[str],
                version: str) -> dict[str, int]:
    """Writes each tier, with the lower tiers included, in every format, and returns their sizes."""
    folder.mkdir(parents=True, exist_ok=True)
    counts = {}
    for position, tier in enumerate(TIERS):
        included = TIERS[:position + 1]
        names = {name: bits for name, (lowest, bits) in published.items() if lowest in included}
        in_order = sorted(names)
        title = tier.capitalize()
        write(folder / f"{tier}.txt", "#", f"{title} (hosts)", version, [f"0.0.0.0 {name}" for name in in_order])
        write(folder / f"{tier}-domains.txt", "#", f"{title} (domains)", version, in_order)
        write(folder / f"{tier}-adblock.txt", "!", f"{title} (Adblock)", version, adblock_rules(names, covering, never))
        counts[tier] = len(names)
    with open(folder / "sha256sums.txt", "w", encoding="utf-8", newline="\n") as f:
        for path in sorted(folder.glob("*.txt")):
            if path.name != "sha256sums.txt":
                f.write(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    return counts


def write_categories(folder: Path, published: dict[str, tuple[str, int]], sources: dict[str, dict], version: str):
    """Writes the lists by category, in hosts format."""
    folder.mkdir(parents=True, exist_ok=True)
    for filename, categories in CATEGORY_FILES.items():
        wanted = sum(1 << bit for bit, source in enumerate(sources.values()) if source["category"] in categories)
        names = sorted(name for name, (_, bits) in published.items() if bits & wanted)
        write(folder / f"{filename}.txt", "#", filename.capitalize(), version, [f"0.0.0.0 {name}" for name in names])


def find_newly_blocked(before: dict[str, tuple[str, int]], after: dict[str, tuple[str, int]],
                       ranking: dict[str, int], sources: list[str]) -> list[str]:
    """The most visited sites that no tier, or only a higher one, blocked in the last build."""
    if not before:  # a first build, where everything is new
        return []
    found = []
    for name, (tier, bits) in after.items():
        rank = ranking.get(name.removeprefix("www."))
        if rank and rank <= POPULAR_SITES and (
                name not in before or TIERS.index(tier) < TIERS.index(before[name][0])):
            listed_by = ", ".join(source for bit, source in enumerate(sources) if bits >> bit & 1)
            found.append((rank, name, f"{name} (number {rank:,}), from {tier.capitalize()} up: {listed_by}"))
    return [line for _, _, line in sorted(found)]


def write_notes(path: Path, folder: Path, version: str, counts: dict[str, int], problems: list[str], popular: list[str]):
    """Writes the start of the release notes. The workflow adds the changes since the last release."""
    lines = [
        f"## Pi-hole Blocklists {version}", "",
        ("Install or switch tiers with `setup.sh`, or add a list's address yourself. See the "
        "[installation guide](https://github.com/hemiipatu/PiHoleBlocklists/blob/main/docs/INSTALLATION_GUIDE.md)."), "",
        "### Files", "", "| Tier | Domains | Hosts | Domains only | Adblock |", "| :--- | :--- | :--- | :--- | :--- |",
        *(f"| **{tier.capitalize()}** | {count:,} | `{tier}.txt` | `{tier}-domains.txt` | `{tier}-adblock.txt` |"
          for tier, count in counts.items()), "",
        "<details><summary>SHA-256 checksums</summary>", "", "```text",
        *(folder / "sha256sums.txt").read_text(encoding="utf-8").splitlines(), "```", "", "</details>", "",
    ]
    if problems:
        lines += ["### ⚠️ Source problems", "", *(f"- {problem}" for problem in problems), ""]
    if popular:
        lines += ["### 🔎 Newly blocked popular sites", "",
                  f"Among the {POPULAR_SITES:,} most visited sites. Many are ads or trackers; report any mistake as an issue.",
                  "", *(f"- {line}" for line in popular), ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
