"""The ranked jobs still to decide on: shared by `job-finder ranked` and the web app."""

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NamedTuple

from job_finder.db.decisions import decided_posting_ids, has_applied
from job_finder.db.extractions import latest_facts
from job_finder.db.jobs import posting_keywords
from job_finder.db.postings import active_postings, postings_with_ad
from job_finder.db.preferences import enabled_preference_sets
from job_finder.db.runs import running_runs
from job_finder.rank.prefs import Preference, union_role_families
from job_finder.rank.ranker import JobView, Ranking, job_view, rank

# A run still "running" after this long has crashed: it must not hide jobs forever.
# The night run (pacing.py) is long by design.
RUN_GUARD = timedelta(hours=8)  # the night run takes ~6 h (01:00 → ~07:00)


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
    read = families_read(conn)
    found = posting_keywords(conn, (row["id"] for row in rows))
    for row in rows:  # newest first; the stable sort below keeps that within a score
        # A card-only score that changes minutes later would be a wrong swipe snapshot.
        if row["id"] in decided or row["first_run_id"] in in_progress:
            continue
        jobs.append(
            _feed_job(
                conn,
                row,
                prefs,
                today=now.date(),
                families=read,
                found_by=found.get(row["id"], frozenset()),
            )
        )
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
    if not rows:
        return None
    return _feed_job(
        conn, rows[0], prefs, today=now.date(), families=families_read(conn)
    )


def added_job(
    conn: sqlite3.Connection,
    profile_id: int,
    posting_id: int,
    prefs: Sequence[Preference],
    *,
    now: datetime,
) -> FeedJob | None:
    """The account's own hand-added job, ranked as a feed job would be; else None."""
    rows = [
        row
        for row in postings_with_ad(conn, [posting_id])
        if row["owner_id"] == profile_id
    ]
    if not rows:
        return None
    return _feed_job(
        conn, rows[0], prefs, today=now.date(), families=families_read(conn)
    )


def applied_job(
    conn: sqlite3.Connection,
    profile_id: int,
    posting_id: int,
    prefs: Sequence[Preference],
    *,
    now: datetime,
) -> FeedJob | None:
    """A job this account applied to, from the stored ad: closed, long unseen or hidden
    by today's rules too (the company may call weeks later); else None."""
    if not has_applied(conn, profile_id, posting_id):
        return None
    (row,) = postings_with_ad(conn, [posting_id])
    return _feed_job(conn, row, prefs, today=now.date(), families=families_read(conn))


def current_rankings(
    conn: sqlite3.Connection, as_of: Mapping[int, date], prefs: Sequence[Preference]
) -> dict[int, Ranking]:
    """Today's preferences on decided postings, closed ones too: for the mismatch report.

    as_of: posting id -> the day to rank it as of (its swipe day), so an ad that has
    aged since the swipe doesn't look like a mismatch.
    """
    read = families_read(conn)
    return {
        row["id"]: _feed_job(
            conn, row, prefs, today=as_of[row["id"]], families=read
        ).ranking
        for row in postings_with_ad(conn, list(as_of))
    }


def families_read(conn: sqlite3.Connection) -> tuple[str, ...]:
    """The role families the AI reads ads against: every account's, as enrich uses."""
    return union_role_families(enabled_preference_sets(conn))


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
    families: Sequence[str],
    found_by: frozenset[str] | None = None,
) -> FeedJob:
    """found_by: the keywords that found the posting, when the caller read them for
    many at once; otherwise read here."""
    if found_by is None:
        found_by = posting_keywords(conn, [row["id"]]).get(row["id"], frozenset())
    address = json.loads(row["detail_structured"] or "{}")
    view = job_view(
        row,
        row["detail_text"],
        latest_facts(conn, row["id"]),
        address,
        today=today,
        page_posted_on=row["detail_posted_on"],
        families_read=families,
        found_by=found_by,
    )
    return FeedJob(row, view, rank(view, prefs))
