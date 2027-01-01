import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import patch

import build
from builder import database, fetching, names

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "Ads": {"maker": "A", "category": "ads", "trust": 3, "url": "https://ads"},
    "Threats": {"maker": "B", "category": "malware", "trust": 2, "subdomains": True, "url": "https://threats"},
    "Phish": {"maker": "C", "category": "phishing", "trust": 2, "url": "https://phish"},
}
WORKING = {"ads": ["ad.example"], "threats": ["bad.example"], "phish": ["phish.example"]}


def ranking_zip(*domains, name="top-1m.csv") -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(name, "".join(f"{rank},{domain}\r\n" for rank, domain in enumerate(domains, 1)))
    return data.getvalue()


def many(count: int) -> list[str]:
    return [f"d{number}.example" for number in range(count)]


class BuildTests(unittest.TestCase):
    """Whole builds in a temporary folder, a day at a time, with made-up sources and no internet."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(contextlib.chdir(folder.name))
        Path("sources.json").write_text(json.dumps(SOURCES), encoding="utf-8")
        for name, text in (("protected.txt", "bank.example\n"), ("whitelist.txt", "allowed.example\n"), ("tiers.txt", "")):
            Path(name).write_text(text, encoding="utf-8")
        self.build(1)

    def build(self, day: int, **changed) -> str:
        """Builds on a day of January; changed gives a source other domains, or an error. Returns the output."""
        answers = WORKING | {"ranking": ranking_zip("search.example", "photos.example")} | changed

        def urlopen(request, timeout):
            url = request.full_url
            answer = answers["ranking" if url == fetching.RANKING_URL else url.removeprefix("https://")]
            if isinstance(answer, int):
                raise urllib.error.HTTPError(url, answer, "Error", None, None)
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(answer if isinstance(answer, bytes) else "\n".join(answer).encode())

        class Today(build.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2027, 1, day, 5, tzinfo=tz)

        async def check(asked):
            return dict.fromkeys(asked, True)

        output = io.StringIO()
        with (
            patch("builder.fetching.urllib.request.urlopen", urlopen), patch("builder.fetching.time.sleep"),
            patch("build.datetime", Today), patch.object(database.Database.check_domains, "__defaults__", (check,)),
            patch.dict(os.environ, {"BLOCKLIST_VERSION": "v2.0.1"}), contextlib.redirect_stdout(output),
        ):
            build.main()
        return output.getvalue()

    def domains(self, name: str) -> set[str]:
        lines = Path("dist/lists", f"{name}-domains.txt").read_text(encoding="utf-8").splitlines()
        return {line.removesuffix(".example") for line in lines if not line.startswith("#")}

    def notes(self) -> str:
        return Path("dist/release_notes.md").read_text(encoding="utf-8")

    def test_the_first_build(self):
        self.assertEqual(self.domains("basic"), {"ad"})
        self.assertEqual(self.domains("balanced"), {"ad", "bad", "phish"})
        self.assertIn("| **Balanced** | 3 | `balanced.txt` |", self.notes())
        self.assertNotIn("Source problems", self.notes())
        self.assertNotIn("popular", self.notes())

    def test_a_failing_source_keeps_its_own_entries_for_seven_days(self):
        for error in (404, 503, TimeoutError("timed out"), []):
            with self.subTest(error=error):
                Path("dist/domains.db").unlink()
                self.build(1)
                for day in (2, 8):
                    output = self.build(day, threats=error, phish=["new.example"])
                    self.assertEqual(self.domains("balanced"), {"ad", "bad", "new"})
                    self.assertIn("since 2 January 2027, its entries from before are kept until 8 January 2027", self.notes())
                    self.assertIn("::warning::Threats: ", output)
                self.build(9, threats=error)
                self.assertEqual(self.domains("balanced"), {"ad", "phish"})
                self.assertIn("since 2 January 2027, it is left out", self.notes())
                self.build(10)
                self.assertEqual(self.domains("balanced"), {"ad", "bad", "phish"})
                self.assertNotIn("Source problems", self.notes())

    def test_old_entries_are_found_after_the_sources_change_places(self):
        Path("sources.json").write_text(json.dumps(dict(reversed(SOURCES.items()))), encoding="utf-8")
        self.build(2, threats=404)
        self.assertEqual(self.domains("balanced"), {"ad", "bad", "phish"})

    def test_an_unusual_size_is_used_after_seven_days(self):
        for before, after, used in ((3000, 1400, False), (3000, 6100, False), (3000, 1600, True), (900, 10, True)):
            with self.subTest(before=before, after=after):
                Path("dist/domains.db").unlink()
                self.build(1, phish=many(before))
                for day in (2, 8):
                    self.build(day, phish=many(after))
                    self.assertEqual(len(self.domains("balanced")) - 2, after if used else before)
                output = self.build(9, phish=many(after))
                self.assertEqual(len(self.domains("balanced")) - 2, after)
                self.assertEqual("its new entries are used" in output, not used)
                self.assertNotIn("::warning::", self.build(10, phish=many(after)))

    def test_nothing_is_published_when_most_sources_fail(self):
        Path("dist/domains.db").unlink()
        with self.assertRaisesRegex(RuntimeError, "Fewer than half"):
            self.build(20, ads=404, threats=404)

    def test_a_download_is_tried_three_times(self):
        answers = [OSError("reset"), OSError("reset"), io.BytesIO(b"a.example")]
        with patch("builder.fetching.urllib.request.urlopen", side_effect=answers), patch("builder.fetching.time.sleep") as sleep, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(fetching.fetch_source("https://a"), {"a.example"})
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5, 20])

    def test_the_last_ranking_is_used_when_there_is_no_new_one(self):
        for answer in (404, b"<html>Sorry</html>", ranking_zip(), ranking_zip("a.example", name="other.csv"), ranking_zip("a,b")):
            with self.subTest(answer=answer):
                self.build(2, ranking=answer, phish=["phish.example", "search.example"])
                self.assertNotIn("search", self.domains("ultimate"))  # still known to be popular
                self.assertIn("Tranco (ranking of popular sites): unavailable", self.notes())
        Path("dist/domains.db").unlink()
        with self.assertRaisesRegex(RuntimeError, "no ranking"):
            self.build(3, ranking=404)

    def test_a_newly_blocked_popular_site_is_named_once(self):
        both = {"ads": ["ad.example", "photos.example"], "threats": ["bad.example", "photos.example"]}
        line = "photos.example (number 2), from Basic up: Ads, Threats"
        self.assertIn(f"::warning::Newly blocked popular site: {line}\n", self.build(2, **both))
        self.assertIn(f"- {line}\n", self.notes())
        self.assertNotIn("popular", self.build(3, **both))

        self.build(4)
        with patch("builder.lists.POPULAR_SITES", 1):
            self.assertNotIn("popular", self.build(5, **both))
        Path("dist/domains.db").unlink()
        self.assertNotIn("popular", self.build(6, **both))  # a first build has nothing to compare with

    def test_a_popular_site_that_moves_to_a_lower_tier_is_named(self):
        Path("tiers.txt").write_text("ultimate photos.example\n", encoding="utf-8")
        both = {"ads": ["ad.example", "photos.example"], "threats": ["bad.example", "photos.example"]}
        self.assertIn("from Ultimate up", self.build(2, **both))
        Path("tiers.txt").write_text("", encoding="utf-8")
        self.assertIn("from Basic up", self.build(3, **both))

    def test_protected_allowed_and_hand_set_sites(self):
        Path("tiers.txt").write_text("ultimate ad.example\nbalanced tracker.example\n", encoding="utf-8")
        self.build(2, phish=["bank.example", "www.bank.example", "allowed.example", "tracker.example"])
        self.assertEqual(self.domains("basic"), set())
        self.assertEqual(self.domains("balanced"), {"bad", "tracker"})
        self.assertEqual(self.domains("ultimate"), {"ad", "bad", "tracker"})


class HandKeptFilesTests(unittest.TestCase):
    def test_the_approval_workflow_tidies_the_whitelist(self):
        workflow = (ROOT / ".github/workflows/issue_triage.yml").read_text(encoding="utf-8")
        command = re.search(r'run: python -c "(.+)"', workflow)[1]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "whitelist.txt").write_text("# Title\n\nb.example\n\na.example\n", encoding="utf-8")
            subprocess.run([sys.executable, "-c", command], cwd=folder, env={"PYTHONPATH": str(ROOT)}, check=True)
            self.assertEqual(Path(folder, "whitelist.txt").read_text(encoding="utf-8"), "# Title\n\na.example\nb.example\n")

    def test_the_real_files_are_valid(self):
        with contextlib.chdir(ROOT):
            self.assertLessEqual({"github.com", "www.gov.uk", "gravatar.com"}, names.read_names("protected.txt"))
            self.assertTrue(names.read_names("whitelist.txt"))
            self.assertEqual(names.read_tiers("tiers.txt")["plesk.page"], "ultimate")
            with open("sources.json", encoding="utf-8") as f:
                for name, source in json.load(f).items():
                    self.assertEqual(set(source) - {"subdomains"}, {"maker", "category", "trust", "url"}, name)
                    self.assertIn(source["category"], {"ads", "malware", "phishing", "fraud", "scams", "adult", "mixed"}, name)

    def test_tidy_sorts_and_keeps_the_comments(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            Path("list.txt").write_text("# Title\n# More\n\nb.example\n\nA.example\nb.example\n", encoding="utf-8")
            names.tidy("list.txt")
            self.assertEqual(Path("list.txt").read_text(encoding="utf-8"), "# Title\n# More\n\na.example\nb.example\n")
            Path("list.txt").write_text("https://a.example\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "list.txt, line 1"):
                names.tidy("list.txt")


if __name__ == "__main__":
    unittest.main()
