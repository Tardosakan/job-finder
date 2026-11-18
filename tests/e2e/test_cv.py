"""The master CV in one language, an item on its own page (iPhone design, Part 3 step 4)."""

from datetime import datetime
from pathlib import Path

from factories import sample_contact, sample_cv, sample_tailored
from playwright.sync_api import Page, expect

from job_finder.db import open_db
from job_finder.db.cv import approve, get_cv, save_draft
from job_finder.db.tailored import save_tailored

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


def tailored_draft(page: Page, tmp_path: Path) -> int:
    """A like on the first job, and a tailored draft for it (no worker in the tests)."""
    approved_pair(tmp_path)
    response = page.request.post(
        "/decisions",
        data={"posting_id": 1, "swipe": "like"},
        headers={"Content-Type": "application/json"},
    )
    assert response.ok, response.text()
    decision = response.json()["decision_id"]
    conn = open_db(tmp_path / "jobs.db")
    tailored_id = save_tailored(
        conn,
        1,
        decision,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=sample_tailored(),
        problems=[],
        pdf=b"%PDF-1.4 tailored",
        pages=1,
        at=NOW,
    )
    conn.commit()
    conn.close()
    return tailored_id


def test_tailored_field_edits_in_a_dialog(phone: Page, tmp_path: Path) -> None:
    tid = tailored_draft(phone, tmp_path)
    phone.goto(f"/cv/tailored/{tid}")
    phone.locator("details[data-section=summary] > summary").click()
    phone.locator("button[data-edit=summary]").click()
    dialog = phone.locator("dialog.tedit")
    expect(dialog).to_be_visible()
    phone.locator("dialog.tedit textarea").fill("Rendszergazda vagyok, Linuxszal.")
    phone.locator("[data-dialog-save]").click()
    phone.wait_for_url("**open=summary")
    expect(phone.locator("details[data-section=summary]")).to_have_attribute("open", "")
    expect(phone.locator("button[data-edit=summary]")).to_contain_text("Linuxszal")


def test_tailored_dialog_cancel_sends_nothing(phone: Page, tmp_path: Path) -> None:
    tid = tailored_draft(phone, tmp_path)
    phone.goto(f"/cv/tailored/{tid}")
    phone.locator("details[data-section=summary] > summary").click()
    phone.locator("button[data-edit=summary]").click()
    phone.locator("dialog.tedit textarea").fill("Ezt nem mentem.")
    phone.get_by_role("button", name="Cancel").click()
    expect(phone.locator("dialog.tedit")).to_be_hidden()
    expect(phone.locator("button[data-edit=summary]")).not_to_contain_text("nem mentem")
    assert "open=" not in phone.url


def test_tailored_escape_after_a_save_sends_nothing(
    phone: Page, tmp_path: Path
) -> None:
    # Escape keeps the dialog's last returnValue: an earlier "save" must not save this.
    tid = tailored_draft(phone, tmp_path)
    phone.goto(f"/cv/tailored/{tid}")
    phone.locator("details[data-section=summary] > summary").click()
    phone.locator("button[data-edit=summary]").click()
    phone.locator("[data-dialog-save]").click()  # nothing changed: no request
    expect(phone.locator("dialog.tedit")).to_be_hidden()
    phone.locator("button[data-edit=summary]").click()
    phone.locator("dialog.tedit textarea").fill("Ezt nem mentem.")
    phone.keyboard.press("Escape")
    expect(phone.locator("dialog.tedit")).to_be_hidden()
    phone.reload()
    expect(phone.locator("button[data-edit=summary]")).not_to_contain_text("nem mentem")


FIELD_SIZES = """() => [...document.querySelectorAll(
     "input:not([type=file]):not([type=hidden]):not([type=checkbox]), textarea, select")]
   .map(e => [e.name || e.dataset.path || e.outerHTML.slice(0, 60),
              parseFloat(getComputedStyle(e).fontSize)])"""


def test_cv_edit_tailored_and_saved_fields_never_zoom(
    phone: Page, tmp_path: Path
) -> None:
    # The pages test_phone.py's zoom test can't reach without data: iOS zooms into a
    # field under 16 px on focus.
    tid = tailored_draft(phone, tmp_path)
    added = phone.request.post(
        "/api/added",
        data={"text": "Rendszergazda kerestetik. " * 20},
        headers={"Content-Type": "application/json"},
    )
    assert added.ok, added.text()
    small = []
    open_first_job(phone)
    for path in (None, f"/cv/tailored/{tid}", "/saved"):
        if path:
            phone.goto(path)
        sizes = phone.evaluate(FIELD_SIZES)
        assert sizes, path  # each page has fields to check
        small += [(path, name, size) for name, size in sizes if size < 16]
    assert small == []
