"""The database of every listed domain: who lists it, how popular it is, its tier and whether it still exists."""
import asyncio
import sqlite3
from datetime import date, timedelta

from .dns_check import check_all
from .rating import rate

CHECKS_PER_BUILD = 300_000  # about 9 minutes; every domain gets its turn in about a week
DEAD_AFTER_DAYS = 14  # how long a domain has to be gone before the lists leave it out
CONTROL_NAMES = ("google.com", "github.com", "wikipedia.org")  # if these are gone, the checks are wrong
KEEP_DAYS = 7  # how long a failing source's old entries are used
UNUSUAL_CHANGE = 1_000  # domains; a source that halves or doubles by fewer than this is still used
REMEMBERED_RANKS = 100_000  # kept for a day without a new ranking


def long_date(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


class Database:
    def __init__(self, filename: str, today: str):
        self.today = today
        self.db = sqlite3.connect(filename)
        self.db.executescript("""
            PRAGMA synchronous = OFF;
            CREATE TABLE IF NOT EXISTS domains (
                name TEXT PRIMARY KEY, sources INTEGER, rank INTEGER, tier TEXT, first_seen TEXT, last_seen TEXT,
                checked TEXT, gone_since TEXT
            ) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS sources (name TEXT PRIMARY KEY, bit INTEGER, size INTEGER, problem_since TEXT);
            CREATE TABLE IF NOT EXISTS ranking (name TEXT PRIMARY KEY, rank INTEGER) WITHOUT ROWID;
        """)

    def close(self):
        self.db.close()

    def settle_sources(self, fetched: dict[str, set[str] | None]) -> tuple[dict[str, set[str]], dict[str, str], list[str]]:
        """
        What to use for each source: its new domains, or the ones from the last build for up to KEEP_DAYS when it
        can't be downloaded, is empty, or has less than half or more than double the domains it had. Returns the
        domains, the day each problem was first seen, and a note about each problem.
        """
        known = {name: row for name, *row in self.db.execute("SELECT name, bit, size, problem_since FROM sources")}
        used, since, notes = {}, {}, []
        for name, found in fetched.items():
            bit, size, problem_since = known.get(name, (None, None, None))
            if not found:
                problem = "unavailable" if found is None else "empty"
            elif size and abs(len(found) - size) >= UNUSUAL_CHANGE and not size / 2 <= len(found) <= size * 2:
                problem = f"unusual size ({len(found):,} domains, was {size:,})"
            else:
                used[name] = found
                continue
            first = date.fromisoformat(problem_since or self.today)
            last = first + timedelta(KEEP_DAYS - 1)
            if bit is not None and size and date.fromisoformat(self.today) <= last:
                used[name] = {n for (n,) in self.db.execute("SELECT name FROM domains WHERE sources >> ? & 1", (bit,))}
                action = f"its entries from before are kept until {long_date(last)}"
            else:
                used[name] = found or set()
                action = "its new entries are used" if found else "it is left out"
            since[name] = first.isoformat()
            notes.append(f"{name}: {problem} since {long_date(first)}, {action}")
        if sum(map(bool, used.values())) * 2 < len(used):
            raise RuntimeError("Fewer than half of the sources can be used, so nothing is published.")
        return used, since, notes

    def settle_ranking(self, ranking: dict[str, int] | None) -> tuple[dict[str, int], list[str]]:
        """The ranking to use: the new one, or the last one's most visited sites, with a note."""
        if ranking:
            with self.db:
                self.db.execute("DELETE FROM ranking")
                self.db.executemany("INSERT INTO ranking VALUES (?, ?)", (
                    (name, rank) for name, rank in ranking.items() if rank <= REMEMBERED_RANKS))
            return ranking, []
        old = dict(self.db.execute("SELECT name, rank FROM ranking"))
        if not old:
            raise RuntimeError("There is no ranking of popular sites, so their risk can't be rated.")
        return old, ["Tranco (ranking of popular sites): unavailable, the last one is used"]

    def save(self, domains: dict[str, int], tiers: dict[str, str | None], ranking: dict[str, int],
             sources: dict[str, set[str]], since: dict[str, str]):
        """Stores this build. What was known about a domain is kept, and domains that no source lists are removed."""
        with self.db:
            self.db.execute("DELETE FROM sources")
            self.db.executemany("INSERT INTO sources VALUES (?, ?, ?, ?)", (
                (name, bit, len(found), since.get(name))
                for bit, (name, found) in enumerate(sources.items())))
            self.db.executemany(
                "INSERT INTO domains VALUES (?, ?, ?, ?, ?, ?, NULL, NULL) ON CONFLICT (name) DO UPDATE SET "
                "sources = excluded.sources, rank = excluded.rank, tier = excluded.tier, last_seen = excluded.last_seen",
                ((name, domains[name], ranking.get(name.removeprefix("www.")), tiers[name], self.today, self.today)
                 for name in sorted(domains)))
            self.db.execute("DELETE FROM domains WHERE last_seen < ?", (self.today,))

    def check_domains(self, check=check_all) -> list[str]:
        """Looks up the domains that were checked longest ago, new ones first. Returns a note when that went wrong."""
        names = [name for (name,) in self.db.execute(
            "SELECT name FROM domains WHERE tier IS NOT NULL AND checked IS NOT ? ORDER BY checked LIMIT ?",
            (self.today, CHECKS_PER_BUILD))]
        exists = asyncio.run(check([*CONTROL_NAMES, *names]))
        controls = [exists.pop(name, False) for name in CONTROL_NAMES]
        if not all(controls) or len(exists) < len(names) * 0.8:
            return ["DNS checks: the answers look wrong, so they were not used"]
        with self.db:
            self.db.executemany(
                "UPDATE domains SET checked = ?, "
                "gone_since = CASE WHEN ? THEN NULL ELSE coalesce(gone_since, ?) END WHERE name = ?",
                ((self.today, found, self.today, name) for name, found in exists.items()))
        print(f"checked: {len(exists):,}, gone: {sum(not found for found in exists.values()):,}")
        return []

    def read_published(self) -> dict[str, tuple[str, int]]:
        """Each domain to publish with its lowest tier and its sources, so without the dead ones."""
        # Compared with the last check and not with today, so one failed check is never enough
        return {name: (tier, bits) for name, tier, bits, checked, gone_since in self.db.execute(
            "SELECT name, tier, sources, checked, gone_since FROM domains WHERE tier IS NOT NULL")
            if not gone_since or date.fromisoformat(checked) - date.fromisoformat(gone_since) < timedelta(DEAD_AFTER_DAYS)}


def collect(listed: dict[str, set[str]]) -> dict[str, int]:
    """Each domain with the sources that list it, as a number with one bit for each source, in order."""
    domains: dict[str, int] = {}
    for position, names in enumerate(listed.values()):
        for name in names:
            domains[name] = domains.get(name, 0) | 1 << position
    for name in domains:  # whoever lists example.com means www.example.com too
        if name.startswith("www."):
            domains[name] |= domains.get(name.removeprefix("www."), 0)
    return domains


def rate_all(domains: dict[str, int], sources: dict[str, dict], ranking: dict[str, int],
             never: set[str], by_hand: dict[str, str]) -> dict[str, str | None]:
    """Each domain's lowest tier, or None when no tier blocks it. by_hand: see read_tiers."""
    def describe(bits: int):
        found = [source for position, source in enumerate(sources.values()) if bits >> position & 1]
        categories = {s["category"] for s in found}
        return [(s["maker"], s["trust"]) for s in found], categories <= {"adult", "mixed"} and "adult" in categories

    described = {bits: describe(bits) for bits in set(domains.values())}
    return {
        name: None if name in never else by_hand.get(name) or rate(
            described[bits][0], ranking.get(name.removeprefix("www.")), described[bits][1])
        for name, bits in domains.items()
    }
