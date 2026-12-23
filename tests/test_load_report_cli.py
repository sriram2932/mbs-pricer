import contextlib
import io
import json
import unittest
from pathlib import Path

from mbs_pricer import report
from mbs_pricer.cashflow import project_cashflows
from mbs_pricer.cli import main
from mbs_pricer.model import Pool, find_pool, load_pools, pool_warnings, validate_pool
from mbs_pricer.pricing import price_pool

DATA = Path(__file__).resolve().parent.parent / "data"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestLoading(unittest.TestCase):
    def test_json_and_csv_agree(self):
        from_json = load_pools(DATA / "sample_pools.json")
        from_csv = load_pools(DATA / "sample_pools.csv")
        self.assertEqual(from_json, from_csv)
        self.assertEqual(len(from_json), 4)

    def test_sample_pools_are_valid_and_quiet(self):
        for pool in load_pools(DATA / "sample_pools.json"):
            self.assertEqual(validate_pool(pool), [])
            self.assertEqual(pool_warnings(pool), [])

    def test_find_pool_partial_and_exact(self):
        pools = load_pools(DATA / "sample_pools.json")
        self.assertEqual(find_pool(pools, "premium").id, "premium-30yr")
        self.assertEqual(find_pool(pools, "fifteen-year").id, "fifteen-year")

    def test_find_pool_ambiguous_and_missing(self):
        pools = load_pools(DATA / "sample_pools.json")
        with self.assertRaises(ValueError):
            find_pool(pools, "30 year")
        with self.assertRaises(ValueError):
            find_pool(pools, "nope")

    def test_validation_catches_bad_pools(self):
        bad = Pool("x", "X", -1, 5.0, 6.0, 0, -3, -10)
        errors = validate_pool(bad)
        self.assertGreaterEqual(len(errors), 4)

    def test_warnings_flag_wide_fee(self):
        pool = Pool("x", "X", 1000, 7.0, 5.0, 300, 0, 100)
        self.assertTrue(any("fee strip" in w for w in pool_warnings(pool)))


class TestReports(unittest.TestCase):
    def setUp(self):
        self.pools = load_pools(DATA / "sample_pools.json")

    def test_no_long_dashes_anywhere(self):
        priced = [price_pool(p, 5.2) for p in self.pools]
        texts = [
            report.list_text(self.pools),
            report.compare_text(priced, 5.2),
            report.compare_markdown(priced, 5.2),
            report.cashflows_text(project_cashflows(self.pools[0]), self.pools[0], 5),
        ]
        for text in texts:
            self.assertNotIn("\u2014", text)
            self.assertNotIn("\u2013", text)

    def test_csv_has_one_row_per_month_plus_header(self):
        rows = project_cashflows(self.pools[0])
        lines = report.cashflows_csv(rows).splitlines()
        self.assertEqual(len(lines), len(rows) + 1)


class TestCli(unittest.TestCase):
    def test_list(self):
        code, out, _ = run_cli(["list"])
        self.assertEqual(code, 0)
        self.assertIn("premium-30yr", out)

    def test_compare_json(self):
        code, out, _ = run_cli(["compare", "--format", "json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload), 4)
        self.assertTrue(all("price_per_100" in row for row in payload))

    def test_price_text_and_target_price(self):
        code, out, _ = run_cli(["price", "premium"])
        self.assertEqual(code, 0)
        self.assertIn("Price per 100", out)
        self.assertIn("Responsive duration", out)
        code, out, _ = run_cli(
            ["price", "current", "--target-price", "100", "--format", "json"]
        )
        self.assertEqual(code, 0)
        # Par price means the yield solved back to the 5.5% coupon.
        self.assertAlmostEqual(json.loads(out)["yield_pct"], 5.5, places=4)

    def test_cashflows_formats(self):
        for fmt in ("text", "markdown", "csv", "json"):
            code, out, _ = run_cli(["cashflows", "discount", "--format", fmt])
            self.assertEqual(code, 0, fmt)
            self.assertTrue(out.strip(), fmt)

    def test_sensitivity(self):
        code, out, _ = run_cli(["sensitivity", "premium"])
        self.assertEqual(code, 0)
        self.assertIn("Responsive", out)

    def test_validate_clean_file(self):
        code, out, _ = run_cli(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("no hard errors", out)

    def test_bad_pool_name_exits_2(self):
        code, _, err = run_cli(["price", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_csv_file_option(self):
        code, out, _ = run_cli(
            ["--file", str(DATA / "sample_pools.csv"), "list"]
        )
        self.assertEqual(code, 0)
        self.assertIn("fifteen-year", out)


if __name__ == "__main__":
    unittest.main()
