from datetime import date

from job_finder.health import Problem, evaluate, overall_status
from job_finder.sources.base import JobCard, SearchOutcome


def card(n: int) -> JobCard:
    return JobCard(
        source="profession",
        source_id=str(n),
        url=f"https://www.profession.hu/allas/x-{n}",
        title=f"Job {n}",
        company=None,
        location=None,
        categories=(),
        requirements=(),
        experience=None,
        salary=None,
        employment=(),
        tags=(),
        posted_text=None,
        posted_on=date(2026, 10, 17),
    )


def outcome(
    keyword: str,
    cards: int = 0,
    *,
    parse_errors: int = 0,
    no_results: bool = False,
    error: str | None = None,
    pages: int = 1,
) -> SearchOutcome:
    return SearchOutcome(
        "profession",
        keyword,
        pages,
        [card(i) for i in range(cards)],
        parse_errors,
        no_results=no_results,
        error=error,
    )


def test_healthy_run_has_no_problems():
    problems = evaluate([outcome("a", 20), outcome("b", 3)], {}, planned=2)
    assert problems == []
    assert overall_status(problems) == "ok"


def test_no_saved_searches():
    assert evaluate([], {}, planned=0) == [
        Problem(
            "failed",
            'No saved searches. Add one with: job-finder search add "<keyword>"',
        )
    ]


def test_blocked_source():
    outs = [outcome("a", error="blocked (HTTP 403)")]
    assert Problem(
        "failed",
        "profession refused requests (HTTP 403); stopped querying it for this run.",
    ) in evaluate(outs, {"profession": 403}, planned=1)


def test_blocked_source_error_is_not_repeated_as_a_warning():
    outs = [
        outcome("a", error="blocked (HTTP 403)"),
        outcome("b", error="skipped: source blocked earlier in this run", pages=0),
    ]
    assert [p.level for p in evaluate(outs, {"profession": 403}, planned=2)] == [
        "failed"
    ]


def test_zero_cards_everywhere_means_layout_changed():
    outs = [outcome("a"), outcome("b"), outcome("c", no_results=True)]
    assert evaluate(outs, {}, planned=3) == [
        Problem(
            "failed",
            "0 jobs parsed from 2 searches - the site layout may have changed.",
        )
    ]


def test_all_searches_no_results_is_warning_not_failure():
    outs = [outcome("a", no_results=True), outcome("b", no_results=True)]
    assert evaluate(outs, {}, planned=2) == [
        Problem("warning", "All 2 searches returned no results.")
    ]


def test_parse_error_rate_above_limit():
    outs = [outcome("a", 7, parse_errors=3)]  # 30 %
    assert evaluate(outs, {}, planned=1) == [
        Problem(
            "failed", "30% of job cards failed to parse - the parser needs updating."
        )
    ]


def test_parse_error_rate_at_limit_is_fine():
    assert (
        evaluate([outcome("a", 8, parse_errors=2)], {}, planned=1) == []
    )  # exactly 20 %


def test_fetch_error_is_a_warning():
    outs = [outcome("a", 20), outcome("b", 20, error="https://x: HTTP 503")]
    assert evaluate(outs, {}, planned=2) == [
        Problem("warning", "'b': https://x: HTTP 503")
    ]


def test_one_empty_page_while_others_had_cards():
    outs = [outcome("a", 20), outcome("b", 0)]
    assert evaluate(outs, {}, planned=2) == [
        Problem("warning", "'b': page loaded but no job cards found.")
    ]


def test_overall_status_precedence():
    assert overall_status([Problem("warning", "w"), Problem("failed", "f")]) == "failed"
    assert overall_status([Problem("warning", "w")]) == "warning"
