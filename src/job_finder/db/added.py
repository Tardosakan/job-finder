"""Jobs added by hand: a pasted ad saved straight into Saved (docs/plan-add-job.md).

An added job is a `postings` row with `source = 'added'` and its account in `owner_id`;
the pasted text is its `posting_details` row and a like decision is made on save, so
Saved and the CV flow need no special case. The collector, the feed and dedup skip it.
"""

import secrets
import sqlite3
from datetime import datetime
from typing import Literal, NamedTuple

from job_finder.db.requests import queue_request

SOURCE = "added"
MAX_PASTE_CHARS = 30_000

# Where reading an added job stands: queued, running ("working"), or failed (also a
# refusal over the cap); a finished read has no state.
ReadingState = Literal["queued", "working", "failed"]
_STATES: dict[str, ReadingState] = {
    "queued": "queued",
    "running": "working",
    "failed": "failed",
    "refused": "failed",
}


class AddedJob(NamedTuple):
    posting_id: int
    decision_id: int


def add_job(
    conn: sqlite3.Connection,
    profile_id: int,
    *,
    text: str,
    link: str | None,
    at: datetime,
) -> AddedJob:
    """Save the pasted ad as a like and queue its reading; the caller commits."""
    day = at.date().isoformat()
    stamp = at.isoformat(timespec="seconds")
    posting = conn.execute(
        "INSERT INTO postings (source, source_id, url, title, first_seen, last_seen,"
        " owner_id) VALUES (?, ?, ?, '', ?, ?, ?)",
        (SOURCE, secrets.token_hex(8), link or "", day, day, profile_id),
    )
    assert posting.lastrowid is not None
    conn.execute(
        "INSERT INTO posting_details (posting_id, status, text, attempts, fetched_at)"
        " VALUES (?, 'ok', ?, 0, ?)",
        (posting.lastrowid, text, stamp),
    )
    decision = conn.execute(
        "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score,"
        " hidden, facts_source, prefs_fingerprint)"
        " VALUES (?, ?, 'like', ?, 0, 0, 'ai', '')",
        (profile_id, posting.lastrowid, stamp),
    )
    assert decision.lastrowid is not None
    queue_request(conn, profile_id, "job_read", at=at, decision_id=decision.lastrowid)
    return AddedJob(posting.lastrowid, decision.lastrowid)


def _owned(
    conn: sqlite3.Connection, profile_id: int, decision_id: int
) -> sqlite3.Row | None:
    """The account's added job behind this decision: posting id and applied date."""
    return conn.execute(
        "SELECT p.id AS posting_id, d.applied_at FROM decisions d"
        " JOIN postings p ON p.id = d.posting_id"
        " WHERE d.id = ? AND d.profile_id = ? AND p.owner_id = d.profile_id",
        (decision_id, profile_id),
    ).fetchone()


def set_heading(
    conn: sqlite3.Connection,
    profile_id: int,
    decision_id: int,
    *,
    title: str,
    company: str | None,
) -> bool:
    """Set an added job's title and company (blank company: none). False: not ours."""
    row = _owned(conn, profile_id, decision_id)
    if row is None:
        return False
    conn.execute(
        "UPDATE postings SET title = ?, company = ?, title_edited = 1 WHERE id = ?",
        (title.strip(), (company or "").strip() or None, row["posting_id"]),
    )
    return True


def remove_added(
    conn: sqlite3.Connection, profile_id: int, decision_id: int
) -> Literal["removed", "applied", "unknown"]:
    """Delete an added job with its text, facts, requests and CVs (not once applied).

    The caller runs `checkpoint_wal()` after the commit, as for other deletions.
    """
    row = _owned(conn, profile_id, decision_id)
    if row is None:
        return "unknown"
    if row["applied_at"]:
        return "applied"
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute("DELETE FROM postings WHERE id = ?", (row["posting_id"],))
    return "removed"


def drop_orphans(conn: sqlite3.Connection) -> int:
    """Delete added jobs whose like is gone (Undo): they have nowhere else to live."""
    conn.execute("PRAGMA secure_delete = ON")
    return conn.execute(
        "DELETE FROM postings WHERE owner_id IS NOT NULL AND NOT EXISTS"
        " (SELECT 1 FROM decisions d WHERE d.posting_id = postings.id)"
    ).rowcount


def reading_states(
    conn: sqlite3.Connection, profile_id: int
) -> dict[int, ReadingState]:
    """Each added job's reading state by decision id, from its newest job_read request."""
    rows = conn.execute(
        "SELECT decision_id, status FROM ai_requests WHERE profile_id = ?"
        " AND kind = 'job_read' AND decision_id IS NOT NULL ORDER BY id",
        (profile_id,),
    ).fetchall()
    newest = {row["decision_id"]: row["status"] for row in rows}  # later ids win
    return {d: _STATES[s] for d, s in newest.items() if s in _STATES}


def read_again(
    conn: sqlite3.Connection, profile_id: int, decision_id: int, *, at: datetime
) -> Literal["queued", "busy", "unknown"]:
    """Queue another reading of an added job (Try again); not while one is open."""
    if _owned(conn, profile_id, decision_id) is None:
        return "unknown"
    if reading_states(conn, profile_id).get(decision_id) in ("queued", "working"):
        return "busy"
    queue_request(conn, profile_id, "job_read", at=at, decision_id=decision_id)
    return "queued"


def added_text(conn: sqlite3.Connection, decision_id: int) -> tuple[int, str] | None:
    """(posting id, pasted text) of the added job behind this decision."""
    row = conn.execute(
        "SELECT p.id, t.text FROM decisions d JOIN postings p ON p.id = d.posting_id"
        " JOIN posting_details t ON t.posting_id = p.id"
        " WHERE d.id = ? AND p.owner_id IS NOT NULL",
        (decision_id,),
    ).fetchone()
    return None if row is None else (row[0], row[1])
