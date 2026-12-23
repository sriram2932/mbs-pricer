"""Pool definitions and loading.

A pool here is one made up pass-through security: a current balance, the
weighted average coupon the borrowers pay (WAC), the lower coupon passed
through to investors, how many months are left, and how seasoned the loans
are. The gap between WAC and pass-through coupon is the servicing and
guarantee fee strip.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Pool:
    id: str
    name: str
    balance: float
    wac_pct: float
    pass_through_pct: float
    wam_months: int
    wala_months: int
    base_psa: float

    @property
    def fee_pct(self) -> float:
        """Servicing and guarantee strip, in percentage points a year."""
        return self.wac_pct - self.pass_through_pct

    @property
    def original_term_months(self) -> int:
        return self.wam_months + self.wala_months


def validate_pool(pool: Pool) -> list[str]:
    """Hard errors. An empty list means the pool can be priced."""
    errors: list[str] = []
    if not pool.id.strip():
        errors.append("pool id is empty")
    if pool.balance <= 0:
        errors.append(f"{pool.id}: balance must be positive")
    if pool.wac_pct <= 0:
        errors.append(f"{pool.id}: WAC must be positive")
    if pool.pass_through_pct < 0:
        errors.append(f"{pool.id}: pass-through coupon cannot be negative")
    if pool.pass_through_pct > pool.wac_pct:
        errors.append(f"{pool.id}: pass-through coupon is above the WAC")
    if not 1 <= pool.wam_months <= 600:
        errors.append(f"{pool.id}: WAM must be between 1 and 600 months")
    if not 0 <= pool.wala_months <= 600:
        errors.append(f"{pool.id}: WALA must be between 0 and 600 months")
    if not 0 <= pool.base_psa <= 2000:
        errors.append(f"{pool.id}: base PSA must be between 0 and 2000")
    return errors


def pool_warnings(pool: Pool) -> list[str]:
    """Soft smells worth a look. These never block pricing."""
    warnings: list[str] = []
    if pool.fee_pct > 1.5:
        warnings.append(
            f"{pool.id}: fee strip is {pool.fee_pct:.3f} points, "
            "wide for a pass-through"
        )
    if pool.original_term_months not in (180, 240, 360):
        warnings.append(
            f"{pool.id}: WAM plus WALA is {pool.original_term_months} months, "
            "not a standard 180, 240 or 360 month term"
        )
    if pool.base_psa == 0:
        warnings.append(f"{pool.id}: base PSA is 0, so no prepayments at all")
    if pool.pass_through_pct == 0:
        warnings.append(f"{pool.id}: pass-through coupon is 0, principal only")
    return warnings


def _pool_from_row(row: dict) -> Pool:
    return Pool(
        id=str(row["id"]).strip(),
        name=str(row["name"]).strip(),
        balance=float(row["balance"]),
        wac_pct=float(row["wac_pct"]),
        pass_through_pct=float(row["pass_through_pct"]),
        wam_months=int(row["wam_months"]),
        wala_months=int(row["wala_months"]),
        base_psa=float(row["base_psa"]),
    )


def load_pools(path: str | Path) -> list[Pool]:
    """Load pools from a JSON list or a CSV file with the same columns."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows.get("pools", [])
    elif path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    else:
        raise ValueError(f"unsupported file type: {path.suffix} (use .json or .csv)")
    pools = [_pool_from_row(row) for row in rows]
    if not pools:
        raise ValueError("no pools found in file")
    ids = [pool.id for pool in pools]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate pool ids in file")
    errors = [error for pool in pools for error in validate_pool(pool)]
    if errors:
        raise ValueError("; ".join(errors))
    return pools


def find_pool(pools: list[Pool], query: str) -> Pool:
    """Match by id or name. Partial matches work if they are unique."""
    needle = query.strip().lower()
    exact = [p for p in pools if p.id.lower() == needle or p.name.lower() == needle]
    if len(exact) == 1:
        return exact[0]
    partial = [
        p for p in pools if needle in p.id.lower() or needle in p.name.lower()
    ]
    if len(partial) == 1:
        return partial[0]
    if not partial:
        raise ValueError(f"no pool matches {query!r}")
    names = ", ".join(p.id for p in partial)
    raise ValueError(f"{query!r} matches more than one pool: {names}")
