"""Storing job cards without duplicates."""

import json
import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from job_finder.sources.base import JobCard


@dataclass(frozen=True)
class UpsertResult:
    new: int
    seen: int


_CARD_COLUMNS = (
    "url, title, company, location, categories, requirements, experience,"
    " salary, employment, tags, posted_text, posted_on"
)


def upsert_cards(
    conn: sqlite3.Connection, cards: Iterable[JobCard], *, seen_on: date
) -> UpsertResult:
    unique = {(c.source, c.source_id): c for c in cards}
    new = seen = 0
    for (source, source_id), card in unique.items():
        values = _card_values(card)
        updated = conn.execute(
            "UPDATE postings SET url = ?, title = ?, company = ?, location = ?, categories = ?,"
            " requirements = ?, experience = ?, salary = ?, employment = ?, tags = ?,"
            " posted_text = ?, posted_on = ?, last_seen = ? WHERE source = ? AND source_id = ?",
            (*values, seen_on.isoformat(), source, source_id),
        )
        if updated.rowcount:
            seen += 1
            continue
        conn.execute(
            f"INSERT INTO postings (source, source_id, {_CARD_COLUMNS}, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (source, source_id, *values, seen_on.isoformat(), seen_on.isoformat()),
        )
        new += 1
    return UpsertResult(new=new, seen=seen)


def mark_reposts(conn: sqlite3.Connection, *, window_days: int = 3) -> int:
    """Point same-site reposts (same title, company, place, close dates) at the first one."""
    groups: dict[tuple[str, ...], list[tuple[date, int]]] = defaultdict(list)
    for row in conn.execute(
        "SELECT id, source, title, company, location, posted_on, first_seen FROM postings"
        " WHERE duplicate_of IS NULL AND company IS NOT NULL"
    ):
        # In Python: SQLite's lower() leaves Á, É, Ő ... untouched.
        key = (
            row["source"],
            *(_fold(row[c]) for c in ("title", "company", "location")),
        )
        day = date.fromisoformat(row["posted_on"] or row["first_seen"])
        groups[key].append((day, row["id"]))
    marked = 0
    for postings in groups.values():
        canonical_day, canonical_id = None, 0
        for day, posting_id in sorted(postings):
            if canonical_day is None or (day - canonical_day).days > window_days:
                canonical_day, canonical_id = day, posting_id  # a new hiring round
                continue
            conn.execute(
                "UPDATE postings SET duplicate_of = ? WHERE id = ?",
                (canonical_id, posting_id),
            )
            marked += 1
    return marked


def get_posting(conn: sqlite3.Connection, posting_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM postings WHERE id = ?", (posting_id,)).fetchone()


def active_postings(
    conn: sqlite3.Connection, *, seen_since: date, today: date
) -> list[sqlite3.Row]:
    """Postings still worth showing, with their ad (detail_text, detail_structured)."""
    return conn.execute(
        "SELECT p.*, CASE WHEN d.status = 'ok' THEN d.text END AS detail_text,"
        " CASE WHEN d.status = 'ok' THEN d.structured END AS detail_structured"
        " FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.duplicate_of IS NULL AND p.closed_at IS NULL AND p.last_seen >= ?"
        " AND (d.valid_through IS NULL OR d.valid_through >= ?)"
        " ORDER BY p.first_seen DESC, p.id",
        (seen_since.isoformat(), today.isoformat()),
    ).fetchall()


def recent_postings(conn: sqlite3.Connection, *, limit: int = 20) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM postings ORDER BY first_seen DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()


def _card_values(card: JobCard) -> tuple[str | None, ...]:
    return (
        card.url,
        card.title,
        card.company,
        card.location,
        _json(card.categories),
        _json(card.requirements),
        card.experience,
        card.salary,
        _json(card.employment),
        _json(card.tags),
        card.posted_text,
        card.posted_on.isoformat() if card.posted_on else None,
    )


def _fold(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def _json(values: tuple[str, ...]) -> str:
    return json.dumps(list(values), ensure_ascii=False)
