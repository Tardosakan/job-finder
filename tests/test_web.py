import hashlib
import html
import importlib
import json
import re
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag
from factories import ai_facts, card
from fastapi.testclient import TestClient

from job_finder import cli
from job_finder.config import Settings
from job_finder.db import open_db
from job_finder.db.accounts import add_account, set_login
from job_finder.db.extractions import save_extraction
from job_finder.db.postings import upsert_cards
from job_finder.db.preferences import replace_preferences, save_form
from job_finder.db.runs import finish_run, start_run
from job_finder.db.searches import ensure_default_profile
from job_finder.extract.facts import Facts, LanguageReq
from job_finder.health import Problem
from job_finder.rank.fingerprint import prefs_fingerprint
from job_finder.rank.form import FilterForm, FilterState
from job_finder.rank.prefs import (
    Keywords,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
)
from job_finder.web.app import (
    LOGIN_HEADER,
    NextRun,
    RunStatus,
    create_app,
    next_run,
    run_status,
    run_time,
)
from job_finder.web.display import short_date
from job_finder.web.strings import catalogue

LOGIN = "Me@Example.com"
ME = {"Tailscale-User-Login": " me@example.com "}  # case and spaces don't matter
# How swipe.js and saved.js POST: every write must say it is JSON (CSRF protection).
JSON = {**ME, "Content-Type": "application/json"}

PREFS = [
    Preference("senior", "experience", Keywords(("senior",), ("title",)), "hide", 0),
    Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2),
]


def web_settings(db_path: Path) -> Settings:
    return Settings(
        db_path=db_path,
        log_dir=db_path.parent / "logs",
        request_interval=5.0,
        retry_wait=30.0,
        discord_webhook_url=None,
    )


def my_account(conn: sqlite3.Connection) -> int:
    """The default account, opened by LOGIN: what the phone's requests come as."""
    profile_id = ensure_default_profile(conn)
    set_login(conn, "default", LOGIN)
    return profile_id


def make_db(path: Path, *titles: str, run_id_started: datetime | None = None) -> None:
    conn = open_db(path)
    replace_preferences(conn, my_account(conn), PREFS)
    run_id = None
    if run_id_started is not None:
        run_id = start_run(conn, started_at=run_id_started)
    jobs = [replace(card(n), title=t) for n, t in enumerate(titles, start=1)]
    upsert_cards(conn, jobs, seen_on=date.today(), run_id=run_id)
    conn.commit()
    conn.close()


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda", "Linux rendszergazda", "Senior Linux mérnök")
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def text_of(response) -> str:
    """The page with its entities decoded: the catalogue's apostrophes come as &#39;."""
    return html.unescape(response.text)


# --- the login check ---------------------------------------------------------------


def test_auth_right_login_200(client):
    assert client.get("/", headers=ME).status_code == 200


def test_auth_wrong_login_403(client):
    response = client.get("/", headers={"Tailscale-User-Login": "someone@else.com"})
    assert response.status_code == 403
    # No account behind it, so no language: both, Hungarian first (Part 2).
    assert response.text == "Nincs hozzáférés\nNot allowed"


def test_auth_missing_header_403(client):
    assert client.get("/").status_code == 403
    assert client.get("/", headers={"Tailscale-User-Login": ""}).status_code == 403


def test_auth_applies_to_static_and_sw(client):
    assert client.get("/static/app.css", headers=ME).status_code == 200
    for path in ("/static/app.css", "/sw.js", "/manifest.webmanifest", "/saved"):
        assert client.get(path).status_code == 403, path


def test_login_case_and_spaces(client):
    assert (
        client.get("/", headers={LOGIN_HEADER: " ME@example.COM "}).status_code == 200
    )


def test_login_of_no_account_403(db_path):
    conn = open_db(db_path)
    add_account(conn, "anna")  # an account without a login opens nothing
    conn.commit()
    conn.close()
    client = TestClient(create_app(web_settings(db_path)))
    assert client.get("/", headers={LOGIN_HEADER: "anna"}).status_code == 403


# --- job-finder web ----------------------------------------------------------------


@pytest.fixture
def served(monkeypatch) -> list[dict]:
    import uvicorn

    calls: list[dict] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: calls.append(kw))
    return calls


def test_web_refuses_without_any_login(tmp_path, served, capsys):
    path = tmp_path / "jobs.db"
    conn = open_db(path)
    ensure_default_profile(conn)
    conn.commit()
    conn.close()
    assert cli.main(["web"], settings=web_settings(path)) == 2
    assert (
        "no account has a login: run job-finder account login default"
        in capsys.readouterr().err
    )
    assert served == []


def test_web_starts_with_a_login(db_path, served):
    assert cli.main(["web"], settings=web_settings(db_path)) == 0
    assert len(served) == 1


def test_web_refuses_non_loopback_host(db_path, served, capsys):
    s = web_settings(db_path)
    for host in ("0.0.0.0", "192.168.1.10", "::"):
        assert cli.main(["web", "--host", host], settings=s) == 2
    assert "only listens on 127.0.0.1" in capsys.readouterr().err
    assert served == []


def test_web_refuses_old_schema(v3_db_path, served, capsys):
    assert cli.main(["web"], settings=web_settings(v3_db_path)) == 2
    assert "run `job-finder init` to migrate" in capsys.readouterr().err
    assert served == []
    conn = sqlite3.connect(v3_db_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3  # not migrated
    conn.close()


def test_web_serves_on_loopback_with_one_worker(db_path, served):
    for host in ("127.0.0.1", "localhost", "::1"):
        assert (
            cli.main(
                ["web", "--host", host, "--port", "9000"],
                settings=web_settings(db_path),
            )
            == 0
        )
    assert served[0] == {
        "host": "127.0.0.1",
        "port": 9000,
        "workers": 1,
        "proxy_headers": False,
    }
    assert [c["host"] for c in served] == ["127.0.0.1", "localhost", "::1"]
    assert cli.main(["web"], settings=web_settings(db_path)) == 0
    assert served[-1]["port"] == 8765  # Settings.web_port


# --- the feed page -----------------------------------------------------------------


def test_feed_shows_cards_best_first(client):
    page = client.get("/", headers=ME).text
    assert page.index("Linux rendszergazda") < page.index(">Rendszergazda<")
    assert "Senior Linux mérnök" not in page  # hidden
    assert "linux: linux" in page
    assert "Ad not read yet" in page


def test_feed_escapes_ad_text(tmp_path):
    make_db(tmp_path / "x.db", "<script>alert(1)</script>")
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    page = client.get("/", headers=ME).text
    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;" in page


def test_feed_shows_at_most_30_cards(tmp_path):
    make_db(tmp_path / "x.db", *(f"Helpdesk {n}" for n in range(35)))
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    assert client.get("/", headers=ME).text.count('class="jf-card"') == 30


def test_feed_empty_state_counts_hidden(tmp_path):
    make_db(tmp_path / "x.db", "Senior Linux mérnök")
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    page = text_of(client.get("/", headers=ME))
    assert "That's all for today" in page
    assert "Your filters hide 1 job right now" in page
    assert re.search(r"New jobs (today|tomorrow) by about 07:00", page)
    empty = BeautifulSoup(page, "html.parser").select_one(".jf-empty")
    assert empty is not None and empty.select_one('a[href="/filters"]') is not None


def test_next_run_today_before_the_timer_tomorrow_after():
    morning = datetime(2026, 10, 23, 6, 59).astimezone()
    assert next_run(morning) == NextRun(today=True, time="07:00")
    assert next_run(morning.replace(hour=7, minute=0)).today is False
    assert next_run(morning.replace(hour=22)).today is False


def test_feed_notes_run_in_progress(tmp_path):
    started = datetime.now().astimezone() - timedelta(minutes=10)
    make_db(tmp_path / "x.db", "Helpdesk", run_id_started=started)
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    page = text_of(client.get("/", headers=ME))
    assert "Today's run is still going" in page
    assert "New jobs appear here when it's done." in page
    assert "Helpdesk" not in page
    assert "That's all for now" not in page  # not "no jobs today"


def test_feed_header_shows_last_run_status(db_path):
    conn = open_db(db_path)
    started = datetime(2025, 10, 19, 7, 3).astimezone()
    run_id = start_run(conn, started_at=started)
    problem = Problem("failed", "profession.hu blocked us (403)")
    finish_run(
        conn,
        run_id,
        finished_at=started,
        status="failed",
        new=0,
        seen=0,
        problems=[problem],
    )
    conn.close()
    client = TestClient(create_app(web_settings(db_path)))
    feed = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    assert feed.select_one(".jf-banner") is None  # on Me, not over the cards
    dot = feed.select_one('header a.jf-avatar[href="/me"] .jf-avatar__dot')
    assert dot is not None and dot["data-level"] == "error"
    page = client.get("/me", headers=ME).text
    banner = BeautifulSoup(page, "html.parser").select_one("main .jf-banner--error")
    assert banner is not None and banner["role"] == "alert"
    text = banner.get_text(" ", strip=True)
    assert "Sun 19 Oct 2025 07:03: the run failed" in text
    assert "profession.hu blocked us (403)" in text
    assert "Details: job-finder runs on the Asus." in text


def test_no_tab_bar_the_feed_is_home(client):
    # The decision bar owns the bottom of the screen; the rest is in the top bar.
    feed = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    assert feed.select_one("nav") is None
    actions = feed.select("body > header.jf-topbar > a")
    # Filters lives in Me, as on Android (the author, 2026-11-17).
    assert [a["href"] for a in actions] == ["/saved", "/me"]
    assert actions[0]["aria-label"] == "Saved"
    assert client.get("/hidden", headers=ME).status_code == 404
    for path in ("/saved", "/me"):
        soup = BeautifulSoup(client.get(path, headers=ME).text, "html.parser")
        back = soup.select_one("header.jf-topbar > a:first-child")
        assert back is not None and back["href"] == "/", path
        assert back["aria-label"] == "Back to the feed"


def test_me_is_the_round_button_in_every_top_bar(client):
    for path in ("/", "/saved", "/filters", "/me"):
        soup = BeautifulSoup(client.get(path, headers=ME).text, "html.parser")
        me = soup.select_one('header.jf-topbar a.jf-avatar[href="/me"]')
        assert me is not None, path
        assert me["aria-label"] == "Me"
        assert me.select_one(".jf-avatar__dot") is None  # no run problem
        assert (me.get("aria-current") == "page") == (path == "/me")


# --- the run status -------------------------------------------------------------------

NOW = datetime(2026, 10, 23, 9, 30).astimezone()


def run_db(path: Path, started: datetime, **finish) -> sqlite3.Connection:
    conn = open_db(path)
    run_id = start_run(conn, started_at=started)
    if finish:
        finish_run(conn, run_id, finished_at=started, seen=0, **finish)
    conn.commit()
    return conn


def test_run_time_words():
    at = NOW.replace(hour=7, minute=0)
    assert run_time(at, NOW) == "Today 07:00"
    assert run_time(at - timedelta(days=1), NOW) == "Yesterday 07:00"
    assert run_time(at - timedelta(days=2), NOW) == "Wed 21 Oct 07:00"
    last_year = datetime(2025, 12, 30, 7, 0).astimezone()  # winter time: its own offset
    assert run_time(last_year, NOW) == "Tue 30 Dec 2025 07:00"


def test_run_time_keeps_the_runs_own_dst_offset():
    # Europe/Budapest: summer time ended on 25 Oct 2026; a run from before still says 07:00.
    summer_run = datetime(2026, 10, 24, 7, 0).astimezone()
    winter_now = datetime(2026, 10, 26, 9, 30).astimezone()
    assert run_time(summer_run, winter_now) == "Sat 24 Oct 07:00"


def test_run_status_ok_today(tmp_path):
    started = NOW.replace(hour=7, minute=0)
    conn = run_db(tmp_path / "x.db", started, status="ok", new=14, problems=[])
    assert run_status(conn, now=NOW) == RunStatus(
        "ok", "Today 07:00", 14, [], started.isoformat(timespec="seconds")
    )


def test_run_status_none_before_the_first_run(tmp_path):
    conn = open_db(tmp_path / "x.db")
    assert run_status(conn, now=NOW) is None


def test_run_status_older_day_with_a_warning(tmp_path):
    started = NOW.replace(day=21, hour=7, minute=6)
    problem = Problem("warning", "left 9 email(s) in the inbox")
    conn = run_db(
        tmp_path / "x.db", started, status="warning", new=1, problems=[problem]
    )
    assert run_status(conn, now=NOW) == RunStatus(
        "warning",
        "Wed 21 Oct 07:06",
        1,
        ["left 9 email(s) in the inbox"],
        started.isoformat(timespec="seconds"),
    )


def test_run_status_going_then_stuck(tmp_path):
    conn = run_db(tmp_path / "x.db", NOW - timedelta(minutes=10))
    status = run_status(conn, now=NOW)
    assert status is not None and status.level == "going"
    # Past the feed's guard a "running" run has crashed: say so, don't wait forever.
    status = run_status(conn, now=NOW + timedelta(hours=9))
    assert status is not None and status.level == "stuck"


def test_status_line_and_banners_on_the_page(tmp_path):
    path = tmp_path / "x.db"
    make_db(path, "Helpdesk")
    started = datetime.now().astimezone().replace(hour=0, minute=1)
    run_db(path, started, status="ok", new=0, problems=[]).close()
    client = TestClient(create_app(web_settings(path)))
    page = text_of(client.get("/", headers=ME))
    assert "Today 00:01, no new jobs" in page
    assert "jf-banner" not in page

    run_db(path, started, status="warning", new=2, problems=[]).close()
    saved = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    assert saved.select_one(".jf-banner, .jf-status") is None
    me = saved.select_one("a.jf-avatar")
    assert me is not None and me["aria-label"] == "Me: the last run had problems"
    dot = me.select_one(".jf-avatar__dot")
    assert dot is not None and dot["data-level"] == "warning"
    page = text_of(client.get("/me", headers=ME))
    assert "Today 00:01, 2 new jobs, with problems" in page
    assert "jf-banner--warning" in page


# --- theme and Me ---------------------------------------------------------------------


def theme_of(client: TestClient, path: str = "/", **cookies: str) -> str:
    client.cookies.clear()
    for name, value in cookies.items():
        client.cookies.set(name, value)
    soup = BeautifulSoup(client.get(path, headers=ME).text, "html.parser")
    html_tag = soup.select_one("html")
    assert html_tag is not None
    return str(html_tag["data-theme"])


def test_theme_cookie_sets_data_theme(client):
    assert theme_of(client) == "dark"
    assert theme_of(client, jf_theme="light") == "light"
    assert theme_of(client, "/saved", jf_theme="light") == "light"
    assert theme_of(client, jf_theme="dark") == "dark"
    assert theme_of(client, jf_theme="<script>") == "dark"


def test_theme_color_follows_the_theme(client):
    client.cookies.set("jf_theme", "light")
    page = client.get("/", headers=ME).text
    assert '<meta name="theme-color" content="#f3f5f8">' in page
    css = (STATIC / "app.css").read_text()
    assert "--surface: #f3f5f8" in css and "--surface: #101317" in css


def test_me_shows_the_theme_switch(client):
    client.cookies.set("jf_theme", "light")
    soup = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    choices = {
        str(b["data-theme-choice"]): b["aria-pressed"]
        for b in soup.select("[data-theme-choice]")
    }
    assert choices == {"dark": "false", "light": "true"}
    assert soup.select_one('script[src^="/static/prefs.js?v="]') is not None
    assert "Appearance" in soup.get_text()


def test_me_needs_the_login(client):
    assert client.get("/me").status_code == 403
    assert client.get("/me", headers={LOGIN_HEADER: "someone@else"}).status_code == 403


def test_settings_needs_the_login(client):
    assert client.get("/settings").status_code == 403
    headers = {LOGIN_HEADER: "someone@else"}
    assert client.get("/settings", headers=headers).status_code == 403


def test_settings_has_the_cv_switch_with_the_saved_choice(client):
    client.post("/api/settings", json={"cv_after_like": False}, headers=JSON)
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    # A Yes | No pair: the pressed one is the saved choice.
    pressed = soup.select('[data-cv-after-like][aria-pressed="true"]')
    assert [b["data-cv-after-like"] for b in pressed] == ["false"]
    assert len(soup.select("[data-cv-after-like]")) == 2


def test_me_links_settings_and_keeps_only_the_theme(client):
    soup = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    assert soup.select_one('main a.jf-item[href="/settings"]') is not None
    for hook in ("data-cv-after-like", "data-pay-choice", "data-language-choice"):
        assert soup.select_one(f"[{hook}]") is None
    assert soup.select("[data-theme-choice]")


def test_filters_back_goes_to_me(client):
    # Opened from Me (the Feed no longer links it), so Back goes there, as Settings'.
    soup = BeautifulSoup(client.get("/filters", headers=ME).text, "html.parser")
    back = soup.select_one("header.jf-topbar > a:first-child")
    assert back is not None and back["href"] == "/me"


def test_settings_cv_card_is_not_called_master_cv(client):
    # "Master CV" is the CV page's name (Me); this card is about the CVs for jobs.
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    headings = [h.get_text(strip=True) for h in soup.select("main h2")]
    assert "Master CV" not in headings
    assert "CVs for jobs" in headings


def test_settings_back_goes_to_me(client):
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    back = soup.select_one("header.jf-topbar a.jf-btn--icon")
    assert back is not None and back["href"] == "/me"


# --- the card front and its detail view ---------------------------------------------


def cards_of(page: str) -> dict[str, Tag]:
    """Each card on the page by its posting id."""
    soup = BeautifulSoup(page, "html.parser")
    return {str(c["data-posting-id"]): c for c in soup.select("article.jf-card")}


def front(card: Tag) -> str:
    """The card's own text, without its detail view's <template>."""
    parts = [c for c in card.children if isinstance(c, Tag) and c.name != "template"]
    return " ".join(part.get_text(" ", strip=True) for part in parts)


def detail(card: Tag) -> Tag:
    """The card's detail view, parsed apart: BeautifulSoup keeps a <template>'s text
    out of get_text(), as a browser keeps it off the page."""
    part = card.select_one("template.job-detail")
    assert part is not None
    return BeautifulSoup(part.decode_contents(), "html.parser")


def one_job_db(path: Path, prefs: list[Preference] = PREFS, **card_fields) -> None:
    conn = open_db(path)
    replace_preferences(conn, my_account(conn), prefs)
    upsert_cards(
        conn, [replace(card(1), **card_fields)], seen_on=date.today(), run_id=None
    )
    conn.commit()
    conn.close()


def extracted(path: Path, facts: Facts) -> None:
    """The AI has read posting 1's ad."""
    conn = open_db(path)
    save_extraction(
        conn,
        1,
        model="m",
        prompt_version="v",
        facts=facts,
        error=None,
        created_at=datetime.now().astimezone(),
    )
    conn.commit()
    conn.close()


def test_card_front_shows_six_fields(tmp_path):
    one_job_db(
        tmp_path / "x.db",
        title="Linux rendszergazda",
        company="Példa Kft.",
        location="Hibrid • Budapest XIII.kerület",
        employment=("Teljes munkaidő", "Alkalmazotti jogviszony"),
        salary="Br. 600e - 700e Ft havi bér",
    )
    page = TestClient(create_app(web_settings(tmp_path / "x.db"))).get("/", headers=ME)
    text = front(cards_of(page.text)["1"])
    for shown in (
        "Linux rendszergazda",
        "Példa Kft.",
        "Budapest",
        "Hybrid",
        "Full-time",
        "600\u00a0000 – 700\u00a0000 Ft",  # parsed, no-break spaces
        "Gross/mo",
    ):
        assert shown in text


def test_card_markup_score_age_facts_salary_in_that_order(tmp_path):
    two_days_ago = date.today() - timedelta(days=2)
    one_job_db(tmp_path / "x.db", salary="Br. 600e Ft havi bér", posted_on=two_days_ago)
    page = TestClient(create_app(web_settings(tmp_path / "x.db"))).get("/", headers=ME)
    card = cards_of(page.text)["1"]
    parts = [
        ".jf-card__head .jf-score",
        ".jf-card__head .jf-card__when",
        ".jf-card__title",
        ".jf-facts",
        ".jf-card__foot .jf-salary",
    ]
    order = list(card.descendants)
    places = []
    for part in parts:
        tag = card.select_one(part)
        assert tag is not None, part
        places.append(order.index(tag))
    assert places == sorted(places)
    assert card.select_one(".jf-card__when").get_text() == "2 days ago"  # type: ignore[union-attr]
    icons = [i.get_text() for i in card.select(":scope > .jf-facts .jf-icon")]
    assert icons == ["location_on", "home_work", "schedule"]


def test_no_score_is_placed_absolutely():
    # The design system's rule: nothing sits over the card's text.
    css = (STATIC / "app.css").read_text()
    for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
        if "score" in selector:
            assert "absolute" not in body, selector


def test_card_front_salary_not_posted_and_unknowns(client):
    text = front(cards_of(client.get("/", headers=ME).text)["1"])
    assert "Salary not posted" in text
    assert "Hours not stated" in text
    assert "Place not given" in text


def test_card_front_score_and_no_reasons(client):
    card = cards_of(client.get("/", headers=ME).text)["2"]
    score = card.select_one(".jf-card__head .jf-score")
    assert score is not None and score.get_text(strip=True) == "+2"
    assert score["data-sign"] == "up"


def test_card_has_the_same_short_blocks_every_time(client):
    for each in cards_of(client.get("/", headers=ME).text).values():
        labels = [dt.get_text() for dt in each.select(":scope > .jf-card__req dt")]
        assert labels == ["Experience", "Languages", "Education"]
    card = cards_of(client.get("/", headers=ME).text)["2"]
    assert "linux: linux" not in front(card)  # reasons live in the detail view


def test_card_front_shows_up_to_three_tasks(tmp_path):
    path = tmp_path / "x.db"
    one_job_db(path)
    extracted(path, ai_facts(key_tasks=["a1", "b2", "c3", "d4"]))
    page = TestClient(create_app(web_settings(path))).get("/", headers=ME).text
    card = cards_of(page)["1"]
    tasks = [li.get_text() for li in card.select(".jf-card__tasks li")]
    assert tasks == ["a1", "b2", "c3"]
    assert "d4" in detail(card).get_text()  # the detail view has them all


def test_detail_is_an_inert_template(client):
    card = cards_of(client.get("/", headers=ME).text)["2"]
    template = card.select_one(":scope > template.job-detail")
    assert template is not None and "Key tasks" not in front(card)


def test_detail_header_has_the_score_and_a_total_row(client):
    card = cards_of(client.get("/", headers=ME).text)["2"]
    head = detail(card).select_one(".jf-detail__head")
    assert head is not None
    score = head.select_one(".jf-detail__scoreline .jf-score--lg")
    assert score is not None and score.get_text() == "+2"
    label = head.select_one(".jf-detail__scorelabel")
    assert label is not None and label.get_text().startswith("Match score, posted ")
    rows = detail(card).select(".jf-why li")
    assert [r.get_text(" ", strip=True) for r in rows] == [
        "linux: linux +2",
        "Score +2",
    ]
    assert "is-total" in rows[-1]["class"]


def test_detail_has_tasks_requirements_posted(tmp_path):
    path = tmp_path / "x.db"
    two_days_ago = date.today() - timedelta(days=2)
    one_job_db(path, experience="1-3 év tapasztalat", posted_on=two_days_ago)
    facts = ai_facts(
        key_tasks=["Felhasználókat támogattam"],
        min_years_experience=1,
        languages=[LanguageReq(language="english", level="basic", required=True)],
        education_required="secondary",
        skills_required=["Windows"],
    )
    extracted(path, facts)
    page = TestClient(create_app(web_settings(path))).get("/", headers=ME).text
    text = detail(cards_of(page)["1"]).get_text(" ", strip=True)
    for shown in (
        "Felhasználókat támogattam",
        "At least 1 year",
        "English (basic, required)",
        "Secondary school required",
        "Windows",
        "Match score, posted 2 days ago",
    ):
        assert shown in text
    assert "Ad not read yet" not in text


def test_detail_card_facts_note_and_no_tasks(client):
    text = detail(cards_of(client.get("/", headers=ME).text)["2"]).get_text(" ")
    assert "Ad not read yet: only the card's facts are shown." in text


def test_detail_lists_every_reason(tmp_path):
    prefs = [
        Preference(f"term {n}", "skill", Keywords((f"t{n}",), ("title",)), "boost", n)
        for n in range(1, 6)
    ]
    one_job_db(tmp_path / "x.db", prefs, title="t1 t2 t3 t4 t5")
    page = TestClient(create_app(web_settings(tmp_path / "x.db"))).get("/", headers=ME)
    reasons = detail(cards_of(page.text)["1"]).select(".jf-why li:not(.is-total)")
    texts = [r.get_text(" ", strip=True) for r in reasons]
    assert texts[:2] == ["term 5: t5 +5", "term 4: t4 +4"]
    assert len(reasons) == 5  # every one, not the top 3


def test_detail_links_to_ad(client):
    view = detail(cards_of(client.get("/", headers=ME).text)["2"])
    links = view.select("a")
    assert len(links) == 2  # the top bar's icon and the button under the reasons
    for link in links:
        assert link["href"] == "https://www.profession.hu/allas/x-2"
        assert link["target"] == "_blank"
        assert link["rel"] == ["noopener", "noreferrer"]
    assert links[0]["aria-label"] == "Open the ad on profession.hu"
    assert links[1].get_text(strip=True) == "Open on profession.huopen_in_new"
    site = view.select_one(".jf-topbar__title")
    assert site is not None and site.get_text() == "profession.hu"
    assert view.select_one("[data-close]") is not None


def test_detail_view_has_the_decision_bar(client):
    feed = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    view = feed.select_one("dialog.detail-view")
    assert view is not None
    assert decision_bar(view) == ["Not for me", "Undo the last decision", "Interested"]
    assert "Rescue" not in view.get_text()


def decision_bar(scope: Tag) -> list[str]:
    """The decision bar's buttons as a person hears them: text, or the label."""
    bar = scope.select_one(".jf-decide")
    assert bar is not None
    return [
        str(
            b.get("aria-label") or b.get_text(strip=True).removeprefix("close")
        ).removeprefix("favorite")
        for b in bar.select("button")
    ]


# --- swipes and undo ----------------------------------------------------------------


def swipe(client: TestClient, posting_id: int, how: str = "like", **extra):
    return client.post(
        "/decisions", json={"posting_id": posting_id, "swipe": how, **extra}, headers=ME
    )


def decisions(db_path: Path) -> list[sqlite3.Row]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM decisions ORDER BY id").fetchall()
    conn.close()
    return rows


def test_like_stores_snapshot(client, db_path):
    response = swipe(client, 2)  # "Linux rendszergazda": +2
    assert response.status_code == 200
    [row] = decisions(db_path)
    assert response.json() == {"decision_id": row["id"]}
    assert (row["posting_id"], row["swipe"]) == (2, "like")
    assert (row["score"], row["hidden"], row["facts_source"]) == (2, 0, "card")
    assert json.loads(row["reasons"]) == [
        {"action": "boost", "points": 2, "text": "linux: linux"}
    ]
    assert row["prefs_fingerprint"] == prefs_fingerprint(PREFS)
    assert row["applied_at"] is None


def test_pass_stores_snapshot_of_hidden_job(client, db_path):
    assert swipe(client, 3, "pass").status_code == 200  # "Senior Linux mérnök"
    [row] = decisions(db_path)
    assert (row["swipe"], row["score"], row["hidden"]) == ("pass", 2, 1)
    assert [r["action"] for r in json.loads(row["reasons"])] == ["hide", "boost"]


def test_snapshot_computed_server_side(client, db_path):
    response = swipe(
        client, 1, score=99, hidden=1, reasons=[], facts_source="ai", fingerprint="x"
    )
    assert response.status_code == 200
    [row] = decisions(db_path)
    assert (row["score"], row["hidden"], row["facts_source"]) == (0, 0, "card")
    assert row["prefs_fingerprint"] == prefs_fingerprint(PREFS)


def test_second_decision_409(client, db_path):
    assert swipe(client, 2).status_code == 200
    assert swipe(client, 2, "pass").status_code == 409
    assert [r["swipe"] for r in decisions(db_path)] == ["like"]


def test_running_run_posting_409(tmp_path):
    started = datetime.now().astimezone() - timedelta(minutes=10)
    make_db(tmp_path / "x.db", "Helpdesk", run_id_started=started)
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    assert swipe(client, 1).status_code == 409
    assert decisions(tmp_path / "x.db") == []


def test_unknown_or_closed_posting_404(client, db_path):
    assert swipe(client, 99).status_code == 404
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE postings SET closed_at = '2026-10-18' WHERE id = 1")
    conn.commit()
    conn.close()
    assert swipe(client, 1).status_code == 404
    assert decisions(db_path) == []


def test_bad_swipe_rejected(client, db_path):
    assert swipe(client, 1, "maybe").status_code == 422
    assert decisions(db_path) == []


def test_post_needs_the_login(client, db_path):
    response = client.post("/decisions", json={"posting_id": 1, "swipe": "like"})
    assert response.status_code == 403
    assert decisions(db_path) == []


def test_undo_deletes_latest(client, db_path):
    first = swipe(client, 1).json()["decision_id"]
    second = swipe(client, 2, "pass").json()["decision_id"]
    assert client.post(f"/decisions/{second}/undo", headers=JSON).status_code == 200
    assert [r["id"] for r in decisions(db_path)] == [first]


def test_undo_refuses_older_decision(client, db_path):
    first = swipe(client, 1).json()["decision_id"]
    swipe(client, 2)
    assert client.post(f"/decisions/{first}/undo", headers=JSON).status_code == 409
    assert client.post("/decisions/999/undo", headers=JSON).status_code == 409
    assert len(decisions(db_path)) == 2


def test_undoed_job_back_in_feed(client):
    decision_id = swipe(client, 2).json()["decision_id"]
    assert "Linux rendszergazda" not in client.get("/", headers=ME).text
    client.post(f"/decisions/{decision_id}/undo", headers=JSON)
    assert "Linux rendszergazda" in client.get("/", headers=ME).text


# --- saved and applied --------------------------------------------------------------


def applied(client: TestClient, decision_id: int):
    return client.post(f"/decisions/{decision_id}/applied", headers=JSON)


def saved_rows(page: str) -> list[str]:
    """The Saved list's rows, top to bottom, as HTML."""
    return page.split('<li class="jf-row saved-row"')[1:]


def test_saved_lists_likes_only_newest_first(client, db_path):
    swipe(client, 1)
    swipe(client, 2, "pass")
    swipe(client, 3)  # liked, though hidden: still the user's choice
    page = client.get("/saved", headers=ME).text
    assert "Linux rendszergazda" not in page
    rows = saved_rows(page)
    assert len(rows) == 2
    assert "Senior Linux mérnök" in rows[0] and ">Rendszergazda<" in rows[1]
    assert '<ul class="jf-list">' in page
    assert '<script src="/static/saved.js?v=' in page
    assert client.get("/static/saved.js", headers=ME).status_code == 200


def test_saved_row_has_no_score(client, db_path):
    # The author, 2026-11-19: the row looked squeezed; as Android's, no score on Saved,
    # so the title has the whole left side.
    swipe(client, 1)
    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")
    assert soup.select(".saved-row")
    assert not soup.select(".saved-row .jf-score")


def test_saved_row_meta_and_link(client, db_path):
    swipe(client, 1)
    swipe(client, 3)
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE decisions SET decided_at = '2026-10-21T09:30:00+02:00'")
    conn.execute("UPDATE postings SET company = 'Acme Kft.' WHERE id = 1")
    conn.commit()
    conn.close()
    no_company, row = saved_rows(client.get("/saved", headers=ME).text)
    assert "Acme Kft. · Saved 21 Oct" in row
    assert '<p class="jf-row__meta">Saved 21 Oct <span class="jf-icon"' in no_company
    # A tap opens the ad on its site: the application screen comes later.
    assert 'href="https://www.profession.hu/allas/x-1"' in row
    assert 'target="_blank" rel="noopener"' in row
    assert "open_in_new" in row


def test_saved_stage_lines(tmp_path):
    db_path = tmp_path / "four.db"
    make_db(db_path, "Open", "Closed", "Applied", "Applied then closed")
    client = TestClient(create_app(web_settings(db_path)))
    for posting_id in (1, 2, 3, 4):
        swipe(client, posting_id)
    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE decisions SET applied_at = '2026-10-21T10:00:00+02:00'"
        " WHERE posting_id = 3"
    )
    conn.execute(
        "UPDATE decisions SET applied_at = '2026-10-21T11:00:00+02:00'"
        " WHERE posting_id = 4"
    )
    # Applied, then closed: the application is what counts.
    conn.execute("UPDATE postings SET closed_at = '2026-10-22' WHERE id IN (2, 4)")
    conn.commit()
    conn.close()
    # To apply (newest decision first); Applied, its own tab (newest applied first).
    closed, open_ = saved_rows(client.get("/saved", headers=ME).text)
    applied_closed, applied = saved_rows(
        client.get("/saved?tab=applied", headers=ME).text
    )
    for row in (applied, applied_closed):
        assert "check_circle" in row and "Applied 21 Oct" in row
        assert "Ad closed" not in row and "data-applied=" not in row
    assert "Ad closed" in closed and "data-applied=" not in closed
    assert "Ad closed" not in open_
    decision_id = decisions(db_path)[0]["id"]
    assert f'data-applied="{decision_id}"' in open_ and "Mark applied" in open_


def test_saved_empty_state(client):
    page = client.get("/saved", headers=ME).text
    assert "Nothing saved yet" in page
    assert "Jobs you mark Interested appear here." in page
    assert '<ul class="jf-list">' not in page


def saved_tab(
    client: TestClient, tab: str | None = None
) -> tuple[list[str], str, list[str]]:
    """Saved with one tab open: the two tabs' words (with their counts), the open
    tab's words, and the titles of its rows, top to bottom."""
    url = "/saved" if tab is None else f"/saved?tab={tab}"
    soup = BeautifulSoup(client.get(url, headers=ME).text, "html.parser")
    tabs = [a.get_text(" ", strip=True) for a in soup.select("nav.saved-tabs a")]
    current = soup.select_one('nav.saved-tabs a[aria-current="page"]')
    assert current is not None
    titles = [
        a.get_text(strip=True) for a in soup.select(".saved-group .jf-row__title a")
    ]
    return tabs, current.get_text(" ", strip=True), titles


def mark_applied_at(db_path: Path, when: dict[int, str]) -> None:
    conn = sqlite3.connect(db_path)
    for posting_id, at in when.items():
        conn.execute(
            "UPDATE decisions SET applied_at = ? WHERE posting_id = ?", (at, posting_id)
        )
    conn.commit()
    conn.close()


def test_saved_has_two_tabs_to_apply_first(tmp_path):
    # The author, 2026-11-19: scrolling to the bottom to find what was applied felt
    # wrong; two tabs, as LinkedIn's "My jobs" (and the Android app).
    db_path = tmp_path / "three.db"
    make_db(db_path, "Open", "Applied early", "Applied late")
    client = TestClient(create_app(web_settings(db_path)))
    for posting_id in (1, 2, 3):
        swipe(client, posting_id)
    mark_applied_at(
        db_path, {2: "2026-10-20T10:00:00+02:00", 3: "2026-10-22T10:00:00+02:00"}
    )
    assert saved_tab(client) == (["To apply 1", "Applied 2"], "To apply 1", ["Open"])
    assert saved_tab(client, "applied") == (
        ["To apply 1", "Applied 2"],
        "Applied 2",
        ["Applied late", "Applied early"],
    )


def test_an_unknown_tab_is_to_apply(client):
    swipe(client, 1)
    assert saved_tab(client, "nonsense")[1] == "To apply 1"


def test_an_empty_tab_says_what_goes_there(client):
    swipe(client, 1)
    page = client.get("/saved?tab=applied", headers=ME).text
    assert "No applications yet. A job you mark applied moves here." in page


def test_saved_tabs_speak_hungarian(client, db_path):
    swipe(client, 1)
    swipe(client, 2)
    mark_applied_at(db_path, {2: "2026-10-20T10:00:00+02:00"})
    client.post("/api/settings", json={"language": "hu"}, headers=JSON)
    assert saved_tab(client)[0] == ["Jelentkezésre vár 1", "Jelentkeztél 1"]


def test_mark_applied_sets_date(client, db_path):
    decision_id = swipe(client, 1).json()["decision_id"]
    response = applied(client, decision_id)
    assert response.status_code == 200
    [row] = decisions(db_path)
    assert response.json() == {
        "decision_id": decision_id,
        "applied_at": row["applied_at"],
        "applied": f"Applied {short_date(row['applied_at'])}",  # for the Android app
    }
    assert row["applied_at"].startswith(date.today().isoformat())
    assert row["applied_by"] == "hand"
    page = client.get("/saved?tab=applied", headers=ME).text
    assert f"Applied {short_date(date.today().isoformat())}" in page
    assert "data-applied=" not in page


def test_mark_applied_twice_keeps_first_date(client, db_path):
    decision_id = swipe(client, 1).json()["decision_id"]
    applied(client, decision_id)
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE decisions SET applied_at = '2026-10-01T10:00:00+02:00'")
    conn.commit()
    conn.close()
    response = applied(client, decision_id)
    assert response.status_code == 200
    assert response.json()["applied_at"] == "2026-10-01T10:00:00+02:00"
    assert decisions(db_path)[0]["applied_at"] == "2026-10-01T10:00:00+02:00"


def test_applied_on_pass_409(client, db_path):
    decision_id = swipe(client, 1, "pass").json()["decision_id"]
    assert applied(client, decision_id).status_code == 409
    assert decisions(db_path)[0]["applied_at"] is None


def test_applied_unknown_decision_404(client):
    assert applied(client, 999).status_code == 404


def test_applied_needs_the_login(client, db_path):
    decision_id = swipe(client, 1).json()["decision_id"]
    response = client.post(f"/decisions/{decision_id}/applied")
    assert response.status_code == 403
    assert decisions(db_path)[0]["applied_at"] is None


def test_undo_refused_after_applied(client, db_path):
    decision_id = swipe(client, 1).json()["decision_id"]
    applied(client, decision_id)
    assert (
        client.post(f"/decisions/{decision_id}/undo", headers=JSON).status_code == 409
    )
    assert len(decisions(db_path)) == 1


# --- a second account ---------------------------------------------------------------

ANNA = {LOGIN_HEADER: "anna@example.com"}
ANNA_JSON = {**ANNA, "Content-Type": "application/json"}


def add_anna(db_path: Path, prefs: Sequence[Preference] = ()) -> None:
    """A second person, with her own rules (none by default: she hides nothing)."""
    conn = open_db(db_path)
    anna = add_account(conn, "anna", login="anna@example.com")
    replace_preferences(conn, anna.id, list(prefs))
    conn.commit()
    conn.close()


def test_second_account_sees_its_own_feed(client, db_path):
    add_anna(db_path)
    swipe(client, 2)  # I like "Linux rendszergazda"
    mine = client.get("/", headers=ME).text
    annas = client.get("/", headers=ANNA).text
    assert "Linux rendszergazda" not in mine
    assert "Linux rendszergazda" in annas
    assert "Senior Linux mérnök" not in mine  # my senior rule hides it
    assert "Senior Linux mérnök" in annas  # she has no such rule


def test_other_account_cannot_undo_or_mark_applied(client, db_path):
    add_anna(db_path)
    decision_id = swipe(client, 1).json()["decision_id"]
    undo = client.post(f"/decisions/{decision_id}/undo", headers=ANNA_JSON)
    assert undo.status_code == 409  # not her latest: she has none
    marked = client.post(f"/decisions/{decision_id}/applied", headers=ANNA_JSON)
    assert marked.status_code == 404
    [row] = decisions(db_path)
    assert (row["id"], row["applied_at"]) == (decision_id, None)


def test_saved_is_per_account(client, db_path):
    add_anna(db_path)
    swipe(client, 1)
    assert len(saved_rows(client.get("/saved", headers=ME).text)) == 1
    assert saved_rows(client.get("/saved", headers=ANNA).text) == []
    assert client.get("/api/saved", headers=ANNA).json()["jobs"] == []


def test_swipes_go_to_the_login_s_account(client, db_path):
    add_anna(db_path)
    response = client.post(
        "/decisions", json={"posting_id": 3, "swipe": "like"}, headers=ANNA
    )
    assert response.status_code == 200
    [row] = decisions(db_path)
    conn = open_db(db_path)
    anna_id = conn.execute("SELECT id FROM profiles WHERE name = 'anna'").fetchone()[0]
    conn.close()
    assert row["profile_id"] == anna_id


def test_another_accounts_job_type_is_other_for_me(tmp_path):
    # The AI read the ad against both lists and answered Anna's "nursing": for me
    # (no nursing in my list) it is "other", so my push-down applies.
    mine = [
        Preference("my job type", "job_type", RoleFamilies(("helpdesk",)), "boost", 3),
        Preference("other job type", "job_type", RoleFamilyOther(), "push_down", 8),
    ]
    path = tmp_path / "x.db"
    one_job_db(path, mine, title="Ápoló")
    extracted(path, ai_facts(role_family="nursing", job_type="ápoló"))
    nursing = Preference("nursing", "job_type", RoleFamilies(("nursing",)), "boost", 3)
    add_anna(path, [nursing])
    client = TestClient(create_app(web_settings(path)))
    [my_row] = client.get("/api/feed", headers=ME).json()["jobs"]
    [annas_row] = client.get("/api/feed", headers=ANNA).json()["jobs"]
    assert (my_row["score"], annas_row["score"]) == (-8, 3)


# --- Filters (the form) --------------------------------------------------------------


def filters_db(path: Path, prefs: list[Preference], *titles: str) -> TestClient:
    make_db(path, *titles)
    conn = open_db(path)
    replace_preferences(conn, ensure_default_profile(conn), prefs)
    conn.commit()
    conn.close()
    return TestClient(create_app(web_settings(path)))


def form_db(path: Path, form, state: FilterState = "confirmed") -> TestClient:
    """The account with no rules of its own and this filter form."""
    make_db(path, "Rendszergazda", "Senior Linux mérnök")
    conn = open_db(path)
    replace_preferences(conn, 1, [])
    if form is not None:
        save_form(conn, 1, form, state)
    conn.commit()
    conn.close()
    return TestClient(create_app(web_settings(path)))


def filters_soup(client: TestClient) -> BeautifulSoup:
    return BeautifulSoup(text_of(client.get("/filters", headers=ME)), "html.parser")


def chips(soup: BeautifulSoup, where: str) -> list[str]:
    return [str(b["data-word"]) for b in soup.select(f'[data-remove="{where}"]')]


def test_filters_shows_the_saved_form(tmp_path):
    form = FilterForm(
        settlements=("Debrecen",),
        counties=("Pest",),
        remote_ok=True,
        job_types=("help desk",),
        level="junior",
        max_years=3,
        languages=("english",),
        hide_titles=("senior",),
    )
    soup = filters_soup(form_db(tmp_path / "x.db", form))
    assert chips(soup, "places") == ["Debrecen", "Pest megye"]
    assert chips(soup, "job_types") == []  # job types left Filters (My searches)
    assert soup.select_one('[data-section="job_types"]') is None
    assert chips(soup, "languages") == ["english"]
    assert chips(soup, "hide_titles") == ["senior"]
    remote = soup.select_one("[data-remote-ok]")
    assert remote is not None and remote["aria-pressed"] == "true"
    picked = soup.select('[data-level][aria-pressed="true"]')
    assert [b["data-level"] for b in picked] == ["junior"]
    years = soup.select_one("[data-max-years] input")
    assert years is not None and years["value"] == "3"
    assert soup.select_one("[data-looks-right]") is None  # confirmed: no banner
    blob = soup.select_one("#jf-filters-form")
    assert blob is not None and json.loads(blob.get_text())["max_years"] == 3
    assert "job_types" not in json.loads(blob.get_text())


def test_filters_entry_and_junior_both_show_pressed(tmp_path):
    form = FilterForm(level="entry_junior", max_years=2)
    soup = filters_soup(form_db(tmp_path / "x.db", form))
    picked = soup.select('[data-level][aria-pressed="true"]')
    assert [b["data-level"] for b in picked] == ["entry", "junior"]
    years = soup.select_one("[data-max-years] input")
    assert years is not None and years["value"] == "2"


def test_filters_sections_are_in_androids_order(client):
    soup = filters_soup(client)
    assert [s["data-section"] for s in soup.select("section[data-section]")] == [
        "where",
        "level",
        "languages",
        "hide_titles",
        "students",
    ]


def test_filters_years_only_for_entry_and_junior(tmp_path):
    medior = filters_soup(form_db(tmp_path / "m.db", FilterForm(level="medior")))
    assert medior.select_one("[data-max-years]") is None
    entry = filters_soup(form_db(tmp_path / "e.db", FilterForm(level="entry")))
    assert len(entry.select("[data-max-years]")) == 1


def test_filters_filled_shows_the_banner_and_looks_right(tmp_path):
    client = form_db(tmp_path / "x.db", FilterForm(job_types=("help desk",)), "filled")
    soup = filters_soup(client)
    assert soup.select_one("[data-looks-right]") is not None
    assert catalogue("en")["filters.filled"] in soup.get_text()


def test_filters_of_an_empty_account_shows_empty_sections(tmp_path):
    soup = filters_soup(form_db(tmp_path / "x.db", None))
    assert len(soup.select("section[data-section]")) == 5
    assert soup.select("[data-remove]") == []
    assert soup.select_one("[data-looks-right]") is None
    assert soup.select('[data-level][aria-pressed="true"]') == []
    assert "0 jobs hidden right now" in soup.get_text()


def test_filters_hidden_count_leaves_out_running_run_and_decided_jobs(tmp_path):
    path = tmp_path / "x.db"
    started = datetime.now().astimezone() - timedelta(minutes=10)
    make_db(path, "Senior Linux mérnök", run_id_started=started)  # still being read
    conn = open_db(path)
    upsert_cards(
        conn,
        [replace(card(2), title="Senior Java fejlesztő")],
        seen_on=date.today(),
        run_id=None,
    )
    conn.commit()
    conn.close()
    client = TestClient(create_app(web_settings(path)))
    assert "1 job hidden right now" in filters_soup(client).get_text()
    assert swipe(client, 2, "pass").status_code == 200  # decided: no longer counted
    assert "0 jobs hidden right now" in filters_soup(client).get_text()


def test_filters_reached_from_me_not_the_feeds_top_bar(client):
    # As on Android (the author, 2026-11-17); an empty Feed still offers "Check filters".
    me = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    assert me.select_one('main a[href="/filters"]') is not None
    feed = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    assert feed.select_one('header a[href="/filters"]') is None
    assert client.get("/filters").status_code == 403


def test_like_on_a_hidden_job_keeps_the_hidden_snapshot(client, db_path):
    # No Rescue button any more, but the route still takes any listed job: its
    # snapshot then says hidden = 1, which the mismatch report counts as a rescue.
    assert swipe(client, 3).status_code == 200
    [row] = decisions(db_path)
    assert (row["swipe"], row["hidden"], row["score"]) == ("like", 1, 2)
    assert json.loads(row["reasons"])[0]["action"] == "hide"
    assert "Senior Linux mérnök" in client.get("/saved", headers=ME).text


def test_static_links_are_versioned(client):
    # After a deploy the phone must not keep an old script with the new pages.
    static = Path(create_app.__code__.co_filename).parent / "static"
    for path, name in (
        ("/", "app.css"),
        ("/", "detail.js"),
        ("/", "swipe.js"),
        ("/saved", "saved.js"),
        ("/me", "prefs.js"),
        ("/settings", "prefs.js"),
        ("/filters", "filters.js"),
        ("/", "prefs.js"),
        ("/?view=list", "list.js"),
    ):
        digest = hashlib.sha256((static / name).read_bytes()).hexdigest()[:8]
        url = f"/static/{name}?v={digest}"
        assert f'"{url}"' in client.get(path, headers=ME).text, (path, name)
        assert client.get(url, headers=ME).status_code == 200


def test_versioned_static_files_are_kept_for_good(client):
    # Speed (R5 phone check): without a cache rule the phone re-checked every CSS,
    # JS and font file over Tailscale on each page change, and the fonts show nothing
    # until checked. A ?v= URL changes with its file, and the fonts carry their
    # version in their names (fonts/README.md), so these never need a re-check.
    keep = "public, max-age=31536000, immutable"
    page = client.get("/", headers=ME).text
    css = re.search(r'"(/static/app\.css\?v=\w+)"', page)
    assert css is not None
    assert client.get(css[1], headers=ME).headers["cache-control"] == keep
    font = client.get("/static/fonts/symbols-v3.woff2", headers=ME)
    assert font.headers["cache-control"] == keep
    plain = client.get("/static/app.css", headers=ME)  # no version: may change
    assert "immutable" not in plain.headers.get("cache-control", "")


def test_feed_has_the_decision_bar_in_words(client):
    page = client.get("/", headers=ME).text
    assert 'data-posting-id="2"' in page
    main = BeautifulSoup(page, "html.parser").select_one("main")
    assert main is not None
    bar = main.select_one(":scope > .jf-decide")  # under the cards, in the flow
    assert bar is not None
    assert decision_bar(main) == ["Not for me", "Undo the last decision", "Interested"]
    assert [b.get("data-decide") for b in bar.select("button")] == [
        "pass",
        None,
        "like",
    ]
    assert bar.select_one("[data-undo]")["disabled"] is not None  # type: ignore[index]
    for script in ("detail.js", "swipe.js"):
        assert f'<script src="/static/{script}?v=' in page
        assert client.get(f"/static/{script}", headers=ME).status_code == 200


def test_feed_count_line_is_the_jobs_to_decide(client):
    soup = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    count = soup.select_one("[data-to-decide]")
    assert count is not None
    assert (count["data-to-decide"], count.get_text()) == ("2", "2 to decide")


def test_feed_without_cards_has_no_decision_bar(tmp_path):
    make_db(tmp_path / "x.db", "Senior Linux mérnök")  # hidden
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    page = client.get("/", headers=ME).text
    assert "jf-decide" not in page and "detail.js" in page


# --- List mode and the view switch (docs/plan-restyle.md, R5) -----------------------


def feed_soup(client: TestClient, query: str = "", **cookies: str) -> BeautifulSoup:
    client.cookies.clear()
    for name, value in cookies.items():
        client.cookies.set(name, value)
    return BeautifulSoup(client.get(f"/{query}", headers=ME).text, "html.parser")


def rows_of(soup: BeautifulSoup) -> list[Tag]:
    return soup.select("ul.jf-list > li.jf-row")


def row_titles(soup: BeautifulSoup) -> list[str]:
    titles = []
    for row in rows_of(soup):
        title = row.select_one(".jf-row__title")
        assert title is not None
        titles.append(title.get_text(strip=True))
    return titles


def is_list(soup: BeautifulSoup) -> bool:
    has_list, has_stack = bool(rows_of(soup)), soup.select_one(".jf-stack") is not None
    assert has_list != has_stack  # two branches, never both
    return has_list


def pay(path: Path, posting_id: int, amount: int) -> None:
    """The AI read posting `posting_id`'s ad: a monthly salary of `amount`."""
    conn = open_db(path)
    facts = ai_facts(
        salary_min_huf=amount, salary_max_huf=amount, salary_period="month"
    )
    save_extraction(
        conn,
        posting_id,
        model="m",
        prompt_version="v",
        facts=facts,
        error=None,
        created_at=datetime.now().astimezone(),
    )
    conn.commit()
    conn.close()


def test_feed_cards_without_a_cookie(client):
    assert not is_list(feed_soup(client))


def test_feed_list_with_the_cookie(client):
    soup = feed_soup(client, jf_view="list")
    assert is_list(soup)
    main = soup.select_one("main")
    assert main is not None and main.select_one(":scope > .jf-decide") is None
    assert soup.select_one("dialog.detail-view .jf-decide") is not None  # in the detail
    assert 'src="/static/swipe.js' not in str(soup)


def test_view_query_overrides_the_cookie(client):
    assert is_list(feed_soup(client, "?view=list"))
    assert not is_list(feed_soup(client, "?view=cards", jf_view="list"))


@pytest.mark.parametrize("query, cookie", [("?view=bogus", "list"), ("", "<b>")])
def test_bad_view_is_cards(client, query, cookie):
    # A bad ?view= falls back to the cookie; a bad cookie to Cards.
    assert is_list(feed_soup(client, query, jf_view=cookie)) == (cookie == "list")


def test_switch_marks_the_current_view(client):
    for view in ("cards", "list"):
        switch = feed_soup(client, f"?view={view}").select(".jf-switch a")
        assert {str(a["data-view-choice"]): a.get("aria-current") for a in switch} == {
            "cards": "page" if view == "cards" else None,
            "list": "page" if view == "list" else None,
        }
        assert [a["href"] for a in switch] == ["/?view=cards", "/?view=list"]


def test_switch_sits_above_the_run_line(client):
    page = client.get("/?view=list", headers=ME).text
    assert page.index('class="jf-switch"') < page.index('class="run-status"')


def test_list_rows_in_rank_order(client):
    assert row_titles(feed_soup(client, "?view=list")) == [
        "Linux rendszergazda",  # +2
        "Rendszergazda",
    ]  # the senior one is hidden


def test_list_every_row_has_its_detail(client):
    for row in rows_of(feed_soup(client, "?view=list")):
        assert row.get("data-posting-id")
        assert row.select_one("template.job-detail") is not None
        assert row.get("tabindex") == "0" and row.get("aria-haspopup") == "dialog"


def test_list_loads_list_js_and_cards_do_not(client):
    def scripts(query: str) -> set[str]:
        soup = feed_soup(client, query)
        return {str(s["src"]).split("?")[0] for s in soup.select("script[src]")}

    assert {"/static/list.js", "/static/detail.js", "/static/prefs.js"} <= scripts(
        "?view=list"
    )
    cards = scripts("?view=cards")
    assert "/static/list.js" not in cards and "/static/swipe.js" in cards


def test_list_has_the_message_bar_in_reach(client):
    # The dialog closes after a decision: the "Liked · Undo" message and a failed
    # save's line must be on the page itself, at the bottom, not after 100 rows.
    soup = feed_soup(client, "?view=list")
    bar = soup.select_one("main .list-undo")
    assert bar is not None
    notice = bar.select_one("[data-notice][role=status]")
    assert notice is not None and notice.has_attr("hidden")
    assert notice.select_one("[data-notice-text]") is not None
    undo = notice.select_one("button[data-undo]")
    assert undo is not None and undo.get_text(strip=True).endswith("Undo")
    assert bar.select_one(".swipe-error[role=alert]") is not None
    assert len(soup.select("main .swipe-error")) == 1


def test_cards_have_no_decision_message(client):
    # Android took it away over the cards: it covered the Undo button.
    assert feed_soup(client, "?view=cards").select_one("[data-notice]") is None


def test_the_message_words_reach_the_scripts(client):
    def words() -> dict[str, str]:
        soup = feed_soup(client, "?view=list")
        script = soup.select_one("#jf-strings")
        assert script is not None
        texts = json.loads(script.get_text())
        return {key: texts[key] for key in ("liked", "passed")}

    assert words() == {"liked": "Saved as Interested", "passed": "Passed"}
    client.post("/api/settings", json={"language": "hu"}, headers=JSON)
    assert words() == {"liked": "Elmentve, Érdekel", "passed": "Kihagyva"}


def test_list_row_has_no_swipe_hooks(client):
    soup = feed_soup(client, "?view=list")
    assert soup.select(".jf-card") == [] and soup.select_one(".jf-stack") is None


def test_list_caps_at_100_with_the_line(tmp_path):
    make_db(tmp_path / "x.db", *(f"Helpdesk {n}" for n in range(101)))
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    soup = feed_soup(client, "?view=list")
    assert len(rows_of(soup)) == 100
    assert "Showing the first 100" in soup.get_text()
    count = soup.select_one("[data-to-decide]")
    assert count is not None and count["data-to-decide"] == "101"


def test_list_under_the_cap_has_no_line(client):
    assert "Showing the first" not in feed_soup(client, "?view=list").get_text()


def test_list_sort_chips_mark_the_current(client):
    for sort in ("score", "salary", "newest", "experience", "distance"):
        soup = feed_soup(client, f"?view=list&sort={sort}")
        for icon_span in soup.select(".jf-chips .jf-icon"):
            icon_span.decompose()  # the current chip's check mark is an icon, not text
        chips = soup.select(".jf-chips a")
        assert [a.get_text(strip=True) for a in chips] == [
            "Score",
            "Salary",
            "Newest",
            "Less experience",
            "Distance",
        ]
        assert [a.get("aria-current") for a in chips].count("true") == 1
        current = next(a for a in chips if a.get("aria-current") == "true")
        assert current["href"] == f"/?view=list&sort={sort}"


def test_bad_sort_is_score(client):
    chips = feed_soup(client, "?view=list&sort=<x>").select(".jf-chips a")
    assert chips[0].get("aria-current") == "true"


def test_cards_ignore_sort(client):
    soup = feed_soup(client, "?sort=salary")
    assert not is_list(soup) and soup.select_one(".jf-chips") is None


def test_list_sorts_by_salary(db_path):
    pay(db_path, 1, 900_000)  # Rendszergazda, ranked second
    pay(db_path, 2, 500_000)  # Linux rendszergazda
    client = TestClient(create_app(web_settings(db_path)))
    soup = feed_soup(client, "?view=list&sort=salary")
    assert row_titles(soup) == ["Rendszergazda", "Linux rendszergazda"]


def test_list_sorts_before_the_cap(tmp_path):
    path = tmp_path / "x.db"
    make_db(path, *(f"Linux {n}" for n in range(100)), "Helpdesk")  # ranked last
    pay(path, 101, 900_000)
    client = TestClient(create_app(web_settings(path)))
    assert "Helpdesk" not in row_titles(feed_soup(client, "?view=list"))
    assert row_titles(feed_soup(client, "?view=list&sort=salary"))[0] == "Helpdesk"


def test_list_shows_the_salary_box_and_bars(db_path):
    pay(db_path, 1, 450_000)
    pay(db_path, 2, 800_000)
    client = TestClient(create_app(web_settings(db_path)))
    soup = feed_soup(client, "?view=list")
    box = soup.select_one(".list-box")
    assert box is not None
    assert html.unescape(box.get_text(" ", strip=True)).replace("\u00a0", " ") == (
        "Salaries in this list 450k – 800k Ft · middle 625k"
    )
    bars = [row.select_one(".row-bar__fill") for row in rows_of(soup)]
    assert all(bar is not None for bar in bars)
    assert "left: 97.0%" in str(bars[0]["style"])  # type: ignore[index]  # 800 000, the top


def test_list_without_two_salaries_has_no_box(client):
    soup = feed_soup(client, "?view=list")
    assert soup.select_one(".list-box") is None and soup.select_one(".row-bar") is None


# --- CSRF protection ----------------------------------------------------------------

FORM = {**ME, "Content-Type": "application/x-www-form-urlencoded"}


def test_form_post_to_applied_and_undo_refused(client, db_path):
    decision_id = swipe(client, 1).json()["decision_id"]
    for kind in ("applied", "undo"):
        for headers in (FORM, {**ME, "Content-Type": "text/plain"}, ME):
            response = client.post(f"/decisions/{decision_id}/{kind}", headers=headers)
            assert response.status_code == 415, (kind, headers)
    [row] = decisions(db_path)
    assert row["applied_at"] is None


def test_form_post_to_decisions_refused(client, db_path):
    response = client.post(
        "/decisions", content="posting_id=1&swipe=like", headers=FORM
    )
    assert response.status_code == 415
    assert decisions(db_path) == []


NO_FRAMING = {
    "content-security-policy": "frame-ancestors 'none'",
    "x-frame-options": "DENY",
}


def assert_no_framing(response) -> None:
    for name, value in NO_FRAMING.items():
        assert response.headers.get(name) == value, (response.url, name)


def test_cross_site_get_allowed_but_not_framed(client):
    # The installed PWA's first load from the home screen can come marked
    # cross-site: a GET only reads, so it gets the page, which no site may frame.
    cross = {"Sec-Fetch-Site": "cross-site"}
    for path in ("/", "/saved", "/filters", "/offline", "/sw.js", "/static/app.css"):
        response = client.get(path, headers={**ME, **cross})
        assert response.status_code == 200, path
        assert_no_framing(response)


SAFE_HEADERS = {
    # A file is read only as the type it is sent as; links out (an ad's page) don't
    # tell the other site which page of ours they came from.
    "x-content-type-options": "nosniff",
    "referrer-policy": "same-origin",
}


def test_every_answer_has_the_safe_headers(client):
    for response in (
        client.get("/", headers=ME),
        client.get("/static/app.css", headers=ME),
        client.get("/api/feed", headers=ME),
        client.get("/"),  # 403, no login
        client.post("/decisions/1/undo", headers=ME),  # 415
    ):
        for name, value in SAFE_HEADERS.items():
            assert response.headers.get(name) == value, (response.url, name)


def test_no_framing_on_refusals_too(client):
    assert_no_framing(client.get("/"))  # 403, no login
    assert_no_framing(client.post("/decisions/1/undo", headers=ME))  # 415


def test_cross_site_post_refused(client, db_path):
    cross = {**JSON, "Sec-Fetch-Site": "cross-site"}
    response = client.post(
        "/decisions", json={"posting_id": 1, "swipe": "like"}, headers=cross
    )
    assert response.status_code == 403
    assert decisions(db_path) == []
    decision_id = swipe(client, 1).json()["decision_id"]
    for action in ("applied", "undo"):
        response = client.post(f"/decisions/{decision_id}/{action}", headers=cross)
        assert response.status_code == 403, action
        assert response.text == "Not allowed from another site"
    assert [d["applied_at"] for d in decisions(db_path)] == [None]


def test_own_pages_requests_still_work(client, db_path):
    # Our pages send same-origin; opening the app from the home screen sends none.
    for site in ("same-origin", "none"):
        headers = {"Sec-Fetch-Site": site}
        assert client.get("/saved", headers={**ME, **headers}).status_code == 200
        first = client.post(
            "/decisions",
            json={"posting_id": 1, "swipe": "like"},
            headers={**ME, **headers},
        )
        assert first.status_code == 200
        decision_id = first.json()["decision_id"]
        undo = client.post(
            f"/decisions/{decision_id}/undo",
            headers={
                **JSON,
                **headers,
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        assert undo.status_code == 200
    decision_id = swipe(client, 1).json()["decision_id"]
    response = applied(client, decision_id)
    assert response.status_code == 200
    assert decisions(db_path)[0]["applied_at"] is not None


def test_login_check_comes_first(client):
    # A stranger learns nothing about the CSRF rules: 403 before 415.
    assert client.post("/decisions/1/undo").status_code == 403


# --- the PWA ------------------------------------------------------------------------


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_manifest_served(client):
    response = client.get("/manifest.webmanifest", headers=ME)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/manifest+json")
    manifest = response.json()
    assert manifest["name"] == "Job Finder"
    assert manifest["short_name"] == "Job Finder"  # one name in both languages
    assert manifest["start_url"] == "/"
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] and manifest["background_color"]
    icons = {(i["sizes"], i.get("purpose", "any")): i["src"] for i in manifest["icons"]}
    assert set(icons) == {
        ("192x192", "any"),
        ("512x512", "any"),
        ("512x512", "maskable"),
    }
    for (sizes, _), src in icons.items():
        icon = client.get(src, headers=ME)
        assert icon.status_code == 200, src
        assert icon.headers["content-type"] == "image/png"
        width, height = png_size(icon.content)
        assert f"{width}x{height}" == sizes, src


def test_sw_served_with_js_type_and_root_scope(client):
    response = client.get("/sw.js", headers=ME)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    # The browser must look for a new sw.js, not use a cached one for a day.
    assert response.headers["cache-control"] == "no-cache"
    script = response.text
    assert '"/offline"' in script
    for status in ("502", "503", "504"):
        assert status in script
    # Served at the root, so its scope is "/" and it sees every page's navigation.
    page = client.get("/", headers=ME).text
    assert 'register("/sw.js")' in page
    assert '<link rel="manifest" href="/manifest.webmanifest">' in page


def test_offline_page_has_retry(client):
    response = client.get("/offline", headers=ME)
    assert response.status_code == 200
    page = response.text
    assert "Can&#39;t reach the Asus" in page or "Can't reach the Asus" in page
    assert "location.reload()" in page
    assert "Is Tailscale on on this phone?" in page
    assert "Is the Asus switched on?" in page
    # Cached alone by the service worker: it must not need any other file.
    assert "/static/" not in page
    assert "<script src" not in page


def test_offline_page_is_dark_and_cache_bumped(client):
    page = client.get("/offline", headers=ME).text
    assert "background: #101317" in page
    assert '<meta name="theme-color" content="#101317">' in page
    # offline.html changed in Part 2: the worker must cache it again under a new name.
    assert 'const CACHE = "offline-v3";' in client.get("/sw.js", headers=ME).text


def test_offline_page_needs_no_feed(tmp_path):
    # Served while the Asus is fine, but it must not depend on the run or the feed:
    # the database has the account (the login check reads it) and nothing else.
    conn = open_db(tmp_path / "jobs.db")
    my_account(conn)
    conn.commit()
    conn.close()
    client = TestClient(create_app(web_settings(tmp_path / "jobs.db")))
    assert client.get("/offline", headers=ME).status_code == 200


# --- fonts and icons: served from here, nothing from outside ----------------------

STATIC = Path(create_app.__code__.co_filename).parent / "static"
TEMPLATES = STATIC.parent / "templates"
OUTSIDE = re.compile(r"https?://|//fonts\.|//cdn")


def test_cards_page_never_scrolls():
    # Cards fill exactly the screen you see (100dvh). .jf's "min-height: 100vh" would
    # beat that height where 100vh is taller (the installed app on Android: the page
    # scrolled and carried the decision bar away), so the Cards page resets it and
    # locks scrolling: the card's own text is cut, never the page.
    css = (STATIC / "app.css").read_text()
    rule = re.search(r"\.jf:has\(\.feed-cards\) \{([^}]*)\}", css)
    assert rule is not None
    assert "height: 100dvh" in rule[1]
    assert "min-height: 0" in rule[1] and "overflow: hidden" in rule[1]


def test_page_changes_keep_the_top_bar_still():
    # Every page change is a new page; Chrome's cross-document view transitions keep
    # the top bar and the Cards | List row in place while the rest crossfades (the R5
    # phone check: switching "loads a whole new window"). Not with reduced motion.
    css = (STATIC / "app.css").read_text()
    motion = re.search(
        r"@media \(prefers-reduced-motion: no-preference\) \{(.*?)\n\}", css, re.DOTALL
    )
    assert motion is not None
    assert re.search(r"@view-transition \{\s*navigation: auto;\s*\}", motion[1])
    # Only the page's own bar: the detail's bar (in a <template>) mustn't share a name.
    assert "body > .jf-topbar { view-transition-name: topbar; }" in motion[1]
    assert ".feed-view { view-transition-name: feed-view; }" in motion[1]


def test_no_outside_urls():
    files = [*TEMPLATES.glob("*.html"), *STATIC.glob("*.css"), *STATIC.glob("*.js")]
    files.append(STATIC / "manifest.webmanifest")
    assert len(files) > 5
    for path in files:
        assert not OUTSIDE.search(path.read_text()), path.name


def test_every_icon_used_is_in_the_subset():
    subset = set((STATIC / "fonts" / "icons.txt").read_text().split())
    used = set()
    for path in TEMPLATES.glob("*.html"):
        used |= set(re.findall(r"""\bicon\(\s*["'](\w+)["']""", path.read_text()))
    assert {"tune", "bookmark", "person", "favorite"} <= used  # the scan works
    assert sorted(used - subset) == []


def test_every_font_url_exists(client):
    css = (STATIC / "app.css").read_text()
    urls = re.findall(r"""url\(["']?([^"')]+)["']?\)""", css)
    assert len(urls) == 3
    for url in urls:
        assert (STATIC / url).is_file(), url
        assert client.get(f"/static/{url}", headers=ME).status_code == 200, url


def test_icons_are_hidden_from_screen_readers(client):
    soup = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    icons = soup.select(".jf-icon")
    assert icons and all(i["aria-hidden"] == "true" for i in icons)
    like = soup.select_one('main > .jf-decide [data-decide="like"] .jf-icon')
    assert like is not None and "is-filled" in like["class"]


# --- safety --------------------------------------------------------------------------


def test_get_routes_do_not_write(client, db_path):
    observer = sqlite3.connect(db_path)
    before = observer.execute("PRAGMA data_version").fetchone()[0]
    for path in (
        "/",
        "/saved",
        "/filters",
        "/me",
        "/settings",
        "/static/app.css",
        "/static/fonts/symbols-v3.woff2",
        "/sw.js",
        "/manifest.webmanifest",
        "/offline",
    ):
        assert client.get(path, headers=ME).status_code == 200
    # data_version changes when any other connection commits to the file.
    assert observer.execute("PRAGMA data_version").fetchone()[0] == before
    observer.close()


COSTLY = (
    "job_finder.enrich",
    "job_finder.pipeline",
    "job_finder.extract.ai",
    "job_finder.extract.heading",
    "job_finder.cv.ai",
    "job_finder.translate",
    "job_finder.brief",
    "job_finder.cv.pdf",
    "job_finder.cv.render",
    "job_finder.worker",
    "typst",
    "pypdf",
    "anthropic",
)


def test_web_never_imports_costly_modules():
    saved = {
        name: module
        for name, module in sys.modules.items()
        if name.split(".")[0] in ("job_finder", "anthropic", "pypdf", "typst")
    }
    for name in saved:
        del sys.modules[name]
    try:
        importlib.import_module("job_finder.web.app")
        loaded = [name for name in COSTLY if name in sys.modules]
    finally:
        for name in [
            n
            for n in sys.modules
            if n.split(".")[0] in ("job_finder", "anthropic", "pypdf", "typst")
        ]:
            del sys.modules[name]
        sys.modules.update(saved)
    assert loaded == []


# --- ranking one feed at a time ----------------------------------------------------


def test_feeds_at_the_same_time_rank_one_after_another(client, monkeypatch):
    # Python's sqlite3 hands the GIL back on every row, so feeds ranked in threads at
    # the same time fight over it on each row: 4 at once took 13 s each instead of
    # about 3 (the load test, roadmap §8 small item 9). One at a time is faster.
    import threading
    from concurrent.futures import ThreadPoolExecutor

    import job_finder.web.app as web_app

    real = web_app.ranked_jobs
    guard = threading.Lock()
    running = most = 0

    def slow_ranked_jobs(*args, **kwargs):
        nonlocal running, most
        with guard:
            running += 1
            most = max(most, running)
        try:
            threading.Event().wait(0.2)  # long enough for the others to arrive
            return real(*args, **kwargs)
        finally:
            with guard:
                running -= 1

    monkeypatch.setattr(web_app, "ranked_jobs", slow_ranked_jobs)
    with ThreadPoolExecutor(3) as pool:
        codes = list(
            pool.map(
                lambda path: client.get(path, headers=ME).status_code,
                ["/", "/api/feed", "/filters"],
            )
        )
    assert codes == [200, 200, 200]
    assert most == 1


# ---- The pay period (docs/plan-pay-period.md, Task 4) -----------------------------


def test_api_settings_get(client):
    got = client.get("/api/settings", headers=ME)
    assert got.json() == {
        "cv_after_like": True,
        "pay_period": "month",
        "language": "en",
        "apply_salary": "",
        "apply_start": "",
        "apply_sign_off": "",
        "apply_salary_mode": "suggest",
        "apply_start_mode": "text",
        "apply_start_weeks": 2,
        "apply_start_date": None,
        "auto_approve_cv": False,
    }


def test_api_settings_post_pay_only_keeps_cv_after_like(client):
    client.post("/api/settings", json={"cv_after_like": False}, headers=JSON)
    got = client.post("/api/settings", json={"pay_period": "year"}, headers=JSON)
    assert got.json() == {
        "cv_after_like": False,
        "pay_period": "year",
        "language": "en",
        "apply_salary": "",
        "apply_start": "",
        "apply_sign_off": "",
        "apply_salary_mode": "suggest",
        "apply_start_mode": "text",
        "apply_start_weeks": 2,
        "apply_start_date": None,
        "auto_approve_cv": False,
    }
    again = client.get("/api/settings", headers=ME)
    assert again.json() == {
        "cv_after_like": False,
        "pay_period": "year",
        "language": "en",
        "apply_salary": "",
        "apply_start": "",
        "apply_sign_off": "",
        "apply_salary_mode": "suggest",
        "apply_start_mode": "text",
        "apply_start_weeks": 2,
        "apply_start_date": None,
        "auto_approve_cv": False,
    }


def test_api_settings_post_cv_only_keeps_pay_period(client):
    client.post("/api/settings", json={"pay_period": "hour"}, headers=JSON)
    got = client.post("/api/settings", json={"cv_after_like": False}, headers=JSON)
    assert got.json() == {
        "cv_after_like": False,
        "pay_period": "hour",
        "language": "en",
        "apply_salary": "",
        "apply_start": "",
        "apply_sign_off": "",
        "apply_salary_mode": "suggest",
        "apply_start_mode": "text",
        "apply_start_weeks": 2,
        "apply_start_date": None,
        "auto_approve_cv": False,
    }


def test_api_settings_rejects_unknown_period(client):
    got = client.post("/api/settings", json={"pay_period": "day"}, headers=JSON)
    assert got.status_code == 422


def _yearly(tmp_path: Path) -> TestClient:
    one_job_db(tmp_path / "x.db", salary="Br. 600e Ft havi bér")
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    client.post("/api/settings", json={"pay_period": "year"}, headers=JSON)
    return client


def test_feed_page_uses_the_profile_period(tmp_path):
    page = _yearly(tmp_path).get("/", headers=ME)
    assert "≈ 7\u00a0200\u00a0000" in front(cards_of(page.text)["1"])


def test_list_page_uses_the_profile_period(tmp_path):
    page = _yearly(tmp_path).get("/?view=list", headers=ME)
    assert "≈ 7\u00a0200\u00a0000 Ft/yr gross" in page.text


def test_api_feed_and_job_use_the_profile_period(tmp_path):
    client = _yearly(tmp_path)
    row = client.get("/api/feed", headers=ME).json()["jobs"][0]
    assert row["salary_lines"][0].startswith("≈ 7\u00a0200\u00a0000 Ft")
    job = client.get(f"/api/jobs/{row['posting_id']}", headers=ME).json()
    assert job["salary"][0].startswith("≈ 7\u00a0200\u00a0000 Ft")


def test_settings_shows_the_pay_switch_with_the_saved_choice(client):
    client.post("/api/settings", json={"pay_period": "week"}, headers=JSON)
    soup = BeautifulSoup(client.get("/settings", headers=ME).text, "html.parser")
    buttons = soup.select("[data-pay-choice]")
    assert [b["data-pay-choice"] for b in buttons] == ["hour", "week", "month", "year"]
    assert [b["aria-pressed"] for b in buttons] == ["false", "true", "false", "false"]
    assert soup.select_one("[data-pay-message][role=status]") is not None


def test_home_screen_meta(client):
    page = BeautifulSoup(client.get("/", headers=ME).text, "html.parser")
    icon = page.select_one("link[rel=apple-touch-icon]")
    assert icon is not None and str(icon["href"]).endswith("icon-180.png")
    metas = {str(m["name"]): m["content"] for m in page.select("meta[name]")}
    assert metas["apple-mobile-web-app-capable"] == "yes"
    assert metas["mobile-web-app-capable"] == "yes"
    assert metas["apple-mobile-web-app-title"] == "Job Finder"
    assert metas["apple-mobile-web-app-status-bar-style"] == "default"
    assert client.get("/static/icon-180.png", headers=ME).status_code == 200


def test_photo_picker_accepts_jpeg_png(client):
    # iOS hands over a JPEG for a HEIC photo when HEIC isn't accepted.
    page = BeautifulSoup(client.get("/me", headers=ME).text, "html.parser")
    picker = page.select_one("[data-photo-input]")
    assert picker is not None and picker["accept"] == "image/jpeg,image/png"


def test_filters_fields_allow_what_the_server_allows(tmp_path):
    # A place up to 80 characters, a language up to 40, a title word up to 60: the
    # field stops typing where the server would refuse, no earlier, no later.
    from job_finder.rank.form import (
        MAX_HIDE_LENGTH,
        MAX_LANGUAGE_LENGTH,
        MAX_PLACE_LENGTH,
    )

    soup = filters_soup(form_db(tmp_path / "x.db", FilterForm()))
    limits = {
        str(f["data-add"]): int(str(f.select_one("input")["maxlength"]))  # type: ignore[index]
        for f in soup.select("form[data-add]")
    }
    assert limits == {
        "places": MAX_PLACE_LENGTH,
        "languages": MAX_LANGUAGE_LENGTH,
        "hide_titles": MAX_HIDE_LENGTH,
    }
    assert (MAX_PLACE_LENGTH, MAX_LANGUAGE_LENGTH) == (80, 40)


def test_student_words_show_only_while_the_switch_is_on(tmp_path):
    off = filters_soup(form_db(tmp_path / "off.db", FilterForm()))
    assert off.select_one('[data-add="student_words"]') is None
    form = FilterForm(hide_students=True, student_words=("stage",))
    on = filters_soup(form_db(tmp_path / "on.db", form))
    assert chips(on, "student_words") == ["stage"]
    assert on.select_one('[data-add="student_words"]') is not None


def test_no_more_than_one_rule_line_when_nothing_is_hidden(tmp_path):
    from job_finder.web.strings import catalogue

    soup = filters_soup(form_db(tmp_path / "x.db", FilterForm()))
    banner = soup.select_one(".jf-banner strong")
    assert banner is not None and "0" in banner.get_text()
    assert catalogue("en")["filters.several"] not in soup.get_text()


def test_saved_rows_are_headings_under_their_group(client):
    # Tab (h2, for screen readers) → its jobs (h3): an outline, not a flat list of h2s.
    swipe(client, 1)
    soup = BeautifulSoup(text_of(client.get("/saved", headers=ME)), "html.parser")
    assert soup.select("h2.saved-group__title")
    assert soup.select("h3.jf-row__title")
    assert not soup.select("h2.jf-row__title")
