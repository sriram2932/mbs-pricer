"""Monthly cash flows for a pass-through pool.

Each month the borrowers make one level payment set by the WAC and the
remaining term. Part of it is interest. Investors get interest at the lower
pass-through coupon. The rest of the scheduled payment is principal. On top
of that, some borrowers prepay, and that principal comes back early too.

Prepayments use the PSA ramp by default: at 100 PSA the annual prepayment
rate (CPR) starts at 0.2% in month one of the loan's life, rises by 0.2
points a month, and levels off at 6% from month 30. A constant CPR can be
used instead.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Pool

MAX_CPR = 0.95


def smm_from_cpr(cpr: float) -> float:
    """Single monthly mortality: the monthly slice of an annual CPR."""
    if not 0.0 <= cpr < 1.0:
        raise ValueError("CPR must be between 0 and 1 (exclusive of 1)")
    return 1.0 - (1.0 - cpr) ** (1.0 / 12.0)


def cpr_from_smm(smm: float) -> float:
    if not 0.0 <= smm < 1.0:
        raise ValueError("SMM must be between 0 and 1 (exclusive of 1)")
    return 1.0 - (1.0 - smm) ** 12


def psa_cpr(loan_age_months: int, psa: float) -> float:
    """Annual CPR under the PSA ramp for a loan of this age."""
    if loan_age_months < 1:
        raise ValueError("loan age must be at least 1 month")
    if psa < 0:
        raise ValueError("PSA cannot be negative")
    ramp = min(0.002 * loan_age_months, 0.06)
    return min(ramp * psa / 100.0, MAX_CPR)


def monthly_payment(balance: float, annual_rate_pct: float, months: int) -> float:
    """Level monthly payment that amortises the balance over the term."""
    if balance <= 0 or months < 1:
        raise ValueError("balance and months must be positive")
    rate = annual_rate_pct / 1200.0
    if rate == 0:
        return balance / months
    return balance * rate / (1.0 - (1.0 + rate) ** -months)


@dataclass(frozen=True)
class CashflowRow:
    month: int
    beginning_balance: float
    borrower_payment: float
    gross_interest: float
    investor_interest: float
    scheduled_principal: float
    prepayment_principal: float
    cashflow: float
    ending_balance: float
    cpr_pct: float
    smm: float

    @property
    def total_principal(self) -> float:
        return self.scheduled_principal + self.prepayment_principal


def project_cashflows(
    pool: Pool,
    psa: float | None = None,
    constant_cpr_pct: float | None = None,
    cpr_multiplier: float = 1.0,
) -> list[CashflowRow]:
    """Project monthly investor cash flows until the pool pays off.

    psa defaults to the pool's base PSA. constant_cpr_pct replaces the PSA
    ramp with one flat annual rate. cpr_multiplier scales whichever rate is
    in use, which is how the rate sensitivity scenarios speed prepayments up
    or slow them down.
    """
    if psa is not None and constant_cpr_pct is not None:
        raise ValueError("use either PSA or a constant CPR, not both")
    if cpr_multiplier < 0:
        raise ValueError("CPR multiplier cannot be negative")
    if constant_cpr_pct is not None and not 0 <= constant_cpr_pct < 100:
        raise ValueError("constant CPR must be between 0 and 100 percent")
    speed = pool.base_psa if psa is None else psa
    if speed < 0:
        raise ValueError("PSA cannot be negative")

    payment = monthly_payment(pool.balance, pool.wac_pct, pool.wam_months)
    gross_rate = pool.wac_pct / 1200.0
    investor_rate = pool.pass_through_pct / 1200.0
    balance = pool.balance
    rows: list[CashflowRow] = []

    for month in range(1, pool.wam_months + 1):
        if balance <= 0.005:
            break
        gross_interest = balance * gross_rate
        investor_interest = balance * investor_rate
        scheduled = payment - gross_interest
        if month == pool.wam_months or scheduled >= balance:
            scheduled = balance
        scheduled = max(scheduled, 0.0)

        if constant_cpr_pct is not None:
            cpr = constant_cpr_pct / 100.0
        else:
            cpr = psa_cpr(pool.wala_months + month, speed)
        cpr = min(cpr * cpr_multiplier, MAX_CPR)
        smm = smm_from_cpr(cpr)
        prepaid = smm * (balance - scheduled)
        ending = balance - scheduled - prepaid
        if ending < 0.005:
            prepaid += ending
            ending = 0.0
        rows.append(
            CashflowRow(
                month=month,
                beginning_balance=balance,
                borrower_payment=gross_interest + scheduled,
                gross_interest=gross_interest,
                investor_interest=investor_interest,
                scheduled_principal=scheduled,
                prepayment_principal=prepaid,
                cashflow=investor_interest + scheduled + prepaid,
                ending_balance=ending,
                cpr_pct=cpr * 100.0,
                smm=smm,
            )
        )
        balance = ending
    return rows


def weighted_average_life_years(rows: list[CashflowRow]) -> float:
    """Average time until principal comes back, weighted by principal."""
    principal = sum(row.total_principal for row in rows)
    if principal <= 0:
        raise ValueError("no principal in cash flows")
    weighted = sum(row.month * row.total_principal for row in rows)
    return weighted / principal / 12.0


def summarise(rows: list[CashflowRow]) -> dict:
    return {
        "months": len(rows),
        "years_to_last_payment": len(rows) / 12.0,
        "total_interest": sum(r.investor_interest for r in rows),
        "total_scheduled_principal": sum(r.scheduled_principal for r in rows),
        "total_prepaid_principal": sum(r.prepayment_principal for r in rows),
        "total_principal": sum(r.total_principal for r in rows),
        "total_cashflow": sum(r.cashflow for r in rows),
        "weighted_average_life_years": weighted_average_life_years(rows),
        "first_month_cashflow": rows[0].cashflow if rows else 0.0,
        "peak_month_cashflow": max((r.cashflow for r in rows), default=0.0),
    }
