"""The master CV in one language, an item on its own page (iPhone design, Part 3 step 4)."""

from datetime import datetime
from pathlib import Path

from factories import sample_contact, sample_cv
from playwright.sync_api import Page, expect

from job_finder.db import open_db
from job_finder.db.cv import approve, get_cv, save_draft

NOW = datetime(2026, 11, 17, 9, 0).astimezone()


def approved_pair(tmp_path: Path) -> tuple[int, int]:
    """An approved Hungarian and English CV for the test account (profile 1)."""
    conn = open_db(tmp_path / "jobs.db")
    ids = []
    for language in ("hu", "en"):
        cv_id = save_draft(
            conn,
            1,
            language=language,
            origin="import" if language == "hu" else "translation",
            cv=sample_cv(),
            contact=sample_contact(),
            unsure=[],
            at=NOW,
        )
        approve(conn, 1, cv_id, at=NOW)
        ids.append(cv_id)
    conn.commit()
    conn.close()
    return ids[0], ids[1]


def mirrors(tmp_path: Path) -> int:
    conn = open_db(tmp_path / "jobs.db")
    try:
        sql = "SELECT COUNT(*) FROM ai_requests WHERE kind = 'cv_mirror'"
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


def open_first_job(page: Page) -> None:
    page.goto("/cv?language=hu")
    page.locator("details[data-section=experience] > summary").click()
    page.locator("details[data-section=experience] .cv-row a").first.click()
    expect(page.locator("[data-edit]")).to_be_visible()


def test_edit_a_job_title_goes_back_with_the_section_open(
    phone: Page, tmp_path: Path
) -> None:
    hu, _ = approved_pair(tmp_path)
    open_first_job(phone)
    phone.locator("input[data-path=title]").fill("Rendszergazda")
    phone.locator("[data-save]").click()
    phone.wait_for_url("**/cv?language=hu&open=experience")
    opened = phone.locator("details[data-section=experience]")
    expect(opened).to_have_attribute("open", "")
    expect(opened.locator(".cv-row").first).to_contain_text("Rendszergazda")
    assert mirrors(tmp_path) == 1
    conn = open_db(tmp_path / "jobs.db")
    stored = get_cv(conn, 1, hu)
    conn.close()
    assert stored is not None and stored.cv.experience[0].title == "Rendszergazda"


def test_save_with_nothing_changed_sends_nothing(phone: Page, tmp_path: Path) -> None:
    approved_pair(tmp_path)
    open_first_job(phone)
    phone.locator("[data-save]").click()
    phone.wait_for_url("**/cv?language=hu&open=experience")
    assert mirrors(tmp_path) == 0


def test_refused_save_keeps_the_typed_values(phone: Page, tmp_path: Path) -> None:
    approved_pair(tmp_path)
    open_first_job(phone)
    url = phone.url
    phone.locator("input[data-path=employer]").fill("Új Kft.")
    phone.locator("input[data-path=start]").fill("nem dátum")
    phone.locator("[data-save]").click()
    expect(phone.locator(".cv-error")).to_be_visible()
    assert phone.url == url
    expect(phone.locator("input[data-path=employer]")).to_have_value("Új Kft.")


def test_add_a_skill(phone: Page, tmp_path: Path) -> None:
    approved_pair(tmp_path)
    phone.goto("/cv?language=hu")
    phone.locator("details[data-section=skills] > summary").click()
    phone.locator("details[data-section=skills] a.cv-add").click()
    phone.locator("input[data-path=name]").fill("Bash")
    phone.locator("[data-save]").click()
    phone.wait_for_url("**/cv?language=hu&open=skills")
    rows = phone.locator("details[data-section=skills] .cv-row")
    expect(rows.last).to_contain_text("Bash")


def test_remove_an_item_asks_first(phone: Page, tmp_path: Path) -> None:
    approved_pair(tmp_path)
    phone.goto("/cv?language=hu&open=skills")
    phone.locator("details[data-section=skills] .cv-row a").first.click()
    phone.once("dialog", lambda dialog: dialog.accept())
    phone.locator("[data-remove]").click()
    phone.wait_for_url("**/cv?language=hu&open=skills")
    rows = phone.locator("details[data-section=skills] .cv-row")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("Splunk")
