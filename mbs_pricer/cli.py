"""Command line: list, compare, price, cashflows, sensitivity, validate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import report
from .cashflow import project_cashflows
from .model import find_pool, load_pools, pool_warnings
from .pricing import (
    effective_duration_convexity,
    price_pool,
    psa_sensitivity,
    rate_sensitivity,
    yield_for_price,
)

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "data" / "sample_pools.json"
DEFAULT_YIELD_PCT = 5.2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mbs-pricer",
        description="Price made up mortgage pass-through pools with PSA "
        "prepayments. Learning model, sample data, no financial advice.",
    )
    parser.add_argument("--file", default=str(DEFAULT_FILE),
                        help="pool file, JSON or CSV")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show the pools in the file")

    compare = sub.add_parser("compare", help="price every pool side by side")
    compare.add_argument("--yield", dest="yield_pct", type=float,
                         default=DEFAULT_YIELD_PCT)
    compare.add_argument("--format", choices=["text", "markdown", "json"],
                         default="text")

    price = sub.add_parser("price", help="price one pool in detail")
    price.add_argument("pool")
    price.add_argument("--yield", dest="yield_pct", type=float,
                       default=DEFAULT_YIELD_PCT)
    price.add_argument("--psa", type=float, default=None)
    price.add_argument("--cpr", type=float, default=None,
                       help="flat CPR percent instead of the PSA ramp")
    price.add_argument("--target-price", type=float, default=None,
                       help="solve for the yield that gives this price")
    price.add_argument("--format", choices=["text", "json"], default="text")

    flows = sub.add_parser("cashflows", help="monthly cash flows for one pool")
    flows.add_argument("pool")
    flows.add_argument("--psa", type=float, default=None)
    flows.add_argument("--cpr", type=float, default=None)
    flows.add_argument("--months", type=int, default=12,
                       help="rows to show in text and Markdown (default 12)")
    flows.add_argument("--format", choices=["text", "markdown", "csv", "json"],
                       default="text")

    sens = sub.add_parser("sensitivity",
                          help="prepayment and rate sensitivity for one pool")
    sens.add_argument("pool")
    sens.add_argument("--yield", dest="yield_pct", type=float,
                      default=DEFAULT_YIELD_PCT)
    sens.add_argument("--format", choices=["text", "markdown", "json"],
                      default="text")

    sub.add_parser("validate", help="check the pool file for problems")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        pools = load_pools(args.file)

        if args.command == "list":
            print(report.list_text(pools))
            return 0

        if args.command == "validate":
            warnings = [w for pool in pools for w in pool_warnings(pool)]
            print(f"{len(pools)} pools loaded, no hard errors.")
            if warnings:
                print("Warnings:")
                for warning in warnings:
                    print(f"  {warning}")
                return 1
            print("No warnings.")
            return 0

        if args.command == "compare":
            priced = [price_pool(pool, args.yield_pct) for pool in pools]
            if args.format == "json":
                print(report.to_json([report.priced_dict(p) for p in priced]))
            elif args.format == "markdown":
                print(report.compare_markdown(priced, args.yield_pct))
            else:
                print(report.compare_text(priced, args.yield_pct))
            return 0

        pool = find_pool(pools, args.pool)

        if args.command == "price":
            rows = project_cashflows(pool, psa=args.psa,
                                     constant_cpr_pct=args.cpr)
            yield_pct = args.yield_pct
            if args.target_price is not None:
                yield_pct = yield_for_price(pool, rows, args.target_price)
            priced = price_pool(pool, yield_pct, psa=args.psa,
                                constant_cpr_pct=args.cpr)
            effective = effective_duration_convexity(pool, yield_pct, psa=args.psa)
            responsive = effective_duration_convexity(
                pool, yield_pct, psa=args.psa, responsive_prepayments=True
            )
            if args.format == "json":
                payload = report.priced_dict(priced)
                payload["effective_duration_years"] = round(effective[0], 6)
                payload["effective_convexity"] = round(effective[1], 6)
                payload["responsive_duration_years"] = round(responsive[0], 6)
                payload["responsive_convexity"] = round(responsive[1], 6)
                print(report.to_json(payload))
            else:
                print(report.price_text(priced, effective, responsive))
            return 0

        if args.command == "cashflows":
            if args.months < 1:
                raise ValueError("--months must be at least 1")
            rows = project_cashflows(pool, psa=args.psa,
                                     constant_cpr_pct=args.cpr)
            if args.format == "csv":
                print(report.cashflows_csv(rows))
            elif args.format == "json":
                print(report.to_json(report.rows_to_dicts(rows)))
            elif args.format == "markdown":
                print(report.cashflows_markdown(rows, pool, args.months))
            else:
                print(report.cashflows_text(rows, pool, args.months))
            return 0

        if args.command == "sensitivity":
            psa_rows = psa_sensitivity(
                pool, args.yield_pct, [0, 50, 100, 150, 200, 300, 400]
            )
            rate_rows = rate_sensitivity(
                pool, args.yield_pct, [-200, -100, -50, 0, 50, 100, 200]
            )
            if args.format == "json":
                print(report.to_json({"pool": pool.id,
                                      "yield_pct": args.yield_pct,
                                      "psa": psa_rows, "rates": rate_rows}))
            elif args.format == "markdown":
                print(report.sensitivity_markdown(
                    pool, args.yield_pct, psa_rows, rate_rows))
            else:
                print(report.sensitivity_text(
                    pool, args.yield_pct, psa_rows, rate_rows))
            return 0

    except (ValueError, FileNotFoundError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
