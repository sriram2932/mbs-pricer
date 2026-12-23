import unittest

from mbs_pricer.cashflow import (
    cpr_from_smm,
    monthly_payment,
    project_cashflows,
    psa_cpr,
    smm_from_cpr,
    summarise,
    weighted_average_life_years,
)
from mbs_pricer.model import Pool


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


class TestPrepaymentRates(unittest.TestCase):
    def test_smm_round_trips(self):
        for cpr in (0.0, 0.02, 0.06, 0.25, 0.6):
            self.assertAlmostEqual(cpr_from_smm(smm_from_cpr(cpr)), cpr, places=12)

    def test_smm_of_zero_is_zero(self):
        self.assertEqual(smm_from_cpr(0.0), 0.0)

    def test_smm_rejects_bad_cpr(self):
        with self.assertRaises(ValueError):
            smm_from_cpr(1.0)
        with self.assertRaises(ValueError):
            smm_from_cpr(-0.01)

    def test_psa_ramp_starts_at_point_two(self):
        self.assertAlmostEqual(psa_cpr(1, 100), 0.002)

    def test_psa_ramp_levels_at_six_percent(self):
        self.assertAlmostEqual(psa_cpr(30, 100), 0.06)
        self.assertAlmostEqual(psa_cpr(200, 100), 0.06)

    def test_psa_scales_the_ramp(self):
        self.assertAlmostEqual(psa_cpr(30, 200), 0.12)
        self.assertAlmostEqual(psa_cpr(15, 50), 0.015)

    def test_psa_zero_means_no_prepayments(self):
        self.assertEqual(psa_cpr(30, 0), 0.0)

    def test_psa_cpr_is_capped(self):
        self.assertLessEqual(psa_cpr(30, 2000), 0.95)


class TestMonthlyPayment(unittest.TestCase):
    def test_known_payment(self):
        # USD 100,000 at 6% over 360 months is USD 599.55 a month.
        self.assertAlmostEqual(monthly_payment(100_000, 6.0, 360), 599.55, places=2)

    def test_zero_rate_splits_evenly(self):
        self.assertEqual(monthly_payment(1200, 0.0, 12), 100.0)

    def test_payment_covers_interest(self):
        payment = monthly_payment(100_000, 6.0, 360)
        self.assertGreater(payment, 100_000 * 0.06 / 12)


class TestCashflows(unittest.TestCase):
    def test_principal_adds_back_to_balance(self):
        pool = make_pool()
        rows = project_cashflows(pool)
        self.assertAlmostEqual(
            sum(r.total_principal for r in rows), pool.balance, places=2
        )

    def test_pool_fully_pays_off(self):
        rows = project_cashflows(make_pool())
        self.assertEqual(rows[-1].ending_balance, 0.0)

    def test_balance_only_falls(self):
        rows = project_cashflows(make_pool())
        for earlier, later in zip(rows, rows[1:]):
            self.assertLess(later.beginning_balance, earlier.beginning_balance)
            self.assertAlmostEqual(
                later.beginning_balance, earlier.ending_balance, places=6
            )

    def test_cashflow_is_interest_plus_principal(self):
        for row in project_cashflows(make_pool()):
            self.assertAlmostEqual(
                row.cashflow, row.investor_interest + row.total_principal, places=6
            )

    def test_investor_interest_uses_pass_through_coupon(self):
        pool = make_pool()
        first = project_cashflows(pool)[0]
        self.assertAlmostEqual(
            first.investor_interest, pool.balance * 5.5 / 1200, places=2
        )
        self.assertLess(first.investor_interest, first.gross_interest)

    def test_no_prepayments_at_zero_psa(self):
        rows = project_cashflows(make_pool(), psa=0)
        self.assertTrue(all(r.prepayment_principal == 0 for r in rows))
        self.assertEqual(len(rows), 348)

    def test_faster_psa_pays_off_sooner(self):
        slow = project_cashflows(make_pool(), psa=50)
        fast = project_cashflows(make_pool(), psa=300)
        self.assertLess(len(fast), len(slow))
        self.assertLess(
            weighted_average_life_years(fast), weighted_average_life_years(slow)
        )

    def test_constant_cpr(self):
        rows = project_cashflows(make_pool(), constant_cpr_pct=6.0)
        self.assertTrue(all(abs(r.cpr_pct - 6.0) < 1e-9 for r in rows[:-1]))

    def test_psa_and_cpr_together_is_an_error(self):
        with self.assertRaises(ValueError):
            project_cashflows(make_pool(), psa=100, constant_cpr_pct=6.0)

    def test_seasoning_starts_further_up_the_ramp(self):
        young = project_cashflows(make_pool(wala_months=0, wam_months=360))[0]
        seasoned = project_cashflows(make_pool(wala_months=40, wam_months=320))[0]
        self.assertGreater(seasoned.cpr_pct, young.cpr_pct)

    def test_multiplier_scales_prepayments(self):
        base = project_cashflows(make_pool())
        doubled = project_cashflows(make_pool(), cpr_multiplier=2.0)
        self.assertGreater(
            sum(r.prepayment_principal for r in doubled),
            sum(r.prepayment_principal for r in base),
        )

    def test_wal_between_zero_and_term(self):
        pool = make_pool()
        wal = weighted_average_life_years(project_cashflows(pool))
        self.assertGreater(wal, 0)
        self.assertLess(wal, pool.wam_months / 12)

    def test_summary_totals(self):
        pool = make_pool()
        summary = summarise(project_cashflows(pool))
        self.assertAlmostEqual(summary["total_principal"], pool.balance, places=2)
        self.assertAlmostEqual(
            summary["total_cashflow"],
            summary["total_interest"] + summary["total_principal"],
            places=2,
        )


if __name__ == "__main__":
    unittest.main()
