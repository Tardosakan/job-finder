"""What the phone shows: a job's card front and detail view, and the Filters lines.

Plain strings from a FeedJob, so the templates only print and the rules are tested
without HTTP. Nothing here ranks or reads the DB: the feed already did both.
"""

import json
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from job_finder.extract.facts import Education, Facts
from job_finder.rank.feed import FeedJob
from job_finder.rank.prefs import (
    AdAge,
    Keywords,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
)
from job_finder.rank.ranker import JobView, Reason
from job_finder.web.strings import t, tn

# Catalogue keys, written out so tests/test_strings.py can find every key in use.
_WORK_MODES = {
    "onsite": "work_mode.onsite",
    "hybrid": "work_mode.hybrid",
    "remote": "work_mode.remote",
    "unknown": "work_mode.unknown",
}
_FULL_TIME = "Teljes munkaidő"
_PART_TIME = "Részmunkaidő"
_EDUCATION: dict[Education, str] = {
    "none": "education.none",
    "secondary": "education.secondary",
    "vocational": "education.vocational",
    "degree": "education.degree",
}
_BASIS = {
    ("gross", "month"): "salary.basis.gross_month",
    ("gross", "hour"): "salary.basis.gross_hour",
    ("gross", None): "salary.basis.gross",
    ("net", "month"): "salary.basis.net_month",
    ("net", "hour"): "salary.basis.net_hour",
    ("net", None): "salary.basis.net",
    (None, "month"): "salary.basis.month",
    (None, "hour"): "salary.basis.hour",
    (None, None): "salary.basis.unknown",
}
_AI_BASIS = {
    "month": "salary.basis.ai_month",
    "hour": "salary.basis.ai_hour",
    "year": "salary.basis.ai_year",
    "unknown": "salary.basis.ai",
}
_SHORT_BASIS = {"gross": "salary.short_basis.gross", "net": "salary.short_basis.net"}
MINUS = "\u2212"  # a real minus sign, not a hyphen
NBSP = "\u00a0"


@dataclass(frozen=True)
class CardInfo:
    """The front of the card: enough to decide "worth a look?" while swiping."""

    posting_id: int
    title: str
    company: str | None
    place: str
    work_mode: str
    employment: str
    salary: "SalaryView"
    score: str  # signed with a real minus, e.g. "+3", "0", "−4"
    region_unclear: bool  # remote, and the source doesn't say from where


@dataclass(frozen=True)
class DetailInfo:
    """The detail view, opened by a tap."""

    key_tasks: tuple[str, ...]  # empty when only the card was read
    requirements: tuple[tuple[str, str], ...]  # (label, text), in display order
    posted: str
    reasons: tuple[str, ...]  # every one, hides first
    facts_source: Literal["ai", "card"]
    url: str
    site: str  # the ad link's host, e.g. "profession.hu"


def card_info(job: FeedJob) -> CardInfo:
    row, view, ranking = job
    return CardInfo(
        posting_id=row["id"],
        title=view.title,
        company=view.company,
        place=_place(view.facts),
        work_mode=t(_WORK_MODES[view.facts.work_mode]),
        employment=_employment(json.loads(row["employment"])),
        salary=salary_view(view),
        score=signed(ranking.score),
        region_unclear=view.place_unclear,
    )


def detail_info(job: FeedJob) -> DetailInfo:
    row, view, ranking = job
    return DetailInfo(
        key_tasks=tuple(view.facts.key_tasks),
        requirements=_requirements(view.facts, row["experience"]),
        posted=row["posted_on"] or row["posted_text"] or t("detail.posted_unknown"),
        reasons=tuple(_reason(r) for r in ranking.reasons),
        facts_source=view.facts_source,
        url=row["url"],
        site=(urlsplit(row["url"]).hostname or t("detail.site_unknown")).removeprefix(
            "www."
        ),
    )


def signed(n: int) -> str:
    """+7, 0, −4: always the sign, and a real minus (U+2212) rather than a hyphen."""
    return f"{n:+d}".replace("-", MINUS) if n else "0"


def _reason(reason: Reason) -> str:
    if reason.action == "hide":
        return t("detail.reason_hide", text=reason.text)
    return t("detail.reason_points", points=signed(reason.points), text=reason.text)


@dataclass(frozen=True)
class FilterLine:
    """One rule on the Filters screen: what it is, what it does, how much it hides."""

    label: str
    effect: str  # "Hides", "+3", "−2", "−1 per 30 days"
    hides: str | None  # hide rules only: "Hides 9 jobs", or "Would hide 4 jobs" if off


@dataclass(frozen=True)
class FiltersView:
    """The read-only Filters screen; editing waits for the editable version."""

    hidden_now: int  # jobs hidden right now; one can be hidden by several rules
    families: tuple[str, ...]  # the enabled role families, as tags
    job_types: tuple[FilterLine, ...]  # the role-family rules that are on
    rules: tuple[FilterLine, ...]  # every other rule that is on, in the profile's order
    off: tuple[FilterLine, ...]  # switched off, any kind


def filter_lines(
    prefs: list[Preference], counts: dict[int, int], hidden_now: int
) -> FiltersView:
    """prefs: all of the profile's rules; counts: rank.filters.hide_counts()."""
    job_types: list[FilterLine] = []
    rules: list[FilterLine] = []
    off: list[FilterLine] = []
    families: tuple[str, ...] = ()
    for pref in prefs:
        line = FilterLine(pref.label, _effect(pref), _hides(pref, counts))
        is_job_type = isinstance(pref.match, RoleFamilies | RoleFamilyOther)
        if not pref.enabled:
            off.append(line)
        elif is_job_type:
            job_types.append(line)
            if isinstance(pref.match, RoleFamilies):
                families = pref.match.families
        else:
            rules.append(line)
    return FiltersView(hidden_now, families, tuple(job_types), tuple(rules), tuple(off))


def _effect(pref: Preference) -> str:
    if pref.action == "hide":
        return t("filters.effect.hide")
    points = signed(pref.weight if pref.action == "boost" else -pref.weight)
    match = pref.match
    if isinstance(match, Keywords) and match.per_term:
        return t("filters.effect.per_term", points=points)
    if isinstance(match, AdAge):
        first = match.steps[0]
        if match.steps == tuple(first * n for n in range(1, len(match.steps) + 1)):
            return t("filters.effect.per_days", points=points, days=first)
        days = ", ".join(str(step) for step in match.steps)
        return t("filters.effect.at_days", points=points, days=days)
    return points


def _hides(pref: Preference, counts: dict[int, int]) -> str | None:
    if pref.action != "hide" or pref.id is None:
        return None
    n = counts.get(pref.id, 0)
    return tn("filters.hides" if pref.enabled else "filters.would_hide", n)


def huf(amount: int) -> str:
    """1000000 → "1 000 000", as Hungarian ads write it (no-break spaces)."""
    return f"{amount:,}".replace(",", NBSP)


@dataclass(frozen=True)
class CardSalary:
    """A card's salary text as numbers (parse_card_salary)."""

    low: int  # Ft
    high: int  # == low for one figure
    basis: Literal["gross", "net"] | None  # Br. / Nettó
    per: Literal["month", "hour"] | None  # "havi" / "Ft/óra"


def parse_card_salary(text: str) -> CardSalary | None:
    """The card's salary text as numbers; None when it doesn't read as a salary.

    Written by the user (docs/plan-restyle.md, decision 5). None is always safe: the
    text is then shown as written, with the basis "As the ad says".

    The forms profession.hu writes (cards and alert emails; tests/test_display.py):

      "Br. 600e - 700e Ft havi bér"  → 600 000 – 700 000, gross, month
      "Nettó 400e - 600e Ft havi bér" → 400 000 – 600 000, net, month
      "Br. 520e Ft havi bér"         → 520 000 both ends, gross, month
      "Br. 2 200 Ft/óra bér"         → 2 200 both ends, gross, hour
      "Br. 600e - 600e Ft havi bér"  → 600 000 both ends (shown as one figure)
      "Br. 430,5e Ft havi bér"       → 430 500: "e" is ×1000, the comma is decimal
      "600e - 700e Ft havi bér"      → no Br./Nettó: basis None
      "Br. 600e - 700e Ft"           → no havi/óra: per None

    The user's decisions:

    1. Numbers: "e" is ×1000 ("600e"), "M" is ×1 000 000 ("1,3M"), the comma is
       decimal ("430,5e" → 430 500), and spaces inside a number are thousands
       ("2 200" → 2 200).
    2. A range is two numbers joined by a hyphen or an en dash, spaces optional.
    3. low > high ("Br. 700e - 600e") → None: a typo, not trusted either way.
    4. No "Ft" in the text → None (no figure, or another currency: "EUR", "€").
       Other words ("bér", "Megegyezés szerint" next to a figure) are ignored.
    5. Per: "havi" → month, "óra" → hour, anything else ("napi", "éves") → None,
       keeping the figure.

    More cases: "Br. 650e - 1,3M Ft havi bér" → 650 000 – 1 300 000, gross, month;
    "Br. 500e Ft napi bér" → 500 000, gross, per None.
    """
    if "Ft" not in text:
        return None

    if "Br." in text:
        basis = "gross"
    elif "Nettó" in text:
        basis = "net"
    else:
        basis = None

    if "havi" in text:
        per = "month"
    elif "óra" in text:
        per = "hour"
    else:
        per = None

    amount_text = text.split("Ft")[0]
    amount_text = amount_text.replace("Br.", "").replace("Nettó", "").replace("–", "-")
    parts = amount_text.split("-")
    if len(parts) > 2:
        return None

    numbers: list[int] = []
    for part in parts:
        digits = "".join(part.split())
        unit = 1
        if digits.endswith("e"):
            unit, digits = 1_000, digits[:-1]
        elif digits.endswith("M"):
            unit, digits = 1_000_000, digits[:-1]
        try:
            numbers.append(round(float(digits.replace(",", ".")) * unit))
        except (ValueError, OverflowError):
            return None

    low, high = numbers[0], numbers[-1]
    if low > high:
        return None
    return CardSalary(low, high, basis, per)


@dataclass(frozen=True)
class SalaryView:
    """The salary as the card shows it: a figure and its basis line."""

    amount: str | None  # "600 000 – 700 000", "from 550 000"; the text itself when
    #                     it didn't parse; None when no salary was posted
    unit: str  # "Ft", or "" beside an unparsed text
    basis: str  # "Gross per month", "As the ad says", "Salary not posted"…
    short: str  # List's form: "650 000 Ft gross"

    @property
    def line(self) -> str:
        """The one-line form (until R4 gives the card its two-line salary)."""
        if self.amount is None:
            return self.basis
        figure = f"{self.amount} {self.unit}".strip()
        return t("salary.line", figure=figure, basis=self.basis)


def salary_view(view: JobView) -> SalaryView:
    """The card's text first: it is exact and says gross or net. Then the AI's numbers
    from the ad text, saying so, because the AI drops gross/net and sometimes misreads.
    Then "Salary not posted". (The precedence of the user's salary_line().)
    """
    if view.salary_text:
        parsed = parse_card_salary(view.salary_text)
        if parsed is None:
            text = view.salary_text
            return SalaryView(text, "", t("salary.as_written"), text)
        amount = _amount(parsed.low, parsed.high)
        short_basis = (
            f" {t(_SHORT_BASIS[parsed.basis])}" if parsed.basis is not None else ""
        )
        return SalaryView(
            amount,
            t("salary.unit"),
            t(_BASIS[parsed.basis, parsed.per]),
            f"{amount} {t('salary.unit')}{short_basis}",
        )

    facts = view.facts
    low, high = facts.salary_min_huf, facts.salary_max_huf
    if low is None and high is None:
        return SalaryView(None, "", t("salary.not_posted"), t("salary.not_posted"))
    amount = _amount(low, high)
    return SalaryView(
        amount,
        t("salary.unit"),
        t(_AI_BASIS[facts.salary_period]),
        f"{amount} {t('salary.unit')}",
    )


def _amount(low: int | None, high: int | None) -> str:
    """One figure when the ends are equal; an en dash between two; open ranges."""
    if low is not None and high is not None:
        return huf(low) if low == high else f"{huf(low)} – {huf(high)}"
    if low is not None:
        return t("salary.from", amount=huf(low))
    assert high is not None
    return t("salary.up_to", amount=huf(high))


def _place(facts: Facts) -> str:
    places = [p.settlement for p in facts.places if p.settlement]
    if not places:
        places = [p.county for p in facts.places if p.county]
    return ", ".join(dict.fromkeys(places)) or t("place.unknown")


def _employment(items: list[str]) -> str:
    full, part = _FULL_TIME in items, _PART_TIME in items
    if full and part:
        return t("hours.either")
    if full:
        return t("hours.full")
    return t("hours.part") if part else t("hours.unknown")


def _requirements(
    facts: Facts, card_experience: str | None
) -> tuple[tuple[str, str], ...]:
    lines = [
        (t("requirements.experience"), _experience(facts, card_experience)),
        (t("requirements.languages"), _languages(facts)),
        (t("requirements.education"), _education(facts)),
    ]
    if facts.skills_required:
        lines.append((t("requirements.skills"), ", ".join(facts.skills_required)))
    return tuple(lines)


def _experience(facts: Facts, card_experience: str | None) -> str:
    years = facts.min_years_experience
    if years:
        return tn("requirements.at_least_years", years)
    if years == 0 or facts.entry_level_ok:
        return t("requirements.beginners")
    return card_experience or t("requirements.not_stated")


def _languages(facts: Facts) -> str:
    parts = []
    for lang in facts.languages:
        level = [] if lang.level == "unspecified" else [lang.level]
        need = t("requirements.required" if lang.required else "requirements.advantage")
        details = ", ".join([*level, need])
        parts.append(
            t(
                "requirements.language",
                language=lang.language.capitalize(),
                details=details,
            )
        )
    return ", ".join(parts) or t("requirements.no_languages")


def _education(facts: Facts) -> str:
    required, preferred = facts.education_required, facts.education_preferred
    parts = []
    if required != "unknown":
        parts.append(
            t("requirements.education_required", level=t(_EDUCATION[required]))
        )
    if preferred not in ("unknown", "none", required):
        parts.append(
            t("requirements.education_advantage", level=t(_EDUCATION[preferred]))
        )
    text = ", ".join(parts)
    return text[:1].upper() + text[1:] if text else t("requirements.not_stated")
