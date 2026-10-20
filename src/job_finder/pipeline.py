"""One collection run: every saved search, stored, logged and health-checked."""

import logging
import sqlite3
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from operator import itemgetter

from job_finder.db.postings import upsert_cards
from job_finder.db.runs import finish_run, record_search, start_run
from job_finder.db.searches import planned_searches
from job_finder.health import Problem, evaluate, off_sources_problem, overall_status
from job_finder.sources.base import Collector, SearchOutcome, Source
from job_finder.sources.keyword import search_each

log = logging.getLogger(__name__)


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
    sources: Mapping[str, Collector | Source],
    *,
    now: Callable[[], datetime],
    off: Collection[str] = (),
) -> RunReport:
    """Run every enabled saved search; searches of a source in `off` are left out."""
    run_id = start_run(conn, started_at=now())
    outcomes: list[SearchOutcome] = []
    blocked: dict[str, int] = {}
    new = seen = 0
    handled: set[tuple[str, str]] = set()  # a job found by two keywords counts once
    try:
        everything = planned_searches(conn)
        plan = [p for p in everything if p[0] not in off]
        left_out = Counter(p[0] for p in everything if p[0] in off)
        for outcome in _collect_all(sources, plan):
            if outcome.blocked is not None:
                blocked[outcome.source] = outcome.blocked
            fresh = [c for c in outcome.cards if (c.source, c.source_id) not in handled]
            handled.update((c.source, c.source_id) for c in fresh)
            result = upsert_cards(conn, fresh, seen_on=now().date(), run_id=run_id)
            new, seen = new + result.new, seen + result.seen
            record_search(conn, run_id, outcome)
            conn.commit()  # keep finished searches even if a later one crashes
            outcomes.append(outcome)
            log.info(
                "%s %r: %d pages, %d cards, %d new",
                outcome.source,
                outcome.keyword,
                outcome.pages_fetched,
                len(outcome.cards),
                result.new,
            )
        # "No saved searches" would mislead when the searches exist but their source is off.
        problems = (
            evaluate(outcomes, blocked, planned=len(plan))
            if plan or not left_out
            else []
        )
        off_problem = off_sources_problem(left_out, planned=len(plan))
        if off_problem is not None:
            problems.append(off_problem)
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


def _collect_all(
    sources: Mapping[str, Collector | Source], plan: Sequence[tuple[str, str, int]]
) -> Iterator[SearchOutcome]:
    """Each source's searches, in plan order, from its collector."""
    for source_name, rows in groupby(plan, key=itemgetter(0)):
        searches = [(keyword, max_pages) for _, keyword, max_pages in rows]
        source = sources.get(source_name)
        if source is None:
            for keyword, _ in searches:
                yield SearchOutcome(
                    source_name, keyword, 0, [], 0, error="unknown source"
                )
            continue
        if isinstance(source, Collector):
            outcomes = source.collect(searches)
        else:
            outcomes = search_each(source, searches)
        try:
            yield from outcomes
        except Exception as exc:
            # One broken adapter (a lost mailbox, an API change) must not cost the others.
            log.exception("%s crashed", source_name)
            yield SearchOutcome(
                source_name,
                "*",
                0,
                [],
                0,
                error=f"crashed: {type(exc).__name__}: {exc}",
            )
