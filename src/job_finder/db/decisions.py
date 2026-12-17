"""The user's swipes: a decision per profile and posting, with a ranking snapshot."""

import json
import sqlite3
from datetime import datetime
from typing import Literal, NamedTuple

from job_finder.rank.ranker import Ranking

Swipe = Literal["like", "pass"]


class SwipeCounts(NamedTuple):
    liked: int  # rescues included
    passed: int
    rescued: int  # likes of a job the ranker had hidden
    applied: int


class AlreadyDecided(Exception):
    """The profile has already swiped this posting (a stale page, or a double tap)."""


class NotALike(Exception):
    """Only a saved job can be marked applied."""


def add_decision(
    conn: sqlite3.Connection,
    profile_id: int,
    posting_id: int,
    swipe: Swipe,
    ranking: Ranking,
    facts_source: Literal["ai", "card"],
    fingerprint: str,
    *,
    at: datetime,
) -> int:
    reasons = [
        {"action": r.action, "points": r.points, "text": r.text}
        for r in ranking.reasons
    ]
    try:
        cursor = conn.execute(
            "INSERT INTO decisions (profile_id, posting_id, swipe, decided_at, score,"
            " hidden, reasons, facts_source, prefs_fingerprint)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                profile_id,
                posting_id,
                swipe,
                at.isoformat(timespec="seconds"),
                ranking.score,
                int(ranking.hidden),
                json.dumps(reasons, ensure_ascii=False),
                facts_source,
                fingerprint,
            ),
        )
    except sqlite3.IntegrityError as exc:
        if "UNIQUE" not in str(exc):
            raise
        raise AlreadyDecided(posting_id) from exc
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def latest_decision(conn: sqlite3.Connection, profile_id: int) -> sqlite3.Row | None:
    # By id, not decided_at: two swipes can share a second.
    return conn.execute(
        "SELECT * FROM decisions WHERE profile_id = ? ORDER BY id DESC LIMIT 1",
        (profile_id,),
    ).fetchone()


def undo_last(conn: sqlite3.Connection, profile_id: int, decision_id: int) -> bool:
    """Delete the decision if it is the profile's latest of its kind, not marked applied.

    A thumb slip should leave no trace; an older or applied decision is real data.
    Swipes and jobs added by hand are counted apart: adding a job is not a swipe, so it
    doesn't block the Undo of the last one. Its tailored CV goes too (by cascade),
    under secure_delete; the caller runs `checkpoint_wal()` after the commit.
    """
    conn.execute("PRAGMA secure_delete = ON")
    return (
        conn.execute(
            "DELETE FROM decisions WHERE id = ? AND profile_id = ?"
            " AND applied_at IS NULL"
            " AND id = (SELECT max(d.id) FROM decisions d"
            "  JOIN postings p ON p.id = d.posting_id WHERE d.profile_id = ?"
            "  AND (p.owner_id IS NULL) = (SELECT owner_id IS NULL FROM postings"
            "   WHERE id = decisions.posting_id))",
            (decision_id, profile_id, profile_id),
        ).rowcount
        > 0
    )


def clear_decisions(
    conn: sqlite3.Connection, profile_id: int, *, include_applied: bool
) -> int:
    """Delete the profile's decisions (e.g. test swipes); applied ones only if asked.

    Their postings come back into the feed while they are still active. Their tailored
    CVs go too (by cascade), under secure_delete; the caller runs `checkpoint_wal()`
    after the commit.
    """
    conn.execute("PRAGMA secure_delete = ON")
    # Jobs added by hand stay: without their like they would be deleted for good.
    return conn.execute(
        "DELETE FROM decisions WHERE profile_id = ? AND (? OR applied_at IS NULL)"
        " AND posting_id NOT IN (SELECT id FROM postings WHERE owner_id IS NOT NULL)",
        (profile_id, include_applied),
    ).rowcount


AppliedBy = Literal["email", "hand"]


def mark_applied(
    conn: sqlite3.Connection,
    profile_id: int,
    decision_id: int,
    *,
    at: datetime,
    by: AppliedBy,
) -> str | None:
    """Set `applied_at` and who marked it once, and return the date.

    A second mark (a tap, or the email read again) keeps the first date and who.
    None for an unknown decision or another profile's.
    """
    conn.execute(
        "UPDATE decisions SET applied_at = ?, applied_by = ? WHERE id = ?"
        " AND profile_id = ? AND swipe = 'like' AND applied_at IS NULL",
        (at.isoformat(timespec="seconds"), by, decision_id, profile_id),
    )
    row = conn.execute(
        "SELECT swipe, applied_at FROM decisions WHERE id = ? AND profile_id = ?",
        (decision_id, profile_id),
    ).fetchone()
    if row is None:
        return None
    if row["swipe"] != "like":
        raise NotALike(decision_id)
    return row["applied_at"]


# The newest facts' English title (Facts.english) of the posting `p`; NULL: none.
TITLE_EN = (
    "(SELECT json_extract(e.facts, '$.english.title') FROM extractions e"
    " WHERE e.posting_id = p.id AND e.status = 'ok'"
    " ORDER BY e.created_at DESC, e.id DESC LIMIT 1) AS title_en"
)


def saved_jobs(conn: sqlite3.Connection, profile_id: int) -> list[sqlite3.Row]:
    """The likes, newest first; closed ads stay, they were the user's choice."""
    return conn.execute(
        "SELECT d.id AS decision_id, d.decided_at, d.applied_at, d.applied_by,"
        " d.score, d.apply_route, p.id AS posting_id, p.title, p.company, p.url,"
        " p.closed_at,"
        " p.owner_id IS NOT NULL AS added,"
        f" {TITLE_EN}"
        " FROM decisions d JOIN postings p ON p.id = d.posting_id"
        " WHERE d.profile_id = ? AND d.swipe = 'like'"
        " ORDER BY d.id DESC",
        (profile_id,),
    ).fetchall()


def has_applied(conn: sqlite3.Connection, profile_id: int, posting_id: int) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM decisions WHERE profile_id = ? AND posting_id = ?"
            " AND swipe = 'like' AND applied_at IS NOT NULL",
            (profile_id, posting_id),
        ).fetchone()
        is not None
    )


def decided_posting_ids(conn: sqlite3.Connection, profile_id: int) -> set[int]:
    """Postings decided on, with their whole duplicate group (reposts, other sites).

    A group is a canonical posting and the ones whose duplicate_of points at it, so a
    swipe stays put when its posting later turns out to be a duplicate, or the reverse.
    """
    return {
        row[0]
        for row in conn.execute(
            "WITH heads AS (SELECT coalesce(p.duplicate_of, p.id) AS id"
            " FROM decisions d JOIN postings p ON p.id = d.posting_id"
            " WHERE d.profile_id = ?)"
            " SELECT id FROM heads UNION"
            " SELECT p.id FROM postings p WHERE p.duplicate_of IN (SELECT id FROM heads)",
            (profile_id,),
        )
    }


def all_decisions(conn: sqlite3.Connection, profile_id: int) -> list[sqlite3.Row]:
    """Every swipe with its snapshot and the posting's title, newest first; jobs added
    by hand are no swipes (no ranking to compare)."""
    return conn.execute(
        "SELECT d.*, p.title FROM decisions d JOIN postings p ON p.id = d.posting_id"
        " WHERE d.profile_id = ? AND p.owner_id IS NULL ORDER BY d.id DESC",
        (profile_id,),
    ).fetchall()


def swipe_counts(conn: sqlite3.Connection, profile_id: int) -> SwipeCounts:
    row = conn.execute(
        "SELECT count(*) FILTER (WHERE d.swipe = 'like'),"
        " count(*) FILTER (WHERE d.swipe = 'pass'),"
        " count(*) FILTER (WHERE d.swipe = 'like' AND d.hidden = 1),"
        " count(d.applied_at)"
        " FROM decisions d JOIN postings p ON p.id = d.posting_id"
        " WHERE d.profile_id = ? AND p.owner_id IS NULL",
        (profile_id,),
    ).fetchone()
    return SwipeCounts(*row)


def all_likes(
    conn: sqlite3.Connection, profile_id: int
) -> list[tuple[int, str, str | None, bool]]:
    """(decision id, title, company, applied) of every like of the profile."""
    rows = conn.execute(
        "SELECT d.id, p.title, p.company, d.applied_at IS NOT NULL FROM decisions d"
        " JOIN postings p ON p.id = d.posting_id"
        " WHERE d.profile_id = ? AND d.swipe = 'like'"
        " ORDER BY d.id",
        (profile_id,),
    )
    return [(row[0], row[1], row[2], bool(row[3])) for row in rows]


def set_apply_route(
    conn: sqlite3.Connection,
    profile_id: int,
    decision_id: int,
    route: Literal["email", "quick", "form"] | None,
) -> bool:
    """The route picked by hand for a liked job (None: the app picks it again).

    False when the decision is not this account's like.
    """
    cursor = conn.execute(
        "UPDATE decisions SET apply_route = ?"
        " WHERE id = ? AND profile_id = ? AND swipe = 'like'",
        (route, decision_id, profile_id),
    )
    return cursor.rowcount == 1


def unsave(
    conn: sqlite3.Connection, profile_id: int, decision_id: int
) -> Literal["removed", "applied", "added", "unknown"]:
    """Take a saved job out of Saved: its like becomes a pass (2026-12-14).

    A pass, not a delete, so the job doesn't come back to the Feed. Its tailored CV and
    CV requests go (under secure_delete; the caller runs `checkpoint_wal()` after the
    commit). An applied job stays (real data); a job added by hand is "added": the
    caller deletes it whole with `remove_added()`.
    """
    row = conn.execute(
        "SELECT d.swipe, d.applied_at, p.owner_id FROM decisions d"
        " JOIN postings p ON p.id = d.posting_id WHERE d.id = ? AND d.profile_id = ?",
        (decision_id, profile_id),
    ).fetchone()
    if row is None or row["swipe"] != "like":
        return "unknown"
    if row["applied_at"] is not None:
        return "applied"
    if row["owner_id"] is not None:
        return "added"
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute(
        "DELETE FROM ai_requests WHERE decision_id = ? OR tailored_id IN"
        " (SELECT id FROM tailored_cvs WHERE decision_id = ?)",
        (decision_id, decision_id),
    )
    conn.execute("DELETE FROM tailored_cvs WHERE decision_id = ?", (decision_id,))
    conn.execute(
        "UPDATE decisions SET swipe = 'pass', apply_route = NULL WHERE id = ?",
        (decision_id,),
    )
    return "removed"
