"""Test data builders shared by several test files."""

from datetime import date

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
