from datetime import date

import pytest

from job_finder.apply_values import (
    Pay,
    SalaryAsk,
    monthly,
    net_monthly,
    next_working_day,
    percentile,
    salary_ask,
    salary_text,
    start_date_text,
    start_day,
    start_text,
    typed_monthly,
    under_25,
    young_limit,
)


def _similar(*figures: int) -> list[Pay]:
    return [Pay(f, f, "month") for f in figures]


SIX = _similar(400_000, 500_000, 600_000, 700_000, 800_000, 900_000)


def test_monthly_converts_and_drops_misreads():
    assert monthly(Pay(6_000_000, 7_200_000, "year")) == (500_000, 600_000)
    assert monthly(Pay(2_000, None, "hour", weekly_hours=40)) == (352_000, None)
    assert monthly(Pay(2_000, None, "hour", weekly_hours=None)) == (352_000, None)
    assert monthly(Pay(500_000, None, "unknown")) == (None, None)
    assert monthly(Pay(5_000, 900_000, "month")) == (None, 900_000)  # 5 000 a month


def test_percentile_nearest_rank():
    assert percentile([1, 2, 3, 4], 75) == 3
    assert percentile([5], 75) == 5
    assert percentile([900_000, 400_000, 600_000, 500_000, 800_000], 75) == 800_000


def test_ask_near_the_top_of_the_ads_own_range():
    ask = salary_ask(Pay(500_000, 600_000, "month"), SIX)
    assert ask == SalaryAsk(580_000, "range", 0)


def test_ask_from_similar_ads_when_the_ad_says_nothing():
    # The middles of SIX: 75th percentile by nearest rank is the 5th of 6.
    assert salary_ask(None, SIX) == SalaryAsk(800_000, "similar", 6)
    assert salary_ask(Pay(None, None, "unknown"), SIX) == SalaryAsk(
        800_000, "similar", 6
    )


def test_too_few_similar_ads_give_no_ask():
    assert salary_ask(None, _similar(400_000, 500_000, 600_000, 700_000)) is None


def test_open_range_takes_the_higher_of_its_floor_and_the_similar_ads():
    assert salary_ask(Pay(400_000, None, "month"), SIX) == SalaryAsk(
        800_000, "similar", 6
    )
    assert salary_ask(Pay(950_000, None, "month"), SIX) == SalaryAsk(
        950_000, "range", 0
    )
    assert salary_ask(Pay(400_000, None, "month"), []) == SalaryAsk(400_000, "range", 0)


def test_only_a_ceiling_asks_just_under_it():
    assert salary_ask(Pay(None, 600_000, "month"), []) == SalaryAsk(570_000, "range", 0)


def test_ask_rounds_up_to_ten_thousand():
    assert salary_ask(Pay(401_000, 402_000, "month"), []) == SalaryAsk(
        410_000, "range", 0
    )


def test_salary_text():
    assert salary_text(750_000, "hu") == "750 000 Ft bruttó/hó"
    assert salary_text(1_250_000, "en") == "HUF 1,250,000 gross per month"


# Monday 14 Dec 2026 … ; Friday 18 Dec; Saturday 19 Dec.
MONDAY = date(2026, 12, 14)
FRIDAY = date(2026, 12, 18)


def test_next_working_day_skips_the_weekend():
    assert next_working_day(MONDAY) == date(2026, 12, 15)
    assert next_working_day(FRIDAY) == date(2026, 12, 21)


@pytest.mark.parametrize(
    ("mode", "today", "weeks", "on", "day"),
    [
        ("now", MONDAY, 2, None, date(2026, 12, 15)),
        ("now", FRIDAY, 2, None, date(2026, 12, 21)),
        ("notice", MONDAY, 2, None, date(2026, 12, 28)),
        ("notice", date(2026, 12, 12), 1, None, date(2026, 12, 21)),  # Sat + 1 w → Mon
        ("notice", MONDAY, 0, None, date(2026, 12, 15)),
        ("date", MONDAY, 2, date(2027, 1, 5), date(2027, 1, 5)),
        ("date", MONDAY, 2, date(2026, 12, 1), date(2026, 12, 15)),  # past: soonest
        ("date", MONDAY, 2, None, None),
        ("text", MONDAY, 2, None, None),
    ],
)
def test_start_day(mode, today, weeks, on, day):
    assert start_day(mode, today=today, weeks=weeks, on=on) == day


@pytest.mark.parametrize(
    ("mode", "day", "weeks", "language", "text"),
    [
        ("now", date(2026, 12, 15), 2, "hu", "Azonnal, 2026. december 15-étől"),
        ("now", date(2026, 12, 15), 2, "en", "Immediately, from 15 December 2026"),
        (
            "notice",
            date(2027, 1, 4),
            2,
            "hu",
            "2 hét felmondási idővel, 2027. január 4-étől",
        ),
        (
            "notice",
            date(2027, 1, 4),
            1,
            "en",
            "After 1 week's notice, from 4 January 2027",
        ),
        ("date", date(2027, 1, 1), 2, "hu", "2027. január 1-jétől"),
        ("date", date(2027, 1, 20), 2, "hu", "2027. január 20-ától"),
        ("date", date(2027, 1, 10), 2, "hu", "2027. január 10-étől"),
        ("date", date(2027, 1, 3), 2, "hu", "2027. január 3-ától"),
        ("date", date(2027, 1, 5), 2, "en", "From 5 January 2027"),
    ],
)
def test_start_text(mode, day, weeks, language, text):
    assert start_text(mode, day, weeks=weeks, text="", language=language) == text


def test_start_text_as_written():
    assert start_text("text", None, weeks=2, text=" 1 hónap ", language="hu") == (
        "1 hónap"
    )


def test_start_date_text():
    assert start_date_text(date(2026, 12, 15), "hu") == "2026.12.15."
    assert start_date_text(date(2026, 12, 15), "en") == "2026-12-15"


# ---- Net salary (docs/plan-net-salary.md) -----------------------------------------

BORN = date(2002, 10, 28)


def test_under_25_until_the_end_of_the_birthday_month():
    assert under_25(BORN, date(2027, 10, 31))
    assert not under_25(BORN, date(2027, 11, 1))
    assert under_25(BORN, date(2026, 12, 14))


def test_young_limit_falls_back_to_the_latest_year():
    assert young_limit(2026) == 715_765
    assert young_limit(2027) == 715_765


@pytest.mark.parametrize(
    ("gross", "birth", "today", "net"),
    [
        (800_000, None, date(2026, 12, 14), 530_000),  # 66.5 %: 532 000
        (800_000, BORN, date(2026, 12, 14), 640_000),  # 639 365
        (600_000, BORN, date(2026, 12, 14), 490_000),  # under the limit: 489 000
        (800_000, BORN, date(2027, 11, 1), 530_000),  # 25 and past the month
        (635_000, None, date(2026, 12, 14), 420_000),  # 422 275, nearest
    ],
)
def test_net_monthly(gross, birth, today, net):
    assert net_monthly(gross, birth, today) == net


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("800000", 800_000),
        ("700 000 Ft", 700_000),
        ("700.000", 700_000),
        ("700,000 HUF", 700_000),
        ("megegyezés szerint", None),
        ("", None),
        ("650000.50", None),  # a decimal is not a thousands group: as typed
        ("650000,50", None),
        ("1 2 3", None),
        ("800", None),  # outside the plausible monthly band: as typed
        ("99999999999999", None),
    ],
)
def test_typed_monthly(text, value):
    assert typed_monthly(text) == value


# ---- KSH baseline (docs/plan-pay-estimate.md) -------------------------------------


def test_ksh_when_the_ad_says_nothing_and_few_similar_ads():
    # 85 % of 921 073 = 782 912 → rounded up to 790 000
    assert salary_ask(None, [], ksh=921_073) == SalaryAsk(790_000, "ksh", 0)


def test_close_similar_ads_keep_the_ksh_figure():
    near = _similar(*[780_000] * 6)  # within 15 % of 782 912
    ask = salary_ask(None, near, ksh=921_073)
    assert ask is not None and ask.basis == "ksh"


def test_far_similar_ads_win():
    low = _similar(*[500_000] * 6)  # more than 15 % under 782 912
    assert salary_ask(None, low, ksh=921_073) == SalaryAsk(500_000, "similar", 6)
    high = _similar(*[1_000_000] * 6)  # more than 15 % over it
    assert salary_ask(None, high, ksh=921_073) == SalaryAsk(1_000_000, "similar", 6)


def test_stated_pay_ignores_ksh():
    ask = salary_ask(Pay(500_000, 600_000, "month"), [], ksh=921_073)
    assert ask is not None and ask.basis == "range"


def test_under_30_ends_on_the_30th_birthday():
    from job_finder.apply_values import under_30

    birth = date(1996, 12, 15)
    assert under_30(birth, date(2026, 12, 14))
    assert not under_30(birth, date(2026, 12, 15))
