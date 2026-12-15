"""dreamjob.hu: search pages, paging, refusals and ad pages. Every ad is invented."""

import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from job_finder.db.jobs import add_job
from job_finder.db.searches import ensure_default_profile
from job_finder.http import FetchError, PoliteFetcher, make_client
from job_finder.pipeline import run_collect
from job_finder.sources.base import AdGone, AdParseError, SourceBlocked
from job_finder.sources.dreamjob import ADAPTER, DreamJobSource, parse_search_page
from job_finder.sources.places import CardPlace
from job_finder.web.display import parse_card_salary

BASE = "https://www.dreamjob.hu"


def job_html(
    n: int,
    *,
    title: str = "Rendszergazda (L2)",
    company: str | None = "Minta Kft.",
    place: str | None = "Budapest",
    chips: tuple[str, ...] = (),
    href: str | None = None,
) -> str:
    spans = ""
    if company is not None:
        click = f"if('minta'!='')window.location='{BASE}/ceg/minta'"
        spans += f'<span onclick="{click}"><svg></svg> {company} </span>'
    if place is not None:
        click = f"window.location='{BASE}/allasok?helyszin={place}'"
        spans += f'<span onclick="{click}"><svg></svg> {place} </span>'
    labels = "".join(f"<span><svg></svg>{c}</span>" for c in chips)
    link = f"{BASE}/allasok/minta-{n}" if href is None else href
    return f"""<a class="sp-list-job-card" href="{link}">
      <div class="sp-list-job-inner"><div class="sp-list-job-logo"><span>M</span></div>
      <div><div><div><div class="sp-list-job-title"> {title} </div>
      <div>{spans}</div></div><div>1 órával ezelőtt frissítve</div></div>
      <div>{labels}</div></div></div></a>"""


def page(*jobs: str, total: int | None = None) -> str:
    count = len(jobs) if total is None else total
    return f"""<div class="sp-list-results"><div>Keresési eredmények:
      <strong>{count}</strong> állás</div>{"".join(jobs)}</div>"""


def source_for(answers, fake_time) -> tuple[DreamJobSource, list[str]]:
    """answers: one per request, in order: an HTML body or a bare status code."""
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
    return DreamJobSource(fetcher), asked


def test_reads_a_card():
    chips = ("Teljes munkaidő", "600 000 – 700 000 Ft/hó", "IT programozás")
    [card] = parse_search_page(page(job_html(1, chips=chips))).cards
    assert (card.source, card.source_id) == ("dreamjob", "minta-1")
    assert card.url == f"{BASE}/allasok/minta-1"
    assert (card.title, card.company) == ("Rendszergazda (L2)", "Minta Kft.")
    assert card.location == "Budapest"
    assert card.place == CardPlace(frozenset({"HU"}), "Budapest", None)
    assert card.employment == ("Teljes munkaidő",)
    assert card.salary == "600 000 - 700 000 Ft havi"
    assert card.tags == ("IT programozás",)
    # The card says when it was updated, not when it was posted.
    assert (card.posted_text, card.posted_on) == (None, None)


def test_a_place_that_is_menu_text_is_left_out():
    menu = "Állások6RólunkPartnereknekKapcsolat " * 3
    [card] = parse_search_page(page(job_html(1, place=menu))).cards
    assert card.location is None


def test_pay_too_small_to_be_pay_is_left_out():
    [card] = parse_search_page(page(job_html(1, chips=("365 Ft+/hó",)))).cards
    assert (card.salary, card.tags) == (None, ())


@pytest.mark.parametrize(
    ("chip", "low", "high", "basis", "per"),
    [
        ("800 000 Ft – 1 Mft/hó", 800_000, 1_000_000, None, "month"),
        ("1,2 – 1,5 Mft/hó", 1_200_000, 1_500_000, None, "month"),
        ("600 000 Ft+/hó", 600_000, 600_000, None, "month"),
        ("2500 Ft / óra (Bruttó)", 2500, 2500, "gross", "hour"),
        ("450 000 Ft/hó (Nettó)", 450_000, 450_000, "net", "month"),
        # An hourly figure the site labels monthly: shown without a period.
        ("2 100 – 3 261 Ft/hó", 2100, 3261, None, None),
    ],
)
def test_pay_is_written_so_the_app_reads_it(chip, low, high, basis, per):
    [card] = parse_search_page(page(job_html(1, chips=(chip,)))).cards
    assert card.salary is not None
    read = parse_card_salary(card.salary)
    assert read is not None
    assert (read.low, read.high, read.basis, read.per) == (low, high, basis, per)
    assert card.tags == ()


def test_missing_company_and_place_are_none():
    [card] = parse_search_page(page(job_html(1, company=None, place=None))).cards
    assert (card.company, card.location) == (None, None)


def test_the_link_loses_its_query():
    [card] = parse_search_page(page(job_html(1, href="/allasok/x-1?lang=en"))).cards
    assert (card.url, card.source_id) == (f"{BASE}/allasok/x-1", "x-1")


@pytest.mark.parametrize(
    "bad",
    [
        job_html(2, title=""),
        job_html(2, href="https://evil.example/allasok/x"),
        job_html(2, href="/ceg/minta"),
    ],
)
def test_an_unreadable_card_costs_only_itself(bad):
    parsed = parse_search_page(page(job_html(1), bad))
    assert len(parsed.cards) == 1
    assert len(parsed.parse_errors) == 1


def test_search_pages_until_a_short_page(fake_time):
    full = page(*(job_html(n) for n in range(20)), total=23)
    short = page(*(job_html(n) for n in range(20, 23)), total=23)
    source, asked = source_for([full, short], fake_time)
    out = source.search("it üzemeltető", 5)
    assert (out.pages_fetched, len(out.cards), out.error) == (2, 23, None)
    words = "it%20%C3%BCzemeltet%C5%91"
    assert asked == [
        f"{BASE}/allasok?q={words}",
        f"{BASE}/allasok?q={words}&oldal=2",
    ]


def test_search_stops_at_max_pages(fake_time):
    full = page(*(job_html(n) for n in range(20)), total=200)
    source, asked = source_for([full], fake_time)
    assert len(source.search("asszisztens", 1).cards) == 20
    assert len(asked) == 1


def test_nothing_found_is_not_a_layout_change(fake_time):
    source, _ = source_for([page(total=0), "<html>új oldal</html>"], fake_time)
    assert source.search("xqzvw", 2).no_results is True
    changed = source.search("rendszergazda", 2)
    assert (changed.no_results, changed.cards, changed.error) == (False, [], None)


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_stops_the_site_and_keeps_what_was_read(fake_time, status):
    full = page(*(job_html(n) for n in range(20)), total=90)
    source, asked = source_for([full, status], fake_time)
    first, second = source.collect([("a", 2), ("b", 2)])
    assert (first.blocked, len(first.cards)) == (status, 20)
    assert second.error is not None
    assert len(asked) == 2  # nothing asked after the refusal


def test_a_broken_search_page_is_an_error(fake_time):
    source, _ = source_for([404], fake_time)
    assert "404" in (source.search("a", 2).error or "")


AD = {
    "@type": "JobPosting",
    "title": "Rendszergazda (L2)",
    "description": "<p>Feladatok</p><ul><li>Gépek telepítése</li></ul>",
    "datePosted": "2026-12-15",
    "validThrough": "2027-01-14",
    "hiringOrganization": {"@type": "Organization", "name": "Minta Kft."},
}


def ad_page(posting: dict) -> str:
    return f'<script type="application/ld+json">{json.dumps(posting)}</script>'


def test_reads_an_ad_page(fake_time):
    source, _ = source_for([ad_page(AD)], fake_time)
    ad = source.fetch_ad(f"{BASE}/allasok/minta-1")
    assert ad.text == "Feladatok\nGépek telepítése"
    assert (ad.posted_on, ad.valid_through) == (date(2026, 12, 15), date(2027, 1, 14))


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (404, AdGone),
        (410, AdGone),
        (403, SourceBlocked),
        (429, SourceBlocked),
        (400, FetchError),
        ("<html></html>", AdParseError),
    ],
)
def test_ad_page_problems(fake_time, answer, error):
    source, _ = source_for([answer], fake_time)
    with pytest.raises(error):
        source.fetch_ad(f"{BASE}/allasok/minta-1")


def test_off_until_turned_on():
    assert ADAPTER.terms.forbidden is True


def test_a_run_searches_the_picked_jobs_and_stores_the_cards(db, fake_time):
    add_job(db, ensure_default_profile(db), "system-administrator")
    db.commit()

    def forever():
        while True:
            yield page(job_html(1))

    source, asked = source_for(forever(), fake_time)
    report = run_collect(
        db,
        {"dreamjob": source},
        off={"profession"},
        now=lambda: datetime(2026, 12, 15, 1, tzinfo=timezone(timedelta(hours=1))),
    )
    assert report.new_postings == 1
    assert asked
    found = db.execute("SELECT count(*) FROM posting_keywords").fetchone()[0]
    assert found == len(asked)
