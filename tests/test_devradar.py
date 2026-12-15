"""Dev Radar: the whole list page by page, refusals, pay and ad texts. Invented ads only."""

import json

import httpx
import pytest

from job_finder.http import FetchError, PoliteFetcher, make_client
from job_finder.sources.base import AdGone, AdParseError, SourceBlocked
from job_finder.sources.devradar import ADAPTER, MAX_PAGES, DevRadarSource
from job_finder.sources.places import DEFAULT_RULE, place_verdict
from job_finder.web.display import parse_card_salary


def job(n: int, **fields) -> dict:
    return {
        "id": n,
        "title": "IT Support",
        "company": "Minta Kft.",
        "city": "Budapest",
        "country": "HU",
        "remote": "onsite",
        "seniority": None,
        "salary": None,
        "skills": ["linux", "python"],
        "url": f"https://devradar.hu/job/{n}/it-support",
    } | fields


def pay(low, high, currency="HUF", period="monthly") -> dict:
    return {"min": low, "max": high, "currency": currency, "period": period}


def answer(data: object, *, is_error: bool = False) -> dict:
    text = data if isinstance(data, str) else json.dumps(data)
    content = [{"type": "text", "text": text}]
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"content": content, "isError": is_error},
    }


def listing(*jobs: object, following: int | None = None) -> dict:
    return answer({"count": len(jobs), "next_offset": following, "jobs": list(jobs)})


def source_for(answers, fake_time) -> tuple[DevRadarSource, list[dict]]:
    """answers: one per request: a JSON answer, plain text or a bare status code."""
    asked: list[dict] = []
    left = iter(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        assert (request.method, str(request.url)) == ("POST", "https://devradar.hu/mcp")
        asked.append(json.loads(request.content)["params"])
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
    return DevRadarSource(fetcher), asked


def read_one(fake_time, **fields):
    source, _ = source_for([listing(job(1, **fields))], fake_time)
    [outcome] = source.collect([])
    [card] = outcome.cards
    return card


def test_reads_a_card(fake_time):
    card = read_one(fake_time)
    assert (card.source, card.source_id) == ("devradar", "1")
    assert card.url == "https://devradar.hu/job/1/it-support"
    assert (card.title, card.company) == ("IT Support", "Minta Kft.")
    assert (card.location, card.employment) == ("Budapest", ())
    assert card.tags == ("linux", "python")
    # Its text may be cut, so it must not win over a company board's full one.
    assert card.feed_text is None


def test_reads_every_page_politely(fake_time):
    pages = [listing(job(1), job(2), following=25), listing(job(2), job(3))]
    source, asked = source_for(pages, fake_time)
    [out] = source.collect([])
    assert [c.source_id for c in out.cards] == ["1", "2", "3"]
    assert (out.pages_fetched, out.error) == (2, None)
    assert [a["name"] for a in asked] == ["search_jobs"] * 2
    assert asked[1]["arguments"] == {"country": ["HU"], "limit": 25, "offset": 25}
    assert fake_time.sleeps == [5.0]


@pytest.mark.parametrize(
    ("city", "remote", "location", "employment"),
    [
        ("Budapest", "hybrid", "Budapest", ("Hybrid",)),
        (None, "remote", "Remote", ("Remote",)),
        (None, "onsite", None, ()),
        ("", "onsite", None, ()),
        ("Budapest, Vienna", "onsite", "Budapest, Vienna", ()),
        ("Bulgaria; Croatia; Hungary; No", "onsite", None, ()),  # a cut country list
    ],
)
def test_places(fake_time, city, remote, location, employment):
    card = read_one(fake_time, city=city, remote=remote)
    assert (card.location, card.employment) == (location, employment)
    assert place_verdict(card.place, DEFAULT_RULE) == "keep"


@pytest.mark.parametrize(
    ("stated", "low", "high", "per"),
    [
        (pay(550_000, 800_000), 550_000, 800_000, "month"),
        (pay(1_900_000, 1_900_000), 1_900_000, 1_900_000, "month"),
        (pay(1_900_000, None), 1_900_000, 1_900_000, "month"),
        (pay(2600, 2600, period="hourly"), 2600, 2600, "hour"),
        (pay(12_000_000, 18_000_000, period="yearly"), 1_000_000, 1_500_000, "month"),
    ],
)
def test_pay_in_forints(fake_time, stated, low, high, per):
    text = read_one(fake_time, salary=stated).salary
    assert text is not None
    read = parse_card_salary(text)
    assert read is not None
    assert (read.low, read.high, read.basis, read.per) == (low, high, None, per)


def test_pay_in_another_currency_stays_text(fake_time):
    card = read_one(fake_time, salary=pay(39, 39, "USD", "hourly"))
    assert card.salary == "39 USD/óra"


@pytest.mark.parametrize("odd", [pay(None, None), {}, "sok", pay("a", "b"), pay(0, 0)])
def test_odd_pay_costs_only_the_pay(fake_time, odd):
    assert read_one(fake_time, salary=odd).salary is None


@pytest.mark.parametrize(
    "bad",
    [
        "not a job",
        job(2, title=" "),
        job(2, url="https://evil.example/job/2/x"),
        job(2, url="http://devradar.hu/job/2/x"),
        job(3, url="https://devradar.hu/job/2/x"),
    ],
)
def test_an_unreadable_job_costs_only_itself(fake_time, bad):
    source, _ = source_for([listing(job(1), bad)], fake_time)
    [out] = source.collect([])
    assert (len(out.cards), out.parse_errors) == (1, 1)


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_keeps_what_was_read(fake_time, status):
    source, asked = source_for([listing(job(1), following=25), status], fake_time)
    [out] = source.collect([])
    assert (out.blocked, len(out.cards), len(asked)) == (status, 1, 2)


@pytest.mark.parametrize(
    "broken",
    [
        404,
        "<html>karbantartás</html>",
        {"jsonrpc": "2.0", "id": 1, "error": {"code": -1, "message": "x"}},
        [],
        answer("Hiba: 'country'", is_error=True),
        answer({"count": 3}),
        listing(job(2), following=0),  # would ask the same page for ever
    ],
)
def test_an_unexpected_answer_is_an_error_not_a_quiet_zero(fake_time, broken):
    source, _ = source_for([listing(job(1), following=25), broken], fake_time)
    [out] = source.collect([])
    assert out.error
    assert "1" in [c.source_id for c in out.cards]  # what was read stays


def test_the_list_has_a_hard_stop(fake_time):
    pages = (listing(job(n), following=n * 25) for n in range(1, 1000))
    source, asked = source_for(pages, fake_time)
    [out] = source.collect([])
    assert len(asked) == MAX_PAGES
    assert out.error


URL = "https://devradar.hu/job/7/it-support"


def test_reads_an_ad(fake_time):
    detail = job(7, description="<p>Feladatok</p><p>Gépek telepítése</p>")
    source, asked = source_for([answer(detail)], fake_time)
    assert source.fetch_ad(URL).text == "Feladatok\nGépek telepítése"
    assert asked == [{"name": "job_details", "arguments": {"id": 7}}]


@pytest.mark.parametrize(
    ("given", "error"),
    [
        (answer({"error": "Nincs ilyen aktív állás."}), AdGone),
        (answer({"error": "Valami más hiba"}), FetchError),
        (answer(job(7)), AdParseError),
        (403, SourceBlocked),
        (404, FetchError),  # the interface is gone, not this one ad
        ("<html></html>", FetchError),
    ],
)
def test_ad_problems(fake_time, given, error):
    source, _ = source_for([given], fake_time)
    with pytest.raises(error):
        source.fetch_ad(URL)


def test_its_terms_do_not_forbid_it():
    assert ADAPTER.terms.forbidden is False
    assert DevRadarSource.searched is False
