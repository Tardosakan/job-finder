"""What the app works out from an ad's card is in the app's language, not the site's:
countries, pay in another currency, years, the driving licence. The ad's own words show in
English when the AI wrote them so (Facts.english); Hungarian mode shows the ad's."""

import pytest
from factories import ai_facts
from test_display import feed_job

from job_finder.extract.facts import Place
from job_finder.web.display import (
    card_info,
    detail_info,
    in_app_words,
    row_info,
    saved_title,
)
from job_finder.web.strings import use_language


@pytest.fixture(autouse=True)
def back_to_english():
    yield
    use_language("en")


@pytest.mark.parametrize(
    ("stated", "english", "hungarian"),
    [
        ("Svájc", "Switzerland", "Svájc"),
        ("HU", "Hungary", "Magyarország"),
        ("Budapest, Hungary", "Budapest, Hungary", "Budapest, Magyarország"),
        ("Győr", "Győr", "Győr"),
    ],
)
def test_countries(db, stated, english, hungarian):
    job = feed_job(db, ai_facts(places=[Place(settlement=stated, county=None)]))
    use_language("en")
    assert card_info(job).place.startswith(english)
    assert english in row_info(job, None, []).meta
    use_language("hu")
    assert card_info(job).place.startswith(hungarian)


@pytest.mark.parametrize(
    ("stated", "english"),
    [
        ("39 USD/óra", "39 USD/hr"),
        ("3 000 - 6 000 EUR havi", "3 000 - 6 000 EUR/mo"),
        ("90 000 USD éves", "90 000 USD/yr"),
        ("Br. 3 000 EUR havi bér", "gross 3 000 EUR/mo"),
        ("560 - 600 EUR", "560 - 600 EUR"),
    ],
)
def test_pay_in_another_currency(db, stated, english):
    job = feed_job(db, salary=stated)
    assert card_info(job).salary.amount == english
    use_language("hu")
    assert card_info(job).salary.amount == stated


def test_more_than_ten_years(db):
    job = feed_job(db, ai_facts(), experience=">10 év tapasztalat")
    assert dict(detail_info(job).requirements)["Experience"] == "At least 10 years"


def test_the_driving_licence_in_both(db):
    wanted = ["'B' kategóriás jogosítvány", "C kategóriás vezetői engedély", "ACCA"]
    job = feed_job(db, ai_facts(qualifications_required=wanted))
    assert dict(detail_info(job).requirements)["Qualifications"] == (
        "Category B driving licence, Category C driving licence, ACCA"
    )


def test_a_sites_job_field_is_no_skill(db):
    tags = ("IT / Informatika", "FULL_TIME")
    unread = feed_job(db, source="cvonline", tags=tags)
    assert "Skills" not in dict(detail_info(unread).requirements)


def test_a_tech_stack_is_skills(db):
    stack = feed_job(db, tags=("SQL",))
    assert dict(detail_info(stack).requirements)["Skills"] == "SQL"


def test_full_time_however_a_site_writes_it(db):
    assert card_info(feed_job(db, employment=("Full-time",))).employment == "Full-time"


ENGLISH = {
    "title": "System administrator",
    "key_tasks": ["Answering calls"],
    "skills_required": ["bookkeeping", "SAP"],
    "qualifications_required": [],
}
AD = {
    "key_tasks": ["bejövő hívások fogadása"],
    "skills_required": ["könyvelés", "SAP"],
    "qualifications_required": ["mérlegképes könyvelő"],
}


def test_the_ads_words_follow_the_apps_language(db):
    job = feed_job(db, ai_facts(**AD, english=ENGLISH), title="Rendszergazda")
    assert card_info(job).title == "System administrator"
    assert row_info(job, None, []).card.title == "System administrator"
    assert card_info(job).tasks == ("Answering calls",)
    assert detail_info(job).key_tasks == ("Answering calls",)
    shown = dict(detail_info(job).requirements)
    assert shown["Skills"] == "bookkeeping, SAP"
    # A list the AI left out stays as the ad has it.
    assert shown["Qualifications"] == "mérlegképes könyvelő"
    use_language("hu")
    assert card_info(job).title == "Rendszergazda"
    assert detail_info(job).key_tasks == ("bejövő hívások fogadása",)


def test_english_adds_nothing_the_ad_does_not_list(db):
    facts = ai_facts(**AD | {"skills_required": []}, english=ENGLISH)
    shown = in_app_words(feed_job(db, facts).view.facts)
    assert shown.skills_required == []
    assert shown.key_tasks == ENGLISH["key_tasks"]


def test_an_ad_read_before_shows_as_written(db):
    job = feed_job(db, ai_facts(**AD), title="Rendszergazda")
    assert card_info(job).title == "Rendszergazda"
    assert card_info(job).tasks == ("bejövő hívások fogadása",)


def test_rules_still_read_the_ads_own_words(db):
    job = feed_job(db, ai_facts(**AD, english=ENGLISH), title="Rendszergazda")
    assert job.view.title == "Rendszergazda"
    assert job.view.facts.skills_required == ["könyvelés", "SAP"]


@pytest.mark.parametrize(
    ("language", "added", "title"),
    [("en", 0, "Tester"), ("hu", 0, "Tesztelő"), ("en", 1, "Tesztelő")],
)
def test_saved_title(language, added, title):
    use_language(language)
    row = {"title": "Tesztelő", "title_en": "Tester", "added": added}
    assert saved_title(row) == title  # type: ignore[arg-type]
