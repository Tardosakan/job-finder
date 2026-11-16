import pytest

from job_finder.costs import CSV_HEADER, group_of, usd


def test_usd_haiku():
    # 3000 in × $0.10/M + 1000 out × $0.50/M
    assert usd("claude-haiku-5-5", 3000, 1000) == pytest.approx(0.0008)


def test_unknown_model_counts_at_highest_price():
    assert usd("claude-new-9", 1_000_000, 0) == usd("claude-opus-5-5", 1_000_000, 0)


@pytest.mark.parametrize(
    ("purpose", "group"),
    [
        ("extract", "ads"),
        ("job_read", "ads"),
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
        "usd",
    )
