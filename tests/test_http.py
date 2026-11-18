import httpx
import pytest

from job_finder.http import USER_AGENT, FetchError, PoliteFetcher, make_client


def fetcher_for(
    responses: list[int | Exception], fake_time
) -> tuple[PoliteFetcher, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return httpx.Response(item, text="ok")

    client = make_client(transport=httpx.MockTransport(handler))
    fetcher = PoliteFetcher(
        client,
        min_interval=5.0,
        retry_wait=30.0,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    return fetcher, seen


def test_user_agent_is_honest(fake_time):
    assert USER_AGENT.startswith("job-finder/")
    assert "(+https://github.com/Tardosakan/job-finder)" in USER_AGENT
    assert "Mozilla" not in USER_AGENT
    fetcher, seen = fetcher_for([200], fake_time)
    fetcher.get("https://example.test/")
    assert seen[0].headers["User-Agent"] == USER_AGENT


def test_waits_min_interval_between_requests(fake_time):
    fetcher, _ = fetcher_for([200, 200], fake_time)
    fetcher.get("https://example.test/a")
    assert fake_time.sleeps == []
    fetcher.get("https://example.test/b")
    assert fake_time.sleeps == [5.0]


def test_no_extra_wait_when_interval_already_passed(fake_time):
    fetcher, _ = fetcher_for([200, 200], fake_time)
    fetcher.get("https://example.test/a")
    fake_time.now += 12.0
    fetcher.get("https://example.test/b")
    assert fake_time.sleeps == []


def test_retries_once_on_500_then_succeeds(fake_time):
    fetcher, seen = fetcher_for([500, 200], fake_time)
    assert fetcher.get("https://example.test/").status_code == 200
    assert 30.0 in fake_time.sleeps
    assert len(seen) == 2


def test_retries_once_on_transport_error(fake_time):
    fetcher, seen = fetcher_for([httpx.ConnectError("down"), 200], fake_time)
    assert fetcher.get("https://example.test/").status_code == 200
    assert len(seen) == 2


def test_raises_fetch_error_after_second_failure(fake_time):
    fetcher, seen = fetcher_for([503, 503], fake_time)
    with pytest.raises(FetchError):
        fetcher.get("https://example.test/")
    assert len(seen) == 2


def test_does_not_retry_403(fake_time):
    fetcher, seen = fetcher_for([403], fake_time)
    assert fetcher.get("https://example.test/").status_code == 403
    assert len(seen) == 1


def test_other_request_errors_become_fetch_error(fake_time):
    fetcher, seen = fetcher_for(
        [httpx.TooManyRedirects("loop"), httpx.TooManyRedirects("loop")], fake_time
    )
    with pytest.raises(FetchError):
        fetcher.get("https://example.test/")
    assert len(seen) == 2


def test_min_interval_can_change_between_requests():
    from job_finder.http import PoliteFetcher

    fetcher = PoliteFetcher(None, min_interval=5.0, retry_wait=1.0)  # type: ignore[arg-type]
    fetcher.min_interval = 8.0
    assert fetcher.min_interval == 8.0
