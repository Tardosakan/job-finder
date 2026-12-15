"""HTTP access that stays polite: honest user-agent, spacing, one retry."""

import logging
import time
from collections.abc import Callable
from importlib.metadata import version
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

USER_AGENT = (
    f"job-finder/{version('job-finder')} (+https://github.com/Tardosakan/job-finder)"
)


class FetchError(Exception):
    """A request failed twice (server error, network problem, redirect loop, ...)."""


def make_client(
    *, timeout: float = 20.0, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept-Language": "hu"},
        timeout=timeout,
        follow_redirects=True,
        transport=transport,
    )


class PoliteFetcher:
    def __init__(
        self,
        client: httpx.Client,
        *,
        min_interval: float,
        retry_wait: float,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._min_interval = min_interval
        self._retry_wait = retry_wait
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        # Hosts the night run spreads out (pacing.py): their own, longer spacing.
        self._slow: dict[str, float] = {}
        # Hosts that ask for more than min_interval (robots.txt Crawl-delay).
        self._host_floor: dict[str, float] = {}
        self._last_by_host: dict[str, float] = {}

    @property
    def min_interval(self) -> float:
        """The least time between two requests, in seconds."""
        return self._min_interval

    def at_least(self, host: str, seconds: float) -> None:
        """`host` asks for `seconds` between requests: never closer, whatever the pace."""
        self._host_floor[host] = seconds

    def slow_down(self, host: str, seconds: float | None) -> None:
        """Spaces requests to `host` at least `seconds` apart, the other hosts staying
        at min_interval; None takes `host` back to min_interval."""
        if seconds is None:
            self._slow.pop(host, None)
        else:
            self._slow[host] = seconds

    def get(self, url: str) -> httpx.Response:
        return self._request("GET", url)

    def post(self, url: str, body: object) -> httpx.Response:
        """Sends `body` as JSON. Retried like get(): only for calls that read."""
        return self._request("POST", url, body)

    def _request(self, method: str, url: str, body: object = None) -> httpx.Response:
        try:
            response = self._send(method, url, body)
            if response.status_code < 500:
                return response
            problem = f"HTTP {response.status_code}"
        except httpx.RequestError as exc:
            problem = f"{type(exc).__name__}: {exc}"
        log.info("retrying %s in %gs after %s", url, self._retry_wait, problem)
        self._sleep(self._retry_wait)
        try:
            response = self._send(method, url, body)
        except httpx.RequestError as exc:
            raise FetchError(f"{url}: {type(exc).__name__}: {exc}") from exc
        if response.status_code >= 500:
            raise FetchError(f"{url}: HTTP {response.status_code}")
        return response

    def _send(self, method: str, url: str, body: object) -> httpx.Response:
        host = urlsplit(url).hostname or ""
        waits = []
        if self._last_request is not None:
            waits.append(self._min_interval - (self._clock() - self._last_request))
        spacing = max(self._slow.get(host, 0.0), self._host_floor.get(host, 0.0))
        if spacing and host in self._last_by_host:
            waits.append(spacing - (self._clock() - self._last_by_host[host]))
        wait = max(waits, default=0.0)
        if wait > 0:
            self._sleep(wait)
        self._last_request = self._clock()
        self._last_by_host[host] = self._last_request
        if body is None:
            return self._client.request(method, url)
        return self._client.request(method, url, json=body)
