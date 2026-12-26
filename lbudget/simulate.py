"""Sum the hops into one request and see where the budget goes."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence

from .model import Hop, Plan


@dataclass(frozen=True)
class Result:
    draws: int
    p50_ms: float
    p95_ms: float
    p99_ms: float
    mean_ms: float
    target_p95_ms: float

    @property
    def headroom_ms(self) -> float:
        return round(self.target_p95_ms - self.p95_ms, 3)

    @property
    def over_budget(self) -> bool:
        return self.p95_ms > self.target_p95_ms

    @property
    def over_by_pct(self) -> float:
        if self.target_p95_ms <= 0:
            return 0.0
        return round(100.0 * (self.p95_ms - self.target_p95_ms) / self.target_p95_ms, 2)

    def as_dict(self) -> dict:
        return {
            "draws": self.draws,
            "p50_ms": round(self.p50_ms, 3),
            "p95_ms": round(self.p95_ms, 3),
            "p99_ms": round(self.p99_ms, 3),
            "mean_ms": round(self.mean_ms, 3),
            "target_p95_ms": self.target_p95_ms,
            "headroom_ms": self.headroom_ms,
            "over_budget": self.over_budget,
            "over_by_pct": self.over_by_pct,
        }


@dataclass(frozen=True)
class Contribution:
    name: str
    mean_ms: float
    share: float
    p95_ms: float

    def as_row(self) -> dict:
        return {
            "name": self.name,
            "mean_ms": round(self.mean_ms, 3),
            "share": round(self.share, 4),
            "p95_ms": self.p95_ms,
        }


def _quantile(sorted_values: Sequence[float], fraction: float) -> float:
    if not sorted_values:
        raise ValueError("no samples to take a quantile from")
    position = fraction * (len(sorted_values) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return sorted_values[low]
    weight = position - low
    return sorted_values[low] * (1 - weight) + sorted_values[high] * weight


def simulate(hops: Sequence[Hop], plan: Plan) -> Result:
    """Draw whole requests, one hop at a time, with a fixed seed.

    Each hop is treated as log-normal, which is what per-hop latency usually
    looks like: a floor, a long right tail, and a median that sits below the
    mean. The draws are seeded so the same file always reports the same numbers.
    """

    if not hops:
        raise ValueError("there are no hops to simulate")
    rng = random.Random(plan.seed)
    totals: list[float] = []
    for _ in range(plan.draws):
        total = 0.0
        for hop in hops:
            total += math.exp(rng.gauss(hop.mu, hop.sigma))
        totals.append(total)
    totals.sort()
    return Result(
        draws=plan.draws,
        p50_ms=_quantile(totals, 0.50),
        p95_ms=_quantile(totals, 0.95),
        p99_ms=_quantile(totals, 0.99),
        mean_ms=sum(totals) / len(totals),
        target_p95_ms=plan.target_p95_ms,
    )


def attribute(hops: Sequence[Hop]) -> list[Contribution]:
    """How much of the average request each hop spends, worst first."""

    if not hops:
        raise ValueError("there are no hops to attribute")
    total = sum(hop.mean_ms for hop in hops)
    rows = [
        Contribution(
            name=hop.name,
            mean_ms=hop.mean_ms,
            share=round(hop.mean_ms / total, 4) if total else 0.0,
            p95_ms=hop.p95_ms,
        )
        for hop in hops
    ]
    rows.sort(key=lambda row: (-row.mean_ms, row.name))
    return rows


def suggest(hops: Sequence[Hop], result: Result, top: int = 3) -> list[str]:
    """What has to change for the target to be reachable."""

    if not result.over_budget:
        return [
            f"the target holds with {result.headroom_ms:.1f} ms of headroom at p95; "
            f"keep an eye on {attribute(hops)[0].name}"
        ]
    scale = result.target_p95_ms / result.p95_ms
    needed = round((1 - scale) * 100, 1)
    rows = attribute(hops)
    lines = [
        f"every hop would have to come down by about {needed}% for the target to hold",
        "the hops that decide it, by share of the average request: "
        + ", ".join(f"{row.name} ({row.share * 100:.0f}%)" for row in rows[:top]),
    ]
    fattest = rows[0]
    lines.append(
        f"{fattest.name} alone spends {fattest.mean_ms:.1f} ms of the average request, "
        f"{fattest.share * 100:.0f}% of it"
    )
    return lines
