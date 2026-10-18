"""Preferences × facts → score, hidden flag and a reason for every point."""

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from job_finder.extract.facts import Facts, card_facts
from job_finder.rank.match import find_terms
from job_finder.rank.prefs import (
    Action,
    Area,
    FieldCheck,
    Keywords,
    Languages,
    Match,
    Preference,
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


def job_view(
    posting: sqlite3.Row | Mapping[str, Any],
    detail_text: str | None,
    facts: Facts | None,
) -> JobView:
    """posting is a postings row: its list columns are JSON text."""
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
        facts=_with_card_gaps_filled(facts, card_facts(posting)),
        facts_source="ai" if facts is not None else "card",
    )


def _with_card_gaps_filled(facts: Facts | None, card: Facts) -> Facts:
    """AI facts first, the card per field where the AI found nothing.

    Many ads never name the town in their text; the card always shows it.
    """
    if facts is None:
        return card
    gaps: dict[str, Any] = {}
    if not facts.places:
        gaps["places"] = card.places
    if facts.work_mode == "unknown":
        gaps["work_mode"] = card.work_mode
    if facts.min_years_experience is None:
        gaps["min_years_experience"] = card.min_years_experience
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
    found = [r for p in prefs if p.enabled and (r := _reason(p, job)) is not None]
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


def _reason(pref: Preference, job: JobView) -> Reason | None:
    result, details = _evaluate(pref.match, job)
    if result is None:
        return None  # unknown stays unknown, also when negated
    if pref.negate:
        result, details = not result, ()
    if not result:
        return None
    text = f"{pref.label}: {', '.join(details)}" if details else pref.label
    if pref.action == "hide":
        return Reason("hide", 0, text)
    count = (
        len(details) if isinstance(pref.match, Keywords) and pref.match.per_term else 1
    )
    points = pref.weight * max(count, 1)
    return Reason(pref.action, points if pref.action == "boost" else -points, text)


def _evaluate(match: Match, job: JobView) -> tuple[bool | None, tuple[str, ...]]:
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
    return _in_area(match, job), ()


def _text(job: JobView, field: str) -> str:
    facts = job.facts
    texts: dict[str, str | None] = {
        "title": job.title,
        "company": job.company,
        "categories": "\n".join(job.categories),
        "tags": "\n".join(job.tags),
        "card": job.card_text,
        "description": job.description,
        "skills_required": "\n".join(facts.skills_required),
        "skills_preferred": "\n".join(facts.skills_preferred),
        "key_tasks": "\n".join(facts.key_tasks),
        "job_type": facts.job_type,
    }
    return texts[field] or ""


def _check(check: FieldCheck, job: JobView) -> bool | None:
    if check.field == "salary_shown":
        actual: Any = (
            job.facts.salary_min_huf is not None or job.salary_text is not None
        )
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
    return any(
        (p.settlement or "").casefold() in settlements
        or (p.county or "").casefold() in counties
        for p in facts.places
    )
