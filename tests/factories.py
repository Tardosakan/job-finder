"""Test data builders shared by several test files."""

from datetime import date
from typing import Any

import httpx

from job_finder.extract.facts import Facts
from job_finder.sources.base import JobCard


def card(n: int) -> JobCard:
    return JobCard(
        source="profession",
        source_id=str(n),
        url=f"https://www.profession.hu/allas/x-{n}",
        title=f"Job {n}",
        company=None,
        location=None,
        categories=(),
        requirements=(),
        experience=None,
        salary=None,
        employment=(),
        tags=(),
        posted_text=None,
        posted_on=date(2026, 10, 17),
    )


def ai_facts(**overrides: Any) -> Facts:
    """Neutral AI facts (nothing known) with overrides."""
    base = {
        "work_mode": "unknown",
        "places": [],
        "min_years_experience": None,
        "entry_level_ok": False,
        "student_job": False,
        "education_required": "unknown",
        "education_preferred": "unknown",
        "languages": [],
        "skills_required": [],
        "skills_preferred": [],
        "key_tasks": [],
        "job_type": "",
        "salary_min_huf": None,
        "salary_max_huf": None,
        "salary_period": "unknown",
    }
    return Facts.model_validate({**base, **overrides})


class FakeFetcher:
    """PoliteFetcher stand-in: URL -> (status, body); anything else answers 404."""

    def __init__(self, routes: dict[str, tuple[int, str]]) -> None:
        self.routes = routes
        self.requested: list[str] = []

    def get(self, url: str) -> httpx.Response:
        self.requested.append(url)
        status, body = self.routes.get(url, (404, ""))
        return httpx.Response(status, text=body, request=httpx.Request("GET", url))
