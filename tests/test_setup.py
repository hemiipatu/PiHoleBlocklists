import hashlib
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

SETUP = Path(__file__).resolve().parent.parent / "setup.sh"
PROJECT = "https://github.com/hemiipatu/piholeblocklists"
RAW = "https://raw.githubusercontent.com/hemiipatu/piholeblocklists"
LATEST = f"{PROJECT}/releases/latest/download"

# The parts of Pi-hole's gravity database the script touches, with the triggers that act on them
SCHEMA = """
CREATE TABLE "group" (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
INSERT INTO "group" (id, name) VALUES (0, 'Default'), (1, 'Children'), (2, 'Guests');
CREATE TABLE adlist (id INTEGER PRIMARY KEY AUTOINCREMENT, address TEXT NOT NULL, enabled BOOLEAN NOT NULL DEFAULT 1,
    comment TEXT, type INTEGER NOT NULL DEFAULT 0, UNIQUE(address, type));
CREATE TABLE adlist_by_group (adlist_id INTEGER NOT NULL REFERENCES adlist (id),
    group_id INTEGER NOT NULL REFERENCES "group" (id), PRIMARY KEY (adlist_id, group_id)) WITHOUT ROWID;
CREATE TRIGGER tr_adlist_add AFTER INSERT ON adlist
    BEGIN INSERT INTO adlist_by_group (adlist_id, group_id) VALUES (NEW.id, 0); END;
CREATE TRIGGER tr_adlist_delete AFTER DELETE ON adlist
    BEGIN DELETE FROM adlist_by_group WHERE adlist_id = OLD.id; END;
"""

# Answers from $FAKE/<last part of the address> and notes every address asked for
CURL = """#!/usr/bin/env bash
while [ $# -gt 0 ]; do
  case "$1" in -o) output="$2"; shift ;; -H) shift ;; http*) url="$1" ;; esac
  shift
done
echo "$url" >> "$FAKE/asked"
[ -f "$FAKE/${url##*/}" ] || exit 22
cat "$FAKE/${url##*/}" > "${output:-/dev/stdout}"
"""
PIHOLE = """#!/usr/bin/env bash
if [ "$1" = --help ]; then echo "allow, allowlist"; else echo "$*" >> "$FAKE/pihole"; fi
"""


# Every GitHub runner has sqlite3, so there it fails rather than skipping
@unittest.skipUnless(shutil.which("sqlite3") or os.getenv("CI"), "sqlite3 is not installed")
class SetupTests(unittest.TestCase):
    """Runs setup.sh against a made-up Pi-hole, without root or the internet."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.database = self.folder / "gravity.db"
        self.sql(SCHEMA)

        script = SETUP.read_text(encoding="utf-8")
        for real, fake in (('"/etc/pihole/gravity.db"', f'"{self.database}"'), ('[ "$EUID" -ne 0 ]', "false")):
            self.assertEqual(script.count(real), 1)
            script = script.replace(real, fake)
        (self.folder / "setup.sh").write_text(script, encoding="utf-8")

        for name, content in (("curl", CURL), ("pihole", PIHOLE)):
            path = self.folder / "bin" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content, encoding="utf-8")
            path.chmod(0o755)

        (self.folder / "latest").write_text('  "tag_name": "v1.0.200",\n', encoding="utf-8")
        (self.folder / "whitelist.txt").write_text("# Allowed\n\nallowed.example\n", encoding="utf-8")
        checksums = ""
        for tier in ("basic", "balanced", "ultimate"):
            content = f"0.0.0.0 {tier}.example\n"
            (self.folder / f"{tier}.txt").write_text(content, encoding="utf-8")
            checksums += f"{hashlib.sha256(content.encode()).hexdigest()}  {tier}.txt\n"
        (self.folder / "sha256sums.txt").write_text(checksums, encoding="utf-8")

    def sql(self, script: str):
        connection = sqlite3.connect(self.database)
        connection.executescript(script)
        connection.close()

    def add(self, *addresses: str, enabled: int = 1):
        for address in addresses:
            self.sql(f"INSERT INTO adlist (address, enabled) VALUES ('{address}', {enabled})")

    def lists(self) -> list[tuple[str, int, list[int]]]:
        """Each list's address, whether it is enabled, and its groups."""
        connection = sqlite3.connect(self.database)
        rows = connection.execute("SELECT id, address, enabled FROM adlist ORDER BY id").fetchall()
        groups = connection.execute("SELECT adlist_id, group_id FROM adlist_by_group ORDER BY group_id").fetchall()
        connection.close()
        return [(address, enabled, [group for owner, group in groups if owner == id_]) for id_, address, enabled in rows]

    def run_setup(self, platform: int, tier: int) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", self.folder / "setup.sh"], input=f"{platform}\n{tier}\n", text=True, capture_output=True,
            env={"PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}", "FAKE": str(self.folder)},
            start_new_session=True, timeout=30, check=False,  # no terminal, so the answers come from input
        )

    def read(self, name: str) -> str:
        path = self.folder / name
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_the_list_added_always_leads_to_the_newest_release(self):
        for tier, name in ((1, "basic"), (2, "balanced"), (3, "ultimate")):
            with self.subTest(tier=name):
                result = self.run_setup(1, tier)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.lists(), [(f"{LATEST}/{name}.txt", 1, [0])])
                # The file checked against the checksums is the release's own
                self.assertIn(f"{PROJECT}/releases/download/v1.0.200/{name}.txt\n", self.read("asked"))

        self.assertIn("-g\n", self.read("pihole"))
        self.assertIn("allow --comment Auto-added via Repository Setup allowed.example\n", self.read("pihole"))

    def test_entries_from_every_earlier_setup_script_are_replaced(self):
        self.add(
            f"{PROJECT}/releases/download/v1.0.111/ultimate.txt",
            f"{PROJECT}/releases/download/v1.0.155/basic.txt",
            f"{PROJECT}/releases/download/latest/balanced.txt",
            f"{RAW}/main/blocklists/ultimate.txt",
            "https://github.com/hemiipatu/PiHoleBlocklists/releases/download/v1.0.112/ultimate.txt",
        )
        result = self.run_setup(1, 1)
        self.assertEqual(self.lists(), [(f"{LATEST}/basic.txt", 1, [0])])
        self.assertIn(f"    {PROJECT}/releases/download/v1.0.111/ultimate.txt\n", result.stdout)

    def test_other_lists_stay(self):
        others = [
            "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
            "https://github.com/someone/piholeblocklists/releases/download/v1.0.1/basic.txt",
            f"{RAW}/master/blocklists/malware.txt",
            f"{PROJECT}/releases/download/v1.0.155/whitelist.txt",
        ]
        self.add(*others, enabled=0)
        self.run_setup(1, 2)
        self.assertEqual(self.lists(), [*((address, 0, [0]) for address in others), (f"{LATEST}/balanced.txt", 1, [0])])

    def test_groups_carry_over_to_the_new_entry(self):
        self.add(f"{PROJECT}/releases/download/v1.0.111/ultimate.txt", f"{PROJECT}/releases/download/v1.0.112/ultimate.txt")
        self.sql("DELETE FROM adlist_by_group; INSERT INTO adlist_by_group VALUES (1, 1), (2, 1), (2, 2);")
        self.run_setup(1, 1)
        self.assertEqual(self.lists(), [(f"{LATEST}/basic.txt", 1, [1, 2])])

    def test_the_new_entry_has_its_own_id(self):
        # Pi-hole keeps downloads by ID: with the old one it could go on using the old tier
        self.add(f"{LATEST}/ultimate.txt")
        self.run_setup(1, 1)
        connection = sqlite3.connect(self.database)
        self.assertEqual(connection.execute("SELECT id FROM adlist").fetchall(), [(2,)])
        connection.close()

    def test_running_it_again_keeps_the_entry_and_its_groups_and_turns_it_on(self):
        self.add(f"{LATEST}/basic.txt", enabled=0)
        self.sql("UPDATE adlist_by_group SET group_id = 2")
        result = self.run_setup(1, 1)
        self.assertEqual(self.lists(), [(f"{LATEST}/basic.txt", 1, [2])])
        self.assertNotIn("earlier entries", result.stdout)

    def test_an_entry_already_there_keeps_its_groups_when_others_are_replaced(self):
        self.add(f"{LATEST}/basic.txt", f"{PROJECT}/releases/download/v1.0.111/ultimate.txt")
        self.sql("DELETE FROM adlist_by_group; INSERT INTO adlist_by_group VALUES (1, 2), (2, 1);")
        self.run_setup(1, 1)
        self.assertEqual(self.lists(), [(f"{LATEST}/basic.txt", 1, [1, 2])])

    def test_a_wrong_checksum_changes_nothing(self):
        old = f"{PROJECT}/releases/download/v1.0.111/basic.txt"
        self.add(old)
        (self.folder / "basic.txt").write_text("0.0.0.0 changed.example\n", encoding="utf-8")
        result = self.run_setup(1, 1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Checksum mismatch", result.stdout)
        self.assertEqual(self.lists(), [(old, 1, [0])])
        self.assertEqual(self.read("pihole"), "")

    def test_a_database_error_changes_nothing(self):
        old = f"{PROJECT}/releases/download/v1.0.111/basic.txt"
        self.add(old)
        self.sql("CREATE TRIGGER fail BEFORE DELETE ON adlist BEGIN SELECT RAISE(ABORT, 'no'); END;")
        result = self.run_setup(1, 1)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.lists(), [(old, 1, [0])])
        self.assertEqual(self.read("pihole"), "")

    def test_adguard_home_gets_the_same_address_and_pi_hole_is_left_alone(self):
        result = self.run_setup(2, 3)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"4. URL: {LATEST}/ultimate.txt\n", result.stdout)
        self.assertEqual(self.lists(), [])
        self.assertEqual(self.read("pihole"), "")


if __name__ == "__main__":
    unittest.main()
