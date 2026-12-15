"""Himalayas: search by job name, places, pay. Invented ads only."""

from datetime import date

import httpx
import pytest

from job_finder.http import PoliteFetcher, make_client
from job_finder.sources.himalayas import ADAPTER, HimalayasSource
from job_finder.sources.places import DEFAULT_RULE, place_verdict


def source_for(answers, fake_time) -> tuple[HimalayasSource, list[str]]:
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
    return HimalayasSource(fetcher), asked


def job(n: int, **fields) -> dict:
    return {
        "title": "IT Support &amp; Helpdesk",
        "companyName": "Minta Ltd",
        "employmentType": "Full Time",
        "minSalary": None,
        "maxSalary": None,
        "salaryPeriod": "annual",
        "currency": None,
        "locationRestrictions": ["Hungary"],
        "description": "<h3>Role</h3><p>Help users</p>",
        "pubDate": 1796994394,
        "applicationLink": f"https://himalayas.app/companies/minta/jobs/it-{n}?utm_source=api",
    } | fields


def found(*jobs: object, total: int | None = None) -> dict:
    return {"totalCount": len(jobs) if total is None else total, "jobs": list(jobs)}


def read_one(fake_time, **fields):
    source, _ = source_for([found(job(1, **fields))], fake_time)
    [card] = source.search("it support", 1).cards
    return card


def test_reads_a_card(fake_time):
    card = read_one(fake_time)
    assert (card.source, card.source_id) == ("himalayas", "minta/jobs/it-1")
    # Its terms: the link it supplies, unchanged.
    assert card.url.endswith("/companies/minta/jobs/it-1?utm_source=api")
    assert (card.title, card.company) == ("IT Support & Helpdesk", "Minta Ltd")
    assert card.feed_text == "Role\nHelp users"
    assert card.employment == ("Full Time", "Remote")
    assert (card.posted_on, card.salary) == (date(2026, 12, 11), None)


@pytest.mark.parametrize(
    ("limits", "location", "verdict"),
    [
        (["Hungary"], "Remote, Hungary", "keep"),
        ([], "Remote, Worldwide", "keep"),
        (["Austria", "Germany", "Hungary"], "Remote", "keep"),
        (["Germany"], "Remote, Germany", "drop"),
    ],
)
def test_places(fake_time, limits, location, verdict):
    card = read_one(fake_time, locationRestrictions=limits)
    assert card.location == location
    assert place_verdict(card.place, DEFAULT_RULE) == verdict


def test_pay_in_another_currency(fake_time):
    card = read_one(fake_time, minSalary=30000, maxSalary=40000, currency="EUR")
    assert card.salary == "30 000 - 40 000 EUR éves"


def test_searches_by_name_and_pages(fake_time):
    full = found(*(job(n) for n in range(20)), total=21)
    source, asked = source_for([full, found(job(20), total=21)], fake_time)
    out = source.search("it support", 2)
    assert (out.pages_fetched, len(out.cards)) == (2, 21)
    first = (
        "https://himalayas.app/jobs/api/search"
        "?q=it%20support&country=HU&ai_training=hide"
    )
    assert asked == [first, f"{first}&page=2"]


def test_nothing_found_is_not_a_changed_answer(fake_time):
    answers = [found(total=0), "<html></html>", {"jobs": None}, []]
    source, _ = source_for(answers, fake_time)
    said = [source.search("rendszergazda", 1).no_results for _ in answers]
    assert said == [True, False, False, False]


@pytest.mark.parametrize(
    "bad",
    [
        "x",
        job(2, title=""),
        job(2, description=""),
        job(2, applicationLink="https://evil.example/companies/a/jobs/b"),
    ],
)
def test_an_unreadable_job_costs_only_itself(fake_time, bad):
    source, _ = source_for([found(job(1), bad)], fake_time)
    out = source.search("a", 1)
    assert (len(out.cards), out.parse_errors) == (1, 1)


def test_a_refusal_stops_the_site(fake_time):
    source, asked = source_for([429], fake_time)
    first, _second = source.collect([("a", 2), ("b", 2)])
    assert (first.blocked, len(asked)) == (429, 1)


def test_never_opens_a_job_page():
    assert not hasattr(HimalayasSource, "fetch_ad")  # its pages refuse programs
    assert HimalayasSource.job_names is True
    assert ADAPTER.terms.forbidden is False
