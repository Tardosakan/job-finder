"""The per-run log that feeds the health check and `job-finder runs`."""

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from job_finder.health import Problem
from job_finder.sources.base import SearchOutcome


def start_run(conn: sqlite3.Connection, *, started_at: datetime) -> int:
    cursor = conn.execute(
        "INSERT INTO runs (started_at, status) VALUES (?, 'running')",
        (started_at.isoformat(timespec="seconds"),),
    )
    conn.commit()
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def record_search(
    conn: sqlite3.Connection, run_id: int, outcome: SearchOutcome
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO run_searches (run_id, source, keyword, pages_fetched,"
        " cards_parsed, parse_errors, no_results, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            outcome.source,
            outcome.keyword,
            outcome.pages_fetched,
            len(outcome.cards),
            outcome.parse_errors,
            int(outcome.no_results),
            outcome.error,
        ),
    )


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    finished_at: datetime,
    status: str,
    new: int,
    seen: int,
    problems: Sequence[Problem],
) -> None:
    conn.execute(
        "UPDATE runs SET finished_at = ?, status = ?, new_postings = ?, seen_postings = ?,"
        " problems = ? WHERE id = ?",
        (
            finished_at.isoformat(timespec="seconds"),
            status,
            new,
            seen,
            json.dumps([asdict(p) for p in problems], ensure_ascii=False),
            run_id,
        ),
    )
    conn.commit()


def recent_runs(conn: sqlite3.Connection, *, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
