"""Full ad pages: which postings still need one, and what came back."""

import json
import sqlite3
from datetime import date, datetime

from job_finder.sources.base import AdDetail

# A page that failed this many times (on different days) is not fetched again.
MAX_DETAIL_ATTEMPTS = 3


def pending_details(
    conn: sqlite3.Connection, *, since: date, limit: int
) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT p.* FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.duplicate_of IS NULL AND p.closed_at IS NULL AND p.first_seen >= ?"
        " AND (d.posting_id IS NULL OR (d.status = 'failed' AND d.attempts < ?))"
        " ORDER BY p.first_seen DESC, p.id LIMIT ?",
        (since.isoformat(), MAX_DETAIL_ATTEMPTS, limit),
    ).fetchall()


def save_detail(
    conn: sqlite3.Connection, posting_id: int, detail: AdDetail, *, fetched_at: datetime
) -> None:
    conn.execute(
        "INSERT INTO posting_details (posting_id, status, text, structured, posted_on,"
        " valid_through, error, attempts, fetched_at) VALUES (?, 'ok', ?, ?, ?, ?, NULL, 1, ?)"
        " ON CONFLICT (posting_id) DO UPDATE SET status = 'ok', text = excluded.text,"
        " structured = excluded.structured, posted_on = excluded.posted_on,"
        " valid_through = excluded.valid_through, error = NULL,"
        " attempts = attempts + 1, fetched_at = excluded.fetched_at",
        (
            posting_id,
            detail.text,
            json.dumps(detail.structured, ensure_ascii=False),
            detail.posted_on.isoformat() if detail.posted_on else None,
            detail.valid_through.isoformat() if detail.valid_through else None,
            fetched_at.isoformat(timespec="seconds"),
        ),
    )


def save_detail_failure(
    conn: sqlite3.Connection, posting_id: int, error: str, *, fetched_at: datetime
) -> None:
    conn.execute(
        "INSERT INTO posting_details (posting_id, status, error, attempts, fetched_at)"
        " VALUES (?, 'failed', ?, 1, ?)"
        " ON CONFLICT (posting_id) DO UPDATE SET status = 'failed', error = excluded.error,"
        " attempts = attempts + 1, fetched_at = excluded.fetched_at",
        (posting_id, error, fetched_at.isoformat(timespec="seconds")),
    )


def mark_closed(conn: sqlite3.Connection, posting_id: int, *, closed_on: date) -> None:
    conn.execute(
        "UPDATE postings SET closed_at = ? WHERE id = ?",
        (closed_on.isoformat(), posting_id),
    )


def get_detail(conn: sqlite3.Connection, posting_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM posting_details WHERE posting_id = ?", (posting_id,)
    ).fetchone()


def forget_ad_texts(conn: sqlite3.Connection, *, since: date) -> int:
    """Drop stored ad texts so the next run fetches them again (after a parser fix).

    Only ads the next run will fetch again: open, not a repost, first seen since `since`.
    """
    return conn.execute(
        "DELETE FROM posting_details WHERE posting_id IN ("
        " SELECT id FROM postings WHERE duplicate_of IS NULL AND closed_at IS NULL"
        " AND first_seen >= ?)",
        (since.isoformat(),),
    ).rowcount
