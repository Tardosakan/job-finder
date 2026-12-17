import html
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from test_display import ai_facts, jobs_of, monthly
from test_web import (
    ANNA,
    JSON,
    ME,
    PREFS,
    add_anna,
    feed_soup,
    filters_db,
    make_db,
    pay,
    row_titles,
    run_db,
    web_settings,
)

from job_finder.db import open_db
from job_finder.db.preferences import get_form, list_preferences, save_form
from job_finder.db.requests import Status
from job_finder.geo import counties
from job_finder.health import Problem
from job_finder.rank.feed import FeedResult
from job_finder.rank.form import STUDENT_WORDS, FilterForm, clean_form
from job_finder.rank.prefs import (
    AdAge,
    Keywords,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
)
from job_finder.web import display
from job_finder.web.api import ReasonOut, Sort, feed_out, job_out, salary_lines
from job_finder.web.app import create_app
from job_finder.web.display import SORTS, SalaryView, card_info, short_date
from job_finder.web.strings import t

SHIFTS = [
    Preference("shifts", "other", Keywords(("shift",), ("title",)), "push_down", 3),
]


def result_of(jobs, run_in_progress: bool = False) -> FeedResult:
    return FeedResult(visible=jobs, hidden=[], run_in_progress=run_in_progress)


def test_sort_is_lists_sorts():
    assert get_args(Sort) == SORTS


def test_no_feed_is_empty():
    out = feed_out(None, [], "score")
    assert out.model_dump() == {
        "jobs": [],
        "capped": False,
        "run_in_progress": False,
        "to_decide": 0,
        "hidden": 0,
    }


def test_a_row_has_exactly_the_apps_fields(db):
    (job,) = jobs_of(
        db,
        {"title": "Tester", "company": "Minta Kft.", "salary": "Br. 650e Ft havi bér"},
    )
    out = feed_out(result_of([job]), [], "score")
    card = card_info(job)
    assert out.model_dump()["jobs"] == [
        {
            "posting_id": job.row["id"],
            "title": "Tester",
            "meta": "Minta Kft. · Place not given · Work mode not stated",
            "score": 0,
            "salary": "650 000 Ft/mo gross",
            "company": "Minta Kft.",
            "posted": card.posted,
            "facts": [
                {"icon": f.icon, "text": f.text, "warn": f.warn} for f in card.facts
            ],
            "tasks": [],
            "requirements": [
                {"label": label, "text": text} for label, text in card.requirements
            ],
            "salary_lines": ["650\u00a0000 Ft · Gross/mo"],
            "distance_km": None,
            "distance_band": None,
        }
    ]


def test_a_row_with_tasks_sends_at_most_three(db):
    tasks = ["Egy", "Kettő", "Három", "Négy"]
    (job,) = jobs_of(db, {"title": "A", "facts": ai_facts(key_tasks=tasks)})
    (row,) = feed_out(result_of([job]), [], "score").jobs
    assert row.tasks == ["Egy", "Kettő", "Három"]


def test_to_decide_counts_past_the_cap(db, monkeypatch):
    monkeypatch.setattr(display, "FEED_LIST", 1)
    jobs = jobs_of(db, {"title": "A"}, {"title": "B"})
    out = feed_out(result_of(jobs), [], "score")
    assert (len(out.jobs), out.to_decide) == (1, 2)


def test_a_negative_score_stays_a_number(db):
    jobs = jobs_of(db, {"title": "Night shift"}, prefs=SHIFTS)
    (row,) = feed_out(result_of(jobs), SHIFTS, "score").jobs
    assert row.score == -3


def test_no_salary_is_null(db):
    (row,) = feed_out(result_of(jobs_of(db, {"title": "A"})), [], "score").jobs
    assert row.salary is None


def test_rows_follow_the_sort(db):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(400_000)},
        {"title": "B", "facts": monthly(900_000)},
    )
    by = {s: [r.title for r in feed_out(result_of(jobs), [], s).jobs] for s in SORTS}
    assert by["score"] == ["A", "B"]
    assert by["salary"] == ["B", "A"]


def test_capped_after_the_cap(db, monkeypatch):
    monkeypatch.setattr(display, "FEED_LIST", 1)
    jobs = jobs_of(db, {"title": "A"}, {"title": "B"})
    out = feed_out(result_of(jobs), [], "score")
    assert ([r.title for r in out.jobs], out.capped) == (["A"], True)


def test_run_in_progress_is_passed_on(db):
    out = feed_out(result_of([], run_in_progress=True), [], "score")
    assert out.run_in_progress is True


def test_job_out_has_the_detail_fields(db):
    (job,) = jobs_of(
        db,
        {"title": "Tester", "company": "Minta Kft.", "salary": "Br. 650e Ft havi bér"},
    )
    out = job_out(job)
    assert (out.posting_id, out.title, out.company) == (
        job.row["id"],
        "Tester",
        "Minta Kft.",
    )
    assert (out.score, out.key_tasks, out.reasons) == (0, [], [])
    assert out.salary == ["650\u00a0000 Ft · Gross/mo"]
    assert [(f.icon, f.text) for f in out.facts] == [
        (f.icon, f.text) for f in card_info(job).facts
    ]
    assert (out.url, out.site) == (job.row["url"], "profession.hu")


def test_job_out_no_salary_is_one_line(db):
    (job,) = jobs_of(db, {"title": "A"})
    assert job_out(job).salary == [t("salary.not_posted")]


def test_job_out_reasons_are_signed(db):
    (job,) = jobs_of(db, {"title": "Night shift"}, prefs=SHIFTS)
    out = job_out(job)
    assert out.score == -3
    assert [(r.weight, r.sign) for r in out.reasons] == [("\u22123", "down")]
    assert isinstance(out.reasons[0], ReasonOut)


# --- GET /api/feed ---------------------------------------------------------------


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, "Rendszergazda", "Linux rendszergazda", "Senior Linux mérnök")
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def api_titles(client: TestClient, query: str = "") -> list[str]:
    response = client.get(f"/api/feed{query}", headers=ME)
    assert response.status_code == 200
    return [row["title"] for row in response.json()["jobs"]]


def test_api_needs_the_login(client):
    assert client.get("/api/feed").status_code == 403
    other = {"Tailscale-User-Login": "someone@else.com"}
    assert client.get("/api/feed", headers=other).status_code == 403


def test_api_feed_is_json_in_rank_order(client):
    response = client.get("/api/feed", headers=ME)
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert [row["title"] for row in body["jobs"]] == [
        "Linux rendszergazda",  # +2; the senior job is hidden
        "Rendszergazda",
    ]
    assert body["jobs"][0]["score"] == 2
    assert (body["capped"], body["run_in_progress"]) == (False, False)


def test_api_feed_per_account(client, db_path):
    linux = Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 5)
    add_anna(db_path, [linux])
    rows = client.get("/api/feed", headers=ANNA).json()["jobs"]
    scores = {row["title"]: row["score"] for row in rows}
    assert scores == {
        "Linux rendszergazda": 5,
        "Senior Linux mérnök": 5,  # her rules hide nothing
        "Rendszergazda": 0,
    }


def test_api_feed_has_lists_rows_per_sort(db_path):
    pay(db_path, 1, 900_000)
    client = TestClient(create_app(web_settings(db_path)))
    for sort in display.SORTS:
        page = row_titles(feed_soup(client, f"?view=list&sort={sort}"))
        assert api_titles(client, f"?sort={sort}") == page, sort
    assert api_titles(client, "?sort=salary")[0] == "Rendszergazda"


def test_api_feed_refuses_an_unknown_sort(client):
    response = client.get("/api/feed?sort=bogus", headers=ME)
    assert response.status_code == 422
    assert "detail" in response.json()


def test_api_feed_during_a_run(tmp_path):
    started = datetime.now().astimezone() - timedelta(minutes=10)
    make_db(tmp_path / "x.db", "Helpdesk", run_id_started=started)
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    body = client.get("/api/feed", headers=ME).json()
    assert body == {
        "jobs": [],
        "capped": False,
        "run_in_progress": True,
        "to_decide": 0,
        "hidden": 0,
    }


# --- GET /api/jobs/{id} -----------------------------------------------------------


def test_api_job_needs_the_login(client):
    assert client.get("/api/jobs/1").status_code == 403


def test_api_job_is_the_feeds_job(client):
    row = client.get("/api/feed", headers=ME).json()["jobs"][0]
    response = client.get(f"/api/jobs/{row['posting_id']}", headers=ME)
    assert response.status_code == 200
    body = response.json()
    assert (body["title"], body["score"]) == (row["title"], row["score"])


def test_api_job_hidden_or_unknown_is_404(client, db_path):
    with sqlite3.connect(db_path) as conn:
        (hidden,) = conn.execute(
            "SELECT id FROM postings WHERE title = 'Senior Linux mérnök'"
        ).fetchone()
    for posting_id in (hidden, 999999):
        response = client.get(f"/api/jobs/{posting_id}", headers=ME)
        assert response.status_code == 404, posting_id
        assert "detail" in response.json()


def test_api_job_bad_id_is_422(client):
    assert client.get("/api/jobs/abc", headers=ME).status_code == 422


# --- POST /api/decisions and its undo --------------------------------------------


def feed_ids(client: TestClient) -> list[int]:
    return [
        row["posting_id"] for row in client.get("/api/feed", headers=ME).json()["jobs"]
    ]


def api_decide(client: TestClient, posting_id: int, swipe: str = "pass"):
    return client.post(
        "/api/decisions", json={"posting_id": posting_id, "swipe": swipe}, headers=ME
    )


def api_undo(client: TestClient, decision_id: int):
    # As the app sends it: JSON content type, no body.
    return client.post(f"/api/decisions/{decision_id}/undo", headers=JSON)


def test_api_decide_answers_the_id(client):
    first = feed_ids(client)[0]
    response = api_decide(client, first)
    assert response.status_code == 200
    body = response.json()
    assert list(body) == ["decision_id"]
    assert isinstance(body["decision_id"], int)
    assert first not in feed_ids(client)


def test_api_decide_twice_is_409(client):
    first = feed_ids(client)[0]
    assert api_decide(client, first, "like").status_code == 200
    response = api_decide(client, first)
    assert response.status_code == 409
    assert "detail" in response.json()


def test_api_decide_unknown_job_is_404(client):
    assert api_decide(client, 999999).status_code == 404


def test_api_decide_needs_json(client):
    first = feed_ids(client)[0]
    response = client.post(
        "/api/decisions", data={"posting_id": first, "swipe": "pass"}, headers=ME
    )
    assert response.status_code == 415
    assert first in feed_ids(client)


def test_api_undo_brings_the_job_back(client):
    first = feed_ids(client)[0]
    decision_id = api_decide(client, first).json()["decision_id"]
    response = api_undo(client, decision_id)
    assert response.status_code == 200
    assert response.json() == {"undone": decision_id}
    assert first in feed_ids(client)


def test_api_undo_not_the_last_is_409(client):
    one, two = feed_ids(client)
    older = api_decide(client, one).json()["decision_id"]
    api_decide(client, two)
    assert api_undo(client, older).status_code == 409


# --- GET /api/saved and POST /api/decisions/{id}/applied ---------------------------


def api_saved(client: TestClient) -> list[dict]:
    response = client.get("/api/saved", headers=ME)
    assert response.status_code == 200
    return response.json()["jobs"]


def api_applied(client: TestClient, decision_id: int):
    # As the app sends it: JSON content type, no body.
    return client.post(f"/api/decisions/{decision_id}/applied", headers=JSON)


def test_api_saved_needs_the_login(client):
    assert client.get("/api/saved").status_code == 403


def test_api_saved_is_empty_at_first(client):
    assert client.get("/api/saved", headers=ME).json() == {"jobs": []}


def test_api_saved_rows_have_exactly_the_apps_fields(client):
    first = feed_ids(client)[0]
    decision_id = api_decide(client, first, "like").json()["decision_id"]
    (row,) = api_saved(client)
    assert set(row) == {
        "decision_id",
        "posting_id",
        "title",
        "meta",
        "score",
        "stage",
        "applied",
        "applied_by",
        "company",
        "url",
        "cv",
        "added",
        "reading",
        "route",
        "search",
    }
    assert (row["decision_id"], row["posting_id"]) == (decision_id, first)
    assert (row["added"], row["reading"]) == (False, None)
    assert (row["stage"], row["applied"]) == ("open", None)
    assert isinstance(row["score"], int)
    assert row["meta"].endswith(f"Saved {short_date(date.today().isoformat())}")
    assert row["url"].startswith("https://")


def test_api_saved_is_likes_newest_first(client):
    one, two = feed_ids(client)
    api_decide(client, one, "like")
    api_decide(client, two, "pass")
    assert api_decide(client, 3, "like").status_code == 200  # hidden, still a choice
    assert [row["posting_id"] for row in api_saved(client)] == [3, one]


def test_api_saved_stages(tmp_path):
    db_path = tmp_path / "four.db"
    make_db(db_path, "Open", "Closed", "Applied", "Applied then closed")
    client = TestClient(create_app(web_settings(db_path)))
    for posting_id in (1, 2, 3, 4):
        assert api_decide(client, posting_id, "like").status_code == 200
    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE decisions SET applied_at = '2026-10-21T10:00:00+02:00'"
        " WHERE posting_id IN (3, 4)"
    )
    conn.execute("UPDATE postings SET closed_at = '2026-10-22' WHERE id IN (2, 4)")
    conn.commit()
    conn.close()
    stages = [(row["title"], row["stage"], row["applied"]) for row in api_saved(client)]
    assert stages == [
        ("Applied then closed", "applied", "Applied 21 Oct"),
        ("Applied", "applied", "Applied 21 Oct"),
        ("Closed", "closed", None),
        ("Open", "open", None),
    ]


def test_api_saved_sends_who_applied(tmp_path):
    db_path = tmp_path / "three.db"
    make_db(db_path, "By email", "By hand", "Not applied")
    client = TestClient(create_app(web_settings(db_path)))
    for posting_id in (1, 2, 3):
        assert api_decide(client, posting_id, "like").status_code == 200
    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE decisions SET applied_at = '2026-11-12T10:00:00+01:00',"
        " applied_by = CASE posting_id WHEN 1 THEN 'email' ELSE 'hand' END"
        " WHERE posting_id IN (1, 2)"
    )
    conn.execute("UPDATE postings SET company = 'Minta Kft.' WHERE id = 1")
    conn.commit()
    conn.close()
    rows = [
        (row["title"], row["applied_by"], row["company"]) for row in api_saved(client)
    ]
    assert rows == [
        ("Not applied", None, None),
        ("By hand", "hand", None),
        ("By email", "email", "Minta Kft."),
    ]


def test_api_applied_answers_the_text(client):
    decision_id = api_decide(client, feed_ids(client)[0], "like").json()["decision_id"]
    response = api_applied(client, decision_id)
    assert response.status_code == 200
    body = response.json()
    assert list(body) == ["decision_id", "applied_at", "applied"]
    assert body["decision_id"] == decision_id
    assert body["applied_at"].startswith(date.today().isoformat())
    assert body["applied"] == f"Applied {short_date(date.today().isoformat())}"
    (row,) = api_saved(client)
    assert (row["stage"], row["applied"]) == ("applied", body["applied"])


def test_api_applied_twice_keeps_the_first_date(client):
    decision_id = api_decide(client, feed_ids(client)[0], "like").json()["decision_id"]
    first = api_applied(client, decision_id).json()
    assert api_applied(client, decision_id).json() == first


def test_api_applied_unknown_is_404(client):
    response = api_applied(client, 999999)
    assert response.status_code == 404
    assert "detail" in response.json()


def test_api_applied_on_a_pass_is_409(client):
    decision_id = api_decide(client, feed_ids(client)[0], "pass").json()["decision_id"]
    assert api_applied(client, decision_id).status_code == 409


# --- GET /api/feed: hidden -----------------------------------------------------------


def test_api_feed_counts_the_hidden_jobs(client):
    # The senior job is hidden by a rule: the empty Feed says "Your filters hide 1".
    assert client.get("/api/feed", headers=ME).json()["hidden"] == 1


# --- GET /api/status ------------------------------------------------------------------


def api_status(client: TestClient) -> dict:
    response = client.get("/api/status", headers=ME)
    assert response.status_code == 200
    return response.json()


def test_api_status_needs_the_login(client):
    assert client.get("/api/status").status_code == 403


def test_api_status_before_the_first_run(client):
    body = api_status(client)
    assert list(body) == ["run", "next_run"]
    assert body["run"] is None
    assert list(body["next_run"]) == ["today", "time"]
    assert body["next_run"]["time"] == "07:00"


def test_api_status_sends_the_run(db_path):
    started = datetime.now().astimezone().replace(hour=0, minute=1)
    problem = Problem("warning", "left 9 email(s) in the inbox")
    run_db(db_path, started, status="warning", new=2, problems=[problem]).close()
    client = TestClient(create_app(web_settings(db_path)))
    assert api_status(client)["run"] == {
        "level": "warning",
        "time": "Today 00:01",
        "new": 2,
        "problems": ["left 9 email(s) in the inbox"],
        "started": started.isoformat(timespec="seconds"),
    }


def test_api_status_a_run_past_the_guard_is_stuck(db_path):
    run_db(db_path, datetime.now().astimezone() - timedelta(days=1)).close()
    client = TestClient(create_app(web_settings(db_path)))
    assert api_status(client)["run"]["level"] == "stuck"


# --- GET /api/filters -----------------------------------------------------------------


def api_filters(client: TestClient) -> dict:
    response = client.get("/api/filters", headers=ME)
    assert response.status_code == 200
    return response.json()


def test_api_filters_needs_the_login(client):
    assert client.get("/api/filters").status_code == 403


def test_api_filters_has_the_rule_lines(tmp_path):
    prefs = [
        *PREFS,
        Preference(
            "old ads", "other", AdAge((30, 60, 90)), "push_down", 1, enabled=False
        ),
    ]
    client = filters_db(
        tmp_path / "x.db", prefs, "Rendszergazda", "Senior Linux mérnök"
    )
    body = api_filters(client)
    assert list(body) == [
        "hidden_now",
        "rules",
        "off",
        "state",
        "form",
        "draft_note",
        "language_labels",
    ]
    assert body["state"] == "empty"
    assert body["hidden_now"] == 1
    assert body["rules"] == [
        {"label": "senior", "effect": "Hides", "hides": "Hides 1 job"},
        {"label": "linux", "effect": "+2", "hides": None},
    ]
    assert body["off"] == [
        {"label": "old ads", "effect": "\u22121 per 30 days", "hides": None}
    ]


def test_api_filters_without_a_login_403(tmp_path):
    # No account has a login yet (a fresh database): nobody gets in.
    open_db(tmp_path / "x.db").close()
    client = TestClient(create_app(web_settings(tmp_path / "x.db")))
    assert client.get("/api/filters", headers=ME).status_code == 403


# ---- Imported job-type rules (role_families), kept for hand-written files

JOB_TYPES = [
    Preference(
        "my job type", "job_type", RoleFamilies(("help desk", "network")), "boost", 3
    ),
    Preference("other job type", "job_type", RoleFamilyOther(), "push_down", 8),
]


def families_of(path: Path, profile_id: int) -> list[tuple[str, ...]]:
    conn = open_db(path)
    try:
        prefs = list_preferences(conn, profile_id)
    finally:
        conn.close()
    return [p.match.families for p in prefs if isinstance(p.match, RoleFamilies)]


def test_a_row_carries_its_distance(db):
    (job,) = jobs_of(db, {"location": "Hibrid • Budaörs"})
    job = job._replace(view=replace(job.view, distance_km=23))
    (row,) = feed_out(result_of([job]), [], "distance").jobs
    assert (row.distance_km, row.distance_band) == (23, "mid")
    assert row.meta == "Budaörs · Hybrid"  # the km is in the app's circle instead


# ---- the form: GET /api/filters, POST /api/filters/form and /confirm

FORM = {
    "places": ["Budapest", "Pest megye"],
    "remote_ok": True,
    "level": "junior",
    "max_years": 3,
    "languages": ["angol"],
    "hide_titles": ["senior"],
    "hide_students": False,
    "student_words": ["gyakornok*"],
}


def post_form(client: TestClient, body: dict | None = None, headers=JSON):
    return client.post(
        "/api/filters/form", json=FORM if body is None else body, headers=headers
    )


def stored(path: Path, profile_id: int = 1):
    conn = open_db(path)
    try:
        return get_form(conn, profile_id)
    finally:
        conn.close()


def give_form(path: Path, state, profile_id: int = 1, **changes) -> FilterForm:
    form = clean_form(**{"job_types": [], **FORM, **changes})
    conn = open_db(path)
    save_form(conn, profile_id, form, state)
    conn.commit()
    conn.close()
    return form


def test_api_filters_without_a_form_is_empty(tmp_path):
    client = filters_db(tmp_path / "x.db", PREFS, "Rendszergazda")
    body = api_filters(client)
    assert body["state"] == "empty"
    assert body["form"] == {
        "places": [],
        "remote_ok": False,
        "level": None,
        "max_years": None,
        "languages": [],
        "hide_titles": [],
        "hide_students": False,
        "student_words": list(STUDENT_WORDS),
    }


def test_api_form_save_then_get_shows_it(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, [], "Rendszergazda")
    response = post_form(client)
    assert response.status_code == 200
    body = api_filters(client)
    assert body == response.json()
    assert body["state"] == "confirmed"
    assert body["form"] == {
        **FORM,
        "places": ["Budapest", "Pest megye"],
        "languages": ["english"],
    }
    form, state = stored(path)
    assert state == "confirmed"
    assert form is not None and form.settlements == ("Budapest",)
    assert form.counties == ("Pest",)
    assert form.job_types == ()  # job types come from My searches now


def test_api_form_bad_place_or_language_is_422_and_saves_nothing(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    bad_place = post_form(client, {**FORM, "places": ["Nowhereville"]})
    assert bad_place.status_code == 422
    assert bad_place.json()["detail"] == t("filters.error.place", word="Nowhereville")
    bad_lang = post_form(client, {**FORM, "languages": ["klingon"]})
    assert bad_lang.status_code == 422
    assert "klingon" in bad_lang.json()["detail"]
    assert stored(path) == (None, "empty")
    assert [p.label for p in list_preferences(open_db(path), 1)] == [
        p.label for p in PREFS
    ]


def test_api_form_save_keeps_filled_and_confirmed(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    give_form(path, "filled")
    assert post_form(client, {**FORM, "hide_titles": []}).json()["state"] == "filled"
    assert stored(path)[1] == "filled"
    saved, _ = stored(path)
    assert saved is not None and saved.hide_titles == ()
    give_form(path, "confirmed")
    assert post_form(client).json()["state"] == "confirmed"
    assert stored(path)[1] == "confirmed"


def test_api_form_from_an_older_app_keeps_the_student_switch(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    give_form(path, "confirmed")
    on = post_form(client, {**FORM, "hide_students": True})
    assert on.json()["form"]["hide_students"] is True
    new = ("hide_students", "student_words")
    older = {k: v for k, v in FORM.items() if k not in new}
    kept = post_form(client, older).json()["form"]
    assert kept["hide_students"] is True
    assert kept["student_words"] == ["gyakornok*"]
    assert post_form(client).json()["form"]["hide_students"] is False


def test_api_confirm_filled_becomes_confirmed(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    form = give_form(path, "filled")
    response = client.post("/api/filters/confirm", json={}, headers=JSON)
    assert response.status_code == 200
    assert response.json()["state"] == "confirmed"
    assert stored(path) == (form, "confirmed")


def test_api_confirm_confirmed_is_a_no_op(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    form = give_form(path, "confirmed")
    response = client.post("/api/filters/confirm", json={}, headers=JSON)
    assert response.status_code == 200
    assert stored(path) == (form, "confirmed")


def test_api_confirm_empty_is_409_and_changes_nothing(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    response = client.post("/api/filters/confirm", json={}, headers=JSON)
    assert response.status_code == 409
    assert response.json()["detail"] == t("filters.error.no_form")
    assert stored(path) == (None, "empty")


def test_api_form_leaves_another_account_alone(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, [], "Rendszergazda")
    add_anna(path, JOB_TYPES)
    assert post_form(client).status_code == 200
    assert stored(path, 2) == (None, "empty")
    assert families_of(path, 2) == [("help desk", "network")]
    annas = client.get("/api/filters", headers=ANNA).json()
    assert annas["state"] == "empty" and annas["form"]["places"] == []
    assert client.post("/api/filters/confirm", json={}, headers=ANNA).status_code == 409


def test_api_form_needs_json_the_login_and_our_site(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    assert post_form(client, headers={}).status_code == 403
    cross = {**JSON, "Sec-Fetch-Site": "cross-site"}
    assert post_form(client, headers=cross).status_code == 403
    form_headers = {**ME, "Content-Type": "application/x-www-form-urlencoded"}
    response = client.post(
        "/api/filters/form", content="places=x", headers=form_headers
    )
    assert response.status_code == 415
    for headers in ({}, cross):
        assert (
            client.post("/api/filters/confirm", json={}, headers=headers).status_code
            == 403
        )
    assert (
        client.post(
            "/api/filters/confirm", content="a=b", headers=form_headers
        ).status_code
        == 415
    )
    assert stored(path) == (None, "empty")


def every_county_form() -> dict:
    return {**FORM, "places": [f"{c} megye" for c in counties()]}


def test_api_every_county_survives_the_form_round_trip(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    saved = give_form(path, "confirmed", places=every_county_form()["places"])
    assert saved.counties == tuple(counties()) and not saved.settlements
    sent = api_filters(client)["form"]
    assert post_form(client, sent).status_code == 200
    assert stored(path) == (saved, "confirmed")


def test_api_form_save_over_imported_rules_is_409_and_changes_nothing(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, JOB_TYPES, "Rendszergazda")
    response = post_form(client)
    assert response.status_code == 409
    assert "job-finder filters convert" in response.json()["detail"]
    assert stored(path) == (None, "empty")
    assert [p.label for p in list_preferences(open_db(path), 1)] == [
        p.label for p in JOB_TYPES
    ]
    assert api_filters(client)["state"] != "filled"


def test_api_families_route_is_gone(tmp_path):
    # Job types left Filters for My searches' job list.
    client = filters_db(tmp_path / "x.db", JOB_TYPES, "Rendszergazda")
    response = client.post(
        "/api/filters/families", json={"families": ["network"]}, headers=JSON
    )
    assert response.status_code in (404, 405)
    assert families_of(tmp_path / "x.db", 1) == [("help desk", "network")]


def test_api_form_save_keeps_the_stored_job_types(tmp_path):
    # Until `job-finder jobs migrate` moves them to My searches, a Filters save
    # leaves a form's old job types as they are.
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    give_form(path, "confirmed", job_types=["help desk"])
    assert post_form(client, {**FORM, "hide_titles": []}).status_code == 200
    saved, _ = stored(path)
    assert saved is not None and saved.job_types == ("help desk",)


def test_salary_lines_converted_has_the_ad_figure_below():
    view = SalaryView("≈ 194 000", "Ft", "Gross/mo", "2 200 Ft/hr gross in the ad", "")
    assert salary_lines(view) == [
        "≈ 194 000 Ft · Gross/mo",
        "2 200 Ft/hr gross in the ad",
    ]


def test_salary_lines_not_posted_is_one_line():
    view = SalaryView(None, "", None, "Salary not posted", "Salary not posted")
    assert salary_lines(view) == ["Salary not posted"]


def test_feed_out_and_job_out_use_the_period(db):
    (job,) = jobs_of(db, {"title": "Tester", "salary": "Br. 600e Ft havi bér"})
    out = feed_out(result_of([job]), [], "score", "year")
    assert out.jobs[0].salary_lines[0].startswith("≈ 7 200 000 Ft")
    assert job_out(job, "year").salary[0].startswith("≈ 7 200 000 Ft")


def _draft(path: Path, status: Status, error: str | None = None) -> None:
    from job_finder.db.requests import finish_request, queue_request

    conn = open_db(path)
    profile = conn.execute("SELECT id FROM profiles ORDER BY id LIMIT 1").fetchone()[0]
    request_id = queue_request(
        conn, profile, "filters_draft", at=datetime.now().astimezone()
    )
    if status != "queued":
        finish_request(
            conn,
            request_id,
            status,
            at=datetime.now().astimezone(),
            error=error,
        )
    conn.commit()
    conn.close()


@pytest.mark.parametrize(
    ("status", "error", "key"),
    [
        ("queued", None, "filters.draft.working"),
        ("refused", "cv.error.daily_limit", "filters.draft.limit"),
        ("failed", "cv.error.ai", "filters.draft.failed"),
        ("refused", "cv.error.cap", "filters.draft.failed"),
    ],
)
def test_filters_reply_says_the_draft_note(tmp_path, status, error, key):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    _draft(path, status, error)
    assert api_filters(client)["draft_note"] == t(key)


def test_filters_reply_no_note_without_a_draft(tmp_path):
    client = filters_db(tmp_path / "x.db", PREFS, "Rendszergazda")
    assert api_filters(client)["draft_note"] is None


def test_filters_reply_no_note_once_filled(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    _draft(path, "refused", "cv.error.daily_limit")
    conn = open_db(path)
    profile = conn.execute("SELECT id FROM profiles ORDER BY id LIMIT 1").fetchone()[0]
    save_form(conn, profile, FilterForm(remote_ok=True), "confirmed")
    conn.commit()
    conn.close()
    assert api_filters(client)["draft_note"] is None


def test_filters_page_shows_the_draft_note(tmp_path):
    path = tmp_path / "x.db"
    client = filters_db(path, PREFS, "Rendszergazda")
    _draft(path, "refused", "cv.error.daily_limit")
    page = client.get("/filters", headers=ME)
    assert t("filters.draft.limit") in html.unescape(page.text)


def test_api_form_entry_and_junior_together(tmp_path):
    # 2026-12-14: both picked; titles asking for more go to the bottom.
    path = tmp_path / "x.db"
    client = filters_db(path, [], "Rendszergazda")
    response = post_form(client, {**FORM, "level": "entry_junior", "max_years": 2})
    assert response.status_code == 200
    assert response.json()["form"]["level"] == "entry_junior"
    assert response.json()["form"]["max_years"] == 2
    labels = [p.label for p in list_preferences(open_db(path), 1)]
    assert "senior or lead title" in labels and "medior title" in labels
