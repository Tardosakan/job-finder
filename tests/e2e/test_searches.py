"""My searches in a phone-sized browser: jobs are picked from the built-in list."""

from playwright.sync_api import Page, expect


def test_type_tap_a_suggestion_then_remove_it(phone: Page) -> None:
    phone.goto("/me")
    phone.get_by_role("link", name="My searches").click()
    phone.wait_for_url("**/searches")

    phone.get_by_role("combobox", name="Start typing a job").fill("rendsz")
    phone.get_by_role("option", name="system administrator").click()

    chip = phone.get_by_role("button", name="Remove system administrator")
    expect(chip).to_be_visible()
    expect(phone.get_by_text("No jobs yet")).to_be_hidden()
    expect(phone.get_by_text("after the next night run")).to_be_visible()
    expect(phone.get_by_role("combobox", name="Start typing a job")).to_have_value("")
    chip.click()
    expect(chip).to_have_count(0)


def test_accents_and_case_do_not_matter(phone: Page) -> None:
    phone.goto("/searches")
    phone.get_by_role("combobox", name="Start typing a job").fill("HALOZATI")
    expect(phone.get_by_role("option", name="network engineer")).to_be_visible()


def test_free_text_cannot_be_added(phone: Page) -> None:
    phone.goto("/searches")
    have = phone.locator("[data-searches-list] [data-remove-job]").count()
    field = phone.get_by_role("combobox", name="Start typing a job")
    field.fill("xyzzy")
    expect(phone.get_by_text("No job in the list starts like that.")).to_be_visible()
    field.press("Enter")
    expect(phone.locator("[data-searches-list] [data-remove-job]")).to_have_count(have)


def test_a_job_removed_elsewhere_leaves_on_tap(phone: Page) -> None:
    # Removed on the other phone first: the tap gets a 404, and the chip goes anyway
    # (the list is read again) instead of staying with an error.
    phone.goto("/searches")
    phone.get_by_role("combobox", name="Start typing a job").fill("rendsz")
    phone.get_by_role("option", name="system administrator").click()
    chip = phone.get_by_role("button", name="Remove system administrator")
    expect(chip).to_be_visible()

    gone = phone.request.post(
        "/api/searches/system-administrator/remove",
        data="{}",
        headers={"Content-Type": "application/json"},
    )
    assert gone.ok
    chip.click()
    expect(chip).to_have_count(0)
