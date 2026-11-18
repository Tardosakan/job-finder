"""End to end: the Filters form saves each change (filters.js), as Android's screen."""

from pathlib import Path

from playwright.sync_api import Page, Route, expect

from job_finder.db import open_db
from job_finder.db.preferences import save_form
from job_finder.rank.form import FilterForm, FilterState

FORM = FilterForm(
    settlements=("Debrecen",),
    level="entry",
    max_years=3,
    hide_titles=("senior",),
)


def open_filters(
    page: Page,
    tmp_path: Path,
    form: FilterForm = FORM,
    state: FilterState = "confirmed",
) -> None:
    """Give the account a form (else a save is refused as "convert first"), open Filters.
    The server fixture's database is tmp_path / "jobs.db", the same tmp_path."""
    conn = open_db(tmp_path / "jobs.db")
    save_form(conn, 1, form, state)
    conn.commit()
    conn.close()
    page.goto("/filters")


def chip(page: Page, where: str, word: str):
    return page.locator(f'[data-remove="{where}"][data-word="{word}"]')


def test_add_a_place_and_it_stays(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    field = phone.locator('[data-add="places"] input')
    field.fill("  szeged ")
    with phone.expect_navigation():
        field.press("Enter")
    expect(chip(phone, "places", "Szeged")).to_be_visible()
    expect(chip(phone, "places", "Debrecen")).to_be_visible()


def test_an_unknown_place_says_why_and_keeps_the_word(
    phone: Page, tmp_path: Path
) -> None:
    open_filters(phone, tmp_path)
    field = phone.locator('[data-add="places"] input')
    field.fill("Debrecenn")
    with phone.expect_response("**/api/filters/form") as response:
        field.press("Enter")
    assert response.value.status == 422
    message = phone.locator('[data-section="where"] [data-filters-message]')
    expect(message).to_contain_text("Debrecenn")
    expect(phone.locator('[data-remove="places"]')).to_have_count(1)
    expect(field).to_have_value("Debrecenn")
    expect(field).to_be_enabled()
    # The field kept its focus through the save: the iPhone keyboard stays open.
    expect(field).to_be_focused()


def test_a_language_already_there_by_another_name_does_not_reload(
    phone: Page, tmp_path: Path
) -> None:
    # "angol" is English, already a chip: the save changes nothing, so no reload; the
    # field is emptied as after an add.
    open_filters(phone, tmp_path, FilterForm(languages=("english",)))
    phone.evaluate("window.jfStill = true")
    field = phone.locator('[data-add="languages"] input')
    field.fill("angol")
    with phone.expect_response("**/api/filters/form") as response:
        field.press("Enter")
    assert response.value.ok
    expect(field).to_have_value("")
    expect(field).to_be_enabled()
    assert phone.evaluate("window.jfStill === true")


def test_remove_a_title_word(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    with phone.expect_navigation():
        chip(phone, "hide_titles", "senior").click()
    expect(phone.locator('[data-remove="hide_titles"]')).to_have_count(0)


def test_medior_hides_the_years(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    expect(phone.locator("[data-max-years]")).to_have_count(1)
    with phone.expect_navigation():
        phone.locator('[data-level="medior"]').click()
    expect(phone.locator('[data-level="medior"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(phone.locator("[data-max-years]")).to_have_count(0)


def test_set_the_years(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    field = phone.locator("[data-max-years] input")
    field.fill("5")
    with phone.expect_navigation():
        field.press("Enter")
    expect(phone.locator("[data-max-years] input")).to_have_value("5")


def test_looks_right_takes_the_banner_away(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path, state="filled")
    with phone.expect_navigation():
        phone.locator("[data-looks-right]").click()
    expect(phone.locator("[data-looks-right]")).to_have_count(0)


def test_a_second_tap_while_saving_sends_nothing(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    held: list[Route] = []
    phone.route("**/api/filters/form", lambda route: held.append(route))
    remote = phone.locator("[data-remote-ok]")
    remote.click()
    remote.dispatch_event("click")  # disabled buttons ignore a real click; force one
    phone.wait_for_timeout(300)
    assert len(held) == 1
    held[0].fulfill(status=500, body="")
    message = phone.locator('[data-section="where"] [data-filters-message]')
    expect(message).not_to_be_empty()
    expect(remote).to_be_enabled()


def test_fields_do_not_zoom_on_the_iphone(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    inputs = phone.locator("[data-filters] input")
    assert inputs.count() >= 4  # places, years, languages, hide titles
    for i in range(inputs.count()):
        size = inputs.nth(i).evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
        assert size >= 16
