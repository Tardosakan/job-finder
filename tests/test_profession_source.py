from datetime import date
from pathlib import Path

import httpx
import pytest

from job_finder.http import FetchError, PoliteFetcher, make_client
from job_finder.sources.base import AdGone, AdParseError, SourceBlocked
from job_finder.sources.profession import ProfessionSource, search_url

PROFESSION_FIXTURES = Path(__file__).parent / "fixtures" / "profession"


def source_for(
    pages: dict[int, int | str], fake_time
) -> tuple[ProfessionSource, list[str]]:
    """pages maps page number -> HTML body (status 200) or a bare status code."""
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        page = int(request.url.raw_path.decode().split("/allasok/")[1].split(",")[0])
        body = pages[page]
        if isinstance(body, int):
            return httpx.Response(body, text="")
        return httpx.Response(200, text=body)

    fetcher = PoliteFetcher(
        make_client(transport=httpx.MockTransport(handler)),
        min_interval=5.0,
        retry_wait=30.0,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    return ProfessionSource(fetcher, today=lambda: date(2026, 10, 17)), requested


def test_search_url_encodes_spaces_and_accents():
    assert (
        search_url("it support", 1)
        == "https://www.profession.hu/allasok/1,0,0,it%20support"
    )
    assert (
        search_url("junior üzemeltető", 2)
        == "https://www.profession.hu/allasok/2,0,0,junior%20%C3%BCzemeltet%C5%91"
    )


def test_stops_after_short_page(fake_time):
    short = (PROFESSION_FIXTURES / "page_short.html").read_text("utf-8")
    source, requested = source_for({1: short}, fake_time)
    out = source.search("helpdesk", 2)
    assert (out.pages_fetched, len(out.cards), out.error) == (1, 1, None)
    assert len(requested) == 1


def test_fetches_up_to_max_pages(fake_time, profession_page):
    pages = {1: profession_page(range(1, 21)), 2: profession_page(range(21, 41))}
    pages[3] = profession_page(range(41, 61))
    source, requested = source_for(pages, fake_time)
    out = source.search("helpdesk", 2)
    assert (out.pages_fetched, len(out.cards)) == (2, 40)
    assert len(requested) == 2


def test_duplicate_cards_across_pages_kept_once(fake_time, profession_page):
    pages = {1: profession_page(range(1, 21)), 2: profession_page([20, *range(21, 40)])}
    source, _ = source_for(pages, fake_time)
    out = source.search("helpdesk", 2)
    assert len(out.cards) == 39


def test_404_on_first_page_means_no_results(fake_time):
    source, _ = source_for({1: 404}, fake_time)
    out = source.search("xqzvw", 2)
    assert (out.no_results, out.pages_fetched, out.cards, out.error) == (
        True,
        1,
        [],
        None,
    )


def test_404_on_later_page_just_ends_paging(fake_time, profession_page):
    source, _ = source_for({1: profession_page(range(1, 21)), 2: 404}, fake_time)
    out = source.search("helpdesk", 3)
    assert (out.no_results, out.pages_fetched, len(out.cards), out.error) == (
        False,
        2,
        20,
        None,
    )


def test_403_raises_source_blocked(fake_time):
    source, _ = source_for({1: 403}, fake_time)
    with pytest.raises(SourceBlocked) as exc:
        source.search("helpdesk", 2)
    assert (exc.value.source, exc.value.status_code) == ("profession", 403)


def test_429_raises_source_blocked(fake_time):
    source, _ = source_for({1: 429}, fake_time)
    with pytest.raises(SourceBlocked) as exc:
        source.search("helpdesk", 2)
    assert exc.value.status_code == 429


def test_fetch_error_returns_partial_outcome(fake_time, profession_page):
    source, _ = source_for({1: profession_page(range(1, 21)), 2: 503}, fake_time)
    out = source.search("helpdesk", 2)
    assert len(out.cards) == 20
    assert out.error is not None and "503" in out.error


def test_parse_errors_are_counted(fake_time):
    page = (PROFESSION_FIXTURES / "search_page.html").read_text("utf-8")
    source, _ = source_for({1: page}, fake_time)
    out = source.search("helpdesk", 1)
    assert (len(out.cards), out.parse_errors) == (3, 1)


def test_block_on_later_page_keeps_earlier_cards(fake_time, profession_page):
    source, _ = source_for({1: profession_page(range(1, 21)), 2: 429}, fake_time)
    with pytest.raises(SourceBlocked) as exc:
        source.search("helpdesk", 3)
    partial = exc.value.partial
    assert partial is not None
    assert (partial.pages_fetched, len(partial.cards)) == (1, 20)


AD_URL = "https://www.profession.hu/allas/rendszergazda-pelda-kft-budapest-3000001"


def ad_source(answer: int | str, fake_time) -> ProfessionSource:
    """answer is the ad page HTML (status 200) or a bare status code."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == AD_URL
        if isinstance(answer, int):
            return httpx.Response(answer, text="")
        return httpx.Response(200, text=answer)

    fetcher = PoliteFetcher(
        make_client(transport=httpx.MockTransport(handler)),
        min_interval=5.0,
        retry_wait=30.0,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    return ProfessionSource(fetcher)


def test_fetch_ad_parses_page(fake_time):
    html = (PROFESSION_FIXTURES / "ad_page.html").read_text("utf-8")
    ad = ad_source(html, fake_time).fetch_ad(AD_URL)
    assert ad.structured["company"] == "Példa Kft."


@pytest.mark.parametrize("status", [404, 410])
def test_fetch_ad_404_and_410_raise_gone(fake_time, status):
    with pytest.raises(AdGone):
        ad_source(status, fake_time).fetch_ad(AD_URL)


@pytest.mark.parametrize("status", [403, 429])
def test_fetch_ad_403_and_429_raise_blocked(fake_time, status):
    with pytest.raises(SourceBlocked) as exc:
        ad_source(status, fake_time).fetch_ad(AD_URL)
    assert (exc.value.source, exc.value.status_code) == ("profession", status)


def test_fetch_ad_other_status_is_fetch_error(fake_time):
    with pytest.raises(FetchError, match="unexpected HTTP 301"):
        ad_source(301, fake_time).fetch_ad(AD_URL)


def test_fetch_ad_page_without_posting_raises_parse_error(fake_time):
    html = (PROFESSION_FIXTURES / "ad_page_no_jsonld.html").read_text("utf-8")
    with pytest.raises(AdParseError):
        ad_source(html, fake_time).fetch_ad(AD_URL)


LISTING_URL = "https://www.profession.hu/allasok/it-support-helpdesk/1,25,0,0,72"
MOVED_AD_URL = "https://www.profession.hu/allas/rendszergazda-pelda-kft-3000001"


def redirecting_source(target: str, body: str, fake_time) -> ProfessionSource:
    """AD_URL answers 301 to target, which answers 200 with body."""

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == AD_URL:
            return httpx.Response(301, headers={"Location": target})
        assert str(request.url) == target
        return httpx.Response(200, text=body)

    fetcher = PoliteFetcher(
        make_client(transport=httpx.MockTransport(handler)),
        min_interval=5.0,
        retry_wait=30.0,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    return ProfessionSource(fetcher)


def test_expired_ad_redirected_to_listing_is_gone(fake_time):
    # Seen 2026-10-18: an expired ad answers 301 to a category listing (HTTP 200).
    landing = (PROFESSION_FIXTURES / "ad_expired_landing.html").read_text("utf-8")
    with pytest.raises(AdGone):
        redirecting_source(LISTING_URL, landing, fake_time).fetch_ad(AD_URL)


def test_ad_redirected_to_another_ad_page_still_parses(fake_time):
    page = (PROFESSION_FIXTURES / "ad_page.html").read_text("utf-8")
    ad = redirecting_source(MOVED_AD_URL, page, fake_time).fetch_ad(AD_URL)
    assert ad.structured["company"] == "Példa Kft."
