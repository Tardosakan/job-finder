"""What the phone shows for one job: the card front and the detail view.

Plain strings from a FeedJob, so the templates only print and the rules are tested
without HTTP. Nothing here ranks or reads the DB: the feed already did both.
"""

import json
from dataclasses import dataclass
from typing import Literal

from job_finder.extract.facts import Education, Facts
from job_finder.rank.feed import FeedJob
from job_finder.rank.ranker import JobView

_WORK_MODES = {
    "onsite": "On site",
    "hybrid": "Hybrid",
    "remote": "Remote",
    "unknown": "Work mode not stated",
}
_FULL_TIME = "Teljes munkaidő"
_PART_TIME = "Részmunkaidő"
_EDUCATION: dict[Education, str] = {
    "none": "none",
    "secondary": "secondary school",
    "vocational": "vocational training",
    "degree": "degree",
}


@dataclass(frozen=True)
class CardInfo:
    """The front of the card: enough to decide "worth a look?" while swiping."""

    posting_id: int
    title: str
    company: str | None
    place: str
    work_mode: str
    employment: str
    salary: str
    score: str  # signed, e.g. "+3"
    hide_reasons: tuple[str, ...]  # shown on the Hidden tab's front


@dataclass(frozen=True)
class DetailInfo:
    """The detail view, opened by a tap."""

    key_tasks: tuple[str, ...]  # empty when only the card was read
    requirements: tuple[tuple[str, str], ...]  # (label, text), in display order
    posted: str
    reasons: tuple[str, ...]  # every one, hides first
    facts_source: Literal["ai", "card"]
    url: str


def card_info(job: FeedJob) -> CardInfo:
    row, view, ranking = job
    return CardInfo(
        posting_id=row["id"],
        title=view.title,
        company=view.company,
        place=_place(view.facts),
        work_mode=_WORK_MODES[view.facts.work_mode],
        employment=_employment(json.loads(row["employment"])),
        salary=salary_line(view),
        score=f"{ranking.score:+d}",
        hide_reasons=tuple(str(r) for r in ranking.reasons if r.action == "hide"),
    )


def detail_info(job: FeedJob) -> DetailInfo:
    row, view, ranking = job
    return DetailInfo(
        key_tasks=tuple(view.facts.key_tasks),
        requirements=_requirements(view.facts, row["experience"]),
        posted=row["posted_on"] or row["posted_text"] or "Not given",
        reasons=tuple(str(r) for r in ranking.reasons),
        facts_source=view.facts_source,
        url=row["url"],
    )


def huf(amount: int) -> str:
    """1000000 → "1 000 000", as Hungarian ads write it."""
    return f"{amount:,}".replace(",", " ")


def salary_line(view: JobView) -> str:
    """The salary line on the card. Written by the user (decision 3 of the plan).

    In plain words: the card's salary text is exact and says gross (Br.) or net
    (Nettó), so it comes first, word for word. Only when the card has none do we use
    the AI's numbers from the ad text, and say so, because the AI drops gross/net
    and sometimes misreads. With neither: "Salary not posted".

    The pieces you have:
      - view.salary_text: the card's text, e.g. "Br. 600e - 700e Ft havi bér", or None
      - view.facts.salary_min_huf / salary_max_huf: int or None (either can be missing)
      - view.facts.salary_period: "month", "hour", "year" or "unknown"
      - huf(n): 1000000 → "1 000 000"
    The expected strings are in tests/test_display.py (test_salary_*): a range uses
    " – " (en dash), one end only is "from …" / "up to …", an unknown period leaves
    out " / …", and every AI line ends with " (from the ad text)".

    C# comparison: like a method with `??` fallbacks, `card ?? FromAi() ?? "Salary
    not posted"`. `x or y` in Python is close to `x ?? y`, except that it also skips
    an empty string. f"{a} – {b}" is C#'s $"{a} – {b}". There's no switch needed:
    an `if`/`elif` chain on which of min and max is None reads fine.
    """
    # TODO(user): the AI fallback. Until then, only the card's text and the
    # "not posted" line; the AI tests in test_display.py are marked xfail.
    return view.salary_text or "Salary not posted"


def _place(facts: Facts) -> str:
    places = [p.settlement for p in facts.places if p.settlement]
    if not places:
        places = [p.county for p in facts.places if p.county]
    return ", ".join(dict.fromkeys(places)) or "Place not given"


def _employment(items: list[str]) -> str:
    full, part = _FULL_TIME in items, _PART_TIME in items
    if full and part:
        return "Full-time or part-time"
    if full:
        return "Full-time"
    return "Part-time" if part else "Hours not stated"


def _requirements(
    facts: Facts, card_experience: str | None
) -> tuple[tuple[str, str], ...]:
    lines = [
        ("Experience", _experience(facts, card_experience)),
        ("Languages", _languages(facts)),
        ("Education", _education(facts)),
    ]
    if facts.skills_required:
        lines.append(("Skills", ", ".join(facts.skills_required)))
    return tuple(lines)


def _experience(facts: Facts, card_experience: str | None) -> str:
    years = facts.min_years_experience
    if years:
        return f"At least {years} year{'s' if years > 1 else ''}"
    if years == 0 or facts.entry_level_ok:
        return "Beginners welcome"
    return card_experience or "Not stated"


def _languages(facts: Facts) -> str:
    parts = []
    for lang in facts.languages:
        level = [] if lang.level == "unspecified" else [lang.level]
        need = "required" if lang.required else "advantage"
        parts.append(f"{lang.language.capitalize()} ({', '.join([*level, need])})")
    return ", ".join(parts) or "None mentioned"


def _education(facts: Facts) -> str:
    required, preferred = facts.education_required, facts.education_preferred
    parts = []
    if required != "unknown":
        parts.append(f"{_EDUCATION[required]} required")
    if preferred not in ("unknown", "none", required):
        parts.append(f"{_EDUCATION[preferred]} an advantage")
    text = ", ".join(parts)
    return text[:1].upper() + text[1:] if text else "Not stated"
