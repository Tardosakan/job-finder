"""The ranked jobs still to decide on: shared by `job-finder ranked` and the web app."""

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NamedTuple

from job_finder.db.decisions import decided_posting_ids
from job_finder.db.extractions import latest_facts
from job_finder.db.postings import active_postings, postings_with_ad
from job_finder.db.runs import running_runs
from job_finder.rank.prefs import Preference
from job_finder.rank.ranker import JobView, Ranking, job_view, rank

# A run still "running" after this long has crashed: it must not hide jobs forever.
RUN_GUARD = timedelta(hours=2)


class FeedJob(NamedTuple):
    row: sqlite3.Row
    view: JobView
    ranking: Ranking


@dataclass(frozen=True)
class FeedResult:
    visible: list[FeedJob]  # best score first, ties newest first
    hidden: list[FeedJob]
    run_in_progress: bool  # its new postings are left out until it finishes


def ranked_jobs(
    conn: sqlite3.Connection,
    profile_id: int,
    prefs: Sequence[Preference],
    *,
    now: datetime,
    seen_days: int = 7,
    include_swiped: bool = False,
) -> FeedResult:
    in_progress = runs_in_progress(conn, now=now)
    decided = set() if include_swiped else decided_posting_ids(conn, profile_id)
    jobs = []
    rows = active_postings(
        conn, seen_since=now.date() - timedelta(days=seen_days), today=now.date()
    )
    for row in rows:  # newest first; the stable sort below keeps that within a score
        # A card-only score that changes minutes later would be a wrong swipe snapshot.
        if row["id"] in decided or row["first_run_id"] in in_progress:
            continue
        jobs.append(_feed_job(conn, row, prefs, today=now.date()))
    jobs.sort(key=lambda j: -j.ranking.score)
    return FeedResult(
        visible=[j for j in jobs if not j.ranking.hidden],
        hidden=[j for j in jobs if j.ranking.hidden],
        run_in_progress=bool(in_progress),
    )


def active_job(
    conn: sqlite3.Connection,
    posting_id: int,
    prefs: Sequence[Preference],
    *,
    now: datetime,
    seen_days: int = 7,
) -> FeedJob | None:
    """One posting ranked as the feed would rank it now; None if it is not active.

    Decisions and running runs are the caller's to check.
    """
    rows = active_postings(
        conn,
        seen_since=now.date() - timedelta(days=seen_days),
        today=now.date(),
        posting_id=posting_id,
    )
    return _feed_job(conn, rows[0], prefs, today=now.date()) if rows else None


def current_rankings(
    conn: sqlite3.Connection, as_of: Mapping[int, date], prefs: Sequence[Preference]
) -> dict[int, Ranking]:
    """Today's preferences on decided postings, closed ones too: for the mismatch report.

    as_of: posting id -> the day to rank it as of (its swipe day), so an ad that has
    aged since the swipe doesn't look like a mismatch.
    """
    return {
        row["id"]: _feed_job(conn, row, prefs, today=as_of[row["id"]]).ranking
        for row in postings_with_ad(conn, list(as_of))
    }


def runs_in_progress(conn: sqlite3.Connection, *, now: datetime) -> set[int]:
    """Runs still storing postings; one older than RUN_GUARD has crashed."""
    # Parsed, not compared as text: started_at carries +02:00 or +01:00 (DST).
    return {
        run["id"]
        for run in running_runs(conn)
        if now - datetime.fromisoformat(run["started_at"]) < RUN_GUARD
    }


def _feed_job(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    prefs: Sequence[Preference],
    *,
    today: date,
) -> FeedJob:
    address = json.loads(row["detail_structured"] or "{}")
    view = job_view(
        row,
        row["detail_text"],
        latest_facts(conn, row["id"]),
        address,
        today=today,
        page_posted_on=row["detail_posted_on"],
    )
    return FeedJob(row, view, rank(view, prefs))
