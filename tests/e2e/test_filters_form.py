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
    with phone.expect_response("**/api/filters/form"):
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


def test_adding_a_word_keeps_the_page_and_the_keyboard(
    phone: Page, tmp_path: Path
) -> None:
    # The author, 2026-11-19: adding a word must not close the keyboard; the new word
    # shows right above the box. So no reload: the list comes in place, the box keeps
    # its focus, and the new chip can be removed like the others.
    open_filters(phone, tmp_path)
    phone.evaluate("window.jfStill = true")
    field = phone.locator('[data-add="hide_titles"] input')
    field.fill("sales")
    with phone.expect_response("**/api/filters/form"):
        field.press("Enter")
    expect(chip(phone, "hide_titles", "sales")).to_be_visible()
    expect(chip(phone, "hide_titles", "senior")).to_be_visible()
    expect(field).to_have_value("")
    expect(field).to_be_focused()
    assert phone.evaluate("window.jfStill === true")
    # The newest word is the last one, right above the box.
    words = phone.locator('[data-remove="hide_titles"]')
    expect(words.last).to_have_attribute("data-word", "sales")
    # A first word in an empty list gets its list too.
    field = phone.locator('[data-add="languages"] input')
    field.fill("english")
    with phone.expect_response("**/api/filters/form"):
        field.press("Enter")
    expect(phone.locator('[data-remove="languages"]')).to_have_count(1)
    assert phone.evaluate("window.jfStill === true")
    # The new chips work: a tap removes the word (and reloads, as a removal does).
    with phone.expect_navigation():
        chip(phone, "hide_titles", "sales").click()
    expect(phone.locator('[data-remove="hide_titles"]')).to_have_count(1)


def test_the_box_goes_just_above_the_keyboard(phone: Page, tmp_path: Path) -> None:
    # jfKeepAboveKeyboard(box, visible): the box's row (field and Add) ends just above
    # the keyboard's top, so the space above shows the words of its list.
    open_filters(phone, tmp_path)
    phone.evaluate("document.body.style.paddingBottom = '2000px'; scrollTo(0, 0)")
    field = phone.locator('[data-add="hide_titles"] input')
    keyboard_top = 300
    phone.evaluate(
        "([el, top]) => jfKeepAboveKeyboard(el, { top: 0, bottom: top })",
        [field.element_handle(), keyboard_top],
    )
    row = phone.locator('[data-add="hide_titles"]').bounding_box()
    assert row is not None
    assert keyboard_top - 16 <= row["y"] + row["height"] <= keyboard_top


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


def test_the_student_switch_stays_on(phone: Page, tmp_path: Path) -> None:
    open_filters(phone, tmp_path)
    switch = phone.locator("[data-hide-students]")
    expect(switch).to_have_attribute("aria-pressed", "false")
    with phone.expect_response("**/api/filters/form"):
        switch.click()
    expect(switch).to_have_attribute("aria-pressed", "true")
    phone.reload()
    expect(switch).to_have_attribute("aria-pressed", "true")


def test_student_words_can_be_added_and_removed(phone: Page, tmp_path: Path) -> None:
    form = FilterForm(hide_students=True, student_words=("intern",))
    open_filters(phone, tmp_path, form)
    field = phone.locator('[data-add="student_words"] input')
    field.fill("stage")
    with phone.expect_response("**/api/filters/form"):
        field.press("Enter")
    expect(chip(phone, "student_words", "stage")).to_be_visible()
    with phone.expect_response("**/api/filters/form"):
        chip(phone, "student_words", "intern").click()
    expect(phone.locator('[data-remove="student_words"]')).to_have_count(1)
    phone.reload()
    expect(chip(phone, "student_words", "stage")).to_be_visible()
