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


def test_a_slowed_host_waits_its_own_spacing_and_others_keep_the_floor(fake_time):
    # The night run spreads profession.hu's searches; an ATS board in between still
    # goes at the floor (5 s after the last request of any host).
    fetcher, _ = fetcher_for([200, 200, 200], fake_time)
    fetcher.slow_down("www.profession.hu", 60.0)
    fetcher.get("https://www.profession.hu/allasok/1")
    fetcher.get("https://boards.example.test/jobs")
    assert fake_time.sleeps == [5.0]
    fetcher.get("https://www.profession.hu/allasok/2")
    assert fake_time.sleeps == [5.0, 55.0]  # 60 s after the last profession.hu request


def test_slow_down_none_goes_back_to_the_floor(fake_time):
    fetcher, _ = fetcher_for([200, 200], fake_time)
    fetcher.slow_down("www.profession.hu", 60.0)
    fetcher.slow_down("www.profession.hu", None)
    fetcher.get("https://www.profession.hu/a")
    fetcher.get("https://www.profession.hu/b")
    assert fake_time.sleeps == [5.0]


def test_a_hosts_own_minimum_holds_with_and_without_the_night_pace(fake_time):
    fetcher, _ = fetcher_for([200] * 4, fake_time)
    fetcher.at_least("slow.example", 10.0)
    fetcher.get("https://slow.example/1")
    fetcher.get("https://slow.example/2")
    fetcher.slow_down("slow.example", 8.0)  # never below the host's own minimum
    fetcher.get("https://slow.example/3")
    fetcher.slow_down("slow.example", None)
    fetcher.get("https://slow.example/4")
    assert fake_time.sleeps == [10.0, 10.0, 10.0]


def test_post_is_spaced_and_retried_like_get(fake_time):
    fetcher, _ = fetcher_for([200, 500, 200], fake_time)
    fetcher.get("https://a.example/1")
    assert fetcher.post("https://a.example/rpc", {"x": 1}).status_code == 200
    assert fake_time.sleeps == [5.0, 30.0]
