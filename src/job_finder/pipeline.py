"""One collection run: every saved search, stored, logged and health-checked."""

import logging
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from job_finder.db.postings import upsert_cards
from job_finder.db.runs import finish_run, record_search, start_run
from job_finder.db.searches import planned_searches
from job_finder.health import Problem, evaluate, overall_status
from job_finder.sources.base import SearchOutcome, Source, SourceBlocked

log = logging.getLogger(__name__)

SKIPPED_BLOCKED = "skipped: source blocked earlier in this run"


@dataclass
class RunReport:
    run_id: int
    status: str
    outcomes: list[SearchOutcome]
    new_postings: int
    seen_postings: int
    blocked: dict[str, int]
    problems: list[Problem]


def run_collect(
    conn: sqlite3.Connection,
    sources: Mapping[str, Source],
    *,
    now: Callable[[], datetime],
) -> RunReport:
    run_id = start_run(conn, started_at=now())
    outcomes: list[SearchOutcome] = []
    blocked: dict[str, int] = {}
    new = seen = 0
    handled: set[tuple[str, str]] = set()  # a job found by two keywords counts once
    try:
        plan = planned_searches(conn)
        for source_name, keyword, max_pages in plan:
            outcome = _search(sources, blocked, source_name, keyword, max_pages)
            fresh = [c for c in outcome.cards if (c.source, c.source_id) not in handled]
            handled.update((c.source, c.source_id) for c in fresh)
            result = upsert_cards(conn, fresh, seen_on=now().date(), run_id=run_id)
            new, seen = new + result.new, seen + result.seen
            record_search(conn, run_id, outcome)
            conn.commit()  # keep finished searches even if a later one crashes
            outcomes.append(outcome)
            log.info(
                "%s %r: %d pages, %d cards, %d new",
                source_name,
                keyword,
                outcome.pages_fetched,
                len(outcome.cards),
                result.new,
            )
        problems = evaluate(outcomes, blocked, planned=len(plan))
    except Exception as exc:
        conn.rollback()
        finish_run(
            conn,
            run_id,
            finished_at=now(),
            status="failed",
            new=new,
            seen=seen,
            problems=[Problem("failed", f"Run crashed: {type(exc).__name__}: {exc}")],
        )
        raise
    status = overall_status(problems)
    finish_run(
        conn,
        run_id,
        finished_at=now(),
        status=status,
        new=new,
        seen=seen,
        problems=problems,
    )
    return RunReport(run_id, status, outcomes, new, seen, blocked, problems)


def _search(
    sources: Mapping[str, Source],
    blocked: dict[str, int],
    source_name: str,
    keyword: str,
    max_pages: int,
) -> SearchOutcome:
    if source_name in blocked:
        return SearchOutcome(source_name, keyword, 0, [], 0, error=SKIPPED_BLOCKED)
    source = sources.get(source_name)
    if source is None:
        return SearchOutcome(source_name, keyword, 0, [], 0, error="unknown source")
    try:
        return source.search(keyword, max_pages)
    except SourceBlocked as exc:
        log.warning("%s blocked us with HTTP %d", source_name, exc.status_code)
        blocked[source_name] = exc.status_code
        if exc.partial is not None:
            return SearchOutcome(
                source_name,
                keyword,
                exc.partial.pages_fetched + 1,  # + the refused request
                exc.partial.cards,
                exc.partial.parse_errors,
                error=f"blocked (HTTP {exc.status_code})",
            )
        return SearchOutcome(
            source_name, keyword, 1, [], 0, error=f"blocked (HTTP {exc.status_code})"
        )
    except Exception as exc:
        # One broken search (odd HTML, a parser bug) must not cost the other searches.
        log.exception("%s %r crashed", source_name, keyword)
        return SearchOutcome(
            source_name,
            keyword,
            0,
            [],
            0,
            error=f"crashed: {type(exc).__name__}: {exc}",
        )
