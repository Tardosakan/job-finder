"""The user's swipes: a decision per profile and posting, with a ranking snapshot."""

import json
import sqlite3
from datetime import datetime
from typing import Literal

from job_finder.rank.ranker import Ranking

Swipe = Literal["like", "pass"]


class AlreadyDecided(Exception):
    """The profile has already swiped this posting (a stale page, or a double tap)."""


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
    """Delete the decision if it is the profile's latest and not marked applied.

    A thumb slip should leave no trace; an older or applied decision is real data.
    """
    return (
        conn.execute(
            "DELETE FROM decisions WHERE id = ? AND profile_id = ?"
            " AND applied_at IS NULL"
            " AND id = (SELECT max(id) FROM decisions WHERE profile_id = ?)",
            (decision_id, profile_id, profile_id),
        ).rowcount
        > 0
    )


def decided_posting_ids(conn: sqlite3.Connection, profile_id: int) -> set[int]:
    return {
        row[0]
        for row in conn.execute(
            "SELECT posting_id FROM decisions WHERE profile_id = ?", (profile_id,)
        )
    }
