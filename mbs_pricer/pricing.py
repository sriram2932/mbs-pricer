"""Pricing, yield and interest rate sensitivity.

Yields here are nominal annual rates compounded monthly, the usual mortgage
convention in this simplified model. Price is quoted per 100 of current
balance, so 102 means paying 102 for every 100 of principal still owed.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cashflow import CashflowRow, project_cashflows, weighted_average_life_years
from .model import Pool

# How strongly prepayments react when market rates move. A 1 point fall in
# rates multiplies the CPR by 1.5 under this rule, a 1 point rise halves it.
# It is a made up rule for teaching, not a fitted model.
REFI_SENSITIVITY_PER_POINT = 0.5
MIN_CPR_MULTIPLIER = 0.2
MAX_CPR_MULTIPLIER = 4.0


def present_value(rows: list[CashflowRow], yield_pct: float) -> float:
    monthly = yield_pct / 1200.0
    if monthly <= -1.0:
        raise ValueError("yield is too negative to discount with")
    return sum(row.cashflow / (1.0 + monthly) ** row.month for row in rows)


def price_per_100(pool: Pool, rows: list[CashflowRow], yield_pct: float) -> float:
    return present_value(rows, yield_pct) / pool.balance * 100.0


def yield_for_price(pool: Pool, rows: list[CashflowRow], target_price: float) -> float:
    """Solve for the yield that gives this price, by bisection."""
    if target_price <= 0:
        raise ValueError("target price must be positive")
    low, high = -50.0, 200.0
    if price_per_100(pool, rows, low) < target_price:
        raise ValueError("target price is above what even a -50% yield gives")
    if price_per_100(pool, rows, high) > target_price:
        raise ValueError("target price is below what even a 200% yield gives")
    for _ in range(200):
        mid = (low + high) / 2.0
        if price_per_100(pool, rows, mid) > target_price:
            low = mid
        else:
            high = mid
        if high - low < 1e-10:
            break
    return (low + high) / 2.0


def macaulay_duration_years(rows: list[CashflowRow], yield_pct: float) -> float:
    monthly = yield_pct / 1200.0
    pv = present_value(rows, yield_pct)
    if pv <= 0:
        raise ValueError("present value must be positive")
    weighted = sum(
        row.month / 12.0 * row.cashflow / (1.0 + monthly) ** row.month
        for row in rows
    )
    return weighted / pv


def modified_duration_years(rows: list[CashflowRow], yield_pct: float) -> float:
    return macaulay_duration_years(rows, yield_pct) / (1.0 + yield_pct / 1200.0)


def convexity(rows: list[CashflowRow], yield_pct: float) -> float:
    """Second derivative of price over price, yield in decimal, years squared."""
    monthly = yield_pct / 1200.0
    pv = present_value(rows, yield_pct)
    if pv <= 0:
        raise ValueError("present value must be positive")
    weighted = sum(
        row.month
        * (row.month + 1)
        / 144.0
        / (1.0 + monthly) ** 2
        * row.cashflow
        / (1.0 + monthly) ** row.month
        for row in rows
    )
    return weighted / pv


def refi_multiplier(rate_shift_bp: float) -> float:
    """CPR multiplier when market rates shift by this many basis points.

    Rates fall, refinancing gets tempting, prepayments speed up. Rates rise
    and borrowers sit tight. The multiplier is clamped so a huge shift does
    not produce a silly speed.
    """
    multiplier = 1.0 - REFI_SENSITIVITY_PER_POINT * rate_shift_bp / 100.0
    return max(MIN_CPR_MULTIPLIER, min(MAX_CPR_MULTIPLIER, multiplier))


@dataclass(frozen=True)
class PricedPool:
    pool: Pool
    yield_pct: float
    psa: float
    price: float
    wal_years: float
    macaulay_years: float
    modified_years: float
    convexity: float
    dv01_per_100: float
    total_cashflow: float
    total_interest: float
    total_prepaid: float
    months: int


def price_pool(
    pool: Pool,
    yield_pct: float,
    psa: float | None = None,
    constant_cpr_pct: float | None = None,
    cpr_multiplier: float = 1.0,
) -> PricedPool:
    rows = project_cashflows(
        pool, psa=psa, constant_cpr_pct=constant_cpr_pct,
        cpr_multiplier=cpr_multiplier,
    )
    price = price_per_100(pool, rows, yield_pct)
    bumped = price_per_100(pool, rows, yield_pct + 0.01)
    return PricedPool(
        pool=pool,
        yield_pct=yield_pct,
        psa=pool.base_psa if psa is None else psa,
        price=price,
        wal_years=weighted_average_life_years(rows),
        macaulay_years=macaulay_duration_years(rows, yield_pct),
        modified_years=modified_duration_years(rows, yield_pct),
        convexity=convexity(rows, yield_pct),
        dv01_per_100=price - bumped,
        total_cashflow=sum(r.cashflow for r in rows),
        total_interest=sum(r.investor_interest for r in rows),
        total_prepaid=sum(r.prepayment_principal for r in rows),
        months=len(rows),
    )


def effective_duration_convexity(
    pool: Pool,
    yield_pct: float,
    psa: float | None = None,
    shift_bp: float = 25.0,
    responsive_prepayments: bool = False,
) -> tuple[float, float]:
    """Reprice at yield plus and minus the shift.

    With responsive prepayments the CPR also moves with rates, which is
    where the negative convexity of a premium pool shows up.
    """
    if shift_bp <= 0:
        raise ValueError("shift must be positive")
    shift_pct = shift_bp / 100.0

    def price_at(shift: float) -> float:
        multiplier = refi_multiplier(shift * 100.0) if responsive_prepayments else 1.0
        return price_pool(
            pool, yield_pct + shift, psa=psa, cpr_multiplier=multiplier
        ).price

    base = price_at(0.0)
    up = price_at(shift_pct)
    down = price_at(-shift_pct)
    duration = (down - up) / (2.0 * base * shift_pct / 100.0)
    convex = (up + down - 2.0 * base) / (base * (shift_pct / 100.0) ** 2)
    return duration, convex


def psa_sensitivity(
    pool: Pool, yield_pct: float, psa_values: list[float]
) -> list[dict]:
    out = []
    for psa in psa_values:
        priced = price_pool(pool, yield_pct, psa=psa)
        out.append(
            {
                "psa": psa,
                "price": priced.price,
                "wal_years": priced.wal_years,
                "total_interest": priced.total_interest,
                "total_prepaid": priced.total_prepaid,
            }
        )
    return out


def rate_sensitivity(
    pool: Pool, yield_pct: float, shifts_bp: list[float], psa: float | None = None
) -> list[dict]:
    """Price at shifted yields, with prepayments fixed and with them reacting."""
    base = price_pool(pool, yield_pct, psa=psa)
    out = []
    for shift in shifts_bp:
        static = price_pool(pool, yield_pct + shift / 100.0, psa=psa)
        reacting = price_pool(
            pool,
            yield_pct + shift / 100.0,
            psa=psa,
            cpr_multiplier=refi_multiplier(shift),
        )
        out.append(
            {
                "shift_bp": shift,
                "yield_pct": yield_pct + shift / 100.0,
                "static_price": static.price,
                "static_change_pct": (static.price / base.price - 1.0) * 100.0,
                "responsive_price": reacting.price,
                "responsive_change_pct": (reacting.price / base.price - 1.0) * 100.0,
                "responsive_wal_years": reacting.wal_years,
                "cpr_multiplier": refi_multiplier(shift),
            }
        )
    return out
