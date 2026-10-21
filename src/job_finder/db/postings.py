"""Storing job cards without duplicates."""

import json
import sqlite3
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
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
    conn: sqlite3.Connection,
    cards: Iterable[JobCard],
    *,
    seen_on: date,
    run_id: int | None,
    unclear: Collection[tuple[str, str]] = (),
) -> UpsertResult:
    """run_id: the run storing them, kept on new postings only (postings.first_run_id).
    unclear: (source, source_id) of cards the place filter kept without a clear region."""
    unique = {(c.source, c.source_id): c for c in cards}
    new = seen = 0
    for (source, source_id), card in unique.items():
        values = _card_values(card)
        marked = int((source, source_id) in unclear)
        if card.from_alert:
            updated = _fill_gaps(conn, card, seen_on)
        else:
            updated = conn.execute(
                "UPDATE postings SET url = ?, title = ?, company = ?, location = ?,"
                " categories = ?, requirements = ?, experience = ?, salary = ?,"
                " employment = ?, tags = ?, posted_text = ?, posted_on = ?, last_seen = ?,"
                " alert_text = COALESCE(?, alert_text), feed_text = COALESCE(?, feed_text),"
                " place_unclear = ? WHERE source = ? AND source_id = ?",
                (
                    *values,
                    seen_on.isoformat(),
                    card.alert_text,
                    card.feed_text,
                    marked,
                    source,
                    source_id,
                ),
            ).rowcount
        if updated:
            seen += 1
            continue
        conn.execute(
            f"INSERT INTO postings (source, source_id, {_CARD_COLUMNS}, first_seen,"
            " last_seen, first_run_id, alert_text, feed_text, place_unclear)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                source,
                source_id,
                *values,
                seen_on.isoformat(),
                seen_on.isoformat(),
                run_id,
                card.alert_text,
                card.feed_text,
                marked,
            ),
        )
        new += 1
    return UpsertResult(new=new, seen=seen)


# An alert email carries less than the site's own card: it only fills what is empty.
_FILL_COLUMNS = (
    "company",
    "location",
    "experience",
    "salary",
    "posted_text",
    "posted_on",
)
_FILL_LISTS = ("categories", "requirements", "employment", "tags")


def _fill_gaps(conn: sqlite3.Connection, card: JobCard, seen_on: date) -> int:
    values = dict(zip(_CARD_COLUMNS.replace(" ", "").split(","), _card_values(card)))
    sets = [f"{c} = COALESCE({c}, ?)" for c in _FILL_COLUMNS]
    sets += [f"{c} = CASE WHEN {c} = '[]' THEN ? ELSE {c} END" for c in _FILL_LISTS]
    return conn.execute(
        f"UPDATE postings SET {', '.join(sets)}, last_seen = ?,"
        " alert_text = COALESCE(?, alert_text) WHERE source = ? AND source_id = ?",
        (
            *(values[c] for c in _FILL_COLUMNS + _FILL_LISTS),
            seen_on.isoformat(),
            card.alert_text,
            card.source,
            card.source_id,
        ),
    ).rowcount


def mark_reposts(conn: sqlite3.Connection, *, window_days: int = 3) -> int:
    """Point same-site reposts (same title, company, place, close dates) at one posting.

    The first one is kept until it is closed or drops out of the searches; then the
    newest repost takes its place. Returns how many postings changed.
    """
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
    return marked + _promote_reposts(conn)


def _promote_reposts(conn: sqlite3.Connection) -> int:
    """Make the newest live repost canonical when the original is closed or stale.

    A read ad is never fetched again, so an original taken down usually shows up as
    "not seen any more" (last_seen behind its repost's), not as closed.
    """
    promoted = 0
    for original in conn.execute(
        "SELECT id, closed_at, last_seen FROM postings c WHERE EXISTS ("
        " SELECT 1 FROM postings d WHERE d.duplicate_of = c.id)"
    ).fetchall():
        newest = conn.execute(
            "SELECT id, last_seen FROM postings WHERE duplicate_of = ? AND closed_at IS NULL"
            " ORDER BY last_seen DESC, coalesce(posted_on, first_seen) DESC, id DESC",
            (original["id"],),
        ).fetchone()
        if newest is None or (
            original["closed_at"] is None
            and original["last_seen"] >= newest["last_seen"]
        ):
            continue
        conn.execute(
            "UPDATE postings SET duplicate_of = NULL WHERE id = ?", (newest["id"],)
        )
        conn.execute(
            "UPDATE postings SET duplicate_of = ? WHERE id = ? OR duplicate_of = ?",
            (newest["id"], original["id"], original["id"]),
        )
        promoted += 1
    return promoted


def get_posting(conn: sqlite3.Connection, posting_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM postings WHERE id = ?", (posting_id,)).fetchone()


def active_postings(
    conn: sqlite3.Connection,
    *,
    seen_since: date,
    today: date,
    posting_id: int | None = None,
) -> list[sqlite3.Row]:
    """Postings still worth showing, with their ad (detail_text, detail_structured).

    posting_id narrows it to that one posting, if it is still active.
    """
    return conn.execute(
        "SELECT p.*, CASE WHEN d.status = 'ok' THEN d.text END AS detail_text,"
        " CASE WHEN d.status = 'ok' THEN d.structured END AS detail_structured"
        " FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.duplicate_of IS NULL AND p.closed_at IS NULL AND p.last_seen >= ?"
        " AND (d.valid_through IS NULL OR d.valid_through >= ?)"
        " AND (? IS NULL OR p.id = ?)"
        " ORDER BY p.first_seen DESC, p.id",
        (seen_since.isoformat(), today.isoformat(), posting_id, posting_id),
    ).fetchall()


def postings_with_ad(
    conn: sqlite3.Connection, posting_ids: Sequence[int]
) -> list[sqlite3.Row]:
    """These postings, closed or not, with their ad as `active_postings` has it."""
    marks = ", ".join("?" * len(posting_ids))
    return conn.execute(
        "SELECT p.*, CASE WHEN d.status = 'ok' THEN d.text END AS detail_text,"
        " CASE WHEN d.status = 'ok' THEN d.structured END AS detail_structured"
        " FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        f" WHERE p.id IN ({marks})",
        tuple(posting_ids),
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
