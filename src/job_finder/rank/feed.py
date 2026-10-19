"""The ranked jobs still to decide on: shared by `job-finder ranked` and the web app."""

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NamedTuple

from job_finder.db.decisions import decided_posting_ids
from job_finder.db.extractions import latest_facts
from job_finder.db.postings import active_postings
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
    today = now.date()
    # Parsed, not compared as text: started_at carries +02:00 or +01:00 (DST).
    in_progress = {
        run["id"]
        for run in running_runs(conn)
        if now - datetime.fromisoformat(run["started_at"]) < RUN_GUARD
    }
    decided = set() if include_swiped else decided_posting_ids(conn, profile_id)
    jobs = []
    rows = active_postings(
        conn, seen_since=today - timedelta(days=seen_days), today=today
    )
    for row in rows:  # newest first; the stable sort below keeps that within a score
        # A card-only score that changes minutes later would be a wrong swipe snapshot.
        if row["id"] in decided or row["first_run_id"] in in_progress:
            continue
        address = json.loads(row["detail_structured"] or "{}")
        view = job_view(row, row["detail_text"], latest_facts(conn, row["id"]), address)
        jobs.append(FeedJob(row, view, rank(view, prefs)))
    jobs.sort(key=lambda j: -j.ranking.score)
    return FeedResult(
        visible=[j for j in jobs if not j.ranking.hidden],
        hidden=[j for j in jobs if j.ranking.hidden],
        run_in_progress=bool(in_progress),
    )
