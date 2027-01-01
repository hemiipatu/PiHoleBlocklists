#!/usr/bin/env python3
"""Builds the lists: collects the sources, rates every domain, checks which still exist and writes the files."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from builder.database import Database, collect, rate_all
from builder.fetching import fetch_ranking, fetch_source
from builder.lists import find_newly_blocked, write_categories, write_lists, write_notes
from builder.names import read_names, read_tiers

OUTPUT = Path("dist")


def main():
    now = datetime.now(UTC)
    version = os.getenv("BLOCKLIST_VERSION") or f"{now:v%Y.%m.%d}"
    with open("sources.json", encoding="utf-8") as f:
        sources = json.load(f)
    never = read_names("protected.txt") | read_names("whitelist.txt")
    by_hand = read_tiers("tiers.txt")

    with ThreadPoolExecutor(6) as pool:
        ranking = pool.submit(fetch_ranking)
        fetched = dict(zip(sources, pool.map(fetch_source, [source["url"] for source in sources.values()])))

    OUTPUT.mkdir(exist_ok=True)
    with closing(Database(str(OUTPUT / "domains.db"), now.date().isoformat())) as database:
        before = database.read_published()
        listed, since, problems = database.settle_sources(fetched)
        ranks, ranking_problems = database.settle_ranking(ranking.result())
        for name, found in listed.items():
            print(f"{name}: {len(found):,}")
        domains = collect(listed)
        database.save(domains, rate_all(domains, sources, ranks, never, by_hand), ranks, listed, since)
        problems += ranking_problems + database.check_domains()
        published = database.read_published()

    popular = find_newly_blocked(before, published, ranks, list(sources))
    for line in problems:
        print(f"::warning::{line}")
    for line in popular:
        print(f"::warning::Newly blocked popular site: {line}")

    covering = sum(1 << bit for bit, source in enumerate(sources.values()) if source.get("subdomains"))
    lists = OUTPUT / "lists"
    counts = write_lists(lists, published, covering, never, version)
    write_categories(OUTPUT / "categories", published, sources, version)
    write_notes(OUTPUT / "release_notes.md", lists, version, counts, problems, popular)
    for tier, count in counts.items():
        print(f"{tier}: {count:,}")


if __name__ == "__main__":
    main()
