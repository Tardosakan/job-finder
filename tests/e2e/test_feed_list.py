"""List's short message: "Saved as Interested" / "Passed" with Undo for 4 s, as on Android
(docs/superpowers/plans/2026-11-17-web-saved-applied.md, Task 2).

The feed has two jobs (conftest.TITLES, the senior one hidden). page.clock stands in for
the 4 s, so no test waits for real; it is paused, so only run_for() moves time and a
slow machine can't eat into the 4 s.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from factories import card
from playwright.sync_api import Page, expect

from job_finder.db import open_db
from job_finder.db.postings import upsert_cards

ROWS = ".feed-list .jf-row"
NOTICE = "[data-notice]"
START = datetime(2026, 11, 17, 9, 0)
LEAVE_MS = 250  # a little over detail.js's LEAVE_MS: the row's fly-out


def open_list(phone: Page, rows: int = 2) -> None:
    phone.clock.install(time=START)  # before the page loads: detail.js's timers fake
    phone.goto("/?view=list")
    phone.clock.pause_at(START + timedelta(minutes=1))
    expect(phone.locator(ROWS)).to_have_count(rows)


def add_a_third_job(tmp_path: Path) -> None:
    """The server's database (conftest's `server` shares tmp_path) gets one more job."""
    conn = open_db(tmp_path / "jobs.db")
    upsert_cards(
        conn,
        [replace(card(4), title="Hálózati üzemeltető")],
        seen_on=date.today(),
        run_id=None,
    )
    conn.commit()
    conn.close()


def decide(phone: Page, name: str) -> None:
    """Tap the first row, then the dialog's button `name`; wait for the save."""
    phone.locator(ROWS).first.click()
    dialog = phone.get_by_role("dialog")
    with phone.expect_response(lambda r: r.request.method == "POST") as response:
        dialog.get_by_role("button", name=name).click()
    assert response.value.ok
    phone.clock.run_for(LEAVE_MS)  # the row leaves; then the message shows


def test_a_decision_says_liked_for_4_s(phone: Page) -> None:
    open_list(phone)
    decide(phone, "Interested")
    notice = phone.locator(NOTICE)
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("Saved as Interested")
    phone.clock.run_for(3500)
    expect(notice).to_be_visible()
    phone.clock.run_for(600)
    expect(notice).to_be_hidden()


def test_undo_in_the_message_brings_the_row_back(phone: Page) -> None:
    open_list(phone)
    decide(phone, "Interested")
    expect(phone.locator(ROWS)).to_have_count(1)
    with phone.expect_response(lambda r: r.request.method == "POST") as response:
        phone.locator(NOTICE).get_by_role("button", name="Undo").click()
    assert response.value.ok
    expect(phone.locator(ROWS)).to_have_count(2)
    expect(phone.locator(NOTICE)).to_be_hidden()


def test_a_second_decision_starts_a_new_4_s(phone: Page, tmp_path: Path) -> None:
    add_a_third_job(tmp_path)  # a job stays after both, so the message can go
    open_list(phone, rows=3)
    decide(phone, "Interested")
    phone.clock.run_for(3000)
    decide(phone, "Not for me")
    phone.clock.run_for(3000)  # 6 s after the first, 3 s after the second
    notice = phone.locator(NOTICE)
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("Passed")
    phone.clock.run_for(1100)
    expect(notice).to_be_hidden()


def test_the_last_row_keeps_the_message(phone: Page) -> None:
    open_list(phone)
    decide(phone, "Interested")
    decide(phone, "Interested")
    expect(phone.locator(ROWS)).to_have_count(0)
    phone.clock.run_for(10_000)
    notice = phone.locator(NOTICE)
    expect(notice).to_be_visible()
    notice.get_by_role("button", name="Undo").click()
    expect(phone.locator(ROWS)).to_have_count(1)


def test_a_failed_save_keeps_the_earlier_message(phone: Page, tmp_path: Path) -> None:
    # The first like saved; the second fails: its row comes back with the error, and
    # the first one's "Saved as Interested" with Undo stays (it is still the one Undo takes back).
    add_a_third_job(tmp_path)
    open_list(phone, rows=3)
    decide(phone, "Interested")
    phone.route("**/decisions", lambda route: route.fulfill(status=500, body="{}"))
    phone.locator(ROWS).first.click()
    with phone.expect_response("**/decisions"):
        phone.get_by_role("dialog").get_by_role("button", name="Not for me").click()
    phone.clock.run_for(LEAVE_MS)
    expect(phone.locator(ROWS)).to_have_count(2)
    notice = phone.locator(NOTICE)
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("Saved as Interested")
    expect(notice.get_by_role("button", name="Undo")).to_be_enabled()
