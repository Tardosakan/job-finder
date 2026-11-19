from datetime import UTC, datetime, timedelta, timezone

import pytest

from job_finder.costs import CSV_HEADER, cost_message, group_of, usd
from job_finder.db.extractions import log_ai_call
from job_finder.extract.ai import Usage


def test_usd_haiku():
    # 3000 in × $0.10/M + 1000 out × $0.50/M
    assert usd("claude-haiku-5-5", 3000, 1000) == pytest.approx(0.0008)


def test_usd_counts_cache_writes_and_reads():
    # Haiku 5.5: a 1 h cache write is 2x input ($0.20/M), a read 0.1x ($0.01/M).
    assert usd(
        "claude-haiku-5-5", 0, 0, cache_write=1_000_000, cache_read=1_000_000
    ) == pytest.approx(0.21)
    # Opus 5.5 / Sonnet 5.5 read at 0.05x.
    assert usd("claude-opus-5-5", 0, 0, cache_read=1_000_000) == pytest.approx(0.20)
    # The batch discount halves the cache prices too.
    assert usd(
        "claude-haiku-5-5", 0, 0, cache_read=1_000_000, purpose="extract_batch"
    ) == pytest.approx(0.005)


def test_cache_tokens_reach_the_usage_rows_and_the_cost(db):
    from job_finder.db.extractions import usage_rows

    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose="extract",
        model="claude-haiku-5-5",
        prompt_version="v",
        outcome="ok",
        usage=Usage(1000, 100, cache_write_tokens=700, cache_read_tokens=7000),
        at=datetime(2026, 11, 18, 3, 0, tzinfo=UTC),
    )
    [row] = usage_rows(db, since="2026-11-18")
    assert (row["cache_write_tokens"], row["cache_read_tokens"]) == (700, 7000)


def test_unknown_model_counts_at_highest_price():
    assert usd("claude-new-9", 1_000_000, 0) == usd("claude-opus-5-5", 1_000_000, 0)


@pytest.mark.parametrize(
    ("purpose", "group"),
    [
        ("extract", "ads"),
        ("job_read", "ads"),
        ("extract_batch", "ads"),
        ("cv_tailor", "CVs"),
        ("cv_import", "CVs"),
        ("filters_draft", "other"),
    ],
)
def test_group_of(purpose, group):
    assert group_of(purpose) == group


def test_csv_header():
    assert CSV_HEADER == (
        "day",
        "purpose",
        "model",
        "calls",
        "failed",
        "input_tokens",
        "output_tokens",
        "cache_write_tokens",
        "cache_read_tokens",
        "usd",
    )


NOW = datetime(2026, 11, 17, 7, 0, tzinfo=timezone(timedelta(hours=1)))
CREDIT = "HTTP 400: Your credit balance is too low to access the Anthropic API."


def _call(db, at, purpose, model, tokens_in, *, outcome="ok", error=None):
    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose=purpose,
        model=model,
        prompt_version="v",
        outcome=outcome,
        usage=Usage(tokens_in, 0),
        at=at,
        error=error,
    )


def _month(db):
    yesterday = NOW - timedelta(days=1)
    _call(db, yesterday, "extract", "claude-haiku-5-5", 500_000)  # $0.05
    _call(db, yesterday, "cv_tailor", "claude-opus-5-5", 287_500)  # $1.15
    _call(
        db, NOW - timedelta(days=15), "cv_tailor", "claude-opus-5-5", 550_000
    )  # $2.20
    _call(
        db, NOW - timedelta(days=20), "cv_tailor", "claude-opus-5-5", 1_000_000
    )  # Oct


def test_cost_message(db):
    _month(db)
    assert cost_message(db, now=NOW, cap_usd=5.0) == (
        "AI cost yesterday ≈ $1.20 (ads $0.05, CVs $1.15)\n"
        "This month ≈ $3.40 (CV work ≈ $3.35 of the $5.00 cap)"
    )


def test_credit_failures_add_a_warning(db):
    _month(db)
    for hours in (2, 20):
        at = NOW - timedelta(hours=hours)
        _call(db, at, "cv_tailor", "claude-opus-5-5", 0, outcome="error", error=CREDIT)
    _call(
        db,
        NOW - timedelta(hours=30),
        "extract",
        "claude-haiku-5-5",
        0,
        outcome="error",
        error=CREDIT,
    )  # older than 24 h
    _call(
        db,
        NOW - timedelta(hours=1),
        "extract",
        "claude-haiku-5-5",
        0,
        outcome="error",
        error="HTTP 529: Overloaded",
    )  # not credit
    message = cost_message(db, now=NOW, cap_usd=5.0)
    assert message is not None
    assert message.endswith(
        "This month ≈ $3.40 (CV work ≈ $3.35 of the $5.00 cap)\n"
        "⚠ AI credit empty: 2 calls failed in the last 24 h. "
        "Top up at console.anthropic.com → Billing."
    )


def test_no_calls_no_cost_message(db):
    _call(db, NOW - timedelta(days=3), "extract", "claude-haiku-5-5", 1000)
    assert cost_message(db, now=NOW, cap_usd=5.0) is None


def test_batch_purpose_costs_half():
    assert usd("claude-haiku-5-5", 1_000_000, 0, purpose="extract_batch") == (
        pytest.approx(0.05)
    )
    assert usd("claude-haiku-5-5", 1_000_000, 0, purpose="extract") == (
        pytest.approx(0.10)
    )


def test_cost_message_counts_batch_reads_at_half(db):
    _call(db, NOW - timedelta(days=1), "extract_batch", "claude-haiku-5-5", 1_000_000)
    assert cost_message(db, now=NOW, cap_usd=5.0) == (
        "AI cost yesterday ≈ $0.05 (ads $0.05)\n"
        "This month ≈ $0.05 (CV work ≈ $0.00 of the $5.00 cap)"
    )


def _credit_at(db, at: datetime) -> None:
    _call(db, at, "extract", "claude-haiku-5-5", 0, outcome="error", error=CREDIT)


def test_credit_window_across_the_autumn_change(db):
    from job_finder.db.extractions import credit_failures

    now = datetime(2026, 10, 25, 7, 0, tzinfo=timezone(timedelta(hours=1)))
    summer = timezone(timedelta(hours=2))
    _credit_at(db, datetime(2026, 10, 24, 8, 30, tzinfo=summer))  # 23.5 h before
    _credit_at(db, datetime(2026, 10, 24, 7, 30, tzinfo=summer))  # 24.5 h before
    assert credit_failures(db, since=now - timedelta(hours=24)) == 1


def test_credit_window_across_the_spring_change(db):
    from job_finder.db.extractions import credit_failures

    now = datetime(2026, 3, 29, 7, 0, tzinfo=timezone(timedelta(hours=2)))
    winter = timezone(timedelta(hours=1))
    _credit_at(db, datetime(2026, 3, 28, 6, 30, tzinfo=winter))  # 23.5 h before
    _credit_at(db, datetime(2026, 3, 28, 5, 30, tzinfo=winter))  # 24.5 h before
    assert credit_failures(db, since=now - timedelta(hours=24)) == 1


def test_cost_message_names_other_failures(db):
    yesterday = NOW - timedelta(days=1)
    for _ in range(3):
        _call(
            db,
            yesterday,
            "extract",
            "claude-haiku-5-5",
            0,
            outcome="error",
            error="HTTP 529: Overloaded",
        )
    message = cost_message(db, now=NOW, cap_usd=5.0)
    assert message is not None
    assert "3 AI calls failed yesterday (not for credit)" in message
    assert "credit empty" not in message
