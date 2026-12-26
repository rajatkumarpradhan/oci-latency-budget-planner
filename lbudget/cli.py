"""Command line entry point: read hops, report the budget."""

from __future__ import annotations

import argparse
import json
import sys

from .model import HopError, Plan, load_hops
from .simulate import attribute, simulate, suggest

EXIT_CLEAN = 0
EXIT_INPUT_ERROR = 1
EXIT_OVER_BUDGET = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lbudget",
        description="Plan an end-to-end latency budget across the hops of a request.",
    )
    parser.add_argument("hops", help="CSV with name,p50_ms,p95_ms,samples")
    parser.add_argument("--plan", help="JSON plan with target_p95_ms, draws and seed")
    parser.add_argument("--target-ms", type=float, help="override the target p95")
    parser.add_argument("--draws", type=int, help="override the number of simulated requests")
    parser.add_argument("--seed", type=int, help="override the simulation seed")
    parser.add_argument(
        "--fail-over",
        action="store_true",
        help="exit 2 when the projected p95 is over the target",
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    return parser


def render(hops, plan, result, rows, advice) -> str:
    lines = [
        f"plan {plan.name}: target p95 {plan.target_p95_ms:.1f} ms, "
        f"{len(hops)} hops, {result.draws} simulated requests",
        f"projected p95 {result.p95_ms:.1f} ms   p50 {result.p50_ms:.1f} ms   "
        f"p99 {result.p99_ms:.1f} ms   mean {result.mean_ms:.1f} ms",
    ]
    if result.over_budget:
        lines.append(
            f"over budget by {abs(result.headroom_ms):.1f} ms ({result.over_by_pct:.1f}% over)"
        )
    else:
        lines.append(f"inside the budget with {result.headroom_ms:.1f} ms to spare at p95")
    lines.append("")
    header = f"{'HOP':22} {'p50':>8} {'p95':>8} {'MEAN':>9} {'SHARE':>7}"
    lines.append(header)
    lines.append("-" * len(header))
    by_name = {hop.name: hop for hop in hops}
    for row in rows:
        hop = by_name[row.name]
        lines.append(
            f"{row.name:22} {hop.p50_ms:8.1f} {hop.p95_ms:8.1f} {row.mean_ms:9.1f} "
            f"{row.share * 100:6.1f}%"
        )
    lines.append("")
    lines.extend(f"  {line}" for line in advice)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        hops = load_hops(args.hops)
        plan = Plan.from_file(args.plan)
        if args.target_ms is not None:
            if args.target_ms <= 0:
                raise HopError("the target must be greater than zero")
            plan = Plan(name=plan.name, target_p95_ms=args.target_ms, draws=plan.draws, seed=plan.seed)
        if args.draws is not None or args.seed is not None:
            plan = Plan(
                name=plan.name,
                target_p95_ms=plan.target_p95_ms,
                draws=args.draws if args.draws is not None else plan.draws,
                seed=args.seed if args.seed is not None else plan.seed,
            )
        result = simulate(hops, plan)
        rows = attribute(hops)
        advice = suggest(hops, result)
    except (HopError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        print(json.dumps(
            {
                "plan": plan.name,
                "hops": len(hops),
                "result": result.as_dict(),
                "contributions": [row.as_row() for row in rows],
                "advice": advice,
            },
            indent=2,
        ))
    else:
        print(render(hops, plan, result, rows, advice))

    if args.fail_over and result.over_budget:
        return EXIT_OVER_BUDGET
    return EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
