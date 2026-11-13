"""Full ad pages: which postings still need one, and what came back."""

import json
import sqlite3
from collections.abc import Collection
from datetime import date, datetime

from job_finder.sources.base import AdDetail

# A page that failed this many times (on different days) is not fetched again.
MAX_DETAIL_ATTEMPTS = 3


def pending_details(
    conn: sqlite3.Connection, *, since: date, limit: int
) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT p.* FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.closed_at IS NULL"
        " AND p.first_seen >= ? AND p.feed_text IS NULL"  # a feed's text is the ad: no page to fetch
        " AND (d.posting_id IS NULL"
        # An alert row's first attempt was the email: it gets as many page tries.
        "  OR (d.origin = 'alert' AND d.attempts <= ?)"
        "  OR (d.status = 'failed' AND d.attempts < ?))"
        " ORDER BY p.first_seen DESC, p.id LIMIT ?",
        (since.isoformat(), MAX_DETAIL_ATTEMPTS, MAX_DETAIL_ATTEMPTS, limit),
    ).fetchall()


def alert_detail_candidates(
    conn: sqlite3.Connection, *, since: date
) -> list[sqlite3.Row]:
    """Open postings with an alert email's text and no detail yet."""
    return conn.execute(
        "SELECT p.* FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.owner_id IS NULL AND p.alert_text IS NOT NULL AND d.posting_id IS NULL"
        " AND p.duplicate_of IS NULL AND p.closed_at IS NULL AND p.first_seen >= ?"
        " ORDER BY p.first_seen DESC, p.id",
        (since.isoformat(),),
    ).fetchall()


def feed_detail_candidates(
    conn: sqlite3.Connection, *, since: date
) -> list[sqlite3.Row]:
    """Open postings with a feed's ad text (job boards) and no detail yet."""
    return conn.execute(
        "SELECT p.* FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.owner_id IS NULL AND p.feed_text IS NOT NULL AND d.posting_id IS NULL"
        " AND p.duplicate_of IS NULL AND p.closed_at IS NULL AND p.first_seen >= ?"
        " ORDER BY p.first_seen DESC, p.id",
        (since.isoformat(),),
    ).fetchall()


def save_detail(
    conn: sqlite3.Connection,
    posting_id: int,
    detail: AdDetail,
    *,
    fetched_at: datetime,
    origin: str = "page",
) -> None:
    """origin 'alert': the email's text. A page over it also drops the facts read from it."""
    if origin == "page":
        conn.execute(
            "DELETE FROM extractions WHERE posting_id = ? AND EXISTS (SELECT 1 FROM"
            " posting_details WHERE posting_id = ? AND origin = 'alert')",
            (posting_id, posting_id),
        )
    conn.execute(
        "INSERT INTO posting_details (posting_id, status, text, structured, posted_on,"
        " valid_through, error, attempts, fetched_at, origin)"
        " VALUES (?, 'ok', ?, ?, ?, ?, NULL, 1, ?, ?)"
        " ON CONFLICT (posting_id) DO UPDATE SET status = 'ok', text = excluded.text,"
        " origin = excluded.origin,"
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
            origin,
        ),
    )


def save_detail_failure(
    conn: sqlite3.Connection, posting_id: int, error: str, *, fetched_at: datetime
) -> None:
    conn.execute(
        "INSERT INTO posting_details (posting_id, status, error, attempts, fetched_at)"
        " VALUES (?, 'failed', ?, 1, ?)"
        # Over an alert row the email's text stays usable: only the page failed.
        " ON CONFLICT (posting_id) DO UPDATE SET"
        " status = CASE WHEN origin = 'alert' THEN 'ok' ELSE 'failed' END,"
        " error = excluded.error,"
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


def refetchable_postings(conn: sqlite3.Connection, *, since: date) -> list[sqlite3.Row]:
    """Postings the next run would fetch again if their text were dropped."""
    return conn.execute(
        "SELECT p.* FROM postings p JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.closed_at IS NULL"
        " AND p.first_seen >= ?",
        (since.isoformat(),),
    ).fetchall()


def forget_ad_texts(
    conn: sqlite3.Connection, *, since: date, keep: Collection[int] = ()
) -> int:
    """Drop stored ad texts so the next run fetches them again (after a parser fix).

    Only ads the next run will fetch again: open, not a repost, first seen since
    `since`, and not in `keep` (e.g. jobs the card rules hide, which are not fetched).
    """
    ids = [
        (row["id"],)
        for row in refetchable_postings(conn, since=since)
        if row["id"] not in keep
    ]
    conn.executemany("DELETE FROM posting_details WHERE posting_id = ?", ids)
    return len(ids)
