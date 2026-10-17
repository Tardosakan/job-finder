"""Storing job cards without duplicates."""

import json
import sqlite3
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


def _json(values: tuple[str, ...]) -> str:
    return json.dumps(list(values), ensure_ascii=False)
