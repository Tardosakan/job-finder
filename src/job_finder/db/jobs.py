"""The jobs each account picked from the built-in list (My searches), and the keywords
that found each posting. Web-safe: plain SQL and the list."""

import sqlite3
from collections.abc import Iterable, Sequence
from datetime import datetime

from job_finder.db.searches import normalise_keyword
from job_finder.jobs import load_jobs

MAX_ACCOUNT_JOBS = 15


def picked_jobs(conn: sqlite3.Connection, profile_id: int) -> list[str]:
    """The account's job ids in the order they were added; ids no longer in the list
    are left out."""
    known = load_jobs()
    rows = conn.execute(
        "SELECT job_id FROM account_jobs WHERE profile_id = ? ORDER BY added_at, rowid",
        (profile_id,),
    ).fetchall()
    return [r[0] for r in rows if r[0] in known]


def add_job(conn: sqlite3.Connection, profile_id: int, job_id: str) -> None:
    """Adds one job. ValueError("unknown") for an id not in the list, ("duplicate")
    for one already picked, ("full") past MAX_ACCOUNT_JOBS."""
    if job_id not in load_jobs():
        raise ValueError("unknown")
    # The write lock before the count: two adds at once (two phones) can't both see
    # MAX_ACCOUNT_JOBS - 1 and both insert. The caller's `with conn:` commits.
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    mine = picked_jobs(conn, profile_id)
    if job_id in mine:
        raise ValueError("duplicate")
    if len(mine) >= MAX_ACCOUNT_JOBS:
        raise ValueError("full")
    conn.execute(
        "INSERT INTO account_jobs (profile_id, job_id, added_at) VALUES (?, ?, ?)",
        (profile_id, job_id, _now()),
    )


def remove_job(conn: sqlite3.Connection, profile_id: int, job_id: str) -> bool:
    """False when the account hasn't picked that job."""
    return (
        conn.execute(
            "DELETE FROM account_jobs WHERE profile_id = ? AND job_id = ?",
            (profile_id, job_id),
        ).rowcount
        > 0
    )


def set_jobs(conn: sqlite3.Connection, profile_id: int, ids: Sequence[str]) -> None:
    """Replaces the account's jobs with `ids` (unknown ones and repeats left out, at
    most MAX_ACCOUNT_JOBS)."""
    known = load_jobs()
    keep = [i for i in dict.fromkeys(ids) if i in known][:MAX_ACCOUNT_JOBS]
    conn.execute("DELETE FROM account_jobs WHERE profile_id = ?", (profile_id,))
    for job_id in keep:
        add_job(conn, profile_id, job_id)


def all_picked_jobs(conn: sqlite3.Connection) -> set[str]:
    """Every job any account picked: what the morning run searches for."""
    known = load_jobs()
    return {
        r[0] for r in conn.execute("SELECT job_id FROM account_jobs") if r[0] in known
    }


def record_keywords(
    conn: sqlite3.Connection,
    source: str,
    keyword: str,
    source_ids: Iterable[str],
) -> None:
    """Remembers that `keyword` found these postings (only those stored)."""
    word = normalise_keyword(keyword)
    conn.executemany(
        "INSERT OR IGNORE INTO posting_keywords (posting_id, keyword)"
        " SELECT id, ? FROM postings WHERE source = ? AND source_id = ?",
        [(word, source, sid) for sid in source_ids],
    )


def posting_keywords(
    conn: sqlite3.Connection, posting_ids: Iterable[int]
) -> dict[int, frozenset[str]]:
    """The keywords that found each of these postings (only postings with some)."""
    ids = list(posting_ids)
    found: dict[int, set[str]] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        marks = ",".join("?" * len(chunk))
        for posting_id, keyword in conn.execute(
            f"SELECT posting_id, keyword FROM posting_keywords WHERE posting_id IN ({marks})",
            chunk,
        ):
            found.setdefault(posting_id, set()).add(keyword)
    return {k: frozenset(v) for k, v in found.items()}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")
