"""Preferences × facts → score, hidden flag and a reason for every point."""

import functools
import json
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Literal

from job_finder.extract.facts import Facts, address_places, card_facts
from job_finder.jobs import jobs_in, keyword_jobs
from job_finder.rank.match import find_terms, unglue
from job_finder.rank.prefs import (
    Action,
    AdAge,
    Area,
    FieldCheck,
    FoundNotMyJobs,
    Keywords,
    Languages,
    Match,
    MyJobs,
    NotMyJobs,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
    role_families,
)


@dataclass(frozen=True)
class JobView:
    """Everything a preference can look at for one posting."""

    posting_id: int
    title: str
    company: str | None
    categories: tuple[str, ...]
    tags: tuple[str, ...]
    card_text: str  # the card's requirements, employment and salary, " · "-joined
    salary_text: str | None
    description: str | None  # the ad text, once fetched
    facts: Facts
    facts_source: Literal["ai", "card"]
    place_unclear: bool = False  # kept by the place filter without a clear region
    # The ad's age (docs/plan-ad-age.md): only looked at with `today`.
    posted_on: date | None = None  # the card's or the feed's date
    posted_on_guessed: bool = False  # its year was guessed (profession.hu "Okt 12")
    page_posted_on: date | None = None  # the ad page's own date
    first_seen: date | None = None
    today: date | None = None  # the day to rank as of
    # Every account's role families, the list the AI reads each ad against (9a): a
    # family in it but not in this account's own list is "other" for this account.
    families_read: tuple[str, ...] = ()
    # Straight-line km from the account's home (web only, never ranked on):
    # docs/plan-distance-sort.md. None: no home, remote, or no town found.
    distance_km: int | None = None
    # The search keywords that found this posting (posting_keywords): one of a picked
    # job's keywords halves the "other job type" push-down (FoundNotMyJobs).
    found_by: frozenset[str] = frozenset()


def job_view(
    posting: sqlite3.Row | Mapping[str, Any],
    detail_text: str | None,
    facts: Facts | None,
    address: Mapping[str, str] | None = None,
    *,
    today: date | None = None,
    page_posted_on: str | None = None,
    families_read: Sequence[str] = (),
    found_by: frozenset[str] = frozenset(),
) -> JobView:
    """posting is a postings row: its list columns are JSON text.

    address is the ad page's structured fields (posting_details.structured), if read.
    today: the day to rank as of; without it an age rule is unknown (card checks).
    page_posted_on: the ad page's date (posting_details.posted_on), if read.
    families_read: `union_role_families()` of all accounts' enabled preferences.
    """
    requirements = json.loads(posting["requirements"])
    employment = json.loads(posting["employment"])
    card_parts = [*requirements, posting["experience"], *employment, posting["salary"]]
    return JobView(
        posting_id=posting["id"],
        title=posting["title"],
        company=posting["company"],
        categories=tuple(json.loads(posting["categories"])),
        tags=tuple(json.loads(posting["tags"])),
        # dict.fromkeys: the experience band is usually also one of the requirements.
        card_text=" · ".join(dict.fromkeys(p for p in card_parts if p)),
        salary_text=posting["salary"],
        description=detail_text,
        facts=_with_gaps_filled(facts, card_facts(posting), address or {}),
        facts_source="ai" if facts is not None else "card",
        place_unclear=bool(_column(posting, "place_unclear")),
        posted_on=_day(_column(posting, "posted_on")),
        posted_on_guessed=bool(_column(posting, "posted_on_guessed")),
        page_posted_on=_day(page_posted_on),
        first_seen=_day(_column(posting, "first_seen")),
        today=today,
        families_read=tuple(families_read),
        found_by=found_by,
    )


def _column(posting: sqlite3.Row | Mapping[str, Any], name: str) -> Any:
    # keys(): `in` on a sqlite3.Row looks at the values, not the column names.
    return posting[name] if name in posting.keys() else None  # noqa: SIM118


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def _with_gaps_filled(
    facts: Facts | None, card: Facts, address: Mapping[str, str]
) -> Facts:
    """AI facts first, then per field the ad page's address, then the card.

    Many ads never name the town in their text; the ad's address has town and county,
    the card has the town only.
    """
    places = (
        address_places(address.get("addressLocality"), address.get("addressRegion"))
        or card.places
    )
    if facts is None:
        return card.model_copy(update={"places": places})
    gaps: dict[str, Any] = {}
    if not facts.places:
        gaps["places"] = places
    if facts.work_mode == "unknown":
        gaps["work_mode"] = card.work_mode
    if facts.min_years_experience is None:
        gaps["min_years_experience"] = card.min_years_experience
    if card.entry_level_ok and not facts.entry_level_ok:
        # False from the AI also means "the ad text does not say"; the card does.
        gaps["entry_level_ok"] = True
    return facts.model_copy(update=gaps)


@dataclass(frozen=True)
class Reason:
    action: Action
    points: int  # signed: +weight boost, -weight push_down, 0 hide
    text: str

    def __str__(self) -> str:
        if self.action == "hide":
            return f"✕ {self.text}"
        return f"{self.points:+d} {self.text}"


@dataclass(frozen=True)
class Ranking:
    score: int
    hidden: bool
    reasons: tuple[Reason, ...]  # hides first, then the biggest contributions


def rank(job: JobView, prefs: Sequence[Preference]) -> Ranking:
    wanted = role_families(prefs)
    found = [
        r for p in prefs if p.enabled and (r := _reason(p, job, wanted)) is not None
    ]
    reasons = sorted(found, key=lambda r: (r.action != "hide", -abs(r.points)))
    return Ranking(
        score=sum(r.points for r in reasons),
        hidden=any(r.action == "hide" for r in reasons),
        reasons=tuple(reasons),
    )


def card_hidden(job: JobView, prefs: Sequence[Preference]) -> Reason | None:
    """The first card-safe hide that matches: such a job needs no ad fetch."""
    for pref in prefs:
        if pref.enabled and pref.on_card and (reason := _reason(pref, job)):
            return reason
    return None


def hidden_for_everyone(
    job: JobView, pref_sets: Sequence[Sequence[Preference]]
) -> bool:
    """True when every account's card rules hide this job, so nobody would see it
    and its ad is not worth fetching or reading. With no accounts (an empty
    pref_sets), nothing is hidden: a job nobody has judged yet is still read."""
    return bool(pref_sets) and all(bool(card_hidden(job, p)) for p in pref_sets)


def rule_reason(
    pref: Preference, job: JobView, wanted: Sequence[str] = ()
) -> Reason | None:
    """What `pref` says about `job`, switched on or off: Filters' "would hide" count.

    wanted: the profile's enabled role families (`role_families(prefs)`).
    """
    return _reason(pref, job, wanted)


def _reason(
    pref: Preference, job: JobView, wanted: Sequence[str] = ()
) -> Reason | None:
    """wanted: the profile's enabled role families, for a RoleFamilyOther match."""
    result, details = _evaluate(pref.match, job, wanted)
    if result is None:
        return None  # unknown stays unknown, also when negated
    if pref.negate:
        result, details = not result, ()
    if not result:
        return None
    text = f"{pref.label}: {', '.join(details)}" if details else pref.label
    if pref.action == "hide":
        return Reason("hide", 0, text)
    if isinstance(pref.match, Keywords) and pref.match.per_term:
        count = len(details)
    elif isinstance(pref.match, AdAge):
        count = _steps_passed(pref.match, job)
    else:
        count = 1
    points = pref.weight * max(count, 1)
    return Reason(pref.action, points if pref.action == "boost" else -points, text)


def _evaluate(
    match: Match, job: JobView, wanted: Sequence[str]
) -> tuple[bool | None, tuple[str, ...]]:
    """True/False with the matched details, or None when the job does not say."""
    if isinstance(match, Keywords):
        texts = [t for f in match.fields if (t := _text(job, f))]
        if not texts:
            return None, ()
        found = find_terms("\n".join(texts), match.terms, unless=match.unless)
        return bool(found), tuple(found)
    if isinstance(match, FieldCheck):
        return _check(match, job), ()
    if isinstance(match, Languages):
        names = dict.fromkeys(
            lang.language
            for lang in job.facts.languages
            if (lang.required or not match.required_only)
            and lang.language not in match.allowed
        )
        return bool(names), tuple(names)
    if isinstance(match, RoleFamilies):
        return _role_family(match, _seen_by(job, match.families), match.families)
    if isinstance(match, RoleFamilyOther):
        # Without an enabled list there is nothing to be "other" than.
        if not wanted:
            return (None, ())
        return _role_family(match, _seen_by(job, wanted), wanted)
    if isinstance(match, MyJobs):
        names = _my_jobs(job, match.jobs)
        return bool(names), names
    if isinstance(match, NotMyJobs):
        return _not_my_jobs(job, match.jobs, found=False), ()
    if isinstance(match, FoundNotMyJobs):
        return _not_my_jobs(job, match.jobs, found=True), ()
    if isinstance(match, AdAge):
        age = _age(job)
        if age is None:
            return None, ()
        days, basis = age
        return _steps_passed(match, job) > 0, (f"{_age_words(days)} ({basis})",)
    return _in_area(match, job), ()


def ad_age(
    card_posted: date | None,
    card_guessed: bool,
    page_posted: date | None,
    first_seen: date,
    today: date,
) -> tuple[int, str]:
    """The ad's age in days and what it is based on: "posted 2023-04-21" or
    "seen since 2026-09-07". Never punish unfairly: unsure means younger.

    docs/plan-ad-age.md §1. Each case:

    - the ad page's date (page_posted) wins over the card's date;
    - a card date whose year was guessed (card_guessed, profession.hu "Okt 12") counts
      as no date; board dates (Greenhouse, Lever, Workable, Teamtailor) are trusted;
    - a date before 2000 is garbage: ignored;
    - the age date is the earlier of the trusted date and first_seen: seen before its
      date says it was posted means refreshed or reposted, so first_seen;
    - a trusted date equal to first_seen says "posted";
    - no trusted date (an email alert, a guessed year): first_seen, "seen since";
    - an age date after today (a clock slip) is 0 days, never negative.
    """
    trusted = page_posted or (None if card_guessed else card_posted)
    if trusted is not None and trusted.year < 2000:
        trusted = None
    if trusted is not None and trusted <= first_seen:
        age_date, basis = trusted, f"posted {trusted}"
    else:
        age_date, basis = first_seen, f"seen since {first_seen}"
    days = (today - age_date).days
    return (max(days, 0), basis)


def _age(job: JobView) -> tuple[int, str] | None:
    if job.today is None or job.first_seen is None:
        return None
    return ad_age(
        job.posted_on,
        job.posted_on_guessed,
        job.page_posted_on,
        job.first_seen,
        job.today,
    )


def _steps_passed(match: AdAge, job: JobView) -> int:
    age = _age(job)
    return 0 if age is None else sum(age[0] > step for step in match.steps)


def _age_words(days: int) -> str:
    if days < 60:
        return f"{days} days"
    if days < 730:
        return f"{days // 30} months"
    return f"{days // 365} years"


def _seen_by(job: JobView, own: Sequence[str]) -> JobView:
    """The job as an account with the families `own` sees it: another account's
    family is "other" for it. A family in no current list stays as it is (an old
    read, neutral in _role_family)."""
    family = job.facts.role_family
    if family in (None, "other") or family in own or family not in job.families_read:
        return job
    return replace(job, facts=job.facts.model_copy(update={"role_family": "other"}))


def _role_family(
    match: RoleFamilies | RoleFamilyOther, job: JobView, wanted: Sequence[str]
) -> tuple[bool | None, tuple[str, ...]]:
    """Whether the AI's role family matches: (result, details), like _evaluate.

    job.facts.role_family is one of the families the AI was given, "other", or None
    (card-only facts, or facts read before v5). wanted is the profile's current list
    (never empty here). docs/plan-ranking-families.md §3:

    - None (no AI answer): (None, ()), unknown, so neither entry adds a reason;
    - a family not in `wanted` (read before the list was edited): (None, ()), neutral
      until the job is read again with the new list;
    - RoleFamilies: (True, (family,)) when the family is in `wanted`, otherwise
      (False, ()), so "other" gets no boost;
    - RoleFamilyOther: (True, (what the AI read,)) for "other": facts.job_type, or
      job.title when job_type is empty; (False, ()) for a family in `wanted`.

    The reason line is then "<label>: <detail>", e.g. "-8 other job type: bérszámfejtő".
    """
    family = job.facts.role_family
    if family is None:
        return (None, ())
    if family != "other" and family not in wanted:
        return (None, ())
    if isinstance(match, RoleFamilies):
        if family == "other":
            return (False, ())
        return (True, (family,))
    if family == "other":
        return (True, (job.facts.job_type or job.title,))
    return (False, ())


def _text(job: JobView, field: str) -> str:
    """One field's text; only that one is built (the ad text is the costly one)."""
    facts = job.facts
    texts: dict[str, Callable[[], str | None]] = {
        "title": lambda: job.title,
        "company": lambda: job.company,
        "categories": lambda: "\n".join(job.categories),
        "tags": lambda: "\n".join(job.tags),
        "card": lambda: job.card_text,
        "description": lambda: _description(job.description),
        "skills_required": lambda: "\n".join(facts.skills_required),
        "skills_preferred": lambda: "\n".join(facts.skills_preferred),
        "key_tasks": lambda: "\n".join(facts.key_tasks),
        "job_type": lambda: facts.job_type,
        "qualifications_required": lambda: "\n".join(facts.qualifications_required),
        "qualifications_preferred": lambda: "\n".join(facts.qualifications_preferred),
    }
    return texts[field]() or ""


@functools.lru_cache(maxsize=1024)
def _description(text: str | None) -> str | None:
    """The ad text as stored plus, if different, with glued list items split apart.

    Both views: splitting also breaks "PowerShell", which the stored text still has.
    find_terms reports each term once, so per-term counts do not double. Cached: every
    rule that reads the ad text asks again, and the split scans the whole ad.
    """
    if not text:
        return text
    split = unglue(text)
    return text if split == text else f"{text}\n{split}"


def _check(check: FieldCheck, job: JobView) -> bool | None:
    if check.field == "salary_shown":
        actual: Any = (
            job.facts.salary_min_huf is not None or job.salary_text is not None
        )
    elif check.field == "place_unclear":
        actual = job.place_unclear
    else:
        actual = getattr(job.facts, check.field)
    if actual is None or actual == "unknown":
        return None
    match check.op:
        case "==":
            return actual == check.value
        case "!=":
            return actual != check.value
        case ">=":
            return actual >= check.value
        case "<=":
            return actual <= check.value
        case "in":
            return actual in check.value  # pyright: ignore[reportOperatorIssue]


def _in_area(area: Area, job: JobView) -> bool | None:
    facts = job.facts
    if area.include_remote and facts.work_mode == "remote":
        return True
    if not facts.places:
        return None  # "Hibrid •" without a place: unknown, not outside
    settlements = {s.casefold() for s in area.settlements}
    counties = {c.casefold() for c in area.counties}
    county_unknown = False
    for place in facts.places:
        if (place.settlement or "").casefold() in settlements or (
            place.county or ""
        ).casefold() in counties:
            return True
        county_unknown = county_unknown or place.county is None
    # "Budaörs" with no county could well be in Pest: unknown, not outside.
    return None if county_unknown else False


def _my_jobs(job: JobView, ids: Sequence[str]) -> tuple[str, ...]:
    """The Hungarian names of the jobs among `ids` that `job` is (MyJobs): its title
    or the AI's job title holds one of their names."""
    return _job_names(job.title, job.facts.job_type, tuple(ids))


def _not_my_jobs(job: JobView, ids: Sequence[str], *, found: bool) -> bool:
    """None of the jobs, and found (FoundNotMyJobs) or not found (NotMyJobs) by one of
    their keywords: an ad is at most one of the two."""
    if _my_jobs(job, ids):
        return False
    return bool(job.found_by and keyword_jobs(ids, job.found_by)) == found


@functools.lru_cache(maxsize=4096)
def _job_names(title: str, job_type: str, ids: tuple[str, ...]) -> tuple[str, ...]:
    # MyJobs and NotMyJobs both ask, for every ad of the feed: worked out once.
    return tuple(e.hu for e in jobs_in(ids, title, job_type))
