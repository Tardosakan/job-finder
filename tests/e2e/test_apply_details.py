"""End to end: Settings → Apply details saves (it never did: prefs.js read `data` before
its own inner `const data`), and a lost connection is said in the app's words."""

from playwright.sync_api import Page, expect


def test_apply_details_save_and_stay(phone: Page) -> None:
    phone.goto("/settings")
    form = phone.locator("[data-apply-details]")
    form.locator('[name="apply_sign_off"]').fill("Minta Péter, +36 30 123 4567")
    with phone.expect_response("**/api/settings") as response:
        form.locator("button[type=submit]").click()
    assert response.value.ok
    expect(form.locator("[data-apply-message]")).to_have_text("Saved")
    phone.reload()
    expect(form.locator('[name="apply_sign_off"]')).to_have_value(
        "Minta Péter, +36 30 123 4567"
    )


def test_no_connection_is_said_in_plain_words(phone: Page) -> None:
    phone.goto("/settings")
    phone.route("**/api/settings", lambda route: route.abort())
    form = phone.locator("[data-apply-details]")
    form.locator("button[type=submit]").click()
    expect(form.locator("[data-apply-message]")).to_have_text(
        "Can't reach the Asus. Try again."
    )


def test_only_the_picked_starts_box_shows(phone: Page) -> None:
    phone.goto("/settings")
    for mode, boxes in (("now", []), ("notice", ["notice"]), ("date", ["date"])):
        phone.locator(f'[data-start-mode="{mode}"]').click()
        for box in ("notice", "date", "text"):
            shown = phone.locator(f'[data-start-for="{box}"]')
            expect(shown).to_be_visible(visible=box in boxes)


def test_settings_look_even_and_a_failed_switch_says_so(phone: Page) -> None:
    phone.goto("/settings")
    heights, widths = set(), set()
    for switch in phone.locator(".settings .jf-switch").all():
        box = switch.bounding_box()
        assert box is not None
        heights.add(round(box["height"]))
        widths.add(round(box["width"]))
    assert len(heights) == 1 and len(widths) == 1
    assert phone.evaluate(
        "[...document.querySelectorAll('.settings .jf-switch button')]"
        ".every(b => b.scrollWidth <= b.clientWidth)"
    )
    phone.route("**/api/settings", lambda route: route.abort())
    phone.locator('[data-auto-approve][aria-pressed="false"]').click()
    expect(phone.locator("[data-auto-approve-message]")).to_have_text("Not saved")
