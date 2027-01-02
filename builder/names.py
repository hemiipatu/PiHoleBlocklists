"""Reads domain names: from the sources' files, and from the lists that are kept by hand."""
import ipaddress
import re

from .rating import TIERS

DOMAIN_REGEX = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,}|xn--[a-z0-9-]+)")


def extract_domains(line: str) -> list[str]:
    """The domains in one line of a hosts file, an Adblock list or a plain list."""
    line = line.split("#", 1)[0].strip().lower()
    if not line or line.startswith(("!", "//")):
        return []
    parts = line.split()
    if len(parts) > 1:
        try:
            ipaddress.ip_address(parts[0])
            parts = parts[1:]
        except ValueError:
            # No address in front, as in a plain list, so every part may be a name
            pass
    # "||example.com^" and "*.example.com" mean example.com and everything under it
    names = (part.removeprefix("||").removeprefix("*.").removesuffix("^") for part in parts)
    return [name for name in names if DOMAIN_REGEX.fullmatch(name)]


def read_lines(filename: str) -> list[tuple[int, str]]:
    """The lines with something on them, with their numbers."""
    with open(filename, encoding="utf-8") as f:
        lines = [(number, line.strip()) for number, line in enumerate(f, 1)]
    return [(number, line) for number, line in lines if line and not line.startswith("#")]


def check_name(name: str, filename: str, number: int) -> str:
    # A typing mistake would leave a site unprotected without anyone noticing
    if not DOMAIN_REGEX.fullmatch(name):
        raise RuntimeError(f"{filename}, line {number}: '{name}' is not a domain in lower case.")
    return name


def read_names(filename: str) -> set[str]:
    """The names in protected.txt or whitelist.txt, and their www. versions."""
    names = {check_name(line, filename, number) for number, line in read_lines(filename)}
    return names | {f"www.{name}" for name in names}


def read_tiers(filename: str) -> dict[str, str]:
    """The tiers set by hand in tiers.txt, also for each domain's www. version."""
    tiers = {}
    for number, line in read_lines(filename):
        tier, _, name = line.partition(" ")
        if tier not in TIERS:
            raise RuntimeError(f"{filename}, line {number}: '{tier}' is not a tier.")
        name = check_name(name.strip(), filename, number)
        tiers[name] = tiers[f"www.{name}"] = tier
    return tiers


def tidy(filename: str):
    """Sorts a list of names and removes repeats. The comments at the top stay."""
    names = sorted({check_name(line.lower(), filename, number) for number, line in read_lines(filename)})
    with open(filename, encoding="utf-8") as f:
        comments = [line for line in f if line.startswith("#")]
    with open(filename, "w", encoding="utf-8") as f:
        f.writelines([*comments, "\n"] if comments else [])
        f.writelines(f"{name}\n" for name in names)
