"""Turn a run's numbers into problems, so a broken scraper never looks like a quiet morning."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from job_finder.sources.base import SearchOutcome

Status = Literal["ok", "warning", "failed"]

# Share of cards that may fail to parse before the run counts as failed.
PARSE_ERROR_LIMIT = 0.2


@dataclass(frozen=True)
class Problem:
    level: Literal["warning", "failed"]
    message: str


def evaluate(
    outcomes: Sequence[SearchOutcome], blocked: Mapping[str, int], *, planned: int
) -> list[Problem]:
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

    if usable and all(o.error for o in usable):
        problems.append(
            Problem(
                "failed",
                f"All {len(usable)} searches failed to fetch - check the network or the site.",
            )
        )
    if fetched and all(not o.cards for o in fetched):
        problems.append(
            Problem(
                "failed",
                f"0 jobs parsed from {len(fetched)} searches - the site layout may have changed.",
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
    if any(o.cards for o in fetched):
        problems.extend(
            Problem("warning", f"'{o.keyword}': page loaded but no job cards found.")
            for o in fetched
            if not o.cards
        )
    return problems


def overall_status(problems: Sequence[Problem]) -> Status:
    if any(p.level == "failed" for p in problems):
        return "failed"
    if problems:
        return "warning"
    return "ok"
