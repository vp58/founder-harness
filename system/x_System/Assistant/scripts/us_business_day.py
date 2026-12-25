#!/usr/bin/env python3
"""US business-day calendar: Monday to Friday, minus the 11 federal holidays.

Outreach and business-hour jobs should only run on weekdays and not
on public holidays. A holiday that lands on a weekend is also skipped on the weekday
it is observed (Saturday moves to Friday, Sunday moves to Monday).

CLI (dates are US Eastern; BUSINESS_DAY_DATE=YYYY-MM-DD overrides today in tests):
  us_business_day.py check [--date D]      exit 0 on a business day, 10 on an off day
  us_business_day.py next [--date D] [-n]  the next n business days after D
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import os
import sys
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())


def _nth(year: int, month: int, weekday: int, n: int) -> dt.date:
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_monday(year: int, month: int) -> dt.date:
    end = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return end - dt.timedelta(days=end.weekday())


def _observed(day: dt.date) -> dt.date:
    return day + dt.timedelta(days={5: -1, 6: 1}.get(day.weekday(), 0))


def _holidays(year: int) -> dict[dt.date, str]:
    fixed = {"New Year's Day": (1, 1), "Juneteenth": (6, 19), "Independence Day": (7, 4),
             "Veterans Day": (11, 11), "Christmas Day": (12, 25)}
    out = {_observed(dt.date(year, m, d)): name for name, (m, d) in fixed.items()}
    out.update({
        _nth(year, 1, 0, 3): "Martin Luther King Jr. Day",
        _nth(year, 2, 0, 3): "Presidents' Day",
        _last_monday(year, 5): "Memorial Day",
        _nth(year, 9, 0, 1): "Labor Day",
        _nth(year, 10, 0, 2): "Columbus Day",
        _nth(year, 11, 3, 4): "Thanksgiving Day",
    })
    return out


def off_reason(day: dt.date) -> str:
    """'' on a business day, otherwise why it is off."""
    if day.weekday() >= 5:
        return day.strftime("%A")
    # Next year's New Year's Day can be observed on December 31 of this year.
    return {**_holidays(day.year), **_holidays(day.year + 1)}.get(day, "")


def is_business_day(day: dt.date) -> bool:
    return not off_reason(day)


def next_business_day(day: dt.date) -> dt.date:
    """The first business day strictly after day."""
    day += dt.timedelta(days=1)
    while off_reason(day):
        day += dt.timedelta(days=1)
    return day


def today() -> dt.date:
    forced = os.environ.get("BUSINESS_DAY_DATE")
    return dt.date.fromisoformat(forced) if forced else dt.datetime.now(ET).date()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["check", "next"])
    ap.add_argument("--date", type=dt.date.fromisoformat)
    ap.add_argument("-n", type=int, default=5)
    a = ap.parse_args()
    day = a.date or today()
    if a.mode == "next":
        for _ in range(a.n):
            day = next_business_day(day)
            print(day.strftime("%a %Y-%m-%d"))
        return 0
    why = off_reason(day)
    if why:
        print(f"{day} is off ({why}); next run day is {next_business_day(day)}")
        return 10
    print(f"{day} is a US business day")
    return 0


if __name__ == "__main__":
    sys.exit(main())
