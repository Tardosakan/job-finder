"""The JSON API for the Android app (docs/plan-android-app.md, decision 6).

The same data as the pages, as typed JSON: display texts made by display.py where a
rule makes them (meta, salary), raw values where the app needs them (ids, the score
as a number, which the app signs itself).
"""

import dataclasses
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel

from job_finder.apply import Route
from job_finder.pay import PayPeriod
from job_finder.rank.feed import FeedJob, FeedResult
from job_finder.rank.form import STUDENT_WORDS, FilterForm, FilterState, form_places
from job_finder.rank.prefs import Preference
from job_finder.web.display import (
    AppliedInfo,
    Band,
    Fact,
    FilterLine,
    FiltersView,
    SalaryView,
    Sign,
    card_info,
    detail_info,
    list_rows,
    row_info,
    saved_row,
    saved_search_text,
    saved_title,
    short_date,
)
from job_finder.web.strings import t
from job_finder.web.tailored import SavedCv

# List's sorts, display.SORTS (a test keeps the two the same).
Sort = Literal["score", "salary", "newest", "experience", "distance"]


class FactOut(BaseModel):
    icon: (
        str  # a Material Symbols name: "location_on", "home_work", "schedule", "public"
    )
    text: str  # "Budaörs", "Hybrid", "Full-time"
    warn: bool  # remote with no region: the one fact to check before saying yes


class RequirementOut(BaseModel):
    label: str  # "Experience"
    text: str


class FeedRowOut(BaseModel):
    """One row of the app's Feed list."""

    posting_id: int
    title: str
    meta: str  # "Minta Kft. · Budaörs · Hybrid"; "" when there is nothing to say
    score: int
    salary: str | None  # "650 000 Ft gross"; None when the ad posts none
    # The card's front (_card.html), so the app's card matches the web's:
    company: str | None
    posted: str | None  # "Today", "2 days ago"; None when the ad's date is unknown
    facts: list[FactOut]
    tasks: list[str]  # the first display.TASKS_ON_CARD key tasks; [] before the AI read
    requirements: list[RequirementOut]  # the same rows on every card
    salary_lines: list[str]  # the card foot's salary block, as salary_lines()
    distance_km: int | None  # from home; None: no home, remote or no town found
    # The circle in front of the row: near/mid/far by km, remote (a house), or None
    # (an empty spot). The limits are the server's (display.NEAR_KM, MID_KM).
    distance_band: Band | None


class FeedOut(BaseModel):
    jobs: list[FeedRowOut]  # in the sort's order, at most display.FEED_LIST
    capped: bool  # more rows than FEED_LIST after the sort
    run_in_progress: bool  # its new postings are left out until it finishes
    to_decide: int  # every job in the feed, also those past the cap
    hidden: int  # the feed's jobs a rule hides now: the empty Feed's "filters hide N"


def feed_out(
    result: FeedResult | None,
    prefs: Sequence[Preference],
    sort: Sort,
    pay: PayPeriod = "month",
) -> FeedOut:
    """result None: no profile yet, an empty feed; pay: the profile's salary period."""
    if result is None:
        return FeedOut(
            jobs=[], capped=False, run_in_progress=False, to_decide=0, hidden=0
        )
    shown, capped = list_rows(result.visible, sort)
    rows = []
    for job in shown:
        info = row_info(job, None, prefs, pay)
        card = info.card
        rows.append(
            FeedRowOut(
                posting_id=card.posting_id,
                title=card.title,
                meta=info.meta,
                score=job.ranking.score,
                salary=card.salary.short if card.salary.amount is not None else None,
                company=card.company,
                posted=card.posted,
                facts=facts_out(card.facts),
                tasks=list(card.tasks),
                requirements=requirements_out(card.requirements),
                salary_lines=salary_lines(card.salary),
                distance_km=job.view.distance_km,
                distance_band=info.band,
            )
        )
    return FeedOut(
        jobs=rows,
        capped=capped,
        run_in_progress=result.run_in_progress,
        to_decide=len(result.visible),
        hidden=len(result.hidden),
    )


def facts_out(facts: Sequence[Fact]) -> list[FactOut]:
    return [FactOut(icon=f.icon, text=f.text, warn=f.warn) for f in facts]


def requirements_out(rows: Sequence[tuple[str, str]]) -> list[RequirementOut]:
    return [RequirementOut(label=label, text=text) for label, text in rows]


class ReasonOut(BaseModel):
    text: str
    weight: str  # "+3", "−2", or "Hides"
    sign: Sign  # the weight's colour


class AppliedJobOut(BaseModel):
    """What an applied job's page adds (display.AppliedInfo)."""

    applied: str  # "Applied 21 Oct"
    company: str | None  # "In short"; None: not written (yet)
    job: str | None
    tailored_id: int | None  # the CV that was sent


class JobOut(BaseModel):
    """One job's detail, as the web's detail view shows it."""

    posting_id: int
    title: str
    company: str | None
    score: int
    score_label: str  # "Match score, posted 2 days ago"
    facts: list[FactOut]
    salary: list[str]  # the salary block's lines: the figure, then its basis
    key_tasks: list[str]  # empty before the AI read
    requirements: list[RequirementOut]
    reasons: list[ReasonOut]  # every one; they sum to the score
    url: str
    site: str  # the ad link's host, e.g. "profession.hu"
    applied: AppliedJobOut | None = None  # only for a job this account applied to


def job_out(
    job: FeedJob, pay: PayPeriod = "month", applied: AppliedInfo | None = None
) -> JobOut:
    card, detail = card_info(job, pay), detail_info(job)
    return JobOut(
        posting_id=card.posting_id,
        title=card.title,
        company=card.company,
        score=job.ranking.score,
        score_label=detail.score_label,
        facts=facts_out(card.facts),
        salary=salary_lines(card.salary),
        key_tasks=list(detail.key_tasks),
        requirements=requirements_out(detail.requirements),
        reasons=[
            ReasonOut(text=r.text, weight=r.weight, sign=r.sign) for r in detail.reasons
        ],
        url=detail.url,
        site=detail.site,
        applied=AppliedJobOut(**dataclasses.asdict(applied)) if applied else None,
    )


def salary_lines(salary: SalaryView) -> list[str]:
    """The lines the web's salary_block macro shows (_job.html)."""
    if salary.amount is None:
        return [salary.basis]
    figure = salary.amount
    if salary.unit:
        figure += f" {salary.unit}"
    if salary.per:
        figure += f" · {salary.per}"
    return [figure, salary.basis] if salary.basis else [figure]


class DecisionOut(BaseModel):
    decision_id: int  # what Undo sends back


class UndoneOut(BaseModel):
    undone: int  # the decision's id


class SavedRowOut(BaseModel):
    """One row of the app's Saved list, as the web's Saved tab shows it."""

    decision_id: int  # what Mark applied sends
    posting_id: int
    title: str
    meta: str  # "Minta Kft. · Saved 21 Oct"
    score: int  # the score swiped on, not today's ranking
    stage: Literal["applied", "closed", "open"]  # only "open" offers Mark applied
    applied: str | None  # "Applied 21 Oct"
    applied_by: Literal["email", "hand"] | None  # None: not applied, or before 14
    company: str | None  # for the "Marked applied" notification
    url: str  # the ad on its site; "" for a job added without a link
    cv: SavedCv  # where its tailored CV stands
    added: bool  # pasted by hand: Edit and Remove, an "Added" label
    reading: Literal["queued", "working", "failed"] | None  # an added job being read
    route: Route = "form"  # how Apply applies (docs/plan-one-tap-apply.md)
    search: str  # what Applied's search looks in: lower case, no accents


class SavedOut(BaseModel):
    jobs: list[SavedRowOut]  # newest decision first


def saved_out(
    rows: Sequence[sqlite3.Row],
    cvs: Mapping[int, SavedCv],
    readings: Mapping[int, str] | None = None,
    routes: Mapping[int, Route] | None = None,
) -> SavedOut:
    """rows: db.decisions.saved_jobs(); cvs: each row's CV by decision id;
    readings: db.added.reading_states(); routes: each row's apply route."""
    readings = readings or {}
    routes = routes or {}
    jobs = []
    for row in rows:
        view = saved_row(row)
        jobs.append(
            SavedRowOut(
                decision_id=row["decision_id"],
                posting_id=row["posting_id"],
                title=saved_title(row) or t("saved.added_job"),
                meta=view.meta,
                score=row["score"],
                stage=view.stage,
                applied=view.applied,
                applied_by=row["applied_by"],
                company=row["company"],
                url=row["url"],
                cv=cvs[row["decision_id"]],
                added=bool(row["added"]),
                reading=readings.get(row["decision_id"]),  # type: ignore[arg-type]
                route=routes.get(row["decision_id"], "form"),
                search=saved_search_text(row),
            )
        )
    return SavedOut(jobs=jobs)


class AppliedOut(BaseModel):
    decision_id: int
    applied_at: str  # ISO timestamp; a second tap answers the first one
    applied: str  # "Applied 26 Oct", so the app formats no date


def applied_out(decision_id: int, applied_at: str) -> AppliedOut:
    return AppliedOut(
        decision_id=decision_id,
        applied_at=applied_at,
        applied=t("saved.applied_on", date=short_date(applied_at)),
    )


class RunOut(BaseModel):
    """The latest run; the app picks its line or banner (app.RunStatus)."""

    level: Literal["ok", "going", "stuck", "warning", "failed"]
    time: str  # "Today 07:00", "Tue 21 Oct 07:00"; not "when", a Kotlin keyword
    new: int
    problems: list[str]
    started: str  # ISO 8601 with offset, "2026-11-13T07:00:12+01:00"


class NextRunOut(BaseModel):
    today: bool  # False: tomorrow
    time: str  # "07:00"


class StatusOut(BaseModel):
    run: RunOut | None  # None before the first run
    next_run: NextRunOut


class FilterLineOut(BaseModel):
    label: str
    effect: str  # "Hides", "+3", "−1 per 30 days"
    hides: str | None  # "Hides 9 jobs", "Would hide 4 jobs"; None for a weight rule


class FormOut(BaseModel):
    """The account's filter form; every field empty for an account without one."""

    places: list[str]  # towns, then counties as "<name> megye", one list of chips
    remote_ok: bool
    level: str | None  # entry, junior, entry_junior (both), medior, senior
    max_years: int | None
    languages: list[str]  # English, lowercase
    hide_titles: list[str]
    hide_students: bool  # student work and internships
    student_words: list[str]  # what it looks for in titles and company names


def form_out(form: FilterForm | None) -> FormOut:
    if form is None:
        return FormOut(
            places=[],
            remote_ok=False,
            level=None,
            max_years=None,
            languages=[],
            hide_titles=[],
            hide_students=False,
            student_words=list(STUDENT_WORDS),
        )
    return FormOut(
        places=form_places(form),
        remote_ok=form.remote_ok,
        level=form.level,
        max_years=form.max_years,
        languages=list(form.languages),
        hide_titles=list(form.hide_titles),
        hide_students=form.hide_students,
        student_words=list(form.student_words),
    )


class FiltersOut(BaseModel):
    """The Filters screen: the rules read-only, and the form with its state."""

    hidden_now: int
    rules: list[FilterLineOut]
    off: list[FilterLineOut]
    state: FilterState  # empty, filled (from the CV, not yet checked), confirmed
    form: FormOut
    # While the form is empty: how the fill-in from the CV is going (None: no news).
    draft_note: str | None = None
    # form.languages as the person reads them: {"english": "angol"}.
    language_labels: dict[str, str] = {}


def filters_out(
    view: FiltersView | None,
    form: FilterForm | None = None,
    state: FilterState = "empty",
) -> FiltersOut:
    """view None: no profile yet."""
    if view is None:
        return FiltersOut(
            hidden_now=0,
            rules=[],
            off=[],
            state=state,
            form=form_out(form),
        )
    return FiltersOut(
        state=state,
        form=form_out(form),
        hidden_now=view.hidden_now,
        rules=_lines_out(view.rules),
        off=_lines_out(view.off),
    )


def _lines_out(lines: Sequence[FilterLine]) -> list[FilterLineOut]:
    return [FilterLineOut(label=x.label, effect=x.effect, hides=x.hides) for x in lines]


class PickedJobOut(BaseModel):
    """One of the account's jobs in My searches (`JobOut` is the feed's job)."""

    id: str  # the list's id: "system-administrator"
    name: str  # in the account's language
    field: str  # "it", "finance", ...


class MyJobsOut(BaseModel):
    jobs: list[PickedJobOut]
    max_jobs: int  # 15: the page says when the list is full


class JobPickIn(BaseModel):
    job: str  # a list id


class JobListItem(BaseModel):
    """One job of the built-in list, both names and the close ones (suggestions)."""

    id: str
    hu: str
    en: str
    also: list[str]
    field: str


class JobListOut(BaseModel):
    jobs: list[JobListItem]
