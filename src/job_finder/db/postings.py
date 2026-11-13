"""Storing job cards without duplicates."""

import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from job_finder.sources.base import JobCard


@dataclass(frozen=True)
class UpsertResult:
    new: int
    seen: int


_CARD_COLUMNS = (
    "url, title, company, location, categories, requirements, experience,"
    " salary, employment, tags, posted_text, posted_on, posted_on_guessed"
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
                " employment = ?, tags = ?, posted_text = ?, posted_on = ?,"
                " posted_on_guessed = ?, last_seen = ?,"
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
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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


# Both postings of a cross-source pair must have been seen this recently.
LIVE_DAYS = 7
# Left out when comparing company names; one name's words must start the other's.
_LEGAL_FORMS = {"kft", "zrt", "nyrt", "bt", "ltd", "gmbh", "inc", "llc", "plc", "sa"}
_COUNTRY_WORDS = {"hungary", "magyarország"}
_REMOTE_WORDS = ("remote", "távmunka", "home office")


def mark_duplicates(
    conn: sqlite3.Connection, *, today: date, live_days: int = LIVE_DAYS
) -> int:
    """Same-site reposts (mark_reposts), then the same job on two sources.

    A cross-source pair is the same company (legal forms aside), the same title and
    an overlapping place, both seen in the last `live_days` days. The posting with a
    feed's full text (a company's own job board) is canonical, else the first seen.
    An English title against a Hungarian one is not matched: seen twice, not merged.
    Returns how many postings changed.
    """
    since = today - timedelta(days=live_days)
    return mark_reposts(conn) + _mark_cross_source(conn, since=since)


def _mark_cross_source(conn: sqlite3.Connection, *, since: date) -> int:
    by_title: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in conn.execute(
        "SELECT id, source, title, company, location, first_seen,"
        " feed_text IS NOT NULL AS has_feed FROM postings"
        " WHERE owner_id IS NULL AND duplicate_of IS NULL AND closed_at IS NULL"
        " AND company IS NOT NULL"
        " AND last_seen >= ?",
        (since.isoformat(),),
    ):
        by_title[_fold(row["title"])].append(row)
    marked = 0
    for group in by_title.values():
        if len({row["source"] for row in group}) < 2:
            continue
        group.sort(key=lambda r: (not r["has_feed"], r["first_seen"], r["id"]))
        canonicals: list[sqlite3.Row] = []
        for row in group:
            match = next(
                (
                    c
                    for c in canonicals
                    if c["source"] != row["source"]
                    and _same_company(c["company"], row["company"])
                    and _places_overlap(c["location"], row["location"])
                ),
                None,
            )
            if match is None:
                canonicals.append(row)
                continue
            # Its own same-site reposts move along with it.
            conn.execute(
                "UPDATE postings SET duplicate_of = ? WHERE id = ? OR duplicate_of = ?",
                (match["id"], row["id"], row["id"]),
            )
            marked += 1
    return marked


def _company_words(name: str) -> list[str]:
    return [
        w
        for w in re.findall(r"\w+", name.casefold())
        if w not in _LEGAL_FORMS and w not in _COUNTRY_WORDS
    ]


def _same_company(one: str, other: str) -> bool:
    a, b = _company_words(one), _company_words(other)
    short, long = sorted((a, b), key=len)
    return bool(short) and long[: len(short)] == short


def _settlement(location: str | None) -> str | None:
    """The place's first word ("budapest"), "remote", or None when unknown."""
    folded = _fold(location)
    if any(word in folded for word in _REMOTE_WORDS):
        return "remote"
    first = re.search(r"[^\W\d_]+", folded)
    return first.group() if first else None


def _places_overlap(one: str | None, other: str | None) -> bool:
    a, b = _settlement(one), _settlement(other)
    return a is None or b is None or "remote" in (a, b) or a == b


def mark_reposts(conn: sqlite3.Connection, *, window_days: int = 3) -> int:
    """Point same-site reposts (same title, company, place, close dates) at one posting.

    The first one is kept until it is closed or drops out of the searches; then the
    newest repost takes its place. Returns how many postings changed.
    """
    groups: dict[tuple[str, ...], list[tuple[date, int]]] = defaultdict(list)
    for row in conn.execute(
        "SELECT id, source, title, company, location, posted_on, first_seen FROM postings"
        " WHERE owner_id IS NULL AND duplicate_of IS NULL AND company IS NOT NULL"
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
        "SELECT id, source, closed_at, last_seen FROM postings c WHERE EXISTS ("
        " SELECT 1 FROM postings d WHERE d.duplicate_of = c.id)"
    ).fetchall():
        newest = conn.execute(
            "SELECT id, source, last_seen FROM postings"
            " WHERE duplicate_of = ? AND closed_at IS NULL"
            " ORDER BY last_seen DESC, coalesce(posted_on, first_seen) DESC, id DESC",
            (original["id"],),
        ).fetchone()
        if newest is None:
            continue
        # Another site's copy takes over only when the original has been gone a while:
        # one failed read of a board must not hand its job to a site.
        behind = date.fromisoformat(newest["last_seen"]) - date.fromisoformat(
            original["last_seen"]
        )
        patience = 0 if newest["source"] == original["source"] else LIVE_DAYS
        if original["closed_at"] is None and behind.days <= patience:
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
        " CASE WHEN d.status = 'ok' THEN d.structured END AS detail_structured,"
        " CASE WHEN d.status = 'ok' THEN d.posted_on END AS detail_posted_on"
        " FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        " WHERE p.owner_id IS NULL AND p.duplicate_of IS NULL AND p.closed_at IS NULL"
        " AND p.last_seen >= ?"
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
        " CASE WHEN d.status = 'ok' THEN d.structured END AS detail_structured,"
        " CASE WHEN d.status = 'ok' THEN d.posted_on END AS detail_posted_on"
        " FROM postings p LEFT JOIN posting_details d ON d.posting_id = p.id"
        f" WHERE p.id IN ({marks})",
        tuple(posting_ids),
    ).fetchall()


def recent_postings(conn: sqlite3.Connection, *, limit: int = 20) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM postings WHERE owner_id IS NULL"
        " ORDER BY first_seen DESC, id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def _card_values(card: JobCard) -> tuple[str | int | None, ...]:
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
        int(card.posted_on_guessed),
    )


def _fold(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


def _json(values: tuple[str, ...]) -> str:
    return json.dumps(list(values), ensure_ascii=False)
