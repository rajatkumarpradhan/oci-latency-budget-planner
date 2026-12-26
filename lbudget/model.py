"""Read hops and the plan they are measured against."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

REQUIRED_COLUMNS = ("name", "p50_ms", "p95_ms", "samples")
MIN_SAMPLES = 30


class HopError(ValueError):
    """Raised when a hop file or plan cannot be read."""


@dataclass(frozen=True)
class Hop:
    name: str
    p50_ms: float
    p95_ms: float
    samples: int

    @property
    def mu(self) -> float:
        """Log-normal location, from the median."""

        return math.log(self.p50_ms)

    @property
    def sigma(self) -> float:
        """Log-normal spread, from the distance between p50 and p95."""

        # 1.6449 is the 95th percentile of the standard normal.
        return max((math.log(self.p95_ms) - math.log(self.p50_ms)) / 1.6449, 1e-6)

    @property
    def mean_ms(self) -> float:
        return math.exp(self.mu + self.sigma ** 2 / 2)


@dataclass(frozen=True)
class Plan:
    name: str
    target_p95_ms: float
    draws: int = 20000
    seed: int = 7

    @classmethod
    def from_file(cls, path: str | Path | None) -> "Plan":
        if not path:
            return cls(name="default", target_p95_ms=800.0)
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise HopError("the plan must be a JSON object")
        target = float(payload.get("target_p95_ms", 800.0))
        draws = int(payload.get("draws", 20000))
        seed = int(payload.get("seed", 7))
        if target <= 0:
            raise HopError("target_p95_ms must be greater than zero")
        if draws < 1000 or draws > 500000:
            raise HopError("draws must be between 1000 and 500000")
        return cls(name=str(payload.get("name", "plan")), target_p95_ms=target, draws=draws, seed=seed)


def load_hops(path: str | Path) -> list[Hop]:
    hops: list[Hop] = []
    seen: set[str] = set()
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise HopError("the hop file is empty") from exc
        columns = [cell.strip().lower() for cell in header]
        missing = [name for name in REQUIRED_COLUMNS if name not in columns]
        if missing:
            raise HopError("missing column(s): " + ", ".join(missing))
        index = {name: columns.index(name) for name in REQUIRED_COLUMNS}
        for row_number, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) < len(columns):
                raise HopError(f"row {row_number}: expected {len(columns)} values, found {len(row)}")
            name = row[index["name"]].strip()
            if not name:
                raise HopError(f"row {row_number}: the hop has no name")
            if name in seen:
                raise HopError(f"row {row_number}: hop {name} appears twice")
            seen.add(name)
            try:
                p50 = float(row[index["p50_ms"]].strip())
                p95 = float(row[index["p95_ms"]].strip())
                samples = int(float(row[index["samples"]].strip()))
            except ValueError as exc:
                raise HopError(f"row {row_number}: a latency or sample count is not a number") from exc
            if p50 <= 0 or p95 <= 0:
                raise HopError(f"row {row_number}: latencies must be greater than zero")
            if p95 < p50:
                raise HopError(f"row {row_number}: p95 {p95} is below p50 {p50}, which cannot happen")
            if samples < MIN_SAMPLES:
                raise HopError(f"row {row_number}: {samples} samples is too few to trust, need {MIN_SAMPLES}")
            hops.append(Hop(name=name, p50_ms=p50, p95_ms=p95, samples=samples))
    if not hops:
        raise HopError("the hop file has no hops")
    return hops
