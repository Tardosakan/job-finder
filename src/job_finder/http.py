"""HTTP access that stays polite: honest user-agent, spacing, one retry."""

import logging
import time
from collections.abc import Callable
from importlib.metadata import version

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

    @property
    def min_interval(self) -> float:
        """The least time between two requests, in seconds."""
        return self._min_interval

    @min_interval.setter
    def min_interval(self, seconds: float) -> None:
        # The night run spreads its searches (pacing.py), then reads ad pages at the floor.
        self._min_interval = seconds

    def get(self, url: str) -> httpx.Response:
        try:
            response = self._send(url)
            if response.status_code < 500:
                return response
            problem = f"HTTP {response.status_code}"
        except httpx.RequestError as exc:
            problem = f"{type(exc).__name__}: {exc}"
        log.info("retrying %s in %gs after %s", url, self._retry_wait, problem)
        self._sleep(self._retry_wait)
        try:
            response = self._send(url)
        except httpx.RequestError as exc:
            raise FetchError(f"{url}: {type(exc).__name__}: {exc}") from exc
        if response.status_code >= 500:
            raise FetchError(f"{url}: HTTP {response.status_code}")
        return response

    def _send(self, url: str) -> httpx.Response:
        if self._last_request is not None:
            wait = self._min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()
        return self._client.get(url)
