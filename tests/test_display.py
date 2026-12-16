import re
import sqlite3
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from factories import ai_facts, card

from job_finder.db.postings import active_postings, upsert_cards
from job_finder.extract.facts import Facts, LanguageReq, Place
from job_finder.geo import home_town
from job_finder.rank.feed import FeedJob
from job_finder.rank.prefs import Keywords, Languages, Preference
from job_finder.rank.ranker import job_view, rank
from job_finder.web import display
from job_finder.web.app import icon
from job_finder.web.display import (
    CardSalary,
    ComparableSalary,
    Fact,
    ReasonLine,
    RowTag,
    SalaryView,
    card_info,
    comparable_salary,
    detail_info,
    huf,
    list_rows,
    parse_card_salary,
    posted_age,
    row_info,
    salary_summary,
    salary_view,
    signed,
    sort_jobs,
    with_distances,
)
from job_finder.web.strings import t_html

TODAY = date(2026, 10, 19)


def feed_job(
    db,
    facts: Facts | None = None,
    prefs: list[Preference] | None = None,
    **card_fields: Any,
) -> FeedJob:
    """One stored posting, ranked as the feed would rank it."""
    upsert_cards(db, [replace(card(1), **card_fields)], seen_on=TODAY, run_id=None)
    (row,) = active_postings(db, seen_since=TODAY, today=TODAY)
    view = job_view(row, row["detail_text"], facts, today=TODAY)
    return FeedJob(row, view, rank(view, prefs or []))


# --- the salary ----------------------------------------------------------------------

NB = "\u00a0"  # the no-break space huf() puts between groups of three digits


def nb(text: str) -> str:
    """ "600 000" → "600\u00a0000": expected amounts written readably."""
    return re.sub(r"(?<=\d) (?=\d)", NB, text)


def test_huf_groups_thousands_with_no_break_spaces():
    assert huf(1_000_000) == nb("1 000 000")
    assert huf(2145) == nb("2 145")
    assert huf(900) == "900"


# parse_card_salary(): written by the user. The texts are the forms profession.hu
# writes on cards and in alert emails (tests/test_profession_parser.py and
# tests/test_profession_alert.py).
CARD_SALARIES = [
    ("Br. 600e - 700e Ft havi bér", CardSalary(600_000, 700_000, "gross", "month")),
    ("Nettó 400e - 600e Ft havi bér", CardSalary(400_000, 600_000, "net", "month")),
    ("Br. 520e Ft havi bér", CardSalary(520_000, 520_000, "gross", "month")),
    ("Nettó 350e Ft havi bér", CardSalary(350_000, 350_000, "net", "month")),
    ("Br. 2 200 Ft/óra bér", CardSalary(2_200, 2_200, "gross", "hour")),
    ("Br. 600e - 600e Ft havi bér", CardSalary(600_000, 600_000, "gross", "month")),
    ("Br. 430,5e Ft havi bér", CardSalary(430_500, 430_500, "gross", "month")),
    ("Br. 600e – 700e Ft havi bér", CardSalary(600_000, 700_000, "gross", "month")),
    ("600e - 700e Ft havi bér", CardSalary(600_000, 700_000, None, "month")),
    ("Br. 600e - 700e Ft", CardSalary(600_000, 700_000, "gross", None)),
    ("Br. 650e - 1,3M Ft havi bér", CardSalary(650_000, 1_300_000, "gross", "month")),
    ("Br. 700e - 600e Ft havi bér", None),  # low > high: a typo, not trusted
    ("Br. 500e Ft napi bér", CardSalary(500_000, 500_000, "gross", None)),
    ("Megegyezés szerint", None),
    ("inf Ft", None),  # float() reads "inf": must be None, not OverflowError
    ("Br. 2 000 EUR havi bér", None),
]


@pytest.mark.parametrize(("text", "expected"), CARD_SALARIES)
def test_parse_card_salary(text: str, expected: CardSalary | None):
    assert parse_card_salary(text) == expected


# salary_view(): the parser is replaced, so these test the view alone.


def card_text_parses_as(monkeypatch, parsed: CardSalary | None) -> None:
    monkeypatch.setattr(display, "parse_card_salary", lambda text: parsed)


def test_salary_card_range(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 700_000, "gross", "month"))
    salary = salary_view(feed_job(db, salary="Br. 600e - 700e Ft havi bér").view)
    assert salary == SalaryView(
        nb("600 000 – 700 000"),
        "Ft",
        "Gross/mo",
        "",
        nb("600 000 – 700 000 Ft/mo gross"),
    )


def test_salary_card_equal_ends_one_figure(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(650_000, 650_000, "net", "month"))
    salary = salary_view(feed_job(db, salary="Nettó 650e - 650e Ft").view)
    assert (salary.amount, salary.per) == (nb("650 000"), "Net/mo")


def test_salary_card_without_basis_or_period(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 600_000, None, None))
    salary = salary_view(feed_job(db, salary="600e Ft").view)
    assert salary.basis == "Gross or net not stated"
    assert salary.per is None
    assert salary.short == nb("600 000 Ft")


def test_salary_card_text_that_does_not_parse_is_shown_as_written(db, monkeypatch):
    card_text_parses_as(monkeypatch, None)
    salary = salary_view(feed_job(db, salary="Megegyezés szerint").view)
    assert salary == SalaryView(
        "Megegyezés szerint", "", None, "As the ad says", "Megegyezés szerint"
    )


def test_salary_card_text_wins_over_the_ai(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(650_000, 800_000, "gross", "month"))
    job = feed_job(
        db,
        ai_facts(salary_min_huf=1_000_000, salary_max_huf=1_000_000),
        salary="Br. 650e - 800e Ft havi bér",
    )
    assert salary_view(job.view).amount == nb("650 000 – 800 000")


def test_salary_from_ai_when_card_has_none(db):
    job = feed_job(
        db,
        ai_facts(
            salary_min_huf=1_000_000, salary_max_huf=1_000_000, salary_period="month"
        ),
    )
    salary = salary_view(job.view)
    assert salary.amount == nb("1 000 000")  # one figure
    assert salary.per == "Per month"
    assert salary.basis == "From the ad text, gross or net not stated"
    assert salary.short == nb("1 000 000 Ft/mo")


def test_salary_ai_range_hourly(db):
    job = feed_job(
        db, ai_facts(salary_min_huf=2145, salary_max_huf=2327, salary_period="hour")
    )
    salary = salary_view(job.view, (), "hour")
    assert salary.amount == nb("2 145 – 2 327")
    assert salary.per == "Per hour"
    assert salary.basis == "From the ad text, gross or net not stated"
    assert salary.short == nb("2 145 – 2 327 Ft/hr")


def test_salary_ai_only_one_end(db):
    low = feed_job(db, ai_facts(salary_min_huf=400_000, salary_period="month"))
    assert salary_view(low.view).amount == nb("from 400 000")
    db.execute("DELETE FROM postings")
    high = feed_job(db, ai_facts(salary_max_huf=500_000, salary_period="year"))
    assert salary_view(high.view, (), "year").amount == nb("up to 500 000")
    assert salary_view(high.view, (), "year").per == "Per year"
    assert salary_view(high.view).amount == nb("≈ up to 42 000")  # 500 000 / 12


def test_salary_ai_period_unknown(db):
    job = feed_job(db, ai_facts(salary_min_huf=300_000, salary_max_huf=300_000))
    assert salary_view(job.view).basis == "From the ad text, gross or net not stated"


def test_salary_not_posted(db):
    salary = salary_view(feed_job(db).view)
    assert salary.amount is None
    assert salary.basis == salary.short == "Salary not posted"
    assert salary.per is None


# --- the hourly salary and its monthly estimate --------------------------------------

FULL_TIME = ("Teljes munkaidő", "Alkalmazotti jogviszony")
PART_TIME = ("Részmunkaidő",)


def hourly(
    db, monkeypatch, low: int, high: int, employment: tuple[str, ...], **facts: Any
):
    """A card "Br. … Ft/óra" job; the facts give its weekly hours."""
    card_text_parses_as(monkeypatch, CardSalary(low, high, "gross", "hour"))
    return feed_job(
        db, ai_facts(**facts), salary="Br. 2 200 Ft/óra bér", employment=employment
    )


def test_salary_hourly_full_time_in_months(db, monkeypatch):
    job = hourly(db, monkeypatch, 2200, 2200, FULL_TIME)
    salary = salary_view(job.view, FULL_TIME, "month")
    assert (salary.amount, salary.unit, salary.per) == (
        nb("≈ 387 000"),  # 2 200 × 176, nearest thousand
        "Ft",
        "Gross/mo",
    )
    assert salary.basis == nb("2 200 Ft/hr gross in the ad")
    assert salary.short == nb("≈ 387 000 Ft/mo gross")


def test_salary_hourly_range_gives_a_range(db, monkeypatch):
    job = hourly(db, monkeypatch, 2200, 2600, FULL_TIME)
    salary = salary_view(job.view, FULL_TIME, "month")
    assert salary.amount == nb("≈ 387 000 – 458 000")
    assert salary.basis == nb("2 200 – 2 600 Ft/hr gross in the ad")


def test_salary_hourly_part_time_in_months(db, monkeypatch):
    job = hourly(db, monkeypatch, 2200, 2200, PART_TIME, weekly_hours=20)
    salary = salary_view(job.view, PART_TIME, "month")
    assert (salary.amount, salary.per, salary.basis) == (
        nb("≈ 194 000"),
        "Gross/mo",
        nb("2 200 Ft/hr gross in the ad"),
    )
    assert salary.short == nb("≈ 194 000 Ft/mo gross")


def test_salary_hourly_chosen_hour_is_the_ad_figure(db, monkeypatch):
    job = hourly(db, monkeypatch, 2200, 2200, PART_TIME, weekly_hours=20)
    salary = salary_view(job.view, PART_TIME, "hour")
    assert (salary.amount, salary.per, salary.basis) == (nb("2 200"), "Gross/hr", "")
    assert salary.short == nb("2 200 Ft/hr gross")


@pytest.mark.parametrize(
    "employment",
    [PART_TIME, ("Teljes munkaidő", "Részmunkaidő")],
    ids=["part-time without weekly hours", "both"],
)
def test_salary_hourly_without_known_hours_stays_hourly(db, monkeypatch, employment):
    job = hourly(db, monkeypatch, 2200, 2200, employment)
    salary = salary_view(job.view, employment, "month")
    assert (salary.amount, salary.per, salary.basis) == (nb("2 200"), "Gross/hr", "")


def test_salary_hourly_from_the_ai_converts_too(db):
    facts = ai_facts(salary_min_huf=2000, salary_max_huf=2000, salary_period="hour")
    job = feed_job(db, facts, employment=FULL_TIME)
    salary = card_info(job, "month").salary
    assert (salary.amount, salary.per) == (nb("≈ 352 000"), "Per month")
    assert salary.basis == nb("2 000 Ft/hr in the ad")


def test_salary_monthly_in_years(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 600_000, "gross", "month"))
    job = feed_job(db, salary="Br. 600e Ft havi bér", employment=FULL_TIME)
    salary = salary_view(job.view, FULL_TIME, "year")
    assert (salary.amount, salary.per, salary.basis) == (
        nb("≈ 7 200 000"),
        "Gross/yr",
        nb("600 000 Ft/mo gross in the ad"),
    )


def test_salary_hourly_not_said_part_time_counts_full_time(db, monkeypatch):
    # An ATS ad with no employment items: 40 h/week, marked ≈.
    job = hourly(db, monkeypatch, 2200, 2200, ())
    salary = salary_view(job.view, (), "month")
    assert (salary.amount, salary.per) == (nb("≈ 387 000"), "Gross/mo")


def test_salary_monthly_in_hours_without_items_counts_full_time(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 600_000, "gross", "month"))
    job = feed_job(db, salary="Br. 600e Ft havi bér", employment=())
    salary = salary_view(job.view, (), "hour")
    assert (salary.amount, salary.per) == (nb("≈ 3 410"), "Gross/hr")


def test_salary_monthly_in_hours_needs_the_hours(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 600_000, "gross", "month"))
    job = feed_job(db, salary="Br. 600e Ft havi bér", employment=PART_TIME)
    salary = salary_view(job.view, PART_TIME, "hour")
    assert (salary.amount, salary.per) == (nb("600 000"), "Gross/mo")


def test_salary_open_range_in_months(db):
    facts = ai_facts(salary_min_huf=2200, salary_period="hour", weekly_hours=20)
    job = feed_job(db, facts, employment=PART_TIME)
    salary = salary_view(job.view, PART_TIME, "month")
    assert (salary.amount, salary.per) == (nb("≈ from 194 000"), "Per month")


def test_salary_ai_month_unconverted_keeps_the_ai_note(db):
    facts = ai_facts(
        salary_min_huf=600_000, salary_max_huf=600_000, salary_period="month"
    )
    salary = salary_view(feed_job(db, facts).view, (), "month")
    assert (salary.amount, salary.per, salary.basis) == (
        nb("600 000"),
        "Per month",
        "From the ad text, gross or net not stated",
    )


def test_salary_card_without_period_is_never_converted(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(500_000, 500_000, "gross", None))
    salary = salary_view(feed_job(db, salary="Br. 500e Ft napi bér").view, (), "year")
    assert (salary.amount, salary.per, salary.basis) == (nb("500 000"), None, "Gross")


def test_card_hours_tag_shows_weekly_hours(db):
    job = feed_job(db, ai_facts(weekly_hours=20), employment=PART_TIME)
    facts = card_info(job).facts
    assert facts[-1] == Fact("schedule", "Part-time · 20 h/wk")


# --- comparable_salary(): one monthly gross figure for List -------------------------
# The real parser: these are the card texts the sites write.


def comparable(db, facts: Facts | None = None, employment=(), **card_fields):
    job = feed_job(db, facts, employment=employment, **card_fields)
    return comparable_salary(job.view, employment)


def test_comparable_salary_monthly_gross_range(db):
    got = comparable(db, salary="Br. 600e - 700e Ft havi bér")
    assert got == ComparableSalary(600_000, 700_000)


def test_comparable_salary_net_counts_as_gross(db):
    # The user's choice: net is 66.5 % of gross (15 % tax + 18.5 % contributions).
    got = comparable(db, salary="Nettó 400e Ft havi bér")
    assert got == ComparableSalary(601_504, 601_504)  # 400 000 / 0.665, rounded


def test_comparable_salary_hourly_full_time_is_its_monthly_estimate(db):
    got = comparable(db, salary="Br. 2 200 Ft/óra bér", employment=FULL_TIME)
    assert got == ComparableSalary(387_000, 387_000)  # as salary_view() in months


def test_comparable_salary_part_time_with_hours(db):
    facts = ai_facts(
        salary_min_huf=2200,
        salary_max_huf=2200,
        salary_period="hour",
        weekly_hours=20,
    )
    got = comparable(db, facts, employment=PART_TIME)
    assert got == ComparableSalary(194_000, 194_000)


@pytest.mark.parametrize(
    "employment",
    [PART_TIME, ("Teljes munkaidő", "Részmunkaidő")],
    ids=["part-time", "both"],
)
def test_comparable_salary_hourly_without_known_hours_is_none(db, employment):
    got = comparable(db, salary="Br. 2 200 Ft/óra bér", employment=employment)
    assert got is None


def test_comparable_salary_ai_month_counts_as_gross(db):
    # The user's choice: the AI's numbers don't say gross or net; most ads are gross.
    facts = ai_facts(
        salary_min_huf=500_000, salary_max_huf=500_000, salary_period="month"
    )
    assert comparable(db, facts) == ComparableSalary(500_000, 500_000)


def test_comparable_salary_ai_year_is_a_twelfth(db):
    facts = ai_facts(
        salary_min_huf=7_200_000, salary_max_huf=7_200_000, salary_period="year"
    )
    assert comparable(db, facts) == ComparableSalary(600_000, 600_000)


def test_comparable_salary_ai_hourly_full_time(db):
    facts = ai_facts(salary_min_huf=2000, salary_max_huf=2000, salary_period="hour")
    got = comparable(db, facts, employment=FULL_TIME)
    assert got == ComparableSalary(352_000, 352_000)


def test_comparable_salary_ai_one_end_is_both_ends(db):
    facts = ai_facts(salary_min_huf=400_000, salary_period="month")
    assert comparable(db, facts) == ComparableSalary(400_000, 400_000)


def test_comparable_salary_ai_period_unknown_is_none(db):
    facts = ai_facts(salary_min_huf=300_000, salary_max_huf=300_000)
    assert comparable(db, facts) is None


def test_comparable_salary_card_wins_over_the_ai(db):
    facts = ai_facts(
        salary_min_huf=1_000_000, salary_max_huf=1_000_000, salary_period="month"
    )
    got = comparable(db, facts, salary="Br. 650e - 800e Ft havi bér")
    assert got == ComparableSalary(650_000, 800_000)


def test_comparable_salary_card_without_period_is_none(db):
    # "Br. 600e Ft": per month? per day? Not compared rather than guessed.
    assert comparable(db, salary="Br. 600e Ft") is None


def test_comparable_salary_none_without_a_salary(db):
    assert comparable(db) is None
    db.execute("DELETE FROM postings")
    assert comparable(db, salary="Megegyezés szerint") is None


# --- List: the sorts, the salary box, the row ---------------------------------------


def jobs_of(db, *specs: dict[str, Any], prefs: list[Preference] | None = None):
    """One FeedJob per spec, in the given order (the "rank order" the sorts start
    from). A spec is card fields, plus "facts" for what the AI read."""
    specs = tuple(dict(spec) for spec in specs)
    facts = [spec.pop("facts", None) for spec in specs]
    upsert_cards(
        db,
        [replace(card(n), **spec) for n, spec in enumerate(specs, start=1)],
        seen_on=TODAY,
        run_id=None,
    )
    rows = {
        r["source_id"]: r for r in active_postings(db, seen_since=TODAY, today=TODAY)
    }
    jobs = []
    for n, fact in enumerate(facts, start=1):
        row = rows[str(n)]
        view = job_view(row, row["detail_text"], fact, today=TODAY)
        jobs.append(FeedJob(row, view, rank(view, prefs or [])))
    return jobs


def titles(jobs) -> list[str]:
    return [job.view.title for job in jobs]


def monthly(amount: int) -> Facts:
    return ai_facts(salary_min_huf=amount, salary_max_huf=amount, salary_period="month")


def test_sort_salary_high_first_none_last(db):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(500_000)},
        {"title": "B"},
        {"title": "C", "facts": monthly(800_000)},
    )
    assert titles(sort_jobs(jobs, "salary")) == ["C", "A", "B"]


def test_sort_salary_range_by_its_middle(db):
    wide = ai_facts(
        salary_min_huf=400_000, salary_max_huf=800_000, salary_period="month"
    )
    jobs = jobs_of(
        db, {"title": "A", "facts": monthly(650_000)}, {"title": "B", "facts": wide}
    )
    assert titles(sort_jobs(jobs, "salary")) == ["A", "B"]  # 650 000 > 600 000


def test_sort_ties_keep_rank_order(db):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(600_000)},
        {"title": "B", "facts": monthly(600_000)},
    )
    assert titles(sort_jobs(jobs, "salary")) == ["A", "B"]
    assert titles(sort_jobs(jobs[::-1], "salary")) == ["B", "A"]


def test_sort_newest_youngest_first(db):
    jobs = jobs_of(
        db,
        {"title": "old", "posted_on": date(2026, 10, 14)},
        {"title": "new", "posted_on": TODAY},
        {"title": "mid", "posted_on": date(2026, 10, 17)},
    )
    assert titles(sort_jobs(jobs, "newest")) == ["new", "mid", "old"]


def test_sort_less_experience_unknown_last(db):
    jobs = jobs_of(
        db,
        {"title": "three", "facts": ai_facts(min_years_experience=3)},
        {"title": "unknown", "facts": ai_facts()},
        {"title": "beginners", "facts": ai_facts(entry_level_ok=True)},
        {"title": "one", "facts": ai_facts(min_years_experience=1)},
        {"title": "zero", "facts": ai_facts(min_years_experience=0)},
    )
    assert titles(sort_jobs(jobs, "experience")) == [
        "beginners",
        "zero",
        "one",
        "three",
        "unknown",
    ]


@pytest.mark.parametrize("sort", ["score", "bogus", ""])
def test_sort_score_or_unknown_is_rank_order(db, sort):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(400_000)},
        {"title": "B", "facts": monthly(900_000)},
    )
    assert titles(sort_jobs(jobs, sort)) == ["A", "B"]


def test_list_rows_sorts_before_the_cap(db, monkeypatch):
    monkeypatch.setattr(display, "FEED_LIST", 2)
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(400_000)},
        {"title": "B"},
        {"title": "C", "facts": monthly(900_000)},
    )
    shown, capped = list_rows(jobs, "salary")
    assert (titles(shown), capped) == (["C", "A"], True)


def test_list_rows_under_the_cap(db):
    jobs = jobs_of(db, {"title": "A"}, {"title": "B"})
    shown, capped = list_rows(jobs, "score")
    assert (titles(shown), capped) == (["A", "B"], False)
    assert list_rows([], "score") == ([], False)


def box_of(db, *amounts: int):
    jobs = jobs_of(db, *({"title": str(a), "facts": monthly(a)} for a in amounts))
    return jobs, salary_summary(jobs)


def test_salary_summary_range_and_median(db):
    _, box = box_of(db, 450_000, 540_000, 800_000)
    assert box is not None
    assert (box.low, box.high, box.middle) == (450_000, 800_000, 540_000)
    assert box.text == nb("450k – 800k Ft · middle 540k")


def test_salary_summary_rounds_to_thousands_and_groups_them(db):
    _, box = box_of(db, 449_500, 1_300_000)
    assert box is not None
    assert box.text == nb("450k – 1 300k Ft · middle 875k")


def test_salary_summary_needs_two(db):
    jobs = jobs_of(db, {"title": "A", "facts": monthly(500_000)}, {"title": "B"})
    assert salary_summary(jobs) is None
    assert salary_summary([]) is None
    row = row_info(jobs[0], None, [])
    assert (row.bar, row.middle) == (None, None)


def test_bar_position(db):
    span = ai_facts(
        salary_min_huf=450_000, salary_max_huf=520_000, salary_period="month"
    )
    jobs = jobs_of(
        db,
        {"title": "one", "facts": monthly(520_000)},
        {"title": "range", "facts": span},
        {"title": "top", "facts": monthly(800_000)},
        {"title": "mid", "facts": monthly(540_000)},
    )
    box = salary_summary(jobs)
    assert box is not None and (box.low, box.high) == (450_000, 800_000)
    one, rng, top, _ = (row_info(job, box, []) for job in jobs)
    assert one.bar == pytest.approx((20.0, 3.0))  # one figure: a short mark, not 0 wide
    assert rng.bar == pytest.approx((0.0, 20.0))
    assert top.bar == pytest.approx((97.0, 3.0))  # the mark stays inside the track
    assert one.middle == pytest.approx(100 * (box.middle - 450_000) / 350_000)


def test_bar_with_a_zero_range(db):
    jobs, box = box_of(db, 600_000, 600_000)
    assert box is not None
    row = row_info(jobs[0], box, [])
    assert (row.bar, row.middle) == ((0.0, 100.0), 50.0)


def test_bar_none_without_a_comparable_salary(db):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(500_000)},
        {"title": "B", "facts": monthly(700_000)},
        {"title": "C"},
    )
    assert row_info(jobs[2], salary_summary(jobs), []).bar is None


def test_row_meta_is_company_place_work_mode(db):
    facts = ai_facts(
        work_mode="hybrid", places=[Place(settlement="Budaörs", county=None)]
    )
    (job,) = jobs_of(db, {"company": "Minta Kft.", "facts": facts})
    assert row_info(job, None, []).meta == "Minta Kft. · Budaörs · Hybrid"
    db.execute("DELETE FROM postings")
    (job,) = jobs_of(db, {"facts": facts})
    assert row_info(job, None, []).meta == "Budaörs · Hybrid"


def test_row_note_only_says_net(db):
    hourly_job, net_job, gross_job = jobs_of(
        db,
        {"salary": "Br. 2 200 Ft/óra bér", "employment": FULL_TIME},
        {"salary": "Nettó 400e Ft havi bér"},
        {"salary": "Br. 600e Ft havi bér"},
    )
    hourly = row_info(hourly_job, None, [])
    assert hourly.note is None  # the ≈ figure says it
    assert hourly.card.salary.short == nb("≈ 387 000 Ft/mo gross")
    assert row_info(net_job, None, []).note == "Net: worth more than it looks"
    assert row_info(gross_job, None, []).note is None


def with_languages(*names: tuple[str, bool]) -> Facts:
    return ai_facts(
        languages=[
            LanguageReq(language=name, level="unspecified", required=required)
            for name, required in names
        ]
    )


def language_rule(enabled: bool = True, required_only: bool = True) -> Preference:
    return Preference(
        "languages",
        "language",
        Languages(("english",), required_only),
        "hide",
        0,
        enabled=enabled,
    )


def language_tags(row) -> list[tuple[str, bool]]:
    return [(tag.text, tag.warn) for tag in row.tags if tag.icon is None]


def test_row_language_tag_warns_only_outside_the_rule(db):
    facts = with_languages(("english", True), ("german", True), ("french", False))
    (job,) = jobs_of(db, {"facts": facts})
    assert language_tags(row_info(job, None, [language_rule()])) == [
        ("English", False),
        ("German", True),
        ("French", False),  # an advantage only: the rule looks at required ones
    ]
    loose = [language_rule(required_only=False)]
    assert language_tags(row_info(job, None, loose))[2] == ("French", True)


def test_row_language_tag_never_warns_without_an_enabled_rule(db):
    (job,) = jobs_of(db, {"facts": with_languages(("german", True))})
    assert language_tags(row_info(job, None, [])) == [("German", False)]
    off = [language_rule(enabled=False)]
    assert language_tags(row_info(job, None, off)) == [("German", False)]


def test_row_tags_order_experience_languages_age(db):
    facts = ai_facts(
        min_years_experience=2, languages=with_languages(("english", True)).languages
    )
    (job,) = jobs_of(db, {"facts": facts, "posted_on": date(2026, 10, 17)})
    assert row_info(job, None, []).tags == (
        RowTag("work", "At least 2 years"),
        RowTag(None, "English"),
        RowTag("schedule", "2 days ago"),
    )


def test_row_tags_leave_out_unknown_experience(db):
    (job,) = jobs_of(db, {"facts": ai_facts()})
    assert [tag.icon for tag in row_info(job, None, []).tags] == ["schedule"]


# --- signed numbers ------------------------------------------------------------------


def test_signed_uses_a_real_minus_and_no_sign_for_zero():
    assert signed(7) == "+7"
    assert signed(0) == "0"
    assert signed(-4) == "\u22124"
    assert "-" not in signed(-12)


# --- the card front ------------------------------------------------------------------


def test_card_front_fields(db):
    job = feed_job(
        db,
        title="Rendszergazda",
        company="Példa Kft.",
        location="Hibrid • Budapest XIII.kerület",
        employment=("Teljes munkaidő", "Kötött munkarend", "Alkalmazotti jogviszony"),
        salary="Br. 600e - 700e Ft havi bér",
    )
    info = card_info(job)
    assert info.title == "Rendszergazda"
    assert info.company == "Példa Kft."
    assert info.place == "Budapest"
    assert info.work_mode == "Hybrid"
    assert info.employment == "Full-time"
    assert info.salary == salary_view(job.view, FULL_TIME[:1])
    assert info.score == "0"
    assert info.sign == "zero"
    assert info.facts == (
        Fact("location_on", "Budapest"),
        Fact("home_work", "Hybrid"),
        Fact("schedule", "Full-time"),
    )


def test_card_tasks_are_the_first_three(db):
    tasks = ["one", "two", "three", "four"]
    assert card_info(feed_job(db, ai_facts(key_tasks=tasks))).tasks == (
        "one",
        "two",
        "three",
    )
    db.execute("DELETE FROM postings")
    assert card_info(feed_job(db)).tasks == ()  # card facts: not read yet


def test_card_requirements_are_the_same_three_rows(db):
    facts = ai_facts(min_years_experience=2, skills_required=["Windows"])
    info = card_info(feed_job(db, facts))
    assert info.requirements == (
        ("Experience", "At least 2 years"),
        ("Languages", "None mentioned"),
        ("Education", "Not stated"),
    )  # no Skills row: every card has the same three


# --- the posted age ------------------------------------------------------------------


def age_of(db, **card_fields: Any) -> str | None:
    db.execute("DELETE FROM postings")
    return posted_age(feed_job(db, **card_fields).view)


def test_posted_age_words(db):
    # feed_job() sees each card first on TODAY, 2026-10-19.
    assert age_of(db, posted_on=TODAY) == "today"
    assert age_of(db, posted_on=date(2026, 10, 18)) == "yesterday"
    assert age_of(db, posted_on=date(2026, 10, 17)) == "2 days ago"
    assert age_of(db, posted_on=date(2026, 8, 21)) == "59 days ago"
    assert age_of(db, posted_on=date(2026, 8, 20)) == "2 months ago"
    assert age_of(db, posted_on=date(2024, 10, 1)) == "2 years ago"
    assert age_of(db, posted_on=None) == "today"  # first seen today


def test_posted_age_ignores_a_guessed_year(db):
    # profession.hu's "Okt 12" with a guessed year is no real date: first seen counts.
    assert age_of(db, posted_on=date(2026, 7, 1), posted_on_guessed=True) == "today"


def test_card_and_detail_say_the_age(db):
    job = feed_job(db, posted_on=date(2026, 10, 17))
    assert card_info(job).posted == "2 days ago"
    assert detail_info(job).score_label == "Match score, posted 2 days ago"
    db.execute("DELETE FROM postings")
    assert card_info(feed_job(db, posted_on=TODAY)).posted == "Today"


def test_employment_labels(db):
    def employment(*items: str) -> str:
        db.execute("DELETE FROM postings")
        return card_info(feed_job(db, employment=items)).employment

    assert employment("Részmunkaidő", "Diákmunka") == "Part-time"
    assert employment("Teljes munkaidő", "Részmunkaidő") == "Full-time or part-time"
    assert employment("Alkalmazotti jogviszony") == "Hours not stated"
    assert employment() == "Hours not stated"


def test_work_mode_labels(db):
    def mode(value: str) -> str:
        db.execute("DELETE FROM postings")
        return card_info(feed_job(db, ai_facts(work_mode=value))).work_mode

    assert mode("onsite") == "On site"
    assert mode("hybrid") == "Hybrid"
    assert mode("remote") == "Remote"
    assert mode("unknown") == "Work mode not stated"


def test_place_settlements_then_counties(db):
    towns = [
        Place(settlement="Budaörs", county="Pest"),
        Place(settlement="Győr", county=None),
    ]
    assert card_info(feed_job(db, ai_facts(places=towns))).place == "Budaörs, Győr"
    db.execute("DELETE FROM postings")
    county = [Place(settlement=None, county="Hajdú-Bihar")]
    assert card_info(feed_job(db, ai_facts(places=county))).place == "Hajdú-Bihar"
    db.execute("DELETE FROM postings")
    assert card_info(feed_job(db)).place == "Place not given"


def test_card_score(db):
    prefs = [
        Preference(
            "senior", "experience", Keywords(("senior",), ("title",)), "hide", 0
        ),
        Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2),
    ]
    info = card_info(feed_job(db, prefs=prefs, title="Senior Linux mérnök"))
    assert info.score == "+2"
    assert info.sign == "up"


# --- the detail view -----------------------------------------------------------------


def test_requirements_lines(db):
    facts = ai_facts(
        min_years_experience=2,
        languages=[
            LanguageReq(language="english", level="intermediate", required=True),
            LanguageReq(language="german", level="unspecified", required=False),
        ],
        education_required="secondary",
        education_preferred="degree",
        skills_required=["Windows", "Active Directory"],
    )
    assert detail_info(feed_job(db, facts)).requirements == (
        ("Experience", "At least 2 years"),
        ("Languages", "English (intermediate, required), German (advantage)"),
        ("Education", "Secondary school required, degree an advantage"),
        ("Skills", "Windows, Active Directory"),
    )


def test_requirements_when_little_is_known(db):
    assert detail_info(feed_job(db, ai_facts())).requirements == (
        ("Experience", "Not stated"),
        ("Languages", "None mentioned"),
        ("Education", "Not stated"),
    )


def test_requirements_experience_variants(db):
    def experience(facts: Facts | None = None, **card_fields: Any) -> str:
        db.execute("DELETE FROM postings")
        lines = dict(detail_info(feed_job(db, facts, **card_fields)).requirements)
        return lines["Experience"]

    assert experience(ai_facts(min_years_experience=1)) == "At least 1 year"
    assert experience(experience="Pályakezdő/friss diplomás") == "Beginners welcome"
    assert experience(ai_facts(entry_level_ok=True)) == "Beginners welcome"
    assert experience(experience="Tapasztalat nélkül") == "Tapasztalat nélkül"


def test_requirements_education_variants(db):
    def education(required: str, preferred: str = "unknown") -> str:
        db.execute("DELETE FROM postings")
        facts = ai_facts(education_required=required, education_preferred=preferred)
        return dict(detail_info(feed_job(db, facts)).requirements)["Education"]

    assert education("degree") == "Degree required"
    assert education("none") == "None required"
    assert education("unknown", "vocational") == "Vocational training an advantage"
    assert education("degree", "degree") == "Degree required"


def test_detail_tasks_posted_url_and_reasons(db):
    prefs = [
        Preference(f"term {n}", "skill", Keywords((f"t{n}",), ("title",)), "boost", n)
        for n in range(1, 6)
    ]
    job = feed_job(
        db,
        ai_facts(key_tasks=["Felhasználókat támogattam", "Hálózat üzemeltetése"]),
        prefs=prefs,
        title="t1 t2 t3 t4 t5",
    )
    detail = detail_info(job)
    assert detail.key_tasks == ("Felhasználókat támogattam", "Hálózat üzemeltetése")
    assert detail.url == "https://www.profession.hu/allas/x-1"
    assert len(detail.reasons) == 5  # every reason, not the top 3
    assert detail.reasons[0] == ReasonLine("term 5: t5", "+5", "up")
    assert detail.facts_source == "ai"


def test_detail_reasons_weights_sum_to_the_score(db):
    prefs = [
        Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 3),
        Preference(
            "senior", "experience", Keywords(("senior",), ("title",)), "push_down", 5
        ),
    ]
    job = feed_job(db, prefs=prefs, title="Senior Linux mérnök")
    reasons = detail_info(job).reasons
    assert reasons == (
        ReasonLine("senior: senior", "\u22125", "down"),
        ReasonLine("linux: linux", "+3", "up"),
    )
    total = sum(int(r.weight.replace("\u2212", "-")) for r in reasons)
    assert signed(total) == card_info(job).score == "\u22122"


def test_detail_hide_reason_says_hides(db):
    prefs = [
        Preference("senior", "experience", Keywords(("senior",), ("title",)), "hide", 0)
    ]
    reasons = detail_info(feed_job(db, prefs=prefs, title="Senior admin")).reasons
    assert reasons == (ReasonLine("senior: senior", "Hides", "down"),)


def test_detail_card_facts_have_no_tasks(db):
    detail = detail_info(feed_job(db, posted_on=None, posted_text="3 napja"))
    assert detail.key_tasks == ()
    assert detail.facts_source == "card"


def test_card_shows_region_not_stated(db):
    unclear = feed_job(db, ai_facts(work_mode="remote"))
    db.execute("UPDATE postings SET place_unclear = 1")
    (row,) = active_postings(db, seen_since=TODAY, today=TODAY)
    view = job_view(row, None, ai_facts(work_mode="remote"))
    marked = FeedJob(row, view, rank(view, []))
    assert card_info(marked).region_unclear is True
    assert card_info(unclear).region_unclear is False
    assert card_info(marked).facts == (
        Fact("public", "Remote, region not stated", warn=True),
        Fact("schedule", "Hours not stated"),
    )
    html = _render_card(marked)
    assert '<li class="jf-fact jf-fact--warn">' in html
    assert "Remote, region not stated" in html


def test_detail_link_names_the_ads_site(db):
    job = feed_job(db, url="https://job-boards.greenhouse.io/example/jobs/1")
    assert detail_info(job).site == "job-boards.greenhouse.io"
    db.execute("DELETE FROM postings")
    assert detail_info(feed_job(db)).site == "profession.hu"


def _render_card(job: FeedJob) -> str:
    from pathlib import Path

    from jinja2 import Environment, FileSystemLoader

    from job_finder import web

    env = Environment(loader=FileSystemLoader(Path(web.__file__).parent / "templates"))
    env.globals.update(
        card_info=card_info, detail_info=detail_info, t=t_html, icon=icon
    )
    return env.get_template("_card.html").render(job=job, tab="feed.html")


# --- the distance (docs/plan-distance-sort.md) ---------------------------------------


def at_km(job: FeedJob, km: int | None) -> FeedJob:
    return job._replace(view=replace(job.view, distance_km=km))


def test_card_place_shows_the_km(db):
    (job,) = jobs_of(db, {"company": "Minta Kft.", "location": "Hibrid • Budaörs"})
    job = at_km(job, 23)
    assert card_info(job).place == "Budaörs · 23 km"
    assert Fact("location_on", "Budaörs · 23 km") in card_info(job).facts
    # List shows the km in its circle in front, so the grey line leaves it out.
    row = row_info(job, None, [])
    assert row.meta == "Minta Kft. · Budaörs · Hybrid"
    assert (row.km, row.band) == ("23 km", "mid")


@pytest.mark.parametrize(
    ("km", "mode", "band"),
    [
        (0, "onsite", "near"),
        (19, "hybrid", "near"),
        (20, "onsite", "mid"),
        (60, "onsite", "mid"),
        (61, "onsite", "far"),
        (None, "remote", "remote"),
        (None, "onsite", None),  # no home, or no town found: an empty spot
    ],
)
def test_distance_band(km, mode, band):
    assert display.distance_band(km, mode) == band


def test_card_place_without_km_is_unchanged(db):
    (job,) = jobs_of(db, {"location": "Hibrid • Budaörs"})
    assert card_info(job).place == "Budaörs"


def test_card_place_at_home_is_zero_km(db):
    (job,) = jobs_of(db, {"location": "Budaörs"})
    assert card_info(at_km(job, 0)).place == "Budaörs · 0 km"


def test_distance_sort_nearest_first_missing_last(db):
    a, b, c, d = jobs_of(db, *({"title": n} for n in "abcd"))
    jobs = [at_km(a, 40), at_km(b, None), at_km(c, 5), at_km(d, None)]
    assert titles(sort_jobs(jobs, "distance")) == ["c", "a", "b", "d"]


def test_with_distances_stamps_each_job(db):
    near, far, remote, nowhere = jobs_of(
        db,
        {"location": "Budaörs"},
        {"location": "Hibrid • Debrecen"},
        {"location": "Távmunka • Budapest"},
        {"location": None},
    )
    home = home_town("Budapest")
    stamped = with_distances([near, far, remote, nowhere], home)
    kms = [job.view.distance_km for job in stamped]
    assert kms[0] is not None and kms[0] < 20
    assert kms[1] is not None and 190 < kms[1] < 200
    assert kms[2:] == [None, None]
    assert [j.view.distance_km for j in with_distances([near], None)] == [None]


def test_card_hours_tag_without_employment_shows_only_the_hours(db):
    # No employment items: "Hours not stated · 30 h/wk" would contradict itself.
    job = feed_job(db, ai_facts(weekly_hours=30), employment=())
    assert card_info(job).facts[-1] == Fact("schedule", "30 h/wk")


# ---- Saved's two groups (docs/superpowers/plans/2026-11-17-web-saved-applied.md) ----


def _rows(*pairs: tuple[int, str | None]) -> list[sqlite3.Row]:
    """Real sqlite3.Rows with a decision_id and an applied_at, in the given order."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    union = " UNION ALL ".join(
        "SELECT ? AS decision_id, ? AS applied_at" for _ in pairs
    )
    return conn.execute(union, [v for pair in pairs for v in pair]).fetchall()


def _ids(groups: list[display.SavedGroup]) -> list[tuple[str, list[int]]]:
    return [(g.name, [r["decision_id"] for r in g.rows]) for g in groups]


def test_saved_groups_keep_the_servers_order_for_saved():
    groups = display.saved_groups(_rows((3, None), (2, None), (1, None)))
    assert _ids(groups) == [("saved", [3, 2, 1])]


def test_saved_groups_applied_newest_first_after_saved():
    groups = display.saved_groups(
        _rows(
            (4, "2026-10-20T09:00:00+02:00"),
            (3, None),
            (2, "2026-10-22T09:00:00+02:00"),
        )
    )
    assert _ids(groups) == [("saved", [3]), ("applied", [2, 4])]


def test_saved_groups_leave_out_an_empty_group():
    applied = _rows((1, "2026-10-20T09:00:00+02:00"))
    assert [g.name for g in display.saved_groups(applied)] == ["applied"]
    assert display.saved_groups([]) == []


def test_requirements_show_qualifications(db):
    facts = ai_facts(
        skills_required=["Excel"],
        qualifications_required=["B kategóriás jogosítvány"],
        qualifications_preferred=["ACCA"],
    )
    assert detail_info(feed_job(db, facts)).requirements[-2:] == (
        ("Skills", "Excel"),
        ("Qualifications", "Category B driving licence"),
    )
    assert "Qualifications" not in dict(
        detail_info(feed_job(db, ai_facts())).requirements
    )
