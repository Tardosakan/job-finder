"""My searches in a phone-sized browser (the iPhone design, Part 3b)."""

from playwright.sync_api import Page, expect


def _add(phone: Page, keyword: str) -> None:
    phone.get_by_role("textbox", name="Keyword").fill(keyword)
    phone.get_by_role("button", name="Add", exact=True).click()


def test_add_and_remove_a_search(phone: Page) -> None:
    phone.goto("/me")
    phone.get_by_role("link", name="My searches").click()
    phone.wait_for_url("**/searches")

    _add(phone, "Tesztelő")

    expect(phone.get_by_role("button", name="Remove tesztelő")).to_be_visible()
    expect(phone.get_by_text("after the next morning run")).to_be_visible()
    expect(phone.get_by_role("textbox", name="Keyword")).to_have_value("")
    phone.get_by_role("button", name="Remove tesztelő").click()
    expect(phone.get_by_role("button", name="Remove tesztelő")).to_have_count(0)


def test_a_sixth_search_is_refused(phone: Page) -> None:
    phone.goto("/searches")
    have = phone.locator("[data-searches-list] [data-remove-search]").count()
    for n in range(5 - have):
        _add(phone, f"kulcsszó {n}")
        expect(
            phone.locator("[data-searches-list] [data-remove-search]")
        ).to_have_count(have + n + 1)

    _add(phone, "hatodik")

    expect(phone.get_by_text("At most 5 searches: remove one first.")).to_be_visible()
    expect(phone.locator("[data-searches-list] [data-remove-search]")).to_have_count(5)
