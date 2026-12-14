"""Two apply answers worked out per job: the expected salary and the earliest start.

Web-safe (no AI, no network). docs/plan-apply-values.md.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

CvLanguage = Literal["hu", "en"]
SalaryMode = Literal["suggest", "fixed"]
StartMode = Literal["now", "notice", "date", "text"]
SALARY_MODES: tuple[SalaryMode, ...] = ("suggest", "fixed")
START_MODES: tuple[StartMode, ...] = ("now", "notice", "date", "text")

MIN_SIMILAR = 5  # fewer similar ads than this: no suggestion from them
PERCENTILE = 75  # "above the middle": more than 3 in 4 similar ads pay
RANGE_SHARE = 0.8  # with the ad's own range: 80 % of the way from its low to its high
STEP = 10_000  # the ask is rounded up to this many Ft
# Monthly figures outside this are misreads (an hourly rate read as monthly, a typo).
PLAUSIBLE = (100_000, 10_000_000)
HOURS_PER_MONTH_FULL_TIME = 176  # 40 h/week × 4.4 (as pay.py)
# An ad without pay: this share of the KSH average for its job (docs/plan-pay-estimate.md),
# all ages; an entry-level ask is under the average. Found ads that differ from it by
# more than KSH_TOLERANCE replace it: they are the market the app actually sees.
KSH_SHARE = 0.85
KSH_TOLERANCE = 0.15


@dataclass(frozen=True)
class Pay:
    """One ad's stated pay, as its facts give it (Ft)."""

    low: int | None
    high: int | None
    period: str  # "month", "hour", "year" or "unknown"
    weekly_hours: int | None = None


@dataclass(frozen=True)
class SalaryAsk:
    monthly: int  # gross Ft a month, rounded up to STEP
    basis: Literal["range", "similar", "ksh"]  # own range, similar ads, or KSH
    similar: int  # how many similar ads were counted (0 for "range" without them)


def monthly(pay: Pay) -> tuple[int | None, int | None]:
    """The ad's range per month (None ends stay None; an unknown period gives none)."""
    if pay.period == "month":
        factor = 1.0
    elif pay.period == "year":
        factor = 1 / 12
    elif pay.period == "hour":
        hours = pay.weekly_hours or 40
        factor = hours * 4.4
    else:
        return (None, None)

    def one(value: int | None) -> int | None:
        if value is None:
            return None
        figure = round(value * factor)
        return figure if PLAUSIBLE[0] <= figure <= PLAUSIBLE[1] else None

    return one(pay.low), one(pay.high)


def middle(pay: Pay) -> int | None:
    """One figure for a similar ad: its range's middle, or its one stated end."""
    low, high = monthly(pay)
    if low is not None and high is not None:
        return (low + high) // 2
    return low if low is not None else high


def percentile(values: Sequence[int], p: int) -> int:
    """The nearest-rank percentile (p in 1..100) of a non-empty list."""
    ordered = sorted(values)
    rank = math.ceil(p / 100 * len(ordered))
    return ordered[max(rank, 1) - 1]


def _round_up(value: float) -> int:
    return math.ceil(value / STEP) * STEP


def salary_ask(
    own: Pay | None, similar: Sequence[Pay], ksh: int | None = None
) -> SalaryAsk | None:
    """The expected salary to write for one job, or None when there is too little data.

    own: this ad's pay (None when it states none); similar: the pay of similar ads.

    - The ad gives a range: 80 % of the way up it (what the employer said it pays).
    - It gives only a lowest figure: that, or the similar ads' 75th percentile when it
      is higher (an open range: "from 400 000").
    - It gives only a highest figure: 95 % of it.
    - It gives none: KSH_SHARE of `ksh` (the KSH average for its job, when known),
      unless at least 5 similar ads put their 75th percentile more than KSH_TOLERANCE
      below or above it; without `ksh`, that 75th percentile, when there are 5.
    """
    figures = [m for p in similar if (m := middle(p)) is not None]
    top = percentile(figures, PERCENTILE) if len(figures) >= MIN_SIMILAR else None
    low, high = monthly(own) if own is not None else (None, None)
    if low is not None and high is not None and high > low:
        return SalaryAsk(_round_up(low + RANGE_SHARE * (high - low)), "range", 0)
    if low is not None:
        if top is not None and top > low:
            return SalaryAsk(_round_up(top), "similar", len(figures))
        return SalaryAsk(_round_up(low), "range", 0)
    if high is not None:
        return SalaryAsk(_round_up(0.95 * high), "range", 0)
    if ksh is not None:
        base = KSH_SHARE * ksh
        far = top is not None and abs(top - base) > KSH_TOLERANCE * base
        if not far:
            return SalaryAsk(_round_up(base), "ksh", 0)
    if top is not None:
        return SalaryAsk(_round_up(top), "similar", len(figures))
    return None


def salary_text(monthly_ft: int, language: CvLanguage) -> str:
    """ "750 000 Ft bruttó/hó" or "HUF 750,000 gross per month"."""
    if language == "hu":
        return f"{monthly_ft:,} Ft bruttó/hó".replace(",", " ")
    return f"HUF {monthly_ft:,} gross per month"


# ---- Net salary (docs/plan-net-salary.md) -----------------------------------------

TB_RATE = 0.185  # társadalombiztosítási járulék, on all of gross, at every age
SZJA_RATE = 0.15  # személyi jövedelemadó
# Under 25, SZJA is due only on the part of gross above this monthly limit (the
# previous July's average gross wage). A new year: one more line.
YOUNG_LIMITS: dict[int, int] = {2026: 715_765}
NET_STEP = 10_000  # the net is rounded to the nearest this many Ft
# A plain number, or thousands groups split by one space, "." or ",": "800000",
# "700 000", "700.000". Not a decimal ("650000.50") or loose digits ("1 2 3").
_TYPED = re.compile(r"\s*(\d{1,3}(?:[ .,]\d{3})+|\d+)\s*(?:ft|huf)?\s*", re.IGNORECASE)


def young_limit(year: int) -> int:
    """That year's under-25 limit; a year without one uses the latest year before it
    (the earliest entry when it is before them all)."""
    known = sorted(YOUNG_LIMITS)
    earlier = [y for y in known if y <= year]
    return YOUNG_LIMITS[earlier[-1] if earlier else known[0]]


def under_25(birth: date, today: date) -> bool:
    """The under-25 rule lasts to the end of the month of the 25th birthday."""
    return (today.year, today.month) <= (birth.year + 25, birth.month)


def under_30(birth: date, today: date) -> bool:
    """Under 30 on `today` (KSH's age group "30 év alatt")."""
    birthday_to_come = (today.month, today.day) < (birth.month, birth.day)
    return today.year - birth.year - birthday_to_come < 30


def net_monthly(gross: int, birth: date | None, today: date) -> int:
    """The monthly net pay for a monthly gross, rounded to the nearest 10 000 Ft.

    TB_RATE is taken from all of gross. SZJA_RATE is taken from all of gross, except
    under 25 (birth known and under_25(birth, today)): then only from the part above
    young_limit(today.year), and nothing when gross is under it.
    Example: 800 000, under 25 → 800 000 − 148 000 − 12 635 = 639 365 → 640 000.
    """
    taxed = gross
    if birth is not None and under_25(birth, today):
        taxed = max(0, gross - young_limit(today.year))
    net = gross - gross * TB_RATE - taxed * SZJA_RATE
    return int(net / NET_STEP + 0.5) * NET_STEP


def typed_monthly(text: str) -> int | None:
    """The Settings figure as a number when it is one ("800000", "700 000 Ft",
    "700.000", "700,000 HUF") and a plausible monthly gross (PLAUSIBLE); None for words
    ("megegyezés szerint"), decimals, nothing, or a figure outside the band."""
    match = _TYPED.fullmatch(text)
    if match is None:
        return None
    value = int(re.sub(r"\D", "", match.group(1)))
    # Outside the band the ad figures use, it's not a monthly gross ("800" meaning
    # 800 thousand): shown as typed, with no net.
    return value if PLAUSIBLE[0] <= value <= PLAUSIBLE[1] else None


# ---- Earliest start --------------------------------------------------------------

_MONTHS = {
    "hu": [
        "január",
        "február",
        "március",
        "április",
        "május",
        "június",
        "július",
        "augusztus",
        "szeptember",
        "október",
        "november",
        "december",
    ],
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
}


def next_working_day(day: date) -> date:
    """The first Monday-to-Friday day after `day`."""
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _working(day: date) -> date:
    """`day` itself on a weekday, else the Monday after."""
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def start_day(
    mode: StartMode, *, today: date, weeks: int, on: date | None
) -> date | None:
    """The first day the person can start; None for "text" (they wrote it themselves).

    now: the next working day; notice: today plus the weeks, moved off a weekend;
    date: that day, but never before the next working day.
    """
    soonest = next_working_day(today)
    if mode == "now":
        return soonest
    if mode == "notice":
        return max(_working(today + timedelta(weeks=weeks)), soonest)
    if mode == "date" and on is not None:
        return max(_working(on), soonest)
    return None


def _from_hu(day: int) -> str:
    """The Hungarian "from" suffix after a day number: 1-jétől, 2-ától, 15-étől."""
    if day % 10 == 0:
        return "-étől" if day == 10 else "-ától"
    return {1: "-jétől", 2: "-ától", 3: "-ától", 6: "-ától", 8: "-ától"}.get(
        day % 10, "-étől"
    )


def start_text(
    mode: StartMode, day: date | None, *, weeks: int, text: str, language: CvLanguage
) -> str:
    """The earliest start as a form answer, in the job's language.

    "Azonnal, 2026. december 15-étől" / "Immediately, from 15 December 2026"; with
    notice "2 hét felmondási idővel, …" / "After 2 weeks' notice, from …"; a date
    alone "2027. január 5-étől" / "From 5 January 2027"; "text": as written.
    """
    if mode == "text" or day is None:
        return text.strip()
    month = _MONTHS[language][day.month - 1]
    if language == "hu":
        when = f"{day.year}. {month} {day.day}{_from_hu(day.day)}"
        if mode == "now":
            return f"Azonnal, {when}"
        if mode == "notice":
            return f"{weeks} hét felmondási idővel, {when}"
        return when
    when = f"from {day.day} {month} {day.year}"
    if mode == "now":
        return f"Immediately, {when}"
    if mode == "notice":
        plural = "week's" if weeks == 1 else "weeks'"
        return f"After {weeks} {plural} notice, {when}"
    return when[0].upper() + when[1:]


def start_date_text(day: date, language: CvLanguage) -> str:
    """The date alone, for a form's date box: "2026.12.15." or "2026-12-15"."""
    if language == "hu":
        return f"{day.year}.{day.month:02}.{day.day:02}."
    return day.isoformat()
