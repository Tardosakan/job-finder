"""The JSON API for the Android app (docs/plan-android-app.md, decision 6).

The same data as the pages, as typed JSON: display texts made by display.py where a
rule makes them (meta, salary), raw values where the app needs them (ids, the score
as a number, which the app signs itself).
"""

import sqlite3
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from job_finder.rank.feed import FeedJob, FeedResult
from job_finder.rank.prefs import Preference
from job_finder.web.display import (
    SalaryView,
    Sign,
    card_info,
    detail_info,
    list_rows,
    row_info,
    saved_row,
    short_date,
)
from job_finder.web.strings import t

# List's sorts, display.SORTS (a test keeps the two the same).
Sort = Literal["score", "salary", "newest", "experience"]


class FeedRowOut(BaseModel):
    """One row of the app's Feed list."""

    posting_id: int
    title: str
    meta: str  # "Minta Kft. · Budaörs · Hybrid"; "" when there is nothing to say
    score: int
    salary: str | None  # "650 000 Ft gross"; None when the ad posts none


class FeedOut(BaseModel):
    jobs: list[FeedRowOut]  # in the sort's order, at most display.FEED_LIST
    capped: bool  # more rows than FEED_LIST after the sort
    run_in_progress: bool  # its new postings are left out until it finishes


def feed_out(
    result: FeedResult | None, prefs: Sequence[Preference], sort: Sort
) -> FeedOut:
    """result None: no profile yet, an empty feed."""
    if result is None:
        return FeedOut(jobs=[], capped=False, run_in_progress=False)
    shown, capped = list_rows(result.visible, sort)
    rows = []
    for job in shown:
        info = row_info(job, None, prefs)
        card = info.card
        rows.append(
            FeedRowOut(
                posting_id=card.posting_id,
                title=card.title,
                meta=info.meta,
                score=job.ranking.score,
                salary=card.salary.short if card.salary.amount is not None else None,
            )
        )
    return FeedOut(jobs=rows, capped=capped, run_in_progress=result.run_in_progress)


class FactOut(BaseModel):
    text: str  # "Budaörs", "Hybrid", "Full-time"
    warn: bool  # remote with no region: the one fact to check before saying yes


class RequirementOut(BaseModel):
    label: str  # "Experience"
    text: str


class ReasonOut(BaseModel):
    text: str
    weight: str  # "+3", "−2", or "Hides"
    sign: Sign  # the weight's colour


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


def job_out(job: FeedJob) -> JobOut:
    card, detail = card_info(job), detail_info(job)
    return JobOut(
        posting_id=card.posting_id,
        title=card.title,
        company=card.company,
        score=job.ranking.score,
        score_label=detail.score_label,
        facts=[FactOut(text=f.text, warn=f.warn) for f in card.facts],
        salary=salary_lines(card.salary),
        key_tasks=list(detail.key_tasks),
        requirements=[
            RequirementOut(label=label, text=text)
            for label, text in detail.requirements
        ],
        reasons=[
            ReasonOut(text=r.text, weight=r.weight, sign=r.sign) for r in detail.reasons
        ],
        url=detail.url,
        site=detail.site,
    )


def salary_lines(salary: SalaryView) -> list[str]:
    """The lines the web's salary_block macro shows (_job.html)."""
    if salary.amount is None:
        return [salary.basis]
    figure = salary.amount
    if salary.unit:
        figure += f" {salary.unit}"
    if salary.per_hour:
        figure += f" · {salary.per_hour}"
    if salary.estimate:
        figure += f" {salary.estimate}"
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
    url: str  # the ad on its site


class SavedOut(BaseModel):
    jobs: list[SavedRowOut]  # newest decision first


def saved_out(rows: Sequence[sqlite3.Row]) -> SavedOut:
    """rows: db.decisions.saved_jobs()."""
    jobs = []
    for row in rows:
        view = saved_row(row)
        jobs.append(
            SavedRowOut(
                decision_id=row["decision_id"],
                posting_id=row["posting_id"],
                title=row["title"],
                meta=view.meta,
                score=row["score"],
                stage=view.stage,
                applied=view.applied,
                url=row["url"],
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
