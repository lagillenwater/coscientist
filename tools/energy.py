#!/usr/bin/env python3
"""Estimate the energy a co-scientist run used, and say it in everyday terms.

    energy.py <tokens> [YYYY-MM-DD] [--log "label"]

This is an ESTIMATE, not a measurement. No per-token energy figure is
published for the model, so the rate is an assumption kept in watch.yaml
(energy.wh_per_1000_tokens) with a low and a high bound, and every output
carries that range. Only the tokens the Agent tool reports are counted; the
orchestrating session's own tokens are not reported and are left out, so the
true figure is higher.

The comparison changes every day: it is picked by date from the table below,
skipping any used in the last seven logged runs and any that would give a
silly quantity for this amount of energy.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "roundups" / "energy_log.md"

# (key, kWh per unit, singular unit, plural unit, sentence with {q}), typical values.
# Wattages are round, typical figures for household equipment, not measurements.
COMPARISONS = [
    ("fridge", 0.050, "hour", "hours", "running a household refrigerator for {q}"),          # ~1.2 kWh/day
    ("led", 0.010, "hour", "hours", "leaving a 10-watt LED bulb on for {q}"),
    ("laptop", 0.050, "hour", "hours", "working on a laptop for {q}"),                       # ~50 W
    ("kettle", 0.110, "litre", "litres", "boiling {q} of water in an electric kettle"),      # 20 C to 100 C
    ("microwave", 1.000 / 60, "minute", "minutes", "running a microwave oven for {q}"),      # ~1,000 W
    ("phone", 0.015, "full charge", "full charges", "giving a smartphone {q}"),
    ("ev", 0.170, "kilometre", "kilometres", "driving an electric car {q}"),                 # ~17 kWh/100 km
    ("tv", 0.100, "hour", "hours", "watching a large television for {q}"),                   # ~100 W
    ("toaster", 0.040, "round of toast", "rounds of toast", "making {q}"),                   # 2 slices
    ("fan", 0.050, "hour", "hours", "running a ceiling fan for {q}"),
    ("dishwasher", 1.200, "cycle", "cycles", "running {q} of a dishwasher"),
    ("dryer", 3.000 / 60, "minute", "minutes", "running a clothes dryer for {q}"),           # ~3 kW
    ("spark", 0.240, "hour", "hours", "running your DGX Spark flat out for {q}"),            # ~240 W
    ("vacuum", 1.200 / 60, "minute", "minutes", "vacuuming for {q}"),                        # ~1,200 W
    ("hairdryer", 1.500 / 60, "minute", "minutes", "using a hair dryer for {q}"),            # ~1,500 W
    ("router", 0.010, "hour", "hours", "keeping a home Wi-Fi router on for {q}"),            # ~10 W
    ("espresso", 0.030, "espresso", "espressos", "pulling {q} on a home machine"),
    ("ebike", 0.010, "kilometre", "kilometres", "riding an e-bike {q}"),                     # ~10 Wh/km
]


def _fmt(q: float, one: str, many: str) -> str:
    if many == "hours" and q >= 48:
        q, one, many = q / 24, "day", "days"
    elif many == "hours" and q < 1:
        q, one, many = q * 60, "minute", "minutes"
    elif many == "minutes" and q >= 90:
        q, one, many = q / 60, "hour", "hours"
    if q < 10:
        r = round(q * 2) / 2 if q >= 2 else round(q, 1)   # halves above 2, tenths below
    else:
        r = float(f"{q:.2g}")                              # two significant figures
    num = f"{r:g}" if r < 1000 else f"{r:,.0f}"
    return f"about {num} {one if r == 1 else many}"


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    tokens = int(args[0].replace(",", ""))
    day = dt.date.fromisoformat(args[1]) if len(args) > 1 else dt.date.today()
    label = sys.argv[sys.argv.index("--log") + 1] if "--log" in sys.argv else None

    rate = yaml.safe_load((ROOT / "watch.yaml").read_text())["energy"]["wh_per_1000_tokens"]
    lo, mid, hi = (tokens / 1000 * rate[k] / 1000 for k in ("low", "central", "high"))  # kWh

    recent = []
    if LOG.exists():
        rows = [l for l in LOG.read_text().splitlines() if l.startswith("| 20")]
        recent = [r.split("|")[-2].strip() for r in rows[-7:]]
    start = day.toordinal() % len(COMPARISONS)
    order = COMPARISONS[start:] + COMPARISONS[:start]
    # Fractions read naturally only for time (they become minutes); counts need at least one.
    ok = [c for c in order if (0.2 if c[3] == "hours" else 1.0) <= mid / c[1] <= 300]
    fresh = [c for c in ok if c[0] not in recent] or ok or order
    key, unit_kwh, one, many, sentence = fresh[0]
    phrase = sentence.format(q=_fmt(mid / unit_kwh, one, many))

    wh = lambda k: f"{k * 1000:,.0f}"
    print(
        f"Energy, estimated: about {wh(mid)} watt-hours, which is like {phrase}. "
        f"This is an estimate from {tokens:,} tokens at an assumed "
        f"{rate['central']:g} watt-hours per thousand, not a measurement; the plausible "
        f"range is {wh(lo)} to {wh(hi)} watt-hours, and it leaves out the orchestrating "
        f"session's own tokens, which are not reported."
    )
    if label:
        if not LOG.exists():
            LOG.write_text(
                "# Energy log\n\nEstimates only; see tools/energy.py and watch.yaml for the assumed rate.\n\n"
                "| Date | Run | Tokens | Wh low | Wh central | Wh high | Comparison |\n|---|---|---|---|---|---|---|\n"
            )
        with LOG.open("a") as f:
            f.write(f"| {day} | {label} | {tokens:,} | {wh(lo)} | {wh(mid)} | {wh(hi)} | {key} |\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
