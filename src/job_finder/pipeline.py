"""One collection run: every saved search, stored, logged and health-checked."""

import logging
import sqlite3
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from operator import itemgetter

from job_finder.applied import record_applications
from job_finder.db.jobs import record_keywords
from job_finder.db.postings import upsert_cards
from job_finder.db.requests import checkpoint_wal
from job_finder.db.runs import finish_run, record_search, record_sources, start_run
from job_finder.db.searches import job_sites, planned_searches
from job_finder.health import (
    Problem,
    evaluate,
    off_sources_problem,
    overall_status,
    quiet_boards,
)
from job_finder.sources.base import Collector, JobCard, SearchOutcome, Source, Terms
from job_finder.sources.keyword import search_each
from job_finder.sources.places import DEFAULT_RULE, PlaceRule, keep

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
    applied: int = 0  # liked jobs a confirmation email marked applied


def run_collect(
    conn: sqlite3.Connection,
    sources: Mapping[str, Collector | Source],
    *,
    now: Callable[[], datetime],
    off: Collection[str] = (),
    terms: Mapping[str, tuple[str, Terms]] = {},
    rules: Sequence[PlaceRule] = (DEFAULT_RULE,),
    owners: Mapping[str, str] = {},
    notes: Sequence[Problem] = (),
) -> RunReport:
    """Run every enabled saved search, then every collector without searches (inboxes).

    Searches of a source in `off` are left out. `terms`: name -> (display name, terms),
    recorded in run_sources for each source that ran. `rules`: every profile's place
    rule; a card no rule keeps is never stored (counted in run_searches.cards_outside).
    `owners`: email address -> profile name, for application confirmations. `notes`:
    problems the caller found before the run (the night's pace), stored with the run's.
    """
    run_id = start_run(conn, started_at=now())
    outcomes: list[SearchOutcome] = []
    blocked: dict[str, int] = {}
    new = seen = applied = 0
    handled: set[tuple[str, str]] = set()  # a job found by two keywords counts once
    try:
        everything = planned_searches(conn, job_sites(sources))
        plan = [p for p in everything if p[0] not in off]
        left_out = Counter(p[0] for p in everything if p[0] in off)
        unsearched = [n for n, s in sources.items() if not _searched(s)]
        empty_ok = {n for n, s in sources.items() if getattr(s, "empty_ok", False)}
        ran = {p[0] for p in plan if p[0] in sources} | set(unsearched)
        record_sources(
            conn, run_id, [(n, *terms[n]) for n in sorted(ran) if n in terms]
        )
        conn.commit()
        planned = len(plan) + len(unsearched)
        for outcome in _collect_all(sources, plan, unsearched):
            if outcome.blocked is not None:
                blocked[outcome.source] = outcome.blocked
            fresh = [c for c in outcome.cards if (c.source, c.source_id) not in handled]
            handled.update((c.source, c.source_id) for c in fresh)
            kept, unclear = _inside(fresh, rules)
            result = upsert_cards(
                conn, kept, seen_on=now().date(), run_id=run_id, unclear=unclear
            )
            new, seen = new + result.new, seen + result.seen
            # Every card the keyword found, also one an earlier keyword already stored:
            # an ad is "your job" when one of your jobs' keywords found it.
            record_keywords(
                conn,
                outcome.source,
                outcome.keyword,
                [c.source_id for c in outcome.cards if c.source == outcome.source],
            )
            outside = len(fresh) - len(kept)
            record_search(conn, run_id, outcome, cards_outside=outside)
            marked = record_applications(conn, outcome.applications, owners)
            applied += marked
            conn.commit()  # keep finished searches even if a later one crashes
            if marked:
                checkpoint_wal(conn)  # the sent CVs' PDFs leave no copy in the WAL
            outcomes.append(outcome)
            log.info(
                "%s %r: %d pages, %d cards, %d outside, %d new",
                outcome.source,
                outcome.keyword,
                outcome.pages_fetched,
                len(outcome.cards),
                outside,
                result.new,
            )
        # "No saved searches" would mislead when the searches exist but their source is off.
        problems = (
            evaluate(outcomes, blocked, planned=planned, empty_ok=empty_ok)
            if planned or not left_out
            else []
        )
        read = {(o.source, o.keyword) for o in outcomes if o.source in empty_ok}
        problems += quiet_boards(conn, now().date(), read)
        off_problem = off_sources_problem(left_out, planned=planned)
        if off_problem is not None:
            problems.append(off_problem)
        problems += notes
    except Exception as exc:
        conn.rollback()
        finish_run(
            conn,
            run_id,
            finished_at=now(),
            status="failed",
            new=new,
            seen=seen,
            problems=[
                Problem(
                    "failed",
                    f"Run crashed: {type(exc).__name__}: {exc}",
                    key="crashed",
                    values={"error": f"{type(exc).__name__}: {exc}"},
                )
            ],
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
    return RunReport(run_id, status, outcomes, new, seen, blocked, problems, applied)


def _inside(
    cards: Sequence[JobCard], rules: Sequence[PlaceRule]
) -> tuple[list[JobCard], set[tuple[str, str]]]:
    """The cards some profile wants, and which of them have no clear region."""
    kept: list[JobCard] = []
    unclear: set[tuple[str, str]] = set()
    for card in cards:
        inside, marked = keep(card.place, rules)
        if inside:
            kept.append(card)
        if marked:
            unclear.add((card.source, card.source_id))
    return kept, unclear


def _searched(source: Collector | Source) -> bool:
    return getattr(source, "searched", True)


def _collect_all(
    sources: Mapping[str, Collector | Source],
    plan: Sequence[tuple[str, str, int]],
    unsearched: Sequence[str],
) -> Iterator[SearchOutcome]:
    """Each source's searches, in plan order, then each collector without searches.

    Searched sources go first: their cards are richer, and a job found twice in one run
    is stored from the first card only.
    """
    groups = [
        (name, [(keyword, max_pages) for _, keyword, max_pages in rows])
        for name, rows in groupby(plan, key=itemgetter(0))
    ]
    for source_name, searches in groups + [(name, []) for name in unsearched]:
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
