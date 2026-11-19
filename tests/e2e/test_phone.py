"""End to end in a real browser: the phone app as its user drives it.

Each test starts the real server (conftest.py), opens Chromium at phone size, and does
what a person does: looks at the feed, swipes a card, opens Saved, taps a card.
"""

import itertools

from playwright.sync_api import Locator, Page, expect

TOP_CARD = ".jf-stack .jf-card"  # the card on top of the stack (detail.js, top())


def swipe(page: Page, card: Locator, direction: int) -> None:
    """Drag the card 60% of its width (+1 right, -1 left) and wait for the decision POST."""
    box = card.bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    with page.expect_response(
        # The decision's own POST (the page's /decisions), not any other request.
        lambda r: r.request.method == "POST" and r.url.endswith("/decisions")
    ) as response:
        page.mouse.move(x, y)
        page.mouse.down()
        for step in range(1, 11):  # several moves, like a finger
            page.mouse.move(x + direction * box["width"] * 0.06 * step, y)
        page.mouse.up()
    assert response.value.ok


def test_feed_shows_the_best_job_first_and_hides_senior(phone: Page) -> None:
    expect(phone.locator(TOP_CARD).first.locator(".jf-card__title")).to_have_text(
        "Linux rendszergazda"
    )
    expect(phone.get_by_text("Senior Linux mérnök")).to_have_count(0)


def test_swipe_right_saves_the_job(phone: Page) -> None:
    swipe(phone, phone.locator(TOP_CARD).first, +1)
    phone.goto("/saved")
    expect(phone.locator(".jf-row__title")).to_contain_text(["Linux rendszergazda"])


def test_swipe_left_takes_it_out_of_the_feed(phone: Page) -> None:
    swipe(phone, phone.locator(TOP_CARD).first, -1)
    phone.reload()
    expect(phone.locator(".jf-card__title")).not_to_contain_text(
        ["Linux rendszergazda"]
    )
    expect(phone.locator(TOP_CARD).first.locator(".jf-card__title")).to_have_text(
        "Rendszergazda"
    )
    phone.goto("/saved")
    expect(phone.get_by_text("Linux rendszergazda")).to_have_count(0)


def test_tap_opens_the_detail(phone: Page) -> None:
    phone.locator(TOP_CARD).first.click()
    dialog = phone.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("Linux rendszergazda")


def test_a_tap_at_the_left_edge_opens_it_too(phone: Page) -> None:
    # A drag from the screen's left edge is left to iOS's back swipe; a tap there
    # still opens the job.
    card = phone.locator(TOP_CARD).first
    box = card.bounding_box()
    assert box is not None and box["x"] < 24
    card.click(position={"x": 2, "y": box["height"] / 2})
    expect(phone.get_by_role("dialog")).to_be_visible()


def test_pay_switch_shows_at_once_and_is_kept(phone: Page) -> None:
    phone.goto("/settings")
    year = phone.locator('[data-pay-choice="year"]')
    with phone.expect_response("**/api/settings") as response:
        year.click()
        expect(year).to_have_attribute("aria-pressed", "true")  # before the answer too
    assert response.value.ok
    phone.reload()
    expect(phone.locator('[data-pay-choice="year"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(phone.locator('[data-pay-choice="month"]')).to_have_attribute(
        "aria-pressed", "false"
    )


def test_pay_two_quick_taps_end_on_the_last(phone: Page) -> None:
    # The Week save is held and then fails after the Year tap: Year stays, no "Not saved",
    # and the server ends on Year.
    held = []

    def answer(route) -> None:
        if not held:
            held.append(route)  # answered later, below
        else:
            route.continue_()

    phone.goto("/settings")
    phone.route("**/api/settings", answer)
    phone.locator('[data-pay-choice="week"]').click()
    phone.locator('[data-pay-choice="year"]').click()
    phone.wait_for_timeout(300)  # the Year request, if sent, is answered by now
    held[0].fulfill(status=500, body="")
    phone.wait_for_timeout(300)
    expect(phone.locator('[data-pay-choice="year"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(phone.locator("[data-pay-message]")).to_have_text("")
    phone.unroute("**/api/settings")
    phone.reload()
    expect(phone.locator('[data-pay-choice="year"]')).to_have_attribute(
        "aria-pressed", "true"
    )


def test_mark_applied_moves_the_row_to_applied(phone: Page) -> None:
    swipe(phone, phone.locator(TOP_CARD).first, +1)
    phone.goto("/saved")
    # No approved CV yet: Mark applied is under ⋮ (the tidier row, 2026-11-19).
    phone.locator(".saved-more > summary").first.click()
    phone.get_by_role("button", name="Mark applied").click()
    # The row leaves To apply (the page reloads on the same tab) and is under Applied.
    expect(phone.locator('nav.saved-tabs a[aria-current="page"]')).to_have_text(
        "To apply 0"
    )
    expect(phone.locator(".saved-tabs__empty")).to_be_visible()
    phone.get_by_role("link", name="Applied 1").click()
    expect(phone.locator(".saved-group .jf-row__title")).to_contain_text(
        ["Linux rendszergazda"]
    )


def test_the_view_switch_stays_put_in_list(phone: Page) -> None:
    # The author, 2026-11-17: in List the Cards | List switch jumped to the left.
    def switch_x() -> float:
        box = phone.locator(".feed-view .jf-switch").bounding_box()
        assert box is not None
        return box["x"]

    in_cards = switch_x()
    phone.goto("/?view=list")
    assert abs(switch_x() - in_cards) < 1


def _drag_from(page: Page, x: float, y: float) -> str:
    """Press at (x, y), move 80 px right, and read the top card's transform mid-drag."""
    page.mouse.move(x, y)
    page.mouse.down()
    for step in range(1, 9):
        page.mouse.move(x + 10 * step, y)
    page.wait_for_timeout(50)  # one animation frame for swipe.js to place the card
    transform = page.locator(TOP_CARD).first.evaluate("card => card.style.transform")
    page.mouse.up()
    return transform


def test_drag_from_the_left_edge_is_ignored(phone: Page) -> None:
    # iOS's back swipe starts at the screen's left edge: the card leaves it alone.
    box = phone.locator(TOP_CARD).first.bounding_box()
    assert box is not None
    y = box["y"] + box["height"] / 2
    assert box["x"] < 24
    assert _drag_from(phone, 20, y) == ""
    assert _drag_from(phone, 40, y) != ""


INPUT_PAGES = ("/", "/me", "/settings", "/filters", "/searches", "/saved/add", "/cv")


def test_inputs_never_zoom(phone: Page) -> None:
    # iOS zooms into a field under 16 px on focus and doesn't zoom back.
    for path in INPUT_PAGES:
        phone.goto(path)
        sizes = phone.evaluate(
            """() => [...document.querySelectorAll(
                 "input:not([type=file]):not([type=hidden]), textarea, select")]
               .map(e => [e.name || e.outerHTML.slice(0, 60),
                          parseFloat(getComputedStyle(e).fontSize)])"""
        )
        small = [(path, name, size) for name, size in sizes if size < 16]
        assert small == []


BEHIND = ".jf-stack > .jf-card:nth-child(2)"
SCALE = "card => new DOMMatrix(getComputedStyle(card).transform).a"


def _settled(page: Page, selector: str) -> float:
    """The element's scale once two reads 50 ms apart agree (at most about 1 s)."""
    last = page.locator(selector).evaluate(SCALE)
    for _ in range(20):
        page.wait_for_timeout(50)
        now = page.locator(selector).evaluate(SCALE)
        if abs(now - last) < 0.0005:
            break
        last = now
    return last


def _behind_scale_mid_drag(
    page: Page, share: float, *, grows: bool = True
) -> tuple[float, float]:
    """Drag the top card `share` of its width, read the card behind's scale, release,
    and read it again once it has settled.

    With `grows`, wait for the grow to start before reading: a slow browser (WebKit in
    CI) may not have started it 100 ms after the drag."""
    box = page.locator(TOP_CARD).first.bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for step in range(1, 6):
        page.mouse.move(x + box["width"] * share * step / 5, y)
    page.wait_for_timeout(100)
    if grows:
        page.wait_for_function(
            "sel => new DOMMatrix(getComputedStyle("
            "document.querySelector(sel)).transform).a > 0.945",
            arg=BEHIND,
            timeout=2000,
        )
    during = _settled(page, BEHIND)
    page.mouse.up()
    page.wait_for_timeout(600)  # the spring back
    return during, page.locator(BEHIND).evaluate(SCALE)


def test_card_behind_grows_while_dragging(phone: Page) -> None:
    during, after = _behind_scale_mid_drag(phone, 0.15)  # half the deciding line
    assert 0.95 < during < 0.99
    assert abs(after - 0.94) < 0.005


def test_reduced_motion_keeps_cards_still(phone: Page) -> None:
    phone.emulate_media(reduced_motion="reduce")
    phone.reload()
    during, _ = _behind_scale_mid_drag(phone, 0.15, grows=False)
    assert abs(during - 0.94) < 0.005


def _names(page: Page) -> list[str]:
    return [
        page.locator('a[href="/saved"]').first.evaluate(
            "e => getComputedStyle(e).viewTransitionName"
        ),
        page.locator(".jf-avatar").evaluate(
            "e => getComputedStyle(e).viewTransitionName"
        ),
    ]


def test_saved_and_me_grow_from_their_icons(phone: Page) -> None:
    assert _names(phone) == ["saved-open", "me-open"]
    phone.goto("/saved")
    assert (
        phone.locator("main").evaluate("e => getComputedStyle(e).viewTransitionName")
        == "saved-open"
    )
    phone.goto("/me")
    assert (
        phone.locator("main").evaluate("e => getComputedStyle(e).viewTransitionName")
        == "me-open"
    )
    # Only the Feed's icons grow: elsewhere the round Me button has no name.
    assert (
        phone.locator(".jf-avatar").evaluate(
            "e => getComputedStyle(e).viewTransitionName"
        )
        == "none"
    )


def test_reduced_motion_has_no_grow(phone: Page) -> None:
    phone.emulate_media(reduced_motion="reduce")
    phone.reload()
    assert _names(phone) == ["none", "none"]


def test_card_behind_never_shrinks_on_a_decision(phone: Page) -> None:
    # Past the line the card behind is full size; it must stay so while the top card
    # flies out (no shrink back to 0.94, then a second grow).
    box = phone.locator(TOP_CARD).first.bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    behind = phone.locator(BEHIND)
    behind.evaluate("card => card.dataset.watch = '1'")
    phone.mouse.move(x, y)
    phone.mouse.down()
    for step in range(1, 11):
        phone.mouse.move(x + box["width"] * 0.06 * step, y)
    phone.wait_for_timeout(100)
    # Read the scale every frame while the top card flies out: a slow browser may
    # still be growing the card behind, but it must never shrink.
    watched = phone.locator("[data-watch]")
    watched.evaluate(
        """card => {
            const scales = (window.__scales = []);
            const t0 = performance.now();
            const tick = () => {
                scales.push(new DOMMatrix(getComputedStyle(card).transform).a);
                if (performance.now() - t0 < 600) requestAnimationFrame(tick);
            };
            tick();
        }"""
    )
    phone.mouse.up()
    phone.wait_for_timeout(700)
    scales = phone.evaluate("window.__scales")
    assert len(scales) > 1
    assert all(b >= a - 0.002 for a, b in itertools.pairwise(scales)), scales
    phone.wait_for_function(
        "() => new DOMMatrix(getComputedStyle("
        "document.querySelector('[data-watch]')).transform).a >= 0.99",
        timeout=2000,
    )


def test_rows_do_not_ease_in_again_on_a_reload(phone: Page) -> None:
    phone.goto("/?view=list")
    row = phone.locator(".jf-list > .jf-row").first
    assert row.evaluate("r => getComputedStyle(r).animationName") == "row-in"
    phone.reload()
    assert row.evaluate("r => getComputedStyle(r).animationName") == "none"
