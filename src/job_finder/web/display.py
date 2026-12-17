"""What the phone shows: a job's card front and detail view, the Filters lines and the
Saved rows.

Plain strings from a FeedJob, so the templates only print and the rules are tested
without HTTP. Nothing here ranks or reads the DB: the feed already did both.
"""

import json
import re
import sqlite3
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from job_finder.db.briefs import Brief
from job_finder.extract.facts import Education, Facts
from job_finder.geo import Town, fold, job_km
from job_finder.jobs import load_jobs
from job_finder.pay import FULL_TIME, PART_TIME, PayPeriod, convert_pay, weekly_hours_of
from job_finder.rank.feed import FeedJob
from job_finder.rank.form import language_label
from job_finder.rank.prefs import (
    AdAge,
    Keywords,
    Languages,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
)
from job_finder.rank.ranker import JobView, Reason, ad_age
from job_finder.web.strings import current_language, t, tn

# Catalogue keys, written out so tests/test_strings.py can find every key in use.
_WORK_MODES = {
    "onsite": "work_mode.onsite",
    "hybrid": "work_mode.hybrid",
    "remote": "work_mode.remote",
    "unknown": "work_mode.unknown",
}
_EDUCATION: dict[Education, str] = {
    "none": "education.none",
    "secondary": "education.secondary",
    "vocational": "education.vocational",
    "degree": "education.degree",
}
_LANGUAGE_LEVELS = {
    "basic": "requirements.level.basic",
    "intermediate": "requirements.level.intermediate",
    "advanced": "requirements.level.advanced",
    "native": "requirements.level.native",
}
# Sites whose card tags are the job's field ("IT / Informatika"), not skills.
_FIELD_TAG_SOURCES = frozenset({"cvonline", "dreamjob", "jobicy"})
_OVER_YEARS = re.compile(r">\s*(\d+) év")  # profession.hu's ">10 év tapasztalat"
_LICENCE = re.compile(
    r"['\"„]?([A-E]1?)['\"”]?[ -]*(?:kategóriás|típusú|kat\.)"
    r" (?:jogosítvány|vezetői engedély)",
    re.IGNORECASE,
)
_SALARY_WORDS = (
    (re.compile(r"\s*/\s*óra\b"), "/hr"),
    (re.compile(r"\s*/\s*hó\b|\s+havi\b"), "/mo"),
    (re.compile(r"\s*/\s*év\b|\s+éves\b"), "/yr"),
    (re.compile(r"\s*/\s*hét\b|\s+heti\b"), "/wk"),
    (re.compile(r"\s*/\s*nap\b|\s+napi\b"), "/day"),
    (re.compile(r"\bBr\.|\bbruttó\b", re.IGNORECASE), "gross"),
    (re.compile(r"\bnettó\b", re.IGNORECASE), "net"),
    (re.compile(r"\s+bér\b"), ""),
)
# A country as an ad may write it (either language) -> (English, Hungarian).
_COUNTRIES = {
    name.casefold(): names
    for names in (
        ("Hungary", "Magyarország"),
        ("Austria", "Ausztria"),
        ("Belgium", "Belgium"),
        ("Bulgaria", "Bulgária"),
        ("China", "Kína"),
        ("Croatia", "Horvátország"),
        ("Czech Republic", "Csehország"),
        ("Denmark", "Dánia"),
        ("Finland", "Finnország"),
        ("France", "Franciaország"),
        ("Germany", "Németország"),
        ("Greece", "Görögország"),
        ("India", "India"),
        ("Ireland", "Írország"),
        ("Israel", "Izrael"),
        ("Italy", "Olaszország"),
        ("Netherlands", "Hollandia"),
        ("Norway", "Norvégia"),
        ("Poland", "Lengyelország"),
        ("Portugal", "Portugália"),
        ("Romania", "Románia"),
        ("Serbia", "Szerbia"),
        ("Slovakia", "Szlovákia"),
        ("Slovenia", "Szlovénia"),
        ("Spain", "Spanyolország"),
        ("Sweden", "Svédország"),
        ("Switzerland", "Svájc"),
        ("Turkey", "Törökország"),
        ("Ukraine", "Ukrajna"),
        ("United Kingdom", "Egyesült Királyság"),
        ("United States", "Egyesült Államok"),
    )
    for name in names
}
_COUNTRIES["hu"] = _COUNTRIES["hungary"]  # dreamjob.hu's place for "all of it"
# The form's rule labels (rank/form.py), which a Reason's text starts with -> their
# texts. A rule imported from a file has its own label, shown as written.
REASONS = {
    "outside my places": "reason.area",
    "my job type": "reason.type",
    "other job type": "reason.type_other",
    "found by my search, other job type": "reason.type_found",
    "years of experience required": "reason.years",
    "other language required": "reason.language_required",
    "other language mentioned": "reason.language_mentioned",
    "hidden title words": "reason.hidden_words",
    "student job": "reason.student",
    "student job or internship in the title or company": "reason.student_words",
    "my skills": "reason.skills",
    "more education than mine": "reason.education",
    "entry level": "reason.entry",
    "junior title": "reason.junior",
    "senior or lead title": "reason.senior_lead",
    "medior title": "reason.medior",
    "senior title": "reason.senior",
    "salary shown": "reason.salary",
    "old ad": "reason.old",
}
# A figure without a period: the line under it says gross or net.
_BASIS = {
    "gross": "salary.basis.gross",
    "net": "salary.basis.net",
    None: "salary.basis.unknown",
}
# The period on the figure's line: "Gross/mo"; "Per month" when the basis is unknown.
_PER: dict[tuple[str | None, PayPeriod], str] = {
    ("gross", "hour"): "salary.per.gross.hour",
    ("gross", "week"): "salary.per.gross.week",
    ("gross", "month"): "salary.per.gross.month",
    ("gross", "year"): "salary.per.gross.year",
    ("net", "hour"): "salary.per.net.hour",
    ("net", "week"): "salary.per.net.week",
    ("net", "month"): "salary.per.net.month",
    ("net", "year"): "salary.per.net.year",
    (None, "hour"): "salary.per.unknown.hour",
    (None, "week"): "salary.per.unknown.week",
    (None, "month"): "salary.per.unknown.month",
    (None, "year"): "salary.per.unknown.year",
}
_UNIT_PER: dict[PayPeriod, str] = {
    "hour": "salary.unit_per.hour",
    "week": "salary.unit_per.week",
    "month": "salary.unit_per.month",
    "year": "salary.unit_per.year",
}
_SHORT_BASIS = {"gross": "salary.short_basis.gross", "net": "salary.short_basis.net"}
MINUS = "\u2212"  # a real minus sign, not a hyphen
NBSP = "\u00a0"
NET_SHARE = 0.665  # net of gross: 15 % income tax and 18.5 % contributions taken off
TASKS_ON_CARD = 3
# List's sort chips, in order, score (rank order) first; their catalogue keys.
SORTS = ("score", "salary", "newest", "experience", "distance")
SORT_LABELS = {
    "score": "list.sort.score",
    "salary": "list.sort.salary",
    "newest": "list.sort.newest",
    "experience": "list.sort.experience",
    "distance": "list.sort.distance",
}
BAR_MIN = 3.0  # % of the track: one figure still shows as a mark
FEED_LIST = 100  # List's rows (and /api/feed's), after its sort

Sign = Literal["up", "down", "zero"]


@dataclass(frozen=True)
class Fact:
    """One fact tag: place, work mode or hours, with its icon (fonts/icons.txt)."""

    icon: str
    text: str
    warn: bool = False  # remote with no region: the one fact to check before saying yes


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
    sign: Sign  # the score's colour: up blue, down orange
    region_unclear: bool  # remote, and the source doesn't say from where
    posted: str | None  # "Today", "2 days ago": from ad_age(), never a guessed year
    facts: tuple[Fact, ...]  # place, work mode, hours; a warn tag for an unclear region
    tasks: tuple[str, ...]  # the first TASKS_ON_CARD key tasks; none before the AI read
    # The same rows on every card, so cards compare at a glance; detail_info() has all.
    requirements: tuple[tuple[str, str], ...]  # experience, languages, education


@dataclass(frozen=True)
class ReasonLine:
    """One line of "Why this score": the rule's text and its weight apart."""

    text: str
    weight: str  # "+3", "−2", or "Hides" for a hide rule
    sign: Sign


@dataclass(frozen=True)
class DetailInfo:
    """The detail view, opened by a tap."""

    key_tasks: tuple[str, ...]  # empty when only the card was read
    requirements: tuple[tuple[str, str], ...]  # (label, text), in display order
    score_label: str  # "Match score, posted 2 days ago"
    reasons: tuple[ReasonLine, ...]  # every one, hides first; they sum to the score
    facts_source: Literal["ai", "card"]
    url: str
    site: str  # the ad link's host, e.g. "profession.hu"


def card_info(job: FeedJob, pay: PayPeriod = "month") -> CardInfo:
    """pay: the profile's period for the salary (profiles.pay_period)."""
    row, view, ranking = job
    shown = in_app_words(view.facts)
    place = _place(view.facts)
    if view.distance_km is not None:
        place = f"{place} · {t('place.km', km=view.distance_km)}"
    work_mode = t(_WORK_MODES[view.facts.work_mode])
    employment_items = json.loads(row["employment"])
    employment = _employment(employment_items)
    if view.facts.weekly_hours is not None:
        hours = t("card.weekly_hours", hours=view.facts.weekly_hours)
        # Without employment items the hours say it all ("Hours not stated" would clash).
        stated = employment != t("hours.unknown")
        employment = f"{employment} · {hours}" if stated else hours
    if view.place_unclear:
        facts = [Fact("public", t("card.region_unclear"), warn=True)]
    else:
        facts = [Fact("location_on", place), Fact("home_work", work_mode)]
    age = posted_age(view)
    return CardInfo(
        posting_id=row["id"],
        # A job added by hand keeps the title its owner sees and can edit.
        title=(
            view.facts.english.title or view.title
            if shown is not view.facts and view.facts.english and not row["owner_id"]
            else view.title
        ),
        company=view.company,
        place=place,
        work_mode=work_mode,
        employment=employment,
        salary=salary_view(view, employment_items, pay),
        score=signed(ranking.score),
        sign=sign_of(ranking.score),
        region_unclear=view.place_unclear,
        posted=_capital(age) if age else None,
        facts=(*facts, Fact("schedule", employment)),
        tasks=tuple(shown.key_tasks[:TASKS_ON_CARD]),
        requirements=_requirements(view, row)[:3],
    )


def in_app_words(facts: Facts) -> Facts:
    """The facts with the ad's words in English when the app is in English and the AI
    wrote them (ads read since extract-v8). A list only one side filled stays as in the
    ad: both languages show the same items."""
    english = facts.english
    if english is None or current_language() != "en":
        return facts

    def shown(own: list[str], translated: list[str]) -> list[str]:
        return translated if own and translated else own

    return facts.model_copy(
        update={
            "key_tasks": shown(facts.key_tasks, english.key_tasks),
            "skills_required": shown(facts.skills_required, english.skills_required),
            "qualifications_required": shown(
                facts.qualifications_required, english.qualifications_required
            ),
        }
    )


def saved_title(row: sqlite3.Row) -> str | None:
    """A Saved row's title in the app's language; a job added by hand keeps its own.

    row: one of db.decisions.saved_jobs()."""
    if current_language() == "en" and row["title_en"] and not row["added"]:
        return row["title_en"]
    return row["title"]


def saved_search_text(row: sqlite3.Row) -> str:
    """What Saved's search looks in: the titles in both languages and the company, lower
    case without accents. The page and the app fold what is typed the same way.

    row: one of db.decisions.saved_jobs()."""
    return fold(" ".join(filter(None, (row["title"], row["title_en"], row["company"]))))


@dataclass(frozen=True)
class AppliedInfo:
    """What an applied job's page adds for the phone call (docs/plan-saved-search.md)."""

    applied: str  # "Applied 21 Oct"
    # "In short", each None until the worker wrote it (`company` then says so when the
    # ad doesn't tell what the company does).
    company: str | None
    job: str | None
    tailored_id: int | None  # the CV that was sent


def applied_info(
    row: sqlite3.Row, brief: Brief | None, tailored_id: int | None
) -> AppliedInfo:
    """row: one of db.decisions.saved_jobs(), applied."""
    company = job = None
    if brief is not None:
        english = current_language() == "en"
        company = (brief.company_en if english else brief.company_hu) or t(
            "detail.company_unknown"
        )
        job = brief.job_en if english else brief.job_hu
    applied = t("saved.applied_on", date=short_date(row["applied_at"]))
    return AppliedInfo(applied, company, job, tailored_id)


def detail_info(job: FeedJob) -> DetailInfo:
    row, view, ranking = job
    age = posted_age(view)
    return DetailInfo(
        key_tasks=tuple(in_app_words(view.facts).key_tasks),
        requirements=_requirements(view, row),
        score_label=t("detail.score_posted", age=age) if age else t("detail.score"),
        reasons=tuple(_reason(r, view) for r in ranking.reasons),
        facts_source=view.facts_source,
        url=row["url"],
        site=(urlsplit(row["url"]).hostname or t("detail.site_unknown")).removeprefix(
            "www."
        ),
    )


def signed(n: int) -> str:
    """+7, 0, −4: always the sign, and a real minus (U+2212) rather than a hyphen."""
    return f"{n:+d}".replace("-", MINUS) if n else "0"


def sign_of(n: int) -> Sign:
    return "up" if n > 0 else "down" if n < 0 else "zero"


def posted_age(view: JobView) -> str | None:
    """The ad's age in words ("today", "2 days ago", "3 months ago"), from ad_age(),
    the date the age penalty trusts. None when the view isn't ranked as of a day."""
    if view.today is None or view.first_seen is None:
        return None
    days, _ = ad_age(
        view.posted_on,
        view.posted_on_guessed,
        view.page_posted_on,
        view.first_seen,
        view.today,
    )
    # The same steps as ranker._age_words.
    if days == 0:
        return t("age.today")
    if days == 1:
        return t("age.yesterday")
    if days < 60:
        return tn("age.days", days)
    if days < 730:
        return tn("age.months", days // 30)
    return tn("age.years", days // 365)


def _reason(reason: Reason, view: JobView) -> ReasonLine:
    text = reason_text(reason.text, view)
    if reason.action == "hide":
        return ReasonLine(text, t("filters.effect.hide"), "down")
    return ReasonLine(text, signed(reason.points), sign_of(reason.points))


def rule_label(label: str) -> str:
    """A rule's label in the app's language; one from a file as it was written."""
    return t(REASONS[label]) if label in REASONS else label


def reason_text(text: str, view: JobView) -> str:
    """The ranker's "<label>: <details>" in the app's language: the label, and the
    details that are the app's own words (a language, the ad's age, a list job)."""
    label, separator, details = text.partition(": ")
    if label not in REASONS:
        return text
    if not separator:
        return t(REASONS[label])
    if label == "old ad":
        details = _age_detail(view) or details
    elif label in ("other language required", "other language mentioned"):
        ui = current_language()
        details = ", ".join(language_label(x, ui) for x in details.split(", "))
    elif label == "my job type" and current_language() == "en":
        names = {e.hu: e.en for e in load_jobs().values()}
        details = ", ".join(names.get(x, x) for x in details.split(", "))
    return f"{t(REASONS[label])}: {details}"


def _age_detail(view: JobView) -> str | None:
    """ "3 months ago, seen since 2026-09-07": the old ad rule's detail."""
    age = posted_age(view)
    if age is None or view.today is None or view.first_seen is None:
        return None
    _, basis = ad_age(
        view.posted_on,
        view.posted_on_guessed,
        view.page_posted_on,
        view.first_seen,
        view.today,
    )
    kind, _, day = basis.rpartition(" ")  # "posted 2023-04-21", "seen since …"
    key = "reason.posted" if kind == "posted" else "reason.seen_since"
    return f"{age}, {t(key, date=day)}"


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
        line = FilterLine(rule_label(pref.label), _effect(pref), _hides(pref, counts))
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
    """The salary as the card shows it: a figure with its period, and a line under it."""

    amount: str | None  # "600 000 – 700 000", "≈ 194 000", "from 550 000"; the text
    #                     itself when it didn't parse; None when no salary was posted
    unit: str  # "Ft", or "" beside an unparsed text
    per: str | None  # on the figure's line: "Gross/mo", "Per hour"; None: no period
    basis: str  # the line under the figure: the ad's own figure when converted
    #             ("2 200 Ft/hr gross in the ad"), "From the ad text…", "Gross",
    #             "As the ad says", "Salary not posted"; "" for none
    short: str  # List's form: "650 000 Ft/mo gross", "≈ 194 000 Ft/mo gross"


def salary_view(
    view: JobView, employment: Sequence[str] = (), pay: PayPeriod = "month"
) -> SalaryView:
    """The card's text first: it is exact and says gross or net. Then the AI's numbers
    from the ad text, saying so, because the AI drops gross/net and sometimes misreads.
    Then "Salary not posted". (The precedence of the user's salary_line().)

    A figure with a period shows in `pay`, the profile's choice, marked ≈ when worked
    out (docs/superpowers/specs/2026-11-15-pay-period-settings-design.md, §4).
    employment: the card's items ("Teljes munkaidő"…), for the hours (weekly_hours_of).
    """
    hours = weekly_hours_of(employment, view.facts)
    if view.salary_text:
        parsed = parse_card_salary(view.salary_text)
        if parsed is None:
            text = _salary_words(view.salary_text)
            return SalaryView(text, "", None, t("salary.as_written"), text)
        if parsed.per is None:
            amount = _amount(parsed.low, parsed.high)
            short = f"{amount} {t('salary.unit')}{_short_basis(parsed.basis)}"
            return SalaryView(
                amount, t("salary.unit"), None, t(_BASIS[parsed.basis]), short
            )
        return _in_period(
            parsed.low, parsed.high, parsed.per, parsed.basis, pay, hours, ""
        )

    facts = view.facts
    low, high = facts.salary_min_huf, facts.salary_max_huf
    if low is None and high is None:
        return SalaryView(
            None, "", None, t("salary.not_posted"), t("salary.not_posted")
        )
    if facts.salary_period == "unknown":
        amount = _amount(low, high)
        short = f"{amount} {t('salary.unit')}"
        return SalaryView(amount, t("salary.unit"), None, t("salary.basis.ai"), short)
    return _in_period(
        low, high, facts.salary_period, None, pay, hours, t("salary.basis.ai")
    )


def _in_period(
    low: int | None,
    high: int | None,
    source: PayPeriod,
    basis: Literal["gross", "net"] | None,
    pay: PayPeriod,
    hours: int | None,
    note: str,
) -> SalaryView:
    """A figure per `source` shown per `pay` when it converts, else as the ad gives it.

    note: the line under an unconverted figure ("" for the card's text)."""
    unit = t("salary.unit")
    short_basis = _short_basis(basis)
    ad = f"{_amount(low, high)} {t(_UNIT_PER[source])}{short_basis}"
    converted = None if source == pay else convert_pay(low, high, source, pay, hours)
    if converted is None:
        return SalaryView(_amount(low, high), unit, t(_PER[basis, source]), note, ad)
    amount = t("salary.approx", amount=_amount(*converted))
    return SalaryView(
        amount,
        unit,
        t(_PER[basis, pay]),
        t("salary.in_ad", figure=ad),
        f"{amount} {t(_UNIT_PER[pay])}{short_basis}",
    )


def _short_basis(basis: Literal["gross", "net"] | None) -> str:
    return f" {t(_SHORT_BASIS[basis])}" if basis is not None else ""


@dataclass(frozen=True)
class ComparableSalary:
    """A job's pay as one monthly gross figure, to sort and draw by in List."""

    low: int  # Ft per month, gross (or treated as gross)
    high: int  # == low for one figure


def comparable_salary(
    view: JobView, employment: Sequence[str] = ()
) -> ComparableSalary | None:
    """The job's pay as monthly gross Ft, to compare in List; None when it can't be.

    The user's design, written by Claude at their request (docs/plan-restyle.md,
    decision 7). The same precedence as
    salary_view(): the card's text first (parse_card_salary()), then the AI's numbers.

    The user's decisions:

    1. Net → gross: ÷ 0.665 (15 % income tax + 18.5 % contributions), rounded to whole
       Ft. The row still says the figure was net.
    2. The AI's numbers, which don't say gross or net, count as gross.
    3. Hourly → monthly only where the hours are known (weekly_hours_of(),
       convert_pay()); otherwise None.
    4. A yearly figure ÷ 12. A card salary with no period ("Br. 600e Ft"), an AI
       period "unknown" and an unparsed card text → None.
    5. Only one end known (AI "from 400 000") → that figure at both ends.

    Cases: tests/test_display.py, test_comparable_salary_*.
    """
    hours = weekly_hours_of(employment, view.facts)
    if view.salary_text:
        parsed = parse_card_salary(view.salary_text)
        if parsed is None:
            return None
        low, high, per = parsed.low, parsed.high, parsed.per
        if parsed.basis == "net":
            low, high = round(low / NET_SHARE), round(high / NET_SHARE)
    else:
        facts = view.facts
        low = facts.salary_min_huf or facts.salary_max_huf
        high = facts.salary_max_huf or facts.salary_min_huf
        if low is None or high is None:
            return None
        per = None if facts.salary_period == "unknown" else facts.salary_period
    if per == "year":
        return ComparableSalary(round(low / 12), round(high / 12))
    if per == "hour":
        month = convert_pay(low, high, "hour", "month", hours)
        if month is None:
            return None
        month_low, month_high = month
        assert month_low is not None and month_high is not None
        return ComparableSalary(month_low, month_high)
    return ComparableSalary(low, high) if per == "month" else None


# --- List: the sorts, the salary box, the row (docs/plan-restyle.md, decision 7) -----


def sort_jobs(jobs: Sequence[FeedJob], sort: str) -> list[FeedJob]:
    """List's order. Stable, so ties keep rank order; a job the sort can't place goes
    last. "score", or a value List doesn't know, is rank order as it came."""
    key = _SORT_KEYS.get(sort)
    if key is None:
        return list(jobs)
    keyed = [(key(job), job) for job in jobs]
    placed = sorted((k, n, job) for n, (k, job) in enumerate(keyed) if k is not None)
    return [job for _, _, job in placed] + [job for k, job in keyed if k is None]


def list_rows(jobs: Sequence[FeedJob], sort: str) -> tuple[list[FeedJob], bool]:
    """List's rows: sorted first, then the first FEED_LIST; True when some were cut.
    The page and /api/feed both use it, so they show the same rows."""
    ordered = sort_jobs(jobs, sort)
    return ordered[:FEED_LIST], len(ordered) > FEED_LIST


def _salary_key(job: FeedJob) -> float | None:
    pay = _comparable(job)
    return None if pay is None else -(pay.low + pay.high) / 2


def _newest_key(job: FeedJob) -> float | None:
    view = job.view
    if view.today is None or view.first_seen is None:
        return None
    days, _ = ad_age(
        view.posted_on,
        view.posted_on_guessed,
        view.page_posted_on,
        view.first_seen,
        view.today,
    )
    return days


def _experience_key(job: FeedJob) -> float | None:
    facts = job.view.facts
    if facts.entry_level_ok:
        return 0
    return facts.min_years_experience


_SORT_KEYS: dict[str, Callable[[FeedJob], float | None]] = {
    "salary": _salary_key,
    "newest": _newest_key,
    "experience": _experience_key,
    "distance": lambda job: job.view.distance_km,
}


def with_distances(jobs: Sequence[FeedJob], home: Town | None) -> list[FeedJob]:
    """The jobs with each one's km from home stamped on its view (geo.job_km)."""
    return [
        job._replace(
            view=replace(
                job.view,
                distance_km=job_km(
                    home, job.view.facts.places, job.view.facts.work_mode
                ),
            )
        )
        for job in jobs
    ]


def _comparable(job: FeedJob) -> ComparableSalary | None:
    return comparable_salary(job.view, json.loads(job.row["employment"]))


@dataclass(frozen=True)
class SalarySummary:
    """The box above List's rows: the range and the middle of their salaries."""

    low: int  # Ft per month, gross
    high: int
    middle: int  # the median of the rows' middles
    text: str  # "450k – 800k Ft · middle 540k"


def salary_summary(jobs: Sequence[FeedJob]) -> SalarySummary | None:
    """None under two comparable salaries: nothing to compare against."""
    pays = [pay for pay in map(_comparable, jobs) if pay is not None]
    if len(pays) < 2:
        return None
    low = min(pay.low for pay in pays)
    high = max(pay.high for pay in pays)
    middle = round(statistics.median((pay.low + pay.high) / 2 for pay in pays))
    text = t(
        "list.box_range",
        low=_thousands(low),
        high=_thousands(high),
        middle=_thousands(middle),
    )
    return SalarySummary(low, high, middle, text)


def _thousands(amount: int) -> str:
    """540 000 → "540k" ("540e" in Hungarian), 1 300 000 → "1 300k": rounded, halves
    up."""
    return f"{huf((amount + 500) // 1000)}{t('number.thousands_suffix')}"


def dollars(amount: float) -> str:
    """5 → "$5.00" in English, "$5,00" in Hungarian (the AI budget's figures)."""
    return f"${amount:.2f}".replace(".", t("number.decimal"))


@dataclass(frozen=True)
class RowTag:
    """A small tag under a List row: experience, a language, the ad's age."""

    icon: str | None  # fonts/icons.txt; None for a language (no icon fits)
    text: str
    warn: bool = False  # a language the profile's language rule doesn't allow


# The km circle's colours (the author, 2026-11-12): near under NEAR_KM, mid up to MID_KM.
Band = Literal["near", "mid", "far", "remote"]
NEAR_KM = 20
MID_KM = 60


@dataclass(frozen=True)
class RowInfo:
    """One List row: the card's words plus what compares it with the others."""

    card: CardInfo
    meta: str  # "Minta Kft. · Budaörs · Hybrid"
    bar: tuple[float, float] | None  # (left %, width %) on the salary box's range
    middle: float | None  # the box's middle, % on the same range
    note: str | None  # that the figure is net
    tags: tuple[RowTag, ...]  # experience, each language, the ad's age
    km: str | None = None  # "23 km" in the circle in front; None: no figure
    band: Band | None = None  # the circle's colour; None: an empty spot


def distance_band(km: int | None, work_mode: str) -> Band | None:
    """The circle's colour: a remote job gets "remote" (a house); no km, None."""
    if work_mode == "remote":
        return "remote"
    if km is None:
        return None
    return "near" if km < NEAR_KM else "mid" if km <= MID_KM else "far"


def row_info(
    job: FeedJob,
    summary: SalarySummary | None,
    prefs: Sequence[Preference],
    pay: PayPeriod = "month",
) -> RowInfo:
    """prefs: the profile's preferences, for the language tags' colour; pay: the
    profile's period for the salary."""
    info = card_info(job, pay)
    # The km is in the circle in front, so the grey line keeps the plain place.
    place = _place(job.view.facts)
    meta = " · ".join(part for part in (info.company, place, info.work_mode) if part)
    bar = middle = None
    monthly = _comparable(job)
    if summary is not None and monthly is not None:
        span = summary.high - summary.low
        if span == 0:
            bar, middle = (0.0, 100.0), 50.0
        else:
            width = max((monthly.high - monthly.low) / span * 100, BAR_MIN)
            left = min((monthly.low - summary.low) / span * 100, 100 - width)
            bar, middle = (left, width), (summary.middle - summary.low) / span * 100
    note = t("list.net_note") if _is_net(job.view) else None
    km = job.view.distance_km
    return RowInfo(
        info,
        meta,
        bar,
        middle,
        note,
        _row_tags(job, prefs),
        km=None if km is None else t("place.km", km=km),
        band=distance_band(km, job.view.facts.work_mode),
    )


def _is_net(view: JobView) -> bool:
    parsed = parse_card_salary(view.salary_text) if view.salary_text else None
    return parsed is not None and parsed.basis == "net"


@dataclass(frozen=True)
class SavedRow:
    """One Saved row: the swipe's snapshot score and where the job stands."""

    score: str  # the score the user swiped on, not today's ranking
    sign: Sign
    meta: str  # "Minta Kft. · Saved 21 Oct"
    # Applied wins over closed: once applied, the ad closing changes nothing.
    stage: Literal["applied", "closed", "open"]
    applied: str | None  # "Applied 21 Oct"


def saved_row(row: sqlite3.Row) -> SavedRow:
    """row: one of db.decisions.saved_jobs()."""
    saved = t("saved.saved_on", date=short_date(row["decided_at"]))
    meta = " · ".join(part for part in (row["company"], saved) if part)
    applied = None
    if row["applied_at"]:
        stage = "applied"
        applied = t("saved.applied_on", date=short_date(row["applied_at"]))
    elif row["closed_at"]:
        stage = "closed"
    else:
        stage = "open"
    return SavedRow(signed(row["score"]), sign_of(row["score"]), meta, stage, applied)


@dataclass(frozen=True)
class SavedGroup:
    """One headed part of the Saved page: "saved" (not applied yet) or "applied"."""

    name: Literal["saved", "applied"]
    rows: list[sqlite3.Row]  # rows of db.decisions.saved_jobs()


def saved_groups(rows: Sequence[sqlite3.Row]) -> list[SavedGroup]:
    """Saved's two groups: the rows not applied, in the given order, then the applied
    ones, newest applied first; an empty group is left out.

    rows: db.decisions.saved_jobs() (newest decision first). Each row's "applied_at"
    is None or an ISO timestamp; timestamps from one place compare correctly as
    strings, so sorting by them needs no date parsing.
    """
    waiting = [row for row in rows if row["applied_at"] is None]
    applied = sorted(
        (row for row in rows if row["applied_at"] is not None),
        key=lambda row: row["applied_at"],
        reverse=True,
    )
    groups = []
    if waiting:
        groups.append(SavedGroup("saved", waiting))
    if applied:
        groups.append(SavedGroup("applied", applied))
    return groups


def short_date(iso: str) -> str:
    """ "21 Oct" from an ISO date or timestamp; month names from the catalogue."""
    day = date.fromisoformat(iso[:10])
    month = t("time.months").split()[day.month - 1]
    return t("time.day_month", day=day.day, month=month)


def _row_tags(job: FeedJob, prefs: Sequence[Preference]) -> tuple[RowTag, ...]:
    facts = job.view.facts
    tags = []
    if facts.min_years_experience is not None or facts.entry_level_ok:
        tags.append(RowTag("work", _experience(facts, None)))
    rules = [p.match for p in prefs if p.enabled and isinstance(p.match, Languages)]
    for lang in facts.languages:
        warn = any(
            lang.language not in rule.allowed
            and (lang.required or not rule.required_only)
            for rule in rules
        )
        tags.append(RowTag(None, _language_name(lang.language), warn))
    age = posted_age(job.view)
    if age:
        tags.append(RowTag("schedule", age))
    return tuple(tags)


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
    shown = ", ".join(_in_app_language(p) for p in dict.fromkeys(places))
    return shown or t("place.unknown")


def _in_app_language(place: str) -> str:
    """The countries in a place, in the app's language: "Svájc" → "Switzerland",
    "Budapest, Hungary" → "Budapest, Magyarország". Towns stay as they are."""
    at = 1 if current_language() == "hu" else 0
    parts = re.split(r"([,;]\s*)", place)
    return "".join(
        _COUNTRIES[p.strip().casefold()][at]
        if p.strip().casefold() in _COUNTRIES
        else p
        for p in parts
    )


def _employment(items: list[str]) -> str:
    words = {re.sub(r"[-_ ]", "", item.casefold()) for item in items}
    full = FULL_TIME in items or "fulltime" in words  # the ATS boards', dreamjob.hu's
    part = PART_TIME in items or "parttime" in words
    if full and part:
        return t("hours.either")
    if full:
        return t("hours.full")
    return t("hours.part") if part else t("hours.unknown")


def _requirements(view: JobView, row: sqlite3.Row) -> tuple[tuple[str, str], ...]:
    facts = in_app_words(view.facts)
    lines = [
        (t("requirements.experience"), _experience(facts, row["experience"])),
        (t("requirements.languages"), _languages(facts)),
        (t("requirements.education"), _education(facts)),
    ]
    # An ad not read yet has its card's tags; these sites' tags are no skills.
    fields = view.facts_source == "card" and row["source"] in _FIELD_TAG_SOURCES
    if facts.skills_required and not fields:
        lines.append((t("requirements.skills"), ", ".join(facts.skills_required)))
    if facts.qualifications_required:
        lines.append(
            (
                t("requirements.qualifications"),
                ", ".join(_licence(q) for q in facts.qualifications_required),
            )
        )
    return tuple(lines)


def _experience(facts: Facts, card_experience: str | None) -> str:
    years = facts.min_years_experience
    if years:
        # Both when the ad says both: the "entry level" points and the sort count it as
        # open to beginners, so the line says why.
        if facts.entry_level_ok:
            return tn("requirements.at_least_years_beginners", years)
        return tn("requirements.at_least_years", years)
    if years == 0 or facts.entry_level_ok:
        return t("requirements.beginners")
    if over := _OVER_YEARS.match(card_experience or ""):
        return tn("requirements.at_least_years", int(over[1]))
    return card_experience or t("requirements.not_stated")


def _licence(qualification: str) -> str:
    """ "B kategóriás jogosítvány" in the app's language: by far the most common
    qualification. Any other one stays as the ad says it."""
    found = _LICENCE.fullmatch(qualification.strip())
    return t("requirements.licence", kind=found[1]) if found else qualification


def _salary_words(text: str) -> str:
    """A salary in another currency as the ad says it, its Hungarian words (the site's,
    or our own adapter's) in the app's language: "39 USD/óra" → "39 USD/hr"."""
    if current_language() == "hu":
        return text
    for pattern, word in _SALARY_WORDS:
        text = pattern.sub(word, text)
    return text.strip()


def _languages(facts: Facts) -> str:
    parts = []
    for lang in facts.languages:
        level = (
            [t(_LANGUAGE_LEVELS[lang.level])] if lang.level in _LANGUAGE_LEVELS else []
        )
        need = t("requirements.required" if lang.required else "requirements.advantage")
        details = ", ".join([*level, need])
        parts.append(
            t(
                "requirements.language",
                language=_language_name(lang.language),
                details=details,
            )
        )
    return ", ".join(parts) or t("requirements.no_languages")


def _language_name(language: str) -> str:
    """ "Angol" / "English"; one not in the table as the ad read it, capitalised."""
    return _capital(language_label(language, current_language()))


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
    return _capital(text) if text else t("requirements.not_stated")


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]
