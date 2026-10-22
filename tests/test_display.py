import re
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from factories import ai_facts, card

from job_finder.db.postings import active_postings, upsert_cards
from job_finder.extract.facts import Facts, LanguageReq, Place
from job_finder.rank.feed import FeedJob
from job_finder.rank.prefs import Keywords, Preference
from job_finder.rank.ranker import job_view, rank
from job_finder.web import display
from job_finder.web.display import (
    CardSalary,
    SalaryView,
    card_info,
    detail_info,
    huf,
    parse_card_salary,
    salary_view,
    signed,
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
    view = job_view(row, row["detail_text"], facts)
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
        "Gross per month",
        nb("600 000 – 700 000 Ft gross"),
    )
    assert salary.line == nb("600 000 – 700 000 Ft · Gross per month")


def test_salary_card_equal_ends_one_figure(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(650_000, 650_000, "net", "hour"))
    salary = salary_view(feed_job(db, salary="Nettó 650e - 650e Ft").view)
    assert (salary.amount, salary.basis) == (nb("650 000"), "Net per hour")


def test_salary_card_without_basis_or_period(db, monkeypatch):
    card_text_parses_as(monkeypatch, CardSalary(600_000, 600_000, None, None))
    salary = salary_view(feed_job(db, salary="600e Ft").view)
    assert salary.basis == "Gross or net not stated"
    assert salary.short == nb("600 000 Ft")


def test_salary_card_text_that_does_not_parse_is_shown_as_written(db, monkeypatch):
    card_text_parses_as(monkeypatch, None)
    salary = salary_view(feed_job(db, salary="Megegyezés szerint").view)
    assert salary == SalaryView(
        "Megegyezés szerint", "", "As the ad says", "Megegyezés szerint"
    )
    assert salary.line == "Megegyezés szerint · As the ad says"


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
    assert salary.basis == "Per month, from the ad text, gross or net not stated"
    assert salary.short == nb("1 000 000 Ft")


def test_salary_ai_range_hourly(db):
    job = feed_job(
        db, ai_facts(salary_min_huf=2145, salary_max_huf=2327, salary_period="hour")
    )
    salary = salary_view(job.view)
    assert salary.amount == nb("2 145 – 2 327")
    assert salary.basis == "Per hour, from the ad text, gross or net not stated"


def test_salary_ai_only_one_end(db):
    low = feed_job(db, ai_facts(salary_min_huf=400_000, salary_period="month"))
    assert salary_view(low.view).amount == nb("from 400 000")
    db.execute("DELETE FROM postings")
    high = feed_job(db, ai_facts(salary_max_huf=500_000, salary_period="year"))
    assert salary_view(high.view).amount == nb("up to 500 000")
    assert salary_view(high.view).basis.startswith("Per year")


def test_salary_ai_period_unknown(db):
    job = feed_job(db, ai_facts(salary_min_huf=300_000, salary_max_huf=300_000))
    assert salary_view(job.view).basis == "From the ad text, gross or net not stated"


def test_salary_not_posted(db):
    salary = salary_view(feed_job(db).view)
    assert salary.amount is None
    assert salary.line == salary.short == "Salary not posted"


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
    assert info.salary == salary_view(job.view)
    assert info.score == "0"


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


def test_card_score_and_hide_reasons(db):
    prefs = [
        Preference(
            "senior", "experience", Keywords(("senior",), ("title",)), "hide", 0
        ),
        Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2),
    ]
    info = card_info(feed_job(db, prefs=prefs, title="Senior Linux mérnök"))
    assert info.score == "+2"
    assert info.hide_reasons == ("✕ senior: senior",)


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
        ai_facts(key_tasks=["Felhasználók támogatása", "Hálózat üzemeltetése"]),
        prefs=prefs,
        title="t1 t2 t3 t4 t5",
    )
    detail = detail_info(job)
    assert detail.key_tasks == ("Felhasználók támogatása", "Hálózat üzemeltetése")
    assert detail.posted == "2026-10-17"
    assert detail.url == "https://www.profession.hu/allas/x-1"
    assert len(detail.reasons) == 5  # every reason, not the top 3
    assert detail.reasons[0] == "+5 term 5: t5"
    assert detail.facts_source == "ai"


def test_detail_card_facts_have_no_tasks(db):
    detail = detail_info(feed_job(db, posted_on=None, posted_text="3 napja"))
    assert detail.key_tasks == ()
    assert detail.facts_source == "card"
    assert detail.posted == "3 napja"


def test_card_shows_region_not_stated(db):
    unclear = feed_job(db, ai_facts(work_mode="remote"))
    db.execute("UPDATE postings SET place_unclear = 1")
    (row,) = active_postings(db, seen_since=TODAY, today=TODAY)
    view = job_view(row, None, ai_facts(work_mode="remote"))
    marked = FeedJob(row, view, rank(view, []))
    assert card_info(marked).region_unclear is True
    assert card_info(unclear).region_unclear is False
    html = _render_card(marked)
    assert "Remote · region not stated" in html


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
    env.globals.update(card_info=card_info, detail_info=detail_info, t=t_html)
    return env.get_template("_card.html").render(job=job, tab="feed.html")
