"""Turn a run's numbers into problems, so a broken scraper never looks like a quiet morning."""

import sqlite3
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Literal

from job_finder.sources.base import SearchOutcome

if TYPE_CHECKING:  # enrich imports this module at run time
    from job_finder.enrich import DetailStats, ExtractStats

Status = Literal["ok", "warning", "failed"]

# Share of cards that may fail to parse before the run counts as failed.
PARSE_ERROR_LIMIT = 0.2
# Fewer unreadable ad pages than this in one run is not yet a pattern.
MIN_AD_FAILURES = 3
# Share of ads the AI could not read before the run warns.
EXTRACT_FAILURE_LIMIT = 0.5


@dataclass(frozen=True)
class Problem:
    level: Literal["warning", "failed"]
    message: str


def evaluate(
    outcomes: Sequence[SearchOutcome],
    blocked: Mapping[str, int],
    *,
    planned: int,
    empty_ok: Collection[str] = (),
) -> list[Problem]:
    """empty_ok: sources whose outcome may hold no jobs (a job board between hirings);
    their silence is judged over days by quiet_boards(), not by one run."""
    if planned == 0:
        return [
            Problem(
                "failed",
                'No saved searches. Add one with: job-finder search add "<keyword>"',
            )
        ]
    problems = [
        Problem(
            "failed",
            f"{source} refused requests (HTTP {code}); stopped querying it for this run.",
        )
        for source, code in blocked.items()
    ]
    # Outcomes of a blocked source are already explained by the problem above.
    usable = [o for o in outcomes if o.source not in blocked]
    fetched = [o for o in usable if not o.no_results and o.error is None]
    pages = [o for o in fetched if o.source not in empty_ok]

    if usable and all(o.error for o in usable):
        problems.append(
            Problem(
                "failed",
                f"All {len(usable)} searches failed to fetch - check the network or the site.",
            )
        )
    if pages and all(not o.cards and not o.applications for o in pages):
        problems.append(
            Problem(
                "failed",
                f"0 jobs parsed from {len(pages)} searches - the site layout may have changed.",
            )
        )
    if outcomes and all(o.no_results for o in outcomes):
        problems.append(
            Problem("warning", f"All {len(outcomes)} searches returned no results.")
        )

    cards = sum(len(o.cards) for o in usable)
    errors = sum(o.parse_errors for o in usable)
    if cards + errors and errors / (cards + errors) > PARSE_ERROR_LIMIT:
        problems.append(
            Problem(
                "failed",
                f"{round(100 * errors / (cards + errors))}% of job cards failed to parse"
                " - the parser needs updating.",
            )
        )

    problems.extend(
        Problem("warning", f"'{o.keyword}': {o.error}") for o in usable if o.error
    )
    if any(o.cards for o in pages):
        problems.extend(
            Problem("warning", f"'{o.keyword}': page loaded but no job cards found.")
            for o in pages
            if not o.cards and not o.applications
        )
    return problems


def quiet_boards(
    conn: sqlite3.Connection,
    today: date,
    boards: Collection[tuple[str, str]],
    *,
    days: int = 14,
    min_runs: int = 3,
) -> list[Problem]:
    """Of `boards` ((source, keyword) read this run), those with no jobs at all in
    every run of the last `days` days. An unfollowed board is not asked about.

    A company that moved to another ATS often leaves an empty board behind. A board
    followed for less than `days` days, or read fewer than `min_runs` times, is not
    judged yet. Failed requests count neither way.
    """
    if not boards:
        return []
    sources = sorted({source for source, _ in boards})
    since = today - timedelta(days=days)
    first: dict[tuple[str, str], date] = {}
    recent: dict[tuple[str, str], list[int]] = defaultdict(list)
    marks = ", ".join("?" * len(sources))
    for row in conn.execute(
        "SELECT s.source, s.keyword, substr(r.started_at, 1, 10) AS day, s.cards_parsed"
        " FROM run_searches s JOIN runs r ON r.id = s.run_id"
        f" WHERE s.error IS NULL AND s.source IN ({marks}) ORDER BY r.started_at",
        tuple(sources),
    ):
        key, day = (row["source"], row["keyword"]), date.fromisoformat(row["day"])
        if key not in boards:
            continue
        first.setdefault(key, day)
        if day >= since:
            recent[key].append(row["cards_parsed"])
    return [
        Problem(
            "warning",
            f"no jobs on {source}/{board} for {days} days: check the name or unfollow",
        )
        for (source, board), cards in recent.items()
        if first[(source, board)] <= since and len(cards) >= min_runs and not any(cards)
    ]


def off_sources_problem(left_out: Mapping[str, int], *, planned: int) -> Problem | None:
    """What to say about saved searches whose source is off in sources.toml.

    left_out: source name -> how many enabled saved searches it has (none of them ran).
    planned:  how many saved searches did run (their sources are on).

    Called on every collect. Return None when there is nothing worth saying.
    """
    if not left_out or planned > 0:
        return None

    names = ", ".join(sorted(left_out))
    searches = sum(left_out.values())
    return Problem(
        "failed",
        f"No saved search ran: {searches} enabled search(es) belong to sources"
        f" that are off ({names}). Check sources.toml.",
    )


def overall_status(problems: Sequence[Problem]) -> Status:
    if any(p.level == "failed" for p in problems):
        return "failed"
    if problems:
        return "warning"
    return "ok"


def evaluate_enrich(
    details: "DetailStats", extraction: "ExtractStats | None", *, ai_enabled: bool
) -> list[Problem]:
    problems = [
        Problem(
            "failed",
            f"{source} refused ad pages (HTTP {code}); stopped fetching ads for this run.",
        )
        for source, code in details.blocked.items()
    ]
    tried = details.fetched + details.failed
    if details.failed >= MIN_AD_FAILURES and details.failed / tried > PARSE_ERROR_LIMIT:
        problems.append(
            Problem(
                "failed",
                f"{round(100 * details.failed / tried)}% of ad pages could not be read"
                " - the ad page parser may need updating.",
            )
        )
    if not ai_enabled and details.fetched:
        problems.append(
            Problem(
                "warning",
                "ANTHROPIC_API_KEY is not set - ads are not read by AI;"
                " ranking uses card fields only.",
            )
        )
    if extraction is None:
        return problems
    if extraction.stopped:
        # The stop reason already explains every ad that was not read.
        problems.append(
            Problem("failed", f"AI extraction stopped: {extraction.stopped}")
        )
        return problems
    missed = extraction.failed + extraction.errors
    attempted = extraction.extracted + missed
    if missed and missed / attempted > EXTRACT_FAILURE_LIMIT:
        problems.append(
            Problem("warning", f"AI extraction failed for {missed} of {attempted} ads.")
        )
    return problems
