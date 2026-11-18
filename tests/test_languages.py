"""Part 2: each request speaks its account's language (docs/plan-languages.md)."""

import html
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_web import JSON, ME, make_db, web_settings

from job_finder.db import open_db
from job_finder.db.accounts import add_account
from job_finder.web.app import create_app
from job_finder.web.display import _thousands, dollars
from job_finder.web.strings import (
    catalogue,
    in_both,
    js_strings,
    t,
    t_in,
    use_language,
)

ANNA = {"Tailscale-User-Login": "anna@example.com"}


@pytest.fixture(autouse=True)
def english_after():
    """use_language() in a test must not reach the next one."""
    yield
    use_language("en")


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda", "Linux rendszergazda")
    conn = open_db(path)
    add_account(conn, "anna", login="anna@example.com", language="hu")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def test_t_follows_the_language():
    use_language("hu")
    assert t("offline.retry") == catalogue("hu")["offline.retry"] == "Újra"
    use_language("en")
    assert t("offline.retry") == "Retry"


def test_js_strings_follow_the_language():
    use_language("hu")
    assert js_strings()["not_saved"] == catalogue("hu")["js.not_saved"]


def test_two_accounts_each_get_their_language(client):
    for _ in range(3):
        assert '<html lang="hu"' in client.get("/me", headers=ANNA).text
        assert '<html lang="en"' in client.get("/me", headers=ME).text


def test_api_labels_follow_the_language(client):
    for headers, language in ((ANNA, "hu"), (ME, "en")):
        feed = client.get("/api/feed", headers=headers).json()
        job = client.get(
            f"/api/jobs/{feed['jobs'][0]['posting_id']}", headers=headers
        ).json()
        assert job["score_label"].startswith(catalogue(language)["detail.score"])


def test_settings_language_round_trip(client):
    assert client.get("/api/settings", headers=ME).json()["language"] == "en"
    answer = client.post("/api/settings", headers=JSON, json={"language": "hu"})
    assert answer.status_code == 200
    assert answer.json()["language"] == "hu"
    assert '<html lang="hu"' in client.get("/", headers=ME).text


def test_settings_rejects_other_languages(client):
    answer = client.post("/api/settings", headers=JSON, json={"language": "de"})
    assert answer.status_code == 422
    assert client.get("/api/settings", headers=ME).json()["language"] == "en"


def test_settings_has_the_language_switch(client):
    page = client.get("/settings", headers=ANNA).text
    assert 'data-language-choice="hu" aria-pressed="true"' in page
    assert 'data-language-choice="en" aria-pressed="false"' in page
    assert catalogue("hu")["me.language"] in page


def test_settings_speaks_hungarian(client):
    from bs4 import BeautifulSoup

    page = html.unescape(client.get("/settings", headers=ANNA).text)
    text = BeautifulSoup(page, "html.parser").get_text(" ", strip=True)
    hu, en = catalogue("hu"), catalogue("en")
    # Every heading and label on the page, not one word of it.
    keys = ("me.settings", "me.pay", "me.pay_sub", "me.language", "me.cv_after_like")
    for key in keys:
        assert hu[key] in text, key
        if en[key] != hu[key]:
            assert en[key] not in text, key


def test_filters_speaks_hungarian(db_path, client):
    from bs4 import BeautifulSoup

    from job_finder.db.preferences import save_form
    from job_finder.rank.form import FilterForm

    conn = open_db(db_path)
    anna = conn.execute("SELECT id FROM profiles WHERE name = 'anna'").fetchone()[0]
    save_form(
        conn, anna, FilterForm(languages=("english",), level="entry"), "confirmed"
    )
    conn.commit()
    conn.close()
    page = html.unescape(client.get("/filters", headers=ANNA).text)
    text = BeautifulSoup(page, "html.parser").get_text(" ", strip=True)
    hu = catalogue("hu")
    for key in ("filters.where", "filters.level", "filters.level_entry"):
        assert hu[key] in text
    assert hu["filters.hide_titles"] in text
    assert "angol" in text and "English" not in text


@pytest.mark.parametrize(
    ("change", "key", "values"),
    [
        ({"places": ["Debrecenn"]}, "filters.error.place", {"word": "Debrecenn"}),
        ({"languages": ["klingon"]}, "filters.error.language", {"word": "klingon"}),
        (
            {"level": "entry", "max_years": 31},
            "filters.error.years",
            {"low": 1, "high": 30},
        ),
        (
            {"hide_titles": [f"w{n}" for n in range(31)]},
            "filters.error.title_words",
            {"most": 30},
        ),
        (
            {"places": ["x" * 81]},
            "filters.error.too_long",
            {"length": 80, "word": "x" * 81},
        ),
    ],
)
def test_form_refusals_speak_hungarian(client, change, key, values):
    empty = {
        "places": [],
        "remote_ok": False,
        "level": None,
        "max_years": None,
        "languages": [],
        "hide_titles": [],
    }
    response = client.post(
        "/api/filters/form",
        json={**empty, **change},
        headers={**ANNA, "Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == catalogue("hu")[key].format(**values)


# Task 4: the pages with no account behind them, and numbers.


def test_in_both_is_hungarian_first():
    assert in_both("error.not_allowed") == "Nincs hozzáférés\nNot allowed"
    assert in_both("offline.retry") == "Újra\nRetry"


def test_the_refusal_is_in_both_languages_after_a_hungarian_request(client):
    # A request with no account after a Hungarian one: nothing of hers carries over.
    client.get("/", headers=ANNA)
    response = client.get("/", headers={"Tailscale-User-Login": "nobody@x"})
    assert response.status_code == 403
    assert response.text == in_both("error.not_allowed")


def test_offline_page_in_both_languages_hungarian_first(client):
    page = html.unescape(client.get("/offline", headers=ME).text)
    assert '<html lang="hu">' in page
    for key in ("offline.title", "offline.tailscale", "offline.asus"):
        hungarian, english = catalogue("hu")[key], catalogue("en")[key]
        assert page.index(hungarian) < page.index(english), key
    # The same in both, whoever's phone cached it.
    assert page == html.unescape(client.get("/offline", headers=ANNA).text)


def test_thousands_suffix_follows_the_language():
    use_language("hu")
    assert _thousands(540_000) == "540e"
    use_language("en")
    assert _thousands(540_000) == "540k"


def test_dollars_use_the_language_decimal_mark():
    use_language("hu")
    assert dollars(5) == "$5,00"
    use_language("en")
    assert dollars(0.5) == "$0.50"


# Final review: Hungarian wording that broke on real values.


def test_hu_salary_ends_need_no_vowel_harmony():
    from job_finder.web.display import _amount

    use_language("hu")
    assert _amount(500_000, None) == "legalább 500\u00a0000"
    assert _amount(None, 800_000) == "legfeljebb 800\u00a0000"


@pytest.mark.parametrize(
    "key", ["cv.working.mirror", "cv.done.mirror", "cv.mirror.draft_waiting"]
)
def test_hu_language_names_start_the_sentence(key):
    # Filled with "Magyar" / "Angol": "A(z) Magyar …" is not Hungarian.
    text = t_in("hu", key, language=catalogue("hu")["cv.language_en"])
    assert text.startswith("Angol ")
