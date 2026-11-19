"""Pay in another period: the hours a job counts, and the conversion.

Web-safe (only the facts model). The rules: docs/superpowers/specs/
2026-11-15-pay-period-settings-design.md, §2 and §3.
"""

from collections.abc import Sequence
from fractions import Fraction
from typing import Literal

from job_finder.extract.facts import Facts

PayPeriod = Literal["hour", "week", "month", "year"]
PAY_PERIODS: tuple[PayPeriod, ...] = ("hour", "week", "month", "year")

FULL_TIME = "Teljes munkaidő"
PART_TIME = "Részmunkaidő"
FULL_TIME_WEEKLY_HOURS = 40
WEEKS_PER_MONTH = Fraction(22, 5)  # 4.4: 40 h/week × 4.4 = 176 h/month (exact)


def weekly_hours_of(employment: Sequence[str], facts: Facts) -> int | None:
    """The hours per week a job counts: the ad's own figure; else, when the ad doesn't say
    part time, 40 (most salaries are full time, and a converted figure is marked ≈);
    else unknown (part time without hours: a guess could be wrong by half)."""
    if facts.weekly_hours is not None:
        return facts.weekly_hours
    if PART_TIME in employment:
        return None
    return FULL_TIME_WEEKLY_HOURS


def convert_pay(
    low: int | None,
    high: int | None,
    source: PayPeriod,
    target: PayPeriod,
    weekly_hours: int | None,
) -> tuple[int | None, int | None] | None:
    """A pay range from one period into another; None when it can't be done.

    The user's design, written by Claude at their request (docs/plan-pay-period.md,
    Task 2). Tests: tests/test_pay.py.

    low, high: the two ends in Ft; either may be None (an open range: "from 400 000").
    source: the period the ad gives; target: the period to show.
    weekly_hours: from weekly_hours_of(); None when unknown.

    The rules:

    1. source == target: the figures exactly as given (no rounding).
    2. "hour" on either side needs the hours: weekly_hours None → return None.
    3. Through months: one hour is 1 / (weekly × 4.4) of a month, one week 1 / 4.4,
       one month 1, one year 12 months.

           from \\ to   hour             week          month          year
           hour        as is            × weekly      × weekly×4.4   × weekly×4.4×12
           week        ÷ weekly         as is         × 4.4          × 4.4×12
           month       ÷ (weekly×4.4)   ÷ 4.4         as is          × 12
           year        ÷ (weekly×4.4×12) ÷ 12 ÷ 4.4   ÷ 12           as is

    4. Each end on its own; a None end stays None.
    5. Rounding (only when converted), halves up: to "hour" the nearest 10 Ft, to
       "week", "month" and "year" the nearest 1 000 Ft.

    Examples: (2200, 2200, "hour", "month", 20) → (194_000, 194_000);
    (400_000, None, "month", "year", None) → (4_800_000, None);
    (2200, 2200, "hour", "month", None) → None.
    """
    if source == target:
        return (low, high)
    if weekly_hours is None and "hour" in (source, target):
        return None
    # How many months one of each period is (the hour only when the hours are known).
    # Fractions, not floats: an exact half must round up, not land on x.4999….
    months = {"week": 1 / WEEKS_PER_MONTH, "month": Fraction(1), "year": Fraction(12)}
    if weekly_hours is not None:
        months["hour"] = 1 / (weekly_hours * WEEKS_PER_MONTH)
    step = 10 if target == "hour" else 1_000

    def one(figure: int | None) -> int | None:
        if figure is None:
            return None
        converted = figure / months[source] * months[target]
        return int((converted + Fraction(step, 2)) // step * step)

    return (one(low), one(high))
