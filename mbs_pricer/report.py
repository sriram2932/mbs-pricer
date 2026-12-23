"""Text, Markdown, CSV and JSON rendering. No maths lives here."""

from __future__ import annotations

import csv
import io
import json

from .cashflow import CashflowRow
from .model import Pool
from .pricing import PricedPool


def money(value: float) -> str:
    return f"USD {value:,.2f}"


def pool_dict(pool: Pool) -> dict:
    return {
        "id": pool.id,
        "name": pool.name,
        "balance": pool.balance,
        "wac_pct": pool.wac_pct,
        "pass_through_pct": pool.pass_through_pct,
        "fee_pct": round(pool.fee_pct, 6),
        "wam_months": pool.wam_months,
        "wala_months": pool.wala_months,
        "base_psa": pool.base_psa,
    }


def priced_dict(priced: PricedPool) -> dict:
    return {
        **pool_dict(priced.pool),
        "yield_pct": priced.yield_pct,
        "psa_used": priced.psa,
        "price_per_100": round(priced.price, 6),
        "wal_years": round(priced.wal_years, 6),
        "macaulay_years": round(priced.macaulay_years, 6),
        "modified_years": round(priced.modified_years, 6),
        "convexity": round(priced.convexity, 6),
        "dv01_per_100": round(priced.dv01_per_100, 6),
        "months": priced.months,
        "total_interest": round(priced.total_interest, 2),
        "total_prepaid": round(priced.total_prepaid, 2),
        "total_cashflow": round(priced.total_cashflow, 2),
    }


def list_text(pools: list[Pool]) -> str:
    lines = [
        f"{'Pool':<16} {'Balance':>16} {'WAC':>7} {'Coupon':>7} "
        f"{'WAM':>5} {'WALA':>5} {'PSA':>6}",
        "-" * 72,
    ]
    for pool in pools:
        lines.append(
            f"{pool.id:<16} {pool.balance:>16,.0f} {pool.wac_pct:>6.3f}% "
            f"{pool.pass_through_pct:>6.3f}% {pool.wam_months:>5} "
            f"{pool.wala_months:>5} {pool.base_psa:>6.0f}"
        )
    lines.append("")
    lines.append("Sample pools, made up. Balances in USD.")
    return "\n".join(lines)


def compare_text(priced: list[PricedPool], yield_pct: float) -> str:
    lines = [
        f"All pools priced at a {yield_pct:.2f}% yield, each at its base PSA.",
        "",
        f"{'Pool':<16} {'Coupon':>7} {'Price':>9} {'WAL yrs':>8} "
        f"{'Mod dur':>8} {'DV01':>8}",
        "-" * 64,
    ]
    for item in priced:
        lines.append(
            f"{item.pool.id:<16} {item.pool.pass_through_pct:>6.3f}% "
            f"{item.price:>9.3f} {item.wal_years:>8.2f} "
            f"{item.modified_years:>8.2f} {item.dv01_per_100:>8.4f}"
        )
    lines.append("")
    lines.append("Price is per 100 of current balance. DV01 is per 100 too.")
    return "\n".join(lines)


def compare_markdown(priced: list[PricedPool], yield_pct: float) -> str:
    lines = [
        f"All pools priced at a {yield_pct:.2f}% yield, each at its base PSA.",
        "",
        "| Pool | Coupon | Price | WAL (yrs) | Modified duration | DV01 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for item in priced:
        lines.append(
            f"| {item.pool.name} | {item.pool.pass_through_pct:.3f}% | "
            f"{item.price:.3f} | {item.wal_years:.2f} | "
            f"{item.modified_years:.2f} | {item.dv01_per_100:.4f} |"
        )
    return "\n".join(lines)


def price_text(
    priced: PricedPool, effective: tuple[float, float],
    responsive: tuple[float, float],
) -> str:
    pool = priced.pool
    if abs(priced.price - 100.0) < 0.0005:
        kind = "par"
    elif priced.price > 100:
        kind = "premium"
    else:
        kind = "discount"
    lines = [
        f"{pool.name} ({pool.id})",
        f"  Balance {money(pool.balance)}, WAC {pool.wac_pct:.3f}%, "
        f"pass-through {pool.pass_through_pct:.3f}%, fee strip {pool.fee_pct:.3f} points",
        f"  WAM {pool.wam_months} months, WALA {pool.wala_months} months, "
        f"priced at {priced.psa:.0f} PSA and a {priced.yield_pct:.2f}% yield",
        "",
        f"  Price per 100:        {priced.price:.3f} ({kind})",
        f"  Weighted avg life:    {priced.wal_years:.2f} years",
        f"  Macaulay duration:    {priced.macaulay_years:.2f} years",
        f"  Modified duration:    {priced.modified_years:.2f} years",
        f"  Convexity (fixed):    {priced.convexity:.1f}",
        f"  Effective duration:   {effective[0]:.2f} years "
        f"(convexity {effective[1]:.1f}, prepayments fixed)",
        f"  Responsive duration:  {responsive[0]:.2f} years "
        f"(convexity {responsive[1]:.1f}, prepayments react to rates)",
        f"  DV01 per 100:         {priced.dv01_per_100:.4f}",
        f"  Cash flows run:       {priced.months} months",
        f"  Total interest:       {money(priced.total_interest)}",
        f"  Total prepaid:        {money(priced.total_prepaid)}",
        f"  Total cash flow:      {money(priced.total_cashflow)}",
    ]
    return "\n".join(lines)


def cashflows_csv(rows: list[CashflowRow]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "month", "beginning_balance", "investor_interest",
            "scheduled_principal", "prepayment_principal", "cashflow",
            "ending_balance", "cpr_pct",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.month,
                f"{row.beginning_balance:.2f}",
                f"{row.investor_interest:.2f}",
                f"{row.scheduled_principal:.2f}",
                f"{row.prepayment_principal:.2f}",
                f"{row.cashflow:.2f}",
                f"{row.ending_balance:.2f}",
                f"{row.cpr_pct:.4f}",
            ]
        )
    return buffer.getvalue().rstrip("\n")


def cashflows_text(rows: list[CashflowRow], pool: Pool, shown: int) -> str:
    lines = [
        f"First {min(shown, len(rows))} of {len(rows)} monthly cash flows, "
        f"{pool.name}. USD.",
        "",
        f"{'Month':>5} {'Beg balance':>16} {'Interest':>14} {'Sched prin':>14} "
        f"{'Prepaid':>14} {'Cash flow':>14} {'CPR':>7}",
        "-" * 92,
    ]
    for row in rows[:shown]:
        lines.append(
            f"{row.month:>5} {row.beginning_balance:>16,.2f} "
            f"{row.investor_interest:>14,.2f} {row.scheduled_principal:>14,.2f} "
            f"{row.prepayment_principal:>14,.2f} {row.cashflow:>14,.2f} "
            f"{row.cpr_pct:>6.2f}%"
        )
    return "\n".join(lines)


def cashflows_markdown(rows: list[CashflowRow], pool: Pool, shown: int) -> str:
    lines = [
        f"First {min(shown, len(rows))} of {len(rows)} monthly cash flows, "
        f"{pool.name}. USD.",
        "",
        "| Month | Beg balance | Interest | Scheduled principal | Prepaid | Cash flow | CPR |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows[:shown]:
        lines.append(
            f"| {row.month} | {row.beginning_balance:,.2f} | "
            f"{row.investor_interest:,.2f} | {row.scheduled_principal:,.2f} | "
            f"{row.prepayment_principal:,.2f} | {row.cashflow:,.2f} | "
            f"{row.cpr_pct:.2f}% |"
        )
    return "\n".join(lines)


def sensitivity_text(pool: Pool, yield_pct: float, psa_rows: list[dict],
                     rate_rows: list[dict]) -> str:
    lines = [
        f"{pool.name} ({pool.id}), base yield {yield_pct:.2f}%, "
        f"base speed {pool.base_psa:.0f} PSA",
        "",
        "Prepayment speed, yield held fixed:",
        f"{'PSA':>6} {'Price':>9} {'WAL yrs':>8} {'Interest':>16} {'Prepaid':>16}",
        "-" * 60,
    ]
    for row in psa_rows:
        lines.append(
            f"{row['psa']:>6.0f} {row['price']:>9.3f} {row['wal_years']:>8.2f} "
            f"{row['total_interest']:>16,.0f} {row['total_prepaid']:>16,.0f}"
        )
    lines += [
        "",
        "Rate shifts at base speed. Static holds prepayments fixed.",
        "Responsive lets prepayments react to the rate move.",
        f"{'Shift':>7} {'Yield':>7} {'Static':>9} {'Resp':>9} "
        f"{'Resp WAL':>9} {'CPR x':>6}",
        "-" * 54,
    ]
    for row in rate_rows:
        lines.append(
            f"{row['shift_bp']:>+6.0f}bp {row['yield_pct']:>6.2f}% "
            f"{row['static_price']:>9.3f} {row['responsive_price']:>9.3f} "
            f"{row['responsive_wal_years']:>9.2f} {row['cpr_multiplier']:>6.2f}"
        )
    return "\n".join(lines)


def sensitivity_markdown(pool: Pool, yield_pct: float, psa_rows: list[dict],
                         rate_rows: list[dict]) -> str:
    lines = [
        f"## {pool.name}",
        "",
        f"Base yield {yield_pct:.2f}%, base speed {pool.base_psa:.0f} PSA.",
        "",
        "### Prepayment speed, yield held fixed",
        "",
        "| PSA | Price | WAL (yrs) | Total interest (USD) | Total prepaid (USD) |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in psa_rows:
        lines.append(
            f"| {row['psa']:.0f} | {row['price']:.3f} | {row['wal_years']:.2f} | "
            f"{row['total_interest']:,.0f} | {row['total_prepaid']:,.0f} |"
        )
    lines += [
        "",
        "### Rate shifts at base speed",
        "",
        "Static holds prepayments fixed. Responsive lets them react to rates.",
        "",
        "| Shift (bp) | Yield | Static price | Responsive price | Responsive WAL (yrs) | CPR multiplier |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rate_rows:
        lines.append(
            f"| {row['shift_bp']:+.0f} | {row['yield_pct']:.2f}% | "
            f"{row['static_price']:.3f} | {row['responsive_price']:.3f} | "
            f"{row['responsive_wal_years']:.2f} | {row['cpr_multiplier']:.2f} |"
        )
    return "\n".join(lines)


def to_json(payload) -> str:
    return json.dumps(payload, indent=2)


def rows_to_dicts(rows: list[CashflowRow]) -> list[dict]:
    return [
        {
            "month": row.month,
            "beginning_balance": round(row.beginning_balance, 2),
            "investor_interest": round(row.investor_interest, 2),
            "scheduled_principal": round(row.scheduled_principal, 2),
            "prepayment_principal": round(row.prepayment_principal, 2),
            "cashflow": round(row.cashflow, 2),
            "ending_balance": round(row.ending_balance, 2),
            "cpr_pct": round(row.cpr_pct, 4),
        }
        for row in rows
    ]
