"""Finding an applied job when the company calls (docs/plan-saved-search.md)."""

from playwright.sync_api import Page, expect


def _apply_to_all(phone: Page) -> list[str]:
    """Every job of the test feed applied to; their titles."""
    jobs = phone.request.get("/api/feed").json()["jobs"]
    for job in jobs:
        liked = phone.request.post(
            "/api/decisions", data={"posting_id": job["posting_id"], "swipe": "like"}
        ).json()
        phone.request.post(f"/api/decisions/{liked['decision_id']}/applied", data={})
    return [job["title"] for job in jobs]


def test_search_filters_and_a_tap_opens_the_job(phone: Page) -> None:
    titles = _apply_to_all(phone)
    assert len(titles) > 1
    phone.goto("/saved?tab=applied")
    rows = phone.locator(".saved-row:visible")
    box = phone.locator("[data-saved-search]")
    expect(rows).to_have_count(len(titles))

    box.fill("   ")
    expect(rows).to_have_count(len(titles))
    box.fill("zzzz")
    expect(rows).to_have_count(0)
    expect(phone.get_by_text("No applied job matches.")).to_be_visible()

    # The title's words the other way round, in capitals.
    box.fill(" ".join(reversed(titles[0].upper().split())))
    expect(rows.first).to_contain_text(titles[0])
    assert rows.count() < len(titles)
    found = rows.count()

    rows.first.click()
    phone.wait_for_url("**/saved/job/*")
    expect(phone.locator(".jf-detail__title")).to_have_text(titles[0])
    phone.go_back()
    expect(phone.locator(".saved-row:visible")).to_have_count(found)  # still filtered
