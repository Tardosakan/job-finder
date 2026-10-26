"""The JSON API for the Android app (docs/plan-android-app.md, decision 6).

The same data as the pages, as typed JSON: display texts made by display.py where a
rule makes them (meta, salary), raw values where the app needs them (ids, the score
as a number, which the app signs itself).
"""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from job_finder.rank.feed import FeedResult
from job_finder.rank.prefs import Preference
from job_finder.web.display import list_rows, row_info

# List's sorts, display.SORTS (a test keeps the two the same).
Sort = Literal["score", "salary", "newest", "experience"]


class FeedRowOut(BaseModel):
    """One row of the app's Feed list."""

    posting_id: int
    title: str
    meta: str  # "Minta Kft. · Budaörs · Hybrid"; "" when there is nothing to say
    score: int
    salary: str | None  # "650 000 Ft gross"; None when the ad posts none


class FeedOut(BaseModel):
    jobs: list[FeedRowOut]  # in the sort's order, at most display.FEED_LIST
    capped: bool  # more rows than FEED_LIST after the sort
    run_in_progress: bool  # its new postings are left out until it finishes


def feed_out(
    result: FeedResult | None, prefs: Sequence[Preference], sort: Sort
) -> FeedOut:
    """result None: no profile yet, an empty feed."""
    if result is None:
        return FeedOut(jobs=[], capped=False, run_in_progress=False)
    shown, capped = list_rows(result.visible, sort)
    rows = []
    for job in shown:
        info = row_info(job, None, prefs)
        card = info.card
        rows.append(
            FeedRowOut(
                posting_id=card.posting_id,
                title=card.title,
                meta=info.meta,
                score=job.ranking.score,
                salary=card.salary.short if card.salary.amount is not None else None,
            )
        )
    return FeedOut(jobs=rows, capped=capped, run_in_progress=result.run_in_progress)
