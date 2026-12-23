import unittest

from mbs_pricer.cashflow import project_cashflows
from mbs_pricer.model import Pool
from mbs_pricer.pricing import (
    convexity,
    effective_duration_convexity,
    macaulay_duration_years,
    modified_duration_years,
    present_value,
    price_per_100,
    price_pool,
    psa_sensitivity,
    rate_sensitivity,
    refi_multiplier,
    yield_for_price,
)


def make_pool(**overrides):
    base = dict(
        id="test-pool",
        name="Test pool",
        balance=100_000_000.0,
        wac_pct=6.0,
        pass_through_pct=5.5,
        wam_months=348,
        wala_months=12,
        base_psa=100.0,
    )
    base.update(overrides)
    return Pool(**base)


PREMIUM = make_pool(
    id="premium", wac_pct=7.0, pass_through_pct=6.5,
    wam_months=330, wala_months=30, base_psa=150.0,
)
DISCOUNT = make_pool(
    id="discount", wac_pct=4.5, pass_through_pct=4.0,
    wam_months=300, wala_months=60, base_psa=75.0,
)


class TestPriceAndYield(unittest.TestCase):
    def test_price_is_par_when_yield_equals_coupon(self):
        # A pass-through priced at its own coupon is worth par at any speed,
        # because every dollar of principal earns the coupon until it returns.
        pool = make_pool()
        for psa in (0, 50, 100, 300):
            rows = project_cashflows(pool, psa=psa)
            self.assertAlmostEqual(price_per_100(pool, rows, 5.5), 100.0, places=6)

    def test_premium_and_discount(self):
        self.assertGreater(price_pool(PREMIUM, 5.2).price, 100.0)
        self.assertLess(price_pool(DISCOUNT, 5.2).price, 100.0)

    def test_price_falls_as_yield_rises(self):
        prices = [price_pool(PREMIUM, y).price for y in (3.0, 4.0, 5.0, 6.0)]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_yield_solver_round_trips(self):
        pool = make_pool()
        rows = project_cashflows(pool)
        price = price_per_100(pool, rows, 4.73)
        self.assertAlmostEqual(yield_for_price(pool, rows, price), 4.73, places=6)

    def test_yield_solver_rejects_silly_price(self):
        pool = make_pool()
        rows = project_cashflows(pool)
        with self.assertRaises(ValueError):
            yield_for_price(pool, rows, 0)
        with self.assertRaises(ValueError):
            yield_for_price(pool, rows, 100000)

    def test_present_value_at_zero_yield_is_total_cashflow(self):
        rows = project_cashflows(make_pool())
        self.assertAlmostEqual(
            present_value(rows, 0.0), sum(r.cashflow for r in rows), places=2
        )


class TestDurationAndConvexity(unittest.TestCase):
    def test_modified_is_macaulay_discounted(self):
        rows = project_cashflows(make_pool())
        mac = macaulay_duration_years(rows, 5.2)
        mod = modified_duration_years(rows, 5.2)
        self.assertAlmostEqual(mod, mac / (1 + 5.2 / 1200), places=9)
        self.assertLess(mod, mac)

    def test_duration_shorter_than_wal_plus_a_bit(self):
        priced = price_pool(make_pool(), 5.2)
        self.assertLess(priced.modified_years, priced.wal_years + 1)

    def test_fixed_cashflow_convexity_is_positive(self):
        rows = project_cashflows(PREMIUM)
        self.assertGreater(convexity(rows, 5.2), 0)

    def test_effective_matches_modified_when_prepayments_fixed(self):
        pool = make_pool()
        duration, _ = effective_duration_convexity(pool, 5.2)
        self.assertAlmostEqual(
            duration, price_pool(pool, 5.2).modified_years, delta=0.05
        )

    def test_responsive_prepayments_flip_convexity_negative(self):
        _, static_convexity = effective_duration_convexity(PREMIUM, 5.2)
        _, responsive_convexity = effective_duration_convexity(
            PREMIUM, 5.2, responsive_prepayments=True
        )
        self.assertGreater(static_convexity, 0)
        self.assertLess(responsive_convexity, 0)

    def test_dv01_matches_duration_approximation(self):
        priced = price_pool(make_pool(), 5.2)
        approx = priced.modified_years * priced.price * 0.0001
        self.assertAlmostEqual(priced.dv01_per_100, approx, delta=0.001)


class TestSensitivity(unittest.TestCase):
    def test_faster_prepayments_hurt_a_premium_pool(self):
        rows = psa_sensitivity(PREMIUM, 5.2, [0, 100, 200, 400])
        prices = [r["price"] for r in rows]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_faster_prepayments_help_a_discount_pool(self):
        rows = psa_sensitivity(DISCOUNT, 5.2, [0, 100, 200, 400])
        prices = [r["price"] for r in rows]
        self.assertEqual(prices, sorted(prices))

    def test_wal_falls_as_speed_rises(self):
        rows = psa_sensitivity(PREMIUM, 5.2, [0, 100, 200, 400])
        wals = [r["wal_years"] for r in rows]
        self.assertEqual(wals, sorted(wals, reverse=True))

    def test_refi_multiplier_direction_and_clamps(self):
        self.assertEqual(refi_multiplier(0), 1.0)
        self.assertAlmostEqual(refi_multiplier(-100), 1.5)
        self.assertAlmostEqual(refi_multiplier(100), 0.5)
        self.assertEqual(refi_multiplier(-10000), 4.0)
        self.assertEqual(refi_multiplier(10000), 0.2)

    def test_rate_fall_helps_less_when_prepayments_react(self):
        rows = rate_sensitivity(PREMIUM, 5.2, [-100, 0, 100])
        down, base, up = rows
        self.assertLess(down["responsive_price"], down["static_price"])
        self.assertAlmostEqual(base["responsive_price"], base["static_price"])
        # Extension: when rates rise the pool lives longer than base.
        self.assertGreater(up["responsive_wal_years"], base["responsive_wal_years"])
        self.assertLess(down["responsive_wal_years"], base["responsive_wal_years"])


if __name__ == "__main__":
    unittest.main()
