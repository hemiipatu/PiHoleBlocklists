import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import build


def fetch_domains(urls: list[str], whitelist: set[str]) -> set[str]:
    return build.fetch_domains_by_category({"test": urls}, whitelist)["test"]


class ExtractDomainsTests(unittest.TestCase):
    def test_extracts_hosts_file_aliases_and_ignores_inline_comment(self):
        self.assertEqual(
            build.extract_domains("0.0.0.0 first.example second.example # comment"),
            {"first.example", "second.example"},
        )

    def test_extracts_adblock_rule(self):
        self.assertEqual(
            build.extract_domains("||ads.example^$third-party"),
            {"ads.example"},
        )

    def test_ignores_comments_and_invalid_entries(self):
        self.assertEqual(build.extract_domains("# comment"), set())
        self.assertEqual(build.extract_domains("0.0.0.0 localhost"), set())
        self.assertEqual(build.extract_domains("||*.example^"), set())


class FetchDomainsTests(unittest.TestCase):
    def test_not_found_and_gone_sources_are_skipped_when_another_succeeds(self):
        for status in (404, 410):
            with self.subTest(status=status):
                unavailable_url = "https://example.test/unavailable"
                available_url = "https://example.test/available"
                unavailable = urllib.error.HTTPError(
                    unavailable_url, status, "Unavailable", None, None
                )
                response = io.BytesIO(b"0.0.0.0 live.example\n")

                with patch(
                    "build.urllib.request.urlopen",
                    side_effect=[unavailable, response],
                ):
                    domains = fetch_domains(
                        [unavailable_url, available_url], set()
                    )

                self.assertEqual(domains, {"live.example"})

    def test_all_permanently_missing_sources_fail(self):
        for status in (404, 410):
            with self.subTest(status=status):
                url = "https://example.test/unavailable"
                unavailable = urllib.error.HTTPError(
                    url, status, "Unavailable", None, None
                )

                with (
                    patch("build.urllib.request.urlopen", side_effect=unavailable),
                    self.assertRaisesRegex(
                        RuntimeError, "No sources could be fetched"
                    ),
                ):
                    fetch_domains([url], set())

    def test_category_without_domains_fails(self):
        gone = urllib.error.HTTPError(
            "https://example.test/gone", 404, "Not Found", None, None
        )
        for reason, phishing in (("gone", gone), ("empty", io.BytesIO(b"# nothing\n"))):
            with (
                self.subTest(reason=reason),
                patch(
                    "build.urllib.request.urlopen",
                    side_effect=[io.BytesIO(b"0.0.0.0 bad.example\n"), phishing],
                ),
                self.assertRaisesRegex(RuntimeError, "No domains found for: phishing"),
            ):
                build.fetch_domains_by_category(
                    {
                        "malware": ["https://example.test/malware"],
                        "phishing": ["https://example.test/phishing"],
                    },
                    set(),
                )

    def test_temporary_read_timeout_retries_source(self):
        response = io.BytesIO(b"0.0.0.0 live.example\n")

        with (
            patch(
                "build.urllib.request.urlopen",
                side_effect=[TimeoutError("read timed out"), response],
            ) as urlopen,
            patch("build.time.sleep"),
        ):
            domains = fetch_domains(
                ["https://example.test/list"], set()
            )

        self.assertEqual(domains, {"live.example"})
        self.assertEqual(urlopen.call_count, 2)

    def test_source_failure_aborts_build(self):
        with (
            patch("build.urllib.request.urlopen", side_effect=OSError("offline")),
            patch("build.time.sleep"),
            self.assertRaisesRegex(RuntimeError, "Failed to fetch source"),
        ):
            fetch_domains(["https://example.test/list"], set())


class WriteTierFileTests(unittest.TestCase):
    def test_unchanged_domains_preserve_existing_file(self):
        with tempfile.TemporaryDirectory() as output_dir:
            output_path = Path(output_dir) / "basic.txt"
            original_content = "# Previous version\n0.0.0.0 ads.example\n"
            output_path.write_text(original_content, encoding="utf-8")

            with patch.object(build, "OUTPUT_DIR", output_dir):
                build.write_tier_file("basic.txt", {"ads.example"}, "Basic")

            self.assertEqual(output_path.read_text(encoding="utf-8"), original_content)


class CategoryBuildTests(unittest.TestCase):
    def test_category_domains_merge_across_tiers_and_aliases(self):
        all_categories = {}

        tier_domains = build.add_category_domains(
            all_categories,
            {
                "malware": {"first.example"},
                "malware_extra": {"second.example"},
            },
        )

        self.assertEqual(tier_domains, {"first.example", "second.example"})
        self.assertEqual(
            all_categories,
            {"malware": {"first.example", "second.example"}},
        )

    def test_category_file_uses_existing_hosts_format(self):
        with tempfile.TemporaryDirectory() as output_dir:
            output_path = Path(output_dir) / "scam.txt"

            with patch.object(build, "OUTPUT_DIR", output_dir):
                build.write_category_file("scam", {"a.example", "b.example"})

            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                "# Category: scam\n"
                "# Total Unique Entries: 2\n"
                "0.0.0.0 a.example\n"
                "0.0.0.0 b.example\n",
            )


if __name__ == "__main__":
    unittest.main()