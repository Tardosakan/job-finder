import pytest
from factories import ai_facts

from job_finder.pay import convert_pay, weekly_hours_of

# convert_pay(): the author's function (docs/plan-pay-period.md, Task 2).


@pytest.mark.parametrize(
    ("low", "source", "target", "hours", "expected"),
    [
        (2200, "hour", "week", 20, 44_000),
        (2200, "hour", "month", 20, 194_000),  # 193 600
        (2200, "hour", "year", 20, 2_323_000),  # 2 323 200
        (600_000, "month", "hour", 40, 3_410),  # 3 409.09, nearest 10
        (600_000, "month", "week", 40, 136_000),  # 136 363.6
        (600_000, "month", "year", None, 7_200_000),  # no hours needed
        (7_200_000, "year", "month", None, 600_000),
        (44_000, "week", "month", None, 194_000),  # 193 600
        (880, "month", "hour", 40, 10),  # 5: halves up to 10
        (2200, "month", "week", None, 1_000),  # 500: halves up to 1 000
    ],
)
def test_convert_pay(low, source, target, hours, expected):
    assert convert_pay(low, low, source, target, hours) == (expected, expected)


def test_convert_pay_range_converts_both_ends():
    assert convert_pay(2200, 2600, "hour", "month", 40) == (387_000, 458_000)


def test_same_period_is_unchanged_and_unrounded():
    assert convert_pay(2205, 2215, "hour", "hour", None) == (2205, 2215)


@pytest.mark.parametrize(("source", "target"), [("hour", "month"), ("year", "hour")])
def test_hour_without_hours_cannot_convert(source, target):
    assert convert_pay(2200, 2200, source, target, None) is None


def test_open_range_stays_open():
    assert convert_pay(400_000, None, "month", "year", None) == (4_800_000, None)
    assert convert_pay(None, 2200, "hour", "week", 20) == (None, 44_000)


def test_weekly_hours_stated_wins_over_full_time():
    assert weekly_hours_of(("Teljes munkaidő",), ai_facts(weekly_hours=36)) == 36


@pytest.mark.parametrize(
    ("employment", "hours", "expected"),
    [
        (("Teljes munkaidő",), None, 40),
        (("Részmunkaidő",), 20, 20),
        (("Részmunkaidő",), None, None),
        (("Teljes munkaidő", "Részmunkaidő"), None, None),
        (("Alkalmazotti jogviszony",), None, 40),  # not said part time: counts full
        ((), None, 40),  # an ATS board gives no employment items
    ],
    ids=[
        "full time",
        "part time with hours",
        "part time",
        "both",
        "neither",
        "no items",
    ],
)
def test_weekly_hours_of(employment, hours, expected):
    assert weekly_hours_of(employment, ai_facts(weekly_hours=hours)) == expected


def test_convert_pay_rounds_an_exact_half_up():
    # 32 010 / (3 × 4.4) is exactly 2 425 Ft an hour; float arithmetic made it 2 424.99…
    assert convert_pay(32_010, 32_010, "month", "hour", 3) == (2_430, 2_430)
