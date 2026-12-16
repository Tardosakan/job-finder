"""One-tap apply on the server: the kit, the route, the apply details, the web page."""

from datetime import date
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from factories import ai_facts
from fastapi.testclient import TestClient
from test_tailored_web import NOW, OTHER, _db, _master, _stored, _swipe
from test_web import JSON, ME, make_db, web_settings

from job_finder.apply_values import Pay, SalaryMode
from job_finder.db import open_db
from job_finder.db.accounts import ApplyDetails, add_account
from job_finder.db.details import save_detail
from job_finder.db.extractions import save_extraction
from job_finder.jobs import load_jobs
from job_finder.ksh import KshFigure
from job_finder.sources.base import AdDetail
from job_finder.web.app import create_app
from job_finder.web.apply import (
    Worked,
    ksh_line,
    list_job_for,
    similar_pay,
    worked_out,
)
from job_finder.web.strings import t


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.db"
    make_db(path, *(f"Rendszergazda {n}" for n in range(1, 10)))
    conn = open_db(path)
    add_account(conn, "b", login="b@example.com")
    conn.commit()
    conn.close()
    return path


@pytest.fixture
def client(db_path: Path) -> TestClient:
    return TestClient(create_app(web_settings(db_path)))


def _ad(db_path, posting_id: int, text: str) -> None:
    conn = _db(db_path)
    save_detail(
        conn,
        posting_id,
        AdDetail(text=text, posted_on=None, valid_through=None, structured={}),
        fetched_at=NOW,
    )
    conn.commit()
    conn.close()


def _kit(client, decision: int, headers=ME):
    return client.get(f"/api/decisions/{decision}/apply", headers=headers)


def test_profession_job_without_cv_is_quick_with_no_pdf(client, db_path):
    decision = _swipe(client, 1)
    kit = _kit(client, decision).json()
    assert (kit["route"], kit["chosen"], kit["email"]) == ("quick", False, None)
    assert kit["url"] == "https://www.profession.hu/allas/x-1"
    assert (kit["tailored_id"], kit["pdf_url"], kit["subject"]) == (None, None, "")
    (row,) = client.get("/api/saved", headers=ME).json()["jobs"]
    assert row["route"] == "quick"


def test_email_in_the_ad_makes_an_email_with_the_cv(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    _ad(db_path, 1, "Önéletrajzát küldje a hr@minta.hu címre.")
    tailored_id = _stored(db_path, decision, "approved")

    kit = _kit(client, decision).json()

    assert (kit["route"], kit["email"]) == ("email", "hr@minta.hu")
    assert kit["subject"] == "Jelentkezés: Rendszergazda 1"
    assert kit["body"].startswith("Tisztelt Címzett!")
    assert "Teszt Elek" in kit["body"]  # the contact's name signs it
    assert kit["pdf_url"] == f"/cv/tailored/{tailored_id}/pdf"
    fields = {f["key"]: f["value"] for f in kit["fields"]}
    assert fields["name"] == "Teszt Elek"
    assert fields["email"] == "teszt@example.com"
    assert "salary" not in fields  # empty fields are left out


def test_route_by_hand_wins_and_can_be_undone(client, db_path):
    decision = _swipe(client, 1)
    url = f"/api/decisions/{decision}/route"

    picked = client.post(url, json={"route": "form"}, headers=JSON).json()
    assert (picked["route"], picked["chosen"]) == ("form", True)

    undone = client.post(url, json={"route": None}, headers=JSON).json()
    assert (undone["route"], undone["chosen"]) == ("quick", False)


def test_route_refuses_another_accounts_job_and_a_bad_route(client, db_path):
    decision = _swipe(client, 1)
    url = f"/api/decisions/{decision}/route"
    assert client.post(url, json={"route": "form"}, headers=OTHER).status_code == 404
    assert client.post(url, json={"route": "fax"}, headers=JSON).status_code == 422
    assert _kit(client, decision, headers=OTHER).status_code == 404


def test_apply_details_are_saved_and_fill_the_kit(client, db_path):
    decision = _swipe(client, 1)
    saved = client.post(
        "/api/settings",
        json={"apply_salary": " 650 000 Ft ", "apply_start": "2 hét"},
        headers=JSON,
    ).json()
    assert (saved["apply_salary"], saved["apply_start"]) == ("650 000 Ft", "2 hét")
    assert saved["apply_sign_off"] == ""

    fields = {f["key"]: f["value"] for f in _kit(client, decision).json()["fields"]}
    # a typed number is formatted like an ask (docs/plan-net-salary.md); no ad: account
    assert (fields["salary"], fields["start"]) == (
        "HUF 650,000 gross per month",
        "2 hét",
    )


def test_apply_details_have_a_length_limit(client):
    response = client.post(
        "/api/settings", json={"apply_start": "x" * 201}, headers=JSON
    )
    assert response.status_code == 422


def test_saved_apply_button_opens_the_apply_page(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    _stored(db_path, decision, "approved")

    page = client.get(f"/apply/{decision}", headers=ME)

    assert page.status_code == 200
    soup = BeautifulSoup(page.text, "html.parser")
    pressed = soup.select('[data-route][aria-pressed="true"]')
    assert [b["data-route"] for b in pressed] == ["quick"]
    opener = soup.select_one('a[href="https://www.profession.hu/allas/x-1"]')
    assert opener is not None
    assert soup.select_one(f'[data-applied="{decision}"]') is not None
    assert soup.select('[data-copy="Teszt Elek"]')


def test_apply_page_of_another_account_is_404(client, db_path):
    decision = _swipe(client, 1)
    assert client.get(f"/apply/{decision}", headers=OTHER).status_code == 404


def test_to_apply_tab_is_the_apply_queue(client, db_path):
    # The master CV after the likes: before them, each like would queue a CV request.
    quick_ready, no_cv, email_ready = (_swipe(client, n) for n in (1, 2, 3))
    _master(db_path)
    _stored(db_path, quick_ready, "approved")
    _stored(db_path, email_ready, "approved")
    _ad(db_path, 3, "Please send your CV to jobs@example.com.")

    soup = BeautifulSoup(client.get("/saved", headers=ME).text, "html.parser")

    order = [int(str(li["data-decision"])) for li in soup.select("[data-decision]")]
    assert order == [email_ready, quick_ready, no_cv]


# ---- Salary and start worked out per job (docs/plan-apply-values.md) -------------


def _facts(db_path, posting_id: int, **overrides) -> None:
    conn = _db(db_path)
    overrides.setdefault("job_type", "Rendszergazda")
    save_extraction(
        conn,
        posting_id,
        model="m",
        prompt_version="v",
        facts=ai_facts(**overrides),
        error=None,
        created_at=NOW,
    )
    conn.commit()
    conn.close()


def _fields(client, decision: int) -> dict[str, dict]:
    return {f["key"]: f for f in _kit(client, decision).json()["fields"]}


def test_salary_suggested_from_similar_ads(client, db_path):
    decision = _swipe(client, 1)
    _facts(db_path, 1)  # this ad states no pay
    for n, pay in zip(range(2, 8), (400, 420, 440, 460, 480, 500), strict=True):
        _facts(
            db_path,
            n,
            salary_min_huf=pay * 1000,
            salary_max_huf=pay * 1000,
            salary_period="month",
        )

    salary = _fields(client, decision)["salary"]

    # P75 480 000, far under 85 % of KSH (796 935): the found ads win; no ad: account
    assert salary["value"] == "HUF 480,000 gross per month"
    assert salary["note"] == t("apply.salary_similar_less")


def test_salary_from_the_ads_own_range_and_the_fixed_mode(client, db_path):
    decision = _swipe(client, 1)
    _facts(
        db_path,
        1,
        salary_min_huf=500_000,
        salary_max_huf=600_000,
        salary_period="month",
    )
    _ad(db_path, 1, "Rendszergazdát keresünk, aki a felhasználók gépeit támogatja.")
    assert _fields(client, decision)["salary"]["value"] == "580 000 Ft bruttó/hó"

    client.post(
        "/api/settings",
        json={"apply_salary_mode": "fixed", "apply_salary": "700 000 Ft"},
        headers=JSON,
    )
    salary = _fields(client, decision)["salary"]
    # no birth date in the test's CV: the standard rule, 465 500 → 470 000
    assert salary["value"] == "700 000 Ft bruttó/hó"
    assert salary["headline"] == t("apply.salary_net", amount="470 000 Ft")
    assert salary["note"] == ""
    assert salary["reference"] == _ksh_line()  # the fixed mode keeps the reference


# ---- The net next to it (docs/plan-net-salary.md) ---------------------------------


def _worked(salary: str, mode: SalaryMode = "fixed", **kwargs) -> Worked:
    return worked_out(
        ApplyDetails(salary=salary, salary_mode=mode),
        facts=kwargs.pop("facts", None),
        similar=[],
        language="hu",
        today=date(2026, 12, 14),
        **kwargs,
    )


def test_net_follows_the_birth_date():
    worked = _worked("800000", birth=date(2002, 10, 28))
    assert worked.salary == "800 000 Ft bruttó/hó"
    assert worked.salary_net == t("apply.salary_net", amount="640 000 Ft")
    assert worked.salary_note == ""
    assert _worked("800000").salary_net == t("apply.salary_net", amount="530 000 Ft")


def test_typed_words_get_no_net():
    worked = _worked("megegyezés szerint", birth=date(2002, 10, 28))
    assert (worked.salary, worked.salary_note) == ("megegyezés szerint", "")
    assert worked.salary_net == ""
    assert (_worked("").salary, _worked("").salary_note) == ("", "")


def test_net_joins_the_existing_note():
    facts = ai_facts(
        job_type="Rendszergazda",
        salary_min_huf=500_000,
        salary_max_huf=600_000,
        salary_period="month",
    )
    worked = _worked("", mode="suggest", facts=facts)
    assert worked.salary == "580 000 Ft bruttó/hó"
    assert worked.salary_net == t("apply.salary_net", amount="390 000 Ft")  # 385 700
    assert worked.salary_note == t("apply.salary_from_range")
    assert worked.salary_reference == ""  # no list job given


def test_start_now_gives_the_next_working_day(client, db_path):
    decision = _swipe(client, 1)
    saved = client.post(
        "/api/settings", json={"apply_start_mode": "now"}, headers=JSON
    ).json()
    assert saved["apply_start_mode"] == "now"

    fields = _fields(client, decision)

    assert fields["start"]["value"].startswith(("Azonnal, ", "Immediately, "))
    assert fields["start_date"]["value"]


def test_start_notice_weeks_are_checked(client):
    bad = client.post("/api/settings", json={"apply_start_weeks": 27}, headers=JSON)
    assert bad.status_code == 422
    bad = client.post("/api/settings", json={"apply_start_mode": "soon"}, headers=JSON)
    assert bad.status_code == 422


# ---- KSH baseline by list job (docs/plan-pay-estimate.md) -------------------------


def test_list_job_prefers_the_account_s_picks():
    jobs = load_jobs()
    text = "IT support és rendszergazda"
    assert list_job_for(["it-support"], text) == jobs["it-support"]
    assert list_job_for(["system-administrator"], text) == jobs["system-administrator"]
    # no pick: the longer name ("IT support", 2 words) beats "rendszergazda"
    assert list_job_for([], text) == jobs["it-support"]
    assert list_job_for([], "Zzyx munkakör") is None


def test_similar_pay_by_list_job():
    job = load_jobs()["system-administrator"]
    rows = [
        (2, None, "Rendszergazda", "", Pay(500_000, 500_000, "month")),
        (3, None, "Könyvelő", "", Pay(900_000, 900_000, "month")),
        (4, None, "", "Junior rendszergazdát keresünk", Pay(600_000, None, "month")),
    ]
    found = similar_pay(rows, 1, ai_facts(job_type="Rendszergazda"), job)
    assert [p.low for p in found] == [500_000, 600_000]


def test_ksh_ask_for_an_ad_without_pay(client, db_path):
    decision = _swipe(client, 1)
    _facts(db_path, 1)  # "Rendszergazda": list job 2152, no pay, no similar ads
    salary = _fields(client, decision)["salary"]
    # 85 % of 937 570 = 796 934.5 → 800 000; no ad text: account language
    assert salary["value"] == "HUF 800,000 gross per month"
    assert salary["note"] == t("apply.salary_from_ksh")
    assert salary["reference"] == _ksh_line()


def test_far_found_ads_beat_ksh(client, db_path):
    decision = _swipe(client, 1)
    _facts(db_path, 1)
    for n in range(2, 8):
        _facts(
            db_path,
            n,
            salary_min_huf=450_000,
            salary_max_huf=450_000,
            salary_period="month",
        )
    salary = _fields(client, decision)["salary"]
    assert salary["value"] == "HUF 450,000 gross per month"
    assert salary["note"] == t("apply.salary_similar_less")


def _ksh_line() -> str:
    # no birth date in the test's CV: the all-ages 937 570, standard rule → 620 000
    return t("apply.salary_ksh_line", amount="620 000 Ft")


def test_far_higher_found_ads_say_more(client, db_path):
    decision = _swipe(client, 1)
    _facts(db_path, 1)
    for n in range(2, 8):
        _facts(
            db_path,
            n,
            salary_min_huf=1_000_000,
            salary_max_huf=1_000_000,
            salary_period="month",
        )
    salary = _fields(client, decision)["salary"]
    assert salary["value"] == "HUF 1,000,000 gross per month"
    assert salary["note"] == t("apply.salary_similar_more")
    assert salary["headline"] == t("apply.salary_net", amount="670 000 Ft")
    assert salary["reference"] == _ksh_line()


def test_no_list_job_no_reference():
    worked = _worked("800000", job=None)
    assert worked.salary_reference == ""


TODAY = date(2026, 12, 14)
SYSADMIN = KshFigure("2152", "Rendszergazda", 937_570, 2025, under_30=711_002)


def test_the_reference_is_the_net_for_the_age_group():
    # 24: the under-30 figure, no SZJA under 715 765 → 579 467 → 580 000
    young = t("apply.salary_ksh_line", amount="580 000 Ft")
    assert ksh_line(SYSADMIN, date(2002, 10, 28), TODAY) == young
    # 36, or no birth date: the all-ages figure, standard rule → 620 000
    older = t("apply.salary_ksh_line", amount="620 000 Ft")
    assert ksh_line(SYSADMIN, date(1990, 5, 1), TODAY) == older
    assert ksh_line(SYSADMIN, None, TODAY) == older


def test_the_reference_without_an_under_30_figure():
    figure = KshFigure("9999", "Valami", 948_596, 2025)  # no under-30 cell
    # young: the all-ages figure with the under-25 rule → 738 181 → 740 000
    assert ksh_line(figure, date(2002, 10, 28), TODAY) == t(
        "apply.salary_ksh_line", amount="740 000 Ft"
    )


def test_no_estimate_says_it_is_your_own_figure():
    worked = _worked("800000", mode="suggest", birth=date(2002, 10, 28))
    assert worked.salary_note == t("apply.salary_from_own")
    assert _worked("800000").salary_note == ""  # fixed: you chose it


def test_service_titles_find_a_list_job_with_a_code():
    jobs = load_jobs()
    for title in ("Szerviztechnikus / szerelő", "Online pénztárgép szervizes"):
        assert list_job_for([], title) == jobs["field-service-technician"], title
    assert jobs["field-service-technician"].feor == "7342"


def test_the_page_shows_the_net_big_and_the_reference(client, db_path):
    decision = _swipe(client, 1)
    _facts(db_path, 1)
    page = BeautifulSoup(
        client.get(f"/apply/{decision}", headers=ME).text, "html.parser"
    )
    headline = page.select_one(".apply-field__headline")
    assert headline is not None and "Ft" in headline.text
    # only the net shows; Copy still copies the gross
    shown = [p.text for p in page.select(".apply-field__value")]
    assert "HUF 800,000 gross per month" not in shown
    assert page.select_one('[data-copy="HUF 800,000 gross per month"]') is not None
    assert _ksh_line() in page.text


def test_the_most_specific_list_job_wins():
    # "programozó" (software developer) is one word; "CNC programozó" two
    jobs = load_jobs()
    assert list_job_for([], "CNC programozó") == jobs["cnc-machinist"]
    assert list_job_for([], "PLC programozó") == jobs["automation-engineer"]
    assert list_job_for([], "Programozó") == jobs["software-developer"]


def test_apply_does_not_ask_for_details_it_worked_out(client, db_path):
    _master(db_path)
    decision = _swipe(client, 1)
    missing = t("apply.details_missing")
    assert missing in client.get(f"/apply/{decision}", headers=ME).text
    change = {
        "apply_salary": "700 000",
        "apply_start": "",  # "Now" is worked out: nothing typed
        "apply_sign_off": "",
        "apply_salary_mode": "fixed",
        "apply_start_mode": "now",
    }
    answer = client.post("/api/settings", json=change, headers=JSON)
    assert answer.status_code == 200, answer.text
    assert missing not in client.get(f"/apply/{decision}", headers=ME).text


def test_email_route_without_an_address_says_why(client, db_path):
    decision = _swipe(client, 1)
    why = t("apply.no_email")
    assert why not in client.get(f"/apply/{decision}", headers=ME).text
    url = f"/api/decisions/{decision}/route"
    client.post(url, json={"route": "email"}, headers=JSON)
    assert why in client.get(f"/apply/{decision}", headers=ME).text
