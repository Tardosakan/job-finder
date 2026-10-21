"""The per-run log that feeds the health check and `job-finder runs`."""

import json
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from datetime import datetime

from job_finder.health import Problem, overall_status
from job_finder.sources.base import SearchOutcome, Terms


def start_run(conn: sqlite3.Connection, *, started_at: datetime) -> int:
    cursor = conn.execute(
        "INSERT INTO runs (started_at, status) VALUES (?, 'running')",
        (started_at.isoformat(timespec="seconds"),),
    )
    conn.commit()
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def record_search(
    conn: sqlite3.Connection,
    run_id: int,
    outcome: SearchOutcome,
    *,
    cards_outside: int = 0,  # dropped by the place filter, so never stored
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO run_searches (run_id, source, keyword, pages_fetched,"
        " cards_parsed, parse_errors, no_results, error, cards_outside)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            outcome.source,
            outcome.keyword,
            outcome.pages_fetched,
            len(outcome.cards),
            outcome.parse_errors,
            int(outcome.no_results),
            outcome.error,
            cards_outside,
        ),
    )


def record_sources(
    conn: sqlite3.Connection, run_id: int, rows: Iterable[tuple[str, str, Terms]]
) -> None:
    """Which adapters ran in this run, under which terms status: (name, display name, terms)."""
    conn.executemany(
        "INSERT OR REPLACE INTO run_sources (run_id, source, display_name, terms_status,"
        " forbidden) VALUES (?, ?, ?, ?, ?)",
        [(run_id, name, shown, t.status, int(t.forbidden)) for name, shown, t in rows],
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
    """The newest runs, each with `cards_outside`: jobs the place filter dropped."""
    return conn.execute(
        "SELECT r.*, (SELECT COALESCE(SUM(s.cards_outside), 0) FROM run_searches s"
        " WHERE s.run_id = r.id) AS cards_outside FROM runs r ORDER BY r.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def running_runs(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Runs not finished: still going, or crashed without a word."""
    return conn.execute(
        "SELECT id, started_at FROM runs WHERE status = 'running'"
    ).fetchall()


_SEVERITY = {"running": 0, "ok": 0, "warning": 1, "failed": 2}


def record_enrich(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    finished_at: datetime,
    ads_fetched: int,
    ads_failed: int,
    facts_extracted: int,
    facts_failed: int,
    problems: Sequence[Problem],
) -> str:
    """Add the enrich step to a run; returns the run's status, never better than before."""
    row = conn.execute(
        "SELECT status, problems FROM runs WHERE id = ?", (run_id,)
    ).fetchone()
    status = max(row["status"], overall_status(problems), key=_SEVERITY.__getitem__)
    if status == "running":
        status = "ok"
    all_problems = json.loads(row["problems"]) + [asdict(p) for p in problems]
    conn.execute(
        "UPDATE runs SET finished_at = ?, status = ?, problems = ?, ads_fetched = ?,"
        " ads_failed = ?, facts_extracted = ?, facts_failed = ? WHERE id = ?",
        (
            finished_at.isoformat(timespec="seconds"),
            status,
            json.dumps(all_problems, ensure_ascii=False),
            ads_fetched,
            ads_failed,
            facts_extracted,
            facts_failed,
            run_id,
        ),
    )
    conn.commit()
    return status
