"""One-off and upkeep steps for the job list (CLI only): `jobs migrate` moves every
account's free keywords and Filters job types onto picked jobs, `jobs unlisted` shows
the job titles the AI read that the list doesn't know yet
(docs/superpowers/specs/2026-11-18-job-list-design.md, calls 5 and 7)."""

import json
import sqlite3
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime

from job_finder.db.accounts import list_accounts
from job_finder.db.jobs import MAX_ACCOUNT_JOBS, picked_jobs, set_jobs
from job_finder.db.preferences import get_form, list_preferences, save_form
from job_finder.db.searches import list_searches
from job_finder.jobs import jobs_for
from job_finder.rank.prefs import RoleFamilies

# Only profession.hu keywords become jobs (My searches' one site); a search on another
# source is left as it is.
MOVED_SOURCE = "profession"


@dataclass(frozen=True)
class AccountMove:
    """What `jobs migrate` does to one account."""

    profile_id: int
    name: str
    kept: tuple[tuple[str, tuple[str, ...]], ...]  # (keyword or job type, job ids)
    removed: tuple[str, ...]  # matched no job: dropped
    jobs: tuple[str, ...]  # the account's jobs afterwards (those picked first)
    search_ids: tuple[int, ...]  # the saved searches removed
    clears_form: bool  # the form has job types to clear
    # Enabled role_families rules (an imported preferences file): their +3/-8 stays
    # next to the picked jobs' own, so the author removes them by hand.
    family_rules: tuple[str, ...] = ()


def plan_moves(conn: sqlite3.Connection) -> list[AccountMove]:
    """Every account with something to move; changes nothing."""
    moves = []
    for account in list_accounts(conn):
        # A search switched off is not a job the account wants: left as it is.
        searches = [
            s
            for s in list_searches(conn, account.id)
            if s.source == MOVED_SOURCE and s.enabled
        ]
        form, _ = get_form(conn, account.id)
        form_types = form.job_types if form else ()
        candidates = list(
            dict.fromkeys([s.keyword for s in searches] + list(form_types))
        )
        if not candidates:
            continue
        kept, removed = [], []
        for text in candidates:
            ids = tuple(jobs_for([text], MAX_ACCOUNT_JOBS))
            if ids:
                kept.append((text, ids))
            else:
                removed.append(text)
        have = picked_jobs(conn, account.id)
        new = jobs_for(candidates, MAX_ACCOUNT_JOBS)
        jobs = list(dict.fromkeys(have + new))[:MAX_ACCOUNT_JOBS]
        moves.append(
            AccountMove(
                account.id,
                account.name,
                tuple(kept),
                tuple(removed),
                tuple(jobs),
                tuple(s.id for s in searches),
                bool(form_types),
                tuple(
                    p.label
                    for p in list_preferences(conn, account.id, enabled_only=True)
                    if isinstance(p.match, RoleFamilies)
                ),
            )
        )
    return moves


def apply_move(conn: sqlite3.Connection, move: AccountMove) -> None:
    """Picks the jobs, clears the form's job types (its state unchanged) and removes
    the moved saved searches, in one transaction."""
    with conn:
        set_jobs(conn, move.profile_id, move.jobs)
        form, state = get_form(conn, move.profile_id)
        if form is not None and form.job_types:
            save_form(conn, move.profile_id, replace(form, job_types=()), state)
        conn.executemany(
            "DELETE FROM saved_searches WHERE id = ? AND profile_id = ?",
            [(i, move.profile_id) for i in move.search_ids],
        )


def unlisted_job_types(
    conn: sqlite3.Connection, since: datetime, limit: int
) -> list[tuple[str, int]]:
    """The job types the AI read in ads since `since` (each ad's latest reading) that
    name no list job, most frequent first."""
    latest: dict[int, str] = {}
    rows = conn.execute(
        "SELECT posting_id, facts FROM extractions"
        " WHERE status = 'ok' AND created_at >= ? ORDER BY created_at",
        (since.isoformat(),),
    )
    for posting_id, facts in rows:
        job_type = " ".join(str(json.loads(facts).get("job_type") or "").split())
        latest[posting_id] = job_type.lower()
    counts = Counter(t for t in latest.values() if t)
    return [
        (job_type, n)
        for job_type, n in counts.most_common()
        if not jobs_for([job_type], 1)
    ][:limit]
