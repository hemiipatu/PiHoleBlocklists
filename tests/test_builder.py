import asyncio
import contextlib
import hashlib
import io
import re
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from builder import database, dns_check, lists, names
from builder.rating import rate


class RateTests(unittest.TestCase):
    def check(self, cases):
        for listings, rank, expected in cases:
            with self.subTest(listings=listings, rank=rank):
                self.assertEqual(rate(listings, rank, adult_only=False), expected)

    def test_trust_decides_the_tier_of_an_unknown_domain(self):
        self.check([([("A", 3)], None, "basic"), ([("A", 2)], None, "balanced"), ([("A", 1)], None, "ultimate")])

    def test_makers_add_up_but_one_makers_lists_do_not(self):
        self.check([([("A", 2), ("B", 1)], None, "basic"), ([("A", 2), ("A", 1)], None, "balanced")])

    def test_a_popular_site_needs_more_proof(self):
        self.check([
            ([("A", 3)], 1_000_001, "basic"), ([("A", 3)], 1_000_000, "balanced"), ([("A", 3)], 100_000, "ultimate"),
            ([("A", 3)], 10_000, "ultimate"), ([("A", 3)], 1_000, None), ([("A", 2)], 10_000, None),
        ])

    def test_popularity_counts_half_when_makers_agree(self):
        self.check([([("A", 3), ("B", 1)], 25, "balanced"), ([("A", 3), ("B", 2)], 25, "basic")])

    def test_adult_sites_are_only_in_ultimate_however_popular(self):
        self.assertEqual(rate([("A", 3), ("B", 3)], None, adult_only=True), "ultimate")
        self.assertEqual(rate([("A", 1)], 1, adult_only=True), "ultimate")


SOURCES = {
    "Ads": {"maker": "A", "trust": 3, "category": "ads"},
    "Threats": {"maker": "B", "trust": 2, "category": "threats"},
    "Adult": {"maker": "A", "trust": 1, "category": "adult"},
    "Mixed": {"maker": "C", "trust": 2, "category": "mixed"},
}


class DatabaseTests(unittest.TestCase):
    def rate_all(self, listed, ranking=None, never=(), by_hand=None):
        return database.rate_all(database.collect(listed), SOURCES, ranking or {}, set(never), by_hand or {})

    def test_each_domain_gets_the_tier_of_the_sources_that_list_it(self):
        self.assertEqual(
            self.rate_all({"Ads": {"ad.example"}, "Threats": {"bad.example"}, "Adult": {"xxx.example", "bad.example"}}),
            {"ad.example": "basic", "bad.example": "basic", "xxx.example": "ultimate"})

    def test_a_mixed_list_does_not_decide_that_a_site_is_or_is_not_adult(self):
        tiers = self.rate_all({"Ads": set(), "Threats": set(), "Adult": {"xxx.example"}, "Mixed": {"xxx.example", "other.example"}})
        self.assertEqual(tiers, {"xxx.example": "ultimate", "other.example": "balanced"})

    def test_www_has_the_rank_and_the_sources_of_its_site(self):
        tiers = self.rate_all({"Ads": {"ad.example"}, "Threats": {"www.ad.example", "www.big.example"}, "Adult": set()},
                              {"ad.example": 5, "big.example": 5})
        self.assertEqual(tiers, {"ad.example": None, "www.ad.example": "basic", "www.big.example": None})

    def test_a_protected_site_is_in_no_tier(self):
        self.assertEqual(self.rate_all({"Ads": {"bank.example"}, "Threats": {"bank.example"}, "Adult": set()},
                                       never={"bank.example"}), {"bank.example": None})

    def test_domains_are_read_from_every_format(self):
        for line, expected in {
            "0.0.0.0 a.example b.example # note": ["a.example", "b.example"], "||A.example^": ["a.example"],
            "*.a.example": ["a.example"], "a.example": ["a.example"], "@@||a.example^": [], "! a.example": [],
            "0.0.0.0": [], "0.0.0.0 0.0.0.0": [], "||a.example^$third-party": [], "||a.*^": [], "127.0.0.1 localhost": [],
            "x.a.xn--p1ai": ["x.a.xn--p1ai"], "": [],
        }.items():
            with self.subTest(line=line):
                self.assertEqual(names.extract_domains(line), expected)


class TiersFileTests(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "tiers.txt")
            path.write_text(text, encoding="utf-8")
            return names.read_tiers(str(path))

    def test_a_tier_set_by_hand_wins_but_not_over_a_protected_site(self):
        by_hand = self.read("# Note\n\nultimate ad.example\nbalanced bank.example\n")
        tiers = database.rate_all({"ad.example": 1, "www.ad.example": 1, "bank.example": 1}, SOURCES, {}, {"bank.example"}, by_hand)
        self.assertEqual(tiers, {"ad.example": "ultimate", "www.ad.example": "ultimate", "bank.example": None})

    def test_a_mistake_stops_the_build(self):
        for line in ("ad.example", "everywhere ad.example", "basic https://ad.example"):
            with self.subTest(line=line), self.assertRaises((RuntimeError, ValueError)):
                self.read(line)


class DeadDomainTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = str(Path(folder.name, "domains.db"))

    def day(self, day, gone=(), names=("a.example", "b.example"), silent=()):
        """A build on a day of January, with the domains that are gone or get no answer that day."""
        async def check(asked):
            self.asked = [name for name in asked if name not in database.CONTROL_NAMES]
            return {name: name not in gone for name in asked if name not in silent}

        with contextlib.closing(database.Database(self.file, f"2027-01-{day:02}")) as db, contextlib.redirect_stdout(io.StringIO()):
            db.save(dict.fromkeys(names, 1), dict.fromkeys(names, "basic"), {}, {"Ads": set(names)}, {})
            self.notes = db.check_domains(check)
            return set(db.read_published())

    def test_a_domain_goes_after_fourteen_days_and_comes_back(self):
        for day in (1, 8, 14):
            self.assertEqual(self.day(day, gone={"a.example"}), {"a.example", "b.example"})
        self.assertEqual(self.day(15, gone={"a.example"}), {"b.example"})
        self.assertEqual(self.day(16), {"a.example", "b.example"})
        self.assertEqual(self.day(30, gone={"a.example"}), {"a.example", "b.example"})

    def test_one_failed_check_long_ago_is_not_enough(self):
        self.day(1, gone={"a.example"})
        with unittest.mock.patch("builder.database.CHECKS_PER_BUILD", 0):
            self.assertEqual(self.day(20), {"a.example", "b.example"})

    def test_no_answer_changes_nothing(self):
        names = [f"{letter}.example" for letter in "abcdefgh"]
        self.day(1, gone={"a.example"}, names=names)
        self.day(15, names=names, silent={"a.example"})
        self.assertNotIn("a.example", self.day(16, gone={"a.example"}, names=names))

    def test_broken_checks_are_not_used(self):
        for day, broken in ((15, {"gone": {"a.example", "github.com"}}), (15, {"gone": {"a.example"}, "silent": {"b.example"}})):
            with self.subTest(broken=broken):
                self.day(1, gone={"a.example"})
                self.assertEqual(self.day(day, **broken), {"a.example", "b.example"})
                self.assertEqual(len(self.notes), 1)

    def test_new_domains_first_then_the_oldest_check(self):
        names = ["a.example", "b.example", "c.example"]
        with unittest.mock.patch("builder.database.CHECKS_PER_BUILD", 1):
            asked = []
            for day, known in ((1, names[:2]), (2, names[:2]), (3, names), (4, names), (5, names)):
                self.day(day, names=known)
                asked += self.asked
        self.assertEqual(asked, ["a.example", "b.example", "c.example", "a.example", "b.example"])


class FormatTests(unittest.TestCase):
    def test_adblock_rules_only_cover_subdomains_when_a_source_means_it(self):
        names = {"wide.example": 1, "ads.wide.example": 2, "exact.example": 2, "x.exact.example": 2, "host.example": 1, "y.host.example": 2}
        self.assertEqual(
            lists.adblock_rules(names, 1, {"shop.host.example"}),
            ["exact.example", "host.example", "||wide.example^", "x.exact.example", "y.host.example"])

    def test_every_format_holds_the_lower_tiers_too(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name, "lists")
            counts = lists.write_lists(folder, {"b.example": ("balanced", 1), "a.example": ("basic", 2)}, 1, set(), "v1")
            self.assertEqual(counts, {"basic": 1, "balanced": 2, "ultimate": 2})
            for file, mark, expected in (
                ("balanced.txt", "#", ["0.0.0.0 a.example", "0.0.0.0 b.example"]), ("balanced-domains.txt", "#", ["a.example", "b.example"]),
                ("balanced-adblock.txt", "!", ["a.example", "||b.example^"]), ("basic.txt", "#", ["0.0.0.0 a.example"]),
            ):
                text = (folder / file).read_text()
                self.assertEqual([line for line in text.splitlines() if line[0] != mark], expected)
                self.assertIn(f"{mark} Number of entries: {len(expected)}\n", text)
            sums = dict(reversed(line.split()) for line in (folder / "sha256sums.txt").read_text().splitlines())
            self.assertEqual(len(sums), 9)
            self.assertEqual(sums["basic.txt"], hashlib.sha256((folder / "basic.txt").read_bytes()).hexdigest())

    def test_category_lists_hold_what_their_sources_list(self):
        sources = {name: {"category": name} for name in ("ads", "adult", "mixed")}
        with tempfile.TemporaryDirectory() as name:
            lists.write_categories(Path(name), {"a.example": ("basic", 0b101), "x.example": ("ultimate", 0b010)}, sources, "v1")
            found = {path.stem: re.findall(r"^0.0.0.0 (.+)$", path.read_text(), re.MULTILINE) for path in Path(name).iterdir()}
        self.assertEqual(found, {"advertisement": ["a.example"], "malware": ["a.example"], "pornography": ["x.example"],
                                 "phishing": [], "fraudulent": [], "scam": []})


class DnsCheckTests(unittest.TestCase):
    """Against a small DNS server on this computer."""

    def check(self, answers):
        """answers: for each name, its reply code each time it is asked, or None for no reply."""
        class Server(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.transport = transport

            def datagram_received(self, data, addr):
                labels, position = [], 12
                while data[position]:
                    labels.append(data[position + 1:position + 1 + data[position]].decode())
                    position += data[position] + 1
                code = answers[".".join(labels)].pop(0)
                if code is not None:
                    self.transport.sendto(data[:2] + bytes([0x81, 0x80 | code]) + data[4:], addr)

        async def run():
            transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(Server, local_addr=("127.0.0.1", 0))
            with (
                unittest.mock.patch("builder.dns_check.SERVERS", ("127.0.0.1",)), unittest.mock.patch("builder.dns_check.TIMEOUT", 0.1),
                unittest.mock.patch("builder.dns_check.PORT", transport.get_extra_info("sockname")[1]),
            ):
                try:
                    return await dns_check.check_all(list(answers))
                finally:
                    transport.close()

        return asyncio.run(run())

    def test_what_each_answer_means(self):
        self.assertEqual(self.check({
            "here.example": [0], "gone.example": [3], "broken.example": [2, 2, 2], "refused.example": [5, 5, 5],
            "silent.example": [None, None, None], "slow.example": [None, 0], "flaky.example": [2, None, 2], "late.example": [2, 2, 3],
        }), {"here.example": True, "gone.example": False, "broken.example": False, "slow.example": True, "late.example": False})


if __name__ == "__main__":
    unittest.main()
