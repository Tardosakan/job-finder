"""cvonline.hu: search pages, paging, places abroad, spacing. Every ad is invented."""

import json
from datetime import date

import httpx
import pytest

from job_finder.http import PoliteFetcher, make_client
from job_finder.sources.base import AdGone, SourceBlocked
from job_finder.sources.cvonline import ADAPTER, CvOnlineSource, parse_search_page
from job_finder.sources.places import DEFAULT_RULE, place_verdict

BASE = "https://www.cvonline.hu"


def job_html(
    n: int,
    *,
    title: str = "Rendszergazda &amp; Support",
    company: str | None = "Minta Kft.",
    place: str | None = "Budapest, Pest",
    day: str = "15.12.2026,",
    terms: str = "IT / Informatika | Rendszergazda | Nincs",
    kind: str = "",
    href: str | None = None,
) -> str:
    link = f"{BASE}/hu/{kind}allas/minta-{n}" if href is None else href
    firm = (
        f'<span class="recruiter-company-profile-job-organization">'
        f'<a href="{BASE}/hu/ceg/minta">{company}</a></span>'
        if company
        else ""
    )
    where = f'<div class="location"><span> {place} </span></div>' if place else ""
    return f"""<article id="node-{n}" class="node node-job">
      <div class="job__logo"><a class="recruiter-job-link" href="{link}"></a></div>
      <h2 class="node__title"><div><span>Kiemelt</span></div>
      <a class="recruiter-job-link" href="{link}"> {title} </a></h2>
      <div class="description"><span class="date"> {day} </span>{firm}</div>
      {where}<div class="terms"> {terms} </div></article>"""


def page(*jobs: str) -> str:
    return f"<main>{''.join(jobs)}</main>"


NOTHING = "<main>Jelenleg nincs a keresésnek megfelelő álláshirdetésünk.</main>"


def source_for(answers, fake_time) -> tuple[CvOnlineSource, list[str]]:
    asked: list[str] = []
    left = iter(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        body = next(left)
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
    return CvOnlineSource(fetcher), asked


def test_reads_a_card():
    [card] = parse_search_page(page(job_html(7))).cards
    assert (card.source, card.source_id) == ("cvonline", "7")
    assert card.url == f"{BASE}/hu/allas/minta-7"
    assert (card.title, card.company) == ("Rendszergazda & Support", "Minta Kft.")
    assert card.location == "Budapest, Pest"
    assert (card.posted_text, card.posted_on) == ("15.12.2026", date(2026, 12, 15))
    assert card.tags == ("IT / Informatika", "Rendszergazda")


@pytest.mark.parametrize("kind", ["premium/", "lite/", "freemium/"])
def test_reads_every_kind_of_ad_link(kind):
    [card] = parse_search_page(page(job_html(7, kind=kind))).cards
    assert (card.source_id, card.url) == ("7", f"{BASE}/hu/{kind}allas/minta-7")


@pytest.mark.parametrize(
    ("stated", "shown"),
    [
        ("Albertirsa, 2730 Magyarország, Pest", "Albertirsa, Pest"),
        ("Herceghalom, 2053 Magyarország", "Herceghalom"),
        ("Gyöngyös, Heves, 3360 Magyarország", "Gyöngyös, Heves"),
        ("Budapest", "Budapest"),
    ],
)
def test_the_post_code_is_left_out_of_the_place(stated, shown):
    [card] = parse_search_page(page(job_html(1, place=stated))).cards
    assert card.location == shown


@pytest.mark.parametrize(
    ("stated", "verdict"),
    [
        ("Budapest", "keep"),
        ("Pécs", "keep"),
        ("Hungary", "keep"),
        (None, "keep"),
        ("Austria", "drop"),
        ("Bécs, Ausztria", "drop"),
    ],
)
def test_a_job_abroad_is_dropped(stated, verdict):
    [card] = parse_search_page(page(job_html(1, place=stated))).cards
    assert place_verdict(card.place, DEFAULT_RULE) == verdict


def test_missing_company_and_odd_date():
    [card] = parse_search_page(page(job_html(1, company=None, day="tegnap"))).cards
    assert (card.company, card.posted_on) == (None, None)


@pytest.mark.parametrize(
    "bad",
    [
        job_html(2, title=""),
        job_html(2, href="https://evil.example/hu/allas/x-2"),
        job_html(2, href="/hu/ceg/minta"),
    ],
)
def test_an_unreadable_card_costs_only_itself(bad):
    parsed = parse_search_page(page(job_html(1), bad))
    assert (len(parsed.cards), len(parsed.parse_errors)) == (1, 1)


def test_pages_count_from_zero_ten_seconds_apart(fake_time):
    full = page(*(job_html(n) for n in range(1, 21)))
    source, asked = source_for([full, page(job_html(21))], fake_time)
    out = source.search("it support", 5)
    assert (out.pages_fetched, len(out.cards), out.error) == (2, 21, None)
    assert asked == [
        f"{BASE}/hu/allashirdetesek?search=it%20support",
        f"{BASE}/hu/allashirdetesek?search=it%20support&page=1",
    ]
    assert fake_time.sleeps == [10.0]  # robots.txt: Crawl-delay 10


def test_nothing_found_is_not_a_layout_change(fake_time):
    source, _ = source_for([NOTHING, "<html>új oldal</html>"], fake_time)
    assert source.search("xqzvw", 2).no_results is True
    assert source.search("rendszergazda", 2).no_results is False


def test_a_full_last_page_then_an_empty_one_is_fine(fake_time):
    full = page(*(job_html(n) for n in range(1, 21)))
    source, _ = source_for([full, NOTHING], fake_time)
    out = source.search("a", 2)
    assert (len(out.cards), out.error, out.no_results) == (20, None, False)


def test_a_refusal_stops_the_site(fake_time):
    source, asked = source_for([403], fake_time)
    first, second = source.collect([("a", 2), ("b", 2)])
    assert first.blocked == 403
    assert second.error is not None
    assert len(asked) == 1


AD = {
    "@type": "JobPosting",
    "description": "<p>Feladatok</p>",
    "datePosted": "2026-12-15",
    "employmentType": ["FULL_TIME"],
    "jobLocation": [
        {"@type": "Place", "address": {"addressLocality": "Budapest"}},
        {"@type": "Place", "address": {"addressLocality": "Pécs"}},
    ],
}


def test_reads_an_ad_page(fake_time):
    html = f'<script type="application/ld+json">{json.dumps(AD)}</script>'
    source, _ = source_for([html, 404, 429], fake_time)
    ad = source.fetch_ad(f"{BASE}/hu/allas/minta-1")
    assert (ad.text, ad.posted_on) == ("Feladatok", date(2026, 12, 15))
    with pytest.raises(AdGone):
        source.fetch_ad(f"{BASE}/hu/allas/minta-2")
    with pytest.raises(SourceBlocked):
        source.fetch_ad(f"{BASE}/hu/allas/minta-3")


def test_off_until_turned_on_and_searched_by_job_name():
    assert ADAPTER.terms.forbidden is True
    assert CvOnlineSource.job_names is True
