"""profession.hu card dates: "Ma 08:15", "Tegnap 02:19", "Szeptember 30." (no year).

Not an adapter: the schema 7 migration needs `posted_year_guessed()` too.
"""

import re
from datetime import date, timedelta

_MONTHS = {
    "január": 1,
    "február": 2,
    "március": 3,
    "április": 4,
    "május": 5,
    "június": 6,
    "július": 7,
    "augusztus": 8,
    "szeptember": 9,
    "október": 10,
    "november": 11,
    "december": 12,
}
_MONTH_DAY = re.compile(r"^(\w+)\s+(\d{1,2})\.?$")


def parse_posted_date(text: str, *, today: date) -> date | None:
    text = _clean(text)
    word = text.split(" ", 1)[0].casefold()
    if word == "ma":
        return today
    if word == "tegnap":
        return today - timedelta(days=1)
    match = _MONTH_DAY.match(text)
    if not match or match.group(1).casefold() not in _MONTHS:
        return None
    month, day = _MONTHS[match.group(1).casefold()], int(match.group(2))
    return _infer_year(month, day, today=today)


def posted_year_guessed(text: str) -> bool:
    """True for a month and day ("Szeptember 30."): `parse_posted_date` guesses the year.

    "Ma" and "Tegnap" are exact: they count from the day the card was read.
    """
    match = _MONTH_DAY.match(_clean(text))
    return match is not None and match.group(1).casefold() in _MONTHS


def _infer_year(month: int, day: int, *, today: date) -> date | None:
    """Most recent date with this month/day that is not after `today`.

    Impossible dates return None. That includes 29 February outside a leap year:
    ads rarely stay up a year, and a missing date is safer than a wrong one.
    """
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return None
    if candidate > today:
        try:
            candidate = date(today.year - 1, month, day)
        except ValueError:
            return None
    return candidate


def _clean(text: str) -> str:
    return " ".join(text.split())
