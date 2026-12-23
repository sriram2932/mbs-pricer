"""Run the sample pools and print the headline numbers.

Usage: python3 scripts/demo.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mbs_pricer import report
from mbs_pricer.model import find_pool, load_pools
from mbs_pricer.pricing import (
    effective_duration_convexity,
    price_pool,
    psa_sensitivity,
    rate_sensitivity,
)

YIELD_PCT = 5.2


def main() -> int:
    pools = load_pools(
        Path(__file__).resolve().parent.parent / "data" / "sample_pools.json"
    )
    print("Made up pools, sample data only. No live prices, no advice.")
    print()
    priced = [price_pool(pool, YIELD_PCT) for pool in pools]
    print(report.compare_text(priced, YIELD_PCT))
    print()
    premium = find_pool(pools, "premium")
    print(report.sensitivity_text(
        premium,
        YIELD_PCT,
        psa_sensitivity(premium, YIELD_PCT, [0, 50, 100, 150, 200, 300, 400]),
        rate_sensitivity(premium, YIELD_PCT, [-200, -100, -50, 0, 50, 100, 200]),
    ))
    print()
    static = effective_duration_convexity(premium, YIELD_PCT)
    responsive = effective_duration_convexity(
        premium, YIELD_PCT, responsive_prepayments=True
    )
    print(
        f"Premium pool convexity is {static[1]:.0f} if prepayments are held "
        f"fixed, and {responsive[1]:.0f} once prepayments react to rates. "
        "That sign flip is the whole MBS story in one line."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
