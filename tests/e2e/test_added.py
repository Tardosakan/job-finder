"""Adding a job by hand in a phone-sized browser (docs/plan-add-job.md, Task 5)."""

import pytest
from factories import sample_ad
from playwright.sync_api import Page, expect


def test_paste_an_ad_and_it_is_saved(phone: Page) -> None:
    phone.goto("/saved")
    phone.get_by_role("link", name="Add a job").click()
    phone.locator("textarea[name=text]").fill(sample_ad("hu"))
    phone.locator("input[name=link]").fill("https://example.com/job/1")
    phone.get_by_role("button", name="Save").click()

    phone.wait_for_url("**/saved")
    expect(phone.locator(".saved-added")).to_have_count(1)
    expect(phone.get_by_text("Reading the ad…")).to_be_visible()


def test_a_short_paste_warns_before_saving(phone: Page) -> None:
    phone.goto("/saved/add")
    phone.locator("textarea[name=text]").fill("Rendszergazda")

    expect(phone.get_by_text("Under 600 characters")).to_be_visible()


def test_tap_an_added_job_opens_its_detail(phone: Page) -> None:
    phone.goto("/saved/add")
    phone.locator("textarea[name=text]").fill(sample_ad("hu"))
    phone.get_by_role("button", name="Save").click()
    phone.wait_for_url("**/saved")

    phone.locator(".saved-row").first.click()

    phone.wait_for_url("**/saved/job/*")
    expect(phone.locator(".jf-detail__title")).to_have_text("Added job")
    phone.get_by_role("link", name="Back").click()
    phone.wait_for_url("**/saved#saved-*")  # back on the job's own row


def test_too_long_turns_save_off(phone: Page) -> None:
    phone.goto("/saved/add")
    box = phone.locator("textarea[name=text]")
    save = phone.get_by_role("button", name="Save")

    expect(save).to_be_disabled()  # blank
    box.fill("a" * 30_001)
    expect(phone.get_by_text("That's too long")).to_be_visible()
    expect(save).to_be_disabled()
    box.fill(sample_ad("hu"))
    expect(phone.get_by_text("That's too long")).to_be_hidden()
    expect(save).to_be_enabled()


def test_paste_fills_the_box(phone: Page, browser_name: str) -> None:
    if browser_name != "chromium":
        pytest.skip("clipboard permissions are Chromium's only")
    phone.context.grant_permissions(["clipboard-read", "clipboard-write"])
    phone.goto("/saved/add")
    phone.evaluate("navigator.clipboard.writeText('Rendszergazda, Budapest')")

    phone.get_by_role("button", name="Paste").click()

    expect(phone.locator("textarea[name=text]")).to_have_value(
        "Rendszergazda, Budapest"
    )
    expect(phone.get_by_text("22 characters")).to_be_visible()


def test_too_long_counts_characters_as_the_server_does(phone: Page) -> None:
    # The server counts code points: 20,000 emoji are 20,000 characters (under the
    # 30,000), though JavaScript's length says 40,000.
    phone.goto("/saved/add")
    phone.locator("textarea[name=text]").fill("Rendszergazda " + "😀" * 20_000)
    expect(phone.get_by_text("That's too long")).to_be_hidden()
    expect(phone.get_by_role("button", name="Save")).to_be_enabled()
