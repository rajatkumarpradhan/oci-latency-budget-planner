"""Plan a latency budget across the hops of a request.

The package reads per-hop latency measurements, fits a distribution to each
hop, and reports the end-to-end p95 against a target. It never calls a
monitoring API: the input is a CSV of what your probes already recorded.
"""

from .model import Hop, HopError, Plan, load_hops
from .simulate import Contribution, Result, attribute, simulate, suggest

__all__ = [
    "Contribution",
    "Hop",
    "HopError",
    "Plan",
    "Result",
    "attribute",
    "load_hops",
    "simulate",
    "suggest",
]
