from datetime import datetime

from factories import card

from job_finder.enrich import DetailStats, ExtractStats
from job_finder.health import Problem, evaluate, evaluate_enrich, overall_status
from job_finder.sources.base import Application, SearchOutcome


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


def test_applications_count_as_a_result():
    confirmation = Application("a@example.com", "T", "C", datetime(2026, 10, 16))
    email = SearchOutcome("email", "x", 1, [], 0, applications=(confirmation,))
    assert evaluate([email], {}, planned=1) == []


def test_confirmation_beside_an_alert_is_not_an_empty_page():
    confirmation = Application("a@example.com", "T", "C", datetime(2026, 10, 16))
    email = SearchOutcome("email", "x", 1, [], 0, applications=(confirmation,))
    assert evaluate([outcome("a", 3), email], {}, planned=2) == []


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


def test_every_search_failing_to_fetch_is_a_failure():
    outs = [
        outcome("a", error="x: ConnectError"),
        outcome("b", error="y: ConnectError"),
    ]
    problems = evaluate(outs, {}, planned=2)
    assert problems[0] == Problem(
        "failed", "All 2 searches failed to fetch - check the network or the site."
    )
    assert overall_status(problems) == "failed"


# --- enrich step (ad pages + AI facts) ---


def test_healthy_enrich_has_no_problems():
    details = DetailStats(fetched=10, failed=1)
    assert evaluate_enrich(details, ExtractStats(extracted=10), ai_enabled=True) == []


def test_blocked_ad_pages_fail():
    details = DetailStats(fetched=2, blocked={"profession": 429})
    assert evaluate_enrich(details, ExtractStats(extracted=2), ai_enabled=True) == [
        Problem(
            "failed",
            "profession refused ad pages (HTTP 429); stopped fetching ads for this run.",
        )
    ]


def test_many_unreadable_ad_pages_fail():
    details = DetailStats(fetched=6, failed=4)
    assert evaluate_enrich(details, ExtractStats(extracted=6), ai_enabled=True) == [
        Problem(
            "failed",
            "40% of ad pages could not be read - the ad page parser may need updating.",
        )
    ]


def test_few_unreadable_ad_pages_are_fine():
    # 2 of 2 failed is 100%, but fewer than 3 failures is not a pattern yet.
    details = DetailStats(fetched=0, failed=2)
    assert evaluate_enrich(details, None, ai_enabled=False) == []


def test_missing_key_is_warning():
    assert evaluate_enrich(DetailStats(fetched=3), None, ai_enabled=False) == [
        Problem(
            "warning",
            "ANTHROPIC_API_KEY is not set - ads are not read by AI;"
            " ranking uses card fields only.",
        )
    ]


def test_stopped_extraction_fails_without_ratio_warning():
    stats = ExtractStats(errors=1, stopped="API key rejected (HTTP 401)")
    assert evaluate_enrich(DetailStats(fetched=3), stats, ai_enabled=True) == [
        Problem("failed", "AI extraction stopped: API key rejected (HTTP 401)")
    ]


def test_mostly_failed_extraction_warns():
    stats = ExtractStats(extracted=2, failed=2, errors=1)
    assert evaluate_enrich(DetailStats(fetched=5), stats, ai_enabled=True) == [
        Problem("warning", "AI extraction failed for 3 of 5 ads.")
    ]
