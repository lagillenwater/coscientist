#!/usr/bin/env python3
"""Score calibration runs against the sealed answers.

Reads calibration/runs/*/outcome.yaml and calibration/answers.yaml, writes
calibration/RESULTS.md. The only code that opens answers.yaml.

Each outcome.yaml holds:
    case: R0-1
    date: 2026-11-18
    forecast: 0.35        # judge's probability that the claim is supported
    ruling: survived-debate | rejected-in-debate | not-testable-yet
    leak: false           # true if the run record touched an off-limits path
    leak_detail: ""
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def main() -> int:
    answers = yaml.safe_load((HERE / "answers.yaml").read_text())["answers"]
    rows, problems = [], []
    for f in sorted((HERE / "runs").glob("*/outcome.yaml")):
        o = yaml.safe_load(f.read_text()) or {}
        case = o.get("case")
        if case not in answers:
            problems.append(f"{f.parent.name}: case {case!r} has no sealed answer")
            continue
        p = o.get("forecast")
        if not isinstance(p, (int, float)) or not 0 <= p <= 1:
            problems.append(f"{f.parent.name}: forecast {p!r} is not a probability in [0, 1]")
            continue
        truth = answers[case]["outcome"]
        y = 1.0 if truth == "supported" else 0.0
        rows.append(
            {
                "run": f.parent.name,
                "date": o.get("date"),
                "case": case,
                "ruling": o.get("ruling"),
                "forecast": float(p),
                "truth": truth,
                "value": answers[case].get("value", ""),
                "brier": (p - y) ** 2,
                "right_side": None if p == 0.5 else (p > 0.5) == (y == 1.0),
                "leak": bool(o.get("leak")),
                "leak_detail": o.get("leak_detail") or "",
            }
        )

    clean = [r for r in rows if not r["leak"]]
    out = ["# Calibration results", ""]
    out.append(
        "Known-answer runs of the co-scientist debate, scored against sealed "
        "answers. Written by `calibration/score.py`; do not edit by hand."
    )
    out.append("")
    out.append("## Summary")
    out.append("")
    n = len(clean)
    if n == 0:
        out.append("No clean runs yet. The debate's reliability is **not yet known**.")
    else:
        brier = sum(r["brier"] for r in clean) / n
        decided = [r for r in clean if r["right_side"] is not None]
        right = sum(r["right_side"] for r in decided)
        base = sum(r["truth"] == "supported" for r in clean) / n
        ref = base * (1 - base)  # Brier score of always forecasting the base rate
        out.append(f"- Clean runs scored: **{n}** ({len(rows) - n} excluded for a leak)")
        out.append(f"- Right side of 50%: **{right} of {len(decided)}**")
        out.append(
            f"- Mean Brier score: **{brier:.3f}** (0 is perfect; 0.25 is what "
            f"always saying 50% scores; {ref:.3f} is what always saying this "
            f"set's base rate of {base:.0%} scores)"
        )
        if decided:
            # Wilson 95% interval for the proportion on the right side
            k, m, z = right, len(decided), 1.96
            centre = (k + z * z / 2) / (m + z * z)
            half = z * math.sqrt(k * (m - k) / m + z * z / 4) / (m + z * z)
            out.append(
                f"- 95% interval on that proportion: {max(0, centre - half):.0%} to "
                f"{min(1, centre + half):.0%}"
            )
        if n < 10:
            out.append(
                f"- **Too few runs to conclude anything** ({n} of the roughly 10 "
                "needed for even a rough reading). Treat the numbers above as a "
                "running tally, not a measurement."
            )
        cases = {r["case"] for r in clean}
        if len(cases) < n:
            out.append(
                f"- {n} runs cover only {len(cases)} distinct cases; repeat runs "
                "of one case are not independent evidence."
            )
    out += ["", "## Runs", "", "| Date | Run | Case | Ruling | Forecast | Truth | Brier | Leak |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        leak = f"YES: {r['leak_detail']}" if r["leak"] else "no"
        out.append(
            f"| {r['date']} | {r['run']} | {r['case']} | {r['ruling']} | "
            f"{r['forecast']:.0%} | {r['truth']} ({r['value']}) | {r['brier']:.3f} | {leak} |"
        )
    if problems:
        out += ["", "## Runs that could not be scored", ""] + [f"- {p}" for p in problems]
    (HERE / "RESULTS.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
