#!/usr/bin/env python3
"""Is this date a day the nightly roundup should run?

    workday.py [YYYY-MM-DD]      exit 0 = run, exit 1 = skip (reason printed)
    workday.py --list YEAR       print that year's federal holidays as observed

Runs Monday to Friday, except US federal holidays on their observed weekday
and anything listed in holidays.yaml.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _nth(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last(year: int, month: int, weekday: int) -> dt.date:
    d = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: dt.date) -> dt.date:
    if d.weekday() == 5:
        return d - dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + dt.timedelta(days=1)
    return d


def federal(year: int) -> dict[dt.date, str]:
    out = {
        _observed(dt.date(year, 1, 1)): "New Year's Day",
        _nth(year, 1, 0, 3): "Martin Luther King Jr. Day",
        _nth(year, 2, 0, 3): "Presidents' Day",
        _last(year, 5, 0): "Memorial Day",
        _observed(dt.date(year, 6, 19)): "Juneteenth",
        _observed(dt.date(year, 7, 4)): "Independence Day",
        _nth(year, 9, 0, 1): "Labor Day",
        _nth(year, 10, 0, 2): "Columbus Day / Indigenous Peoples' Day",
        _observed(dt.date(year, 11, 11)): "Veterans Day",
        _nth(year, 11, 3, 4): "Thanksgiving",
        _observed(dt.date(year, 12, 25)): "Christmas Day",
    }
    # New Year's Day of the next year can be observed on 31 December.
    nxt = _observed(dt.date(year + 1, 1, 1))
    if nxt.year == year:
        out[nxt] = "New Year's Day (observed)"
    return out


def _in(day: dt.date, entries) -> bool:
    for e in entries or []:
        if isinstance(e, (list, tuple)) and len(e) == 2:
            if e[0] <= day <= e[1]:
                return True
        elif e == day:
            return True
    return False


def check(day: dt.date) -> tuple[bool, str]:
    cfg = yaml.safe_load((ROOT / "holidays.yaml").read_text()) or {}
    if _in(day, cfg.get("force")):
        return True, "forced in holidays.yaml"
    if day.weekday() >= 5:
        return False, "weekend"
    if cfg.get("federal_holidays", True) and day in federal(day.year):
        return False, f"federal holiday: {federal(day.year)[day]}"
    if _in(day, cfg.get("skip")):
        return False, "listed under skip in holidays.yaml"
    return True, "workday"


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--list":
        for d, name in sorted(federal(int(sys.argv[2])).items()):
            print(d, d.strftime("%a"), name)
        sys.exit(0)
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today()
    ok, why = check(day)
    print(f"{day} {day.strftime('%A')}: {'run' if ok else 'skip'} ({why})")
    sys.exit(0 if ok else 1)
