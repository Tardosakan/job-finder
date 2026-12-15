"""Jobicy: the whole list by cursor, places, pay. Invented ads only."""

from datetime import date

import httpx
import pytest

from job_finder.http import PoliteFetcher, make_client
from job_finder.sources.jobicy import ADAPTER, MAX_PAGES, JobicySource
from job_finder.sources.places import DEFAULT_RULE, place_verdict


def source_for(answers, fake_time) -> tuple[JobicySource, list[str]]:
    """answers: one per request: a JSON answer, plain text or a bare status code."""
    asked: list[str] = []
    left = iter(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        body = next(left)
        if isinstance(body, int):
            return httpx.Response(body)
        if isinstance(body, str):
            return httpx.Response(200, text=body)
        return httpx.Response(200, json=body)

    fetcher = PoliteFetcher(
        make_client(transport=httpx.MockTransport(handler)),
        min_interval=5.0,
        retry_wait=30.0,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    return JobicySource(fetcher), asked


def job(n: int, **fields) -> dict:
    return {
        "id": n,
        "url": f"https://jobicy.com/jobs/{n}-it-associate",
        "jobTitle": "IT Associate &#8211; EMEA",
        "companyName": "Minta Ltd",
        "jobIndustry": ["DevOps &amp; Infrastructure"],
        "jobType": ["Full-Time"],
        "jobGeo": "Europe",
        "jobLevel": "Director",
        "jobDescription": "<p>Help users</p>",
        "pubDate": "2026-12-15T13:44:37+00:00",
    } | fields


def listing(*jobs: object, cursor: str | None = None) -> dict:
    return {"jobs": list(jobs), "nextCursor": cursor}


def read_one(fake_time, **fields):
    source, _ = source_for([listing(job(1, **fields))], fake_time)
    [out] = source.collect([])
    [card] = out.cards
    return card


def test_reads_a_card(fake_time):
    card = read_one(fake_time)
    assert (card.source, card.source_id) == ("jobicy", "1")
    assert card.url == "https://jobicy.com/jobs/1-it-associate"
    assert card.title == "IT Associate – EMEA"
    assert card.employment == ("Full-Time", "Remote")
    assert card.tags == ("DevOps & Infrastructure",)
    assert card.feed_text == "Help users"
    assert card.posted_on == date(2026, 12, 15)


@pytest.mark.parametrize(
    ("geo", "location"),
    [
        ("Europe", "Remote, Europe"),
        ("Anywhere", "Remote, Anywhere"),
        ("Austria,  Hungary", "Remote, Austria, Hungary"),
        ("APAC,  EMEA,  LATAM,  Canada,  USA,  Brazil,  India", "Remote"),
    ],
)
def test_places(fake_time, geo, location):
    card = read_one(fake_time, jobGeo=geo)
    assert card.location == location
    assert place_verdict(card.place, DEFAULT_RULE) == "keep"


def test_pay(fake_time):
    card = read_one(
        fake_time, salaryMin=50000, salaryCurrency="EUR", salaryPeriod="yearly"
    )
    assert card.salary == "50 000 EUR éves"


def test_follows_the_cursor(fake_time):
    pages = [listing(job(1), cursor="a+b"), listing(job(1), job(2))]
    source, asked = source_for(pages, fake_time)
    [out] = source.collect([])
    assert ([c.source_id for c in out.cards], out.error) == (["1", "2"], None)
    assert asked[1].endswith("&cursor=a%2Bb")
    assert fake_time.sleeps == [5.0]


def test_the_list_has_a_hard_stop(fake_time):
    pages = (listing(job(n), cursor=str(n)) for n in range(1, 1000))
    source, asked = source_for(pages, fake_time)
    [out] = source.collect([])
    assert len(asked) == MAX_PAGES
    assert out.error


@pytest.mark.parametrize("broken", [404, "<html></html>", {"x": 1}, []])
def test_an_unexpected_answer_is_an_error(fake_time, broken):
    source, _ = source_for([listing(job(1), cursor="a"), broken], fake_time)
    [out] = source.collect([])
    assert out.error
    assert len(out.cards) == 1


def test_a_refusal_keeps_what_was_read(fake_time):
    source, _ = source_for([listing(job(1), cursor="a"), 429], fake_time)
    [out] = source.collect([])
    assert (out.blocked, len(out.cards)) == (429, 1)


@pytest.mark.parametrize(
    "bad",
    [
        "x",
        job(2, jobTitle=""),
        job(2, jobDescription=None),
        job(2, url="https://evil.example/jobs/2"),
        job(None),  # type: ignore[arg-type]
    ],
)
def test_an_unreadable_job_costs_only_itself(fake_time, bad):
    source, _ = source_for([listing(job(1), bad)], fake_time)
    [out] = source.collect([])
    assert (len(out.cards), out.parse_errors) == (1, 1)


def test_never_opens_a_job_page():
    assert not hasattr(JobicySource, "fetch_ad")
    assert JobicySource.searched is False
    assert ADAPTER.terms.forbidden is False
