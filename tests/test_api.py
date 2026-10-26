from typing import get_args

from test_display import jobs_of, monthly

from job_finder.rank.feed import FeedResult
from job_finder.rank.prefs import Keywords, Preference
from job_finder.web import display
from job_finder.web.api import Sort, feed_out
from job_finder.web.display import SORTS

SHIFTS = [
    Preference("shifts", "other", Keywords(("shift",), ("title",)), "push_down", 3),
]


def result_of(jobs, run_in_progress: bool = False) -> FeedResult:
    return FeedResult(visible=jobs, hidden=[], run_in_progress=run_in_progress)


def test_sort_is_lists_sorts():
    assert get_args(Sort) == SORTS


def test_no_feed_is_empty():
    out = feed_out(None, [], "score")
    assert out.model_dump() == {"jobs": [], "capped": False, "run_in_progress": False}


def test_a_row_has_exactly_the_apps_fields(db):
    (job,) = jobs_of(
        db,
        {"title": "Tester", "company": "Minta Kft.", "salary": "Br. 650e Ft havi bér"},
    )
    out = feed_out(result_of([job]), [], "score")
    assert out.model_dump()["jobs"] == [
        {
            "posting_id": job.row["id"],
            "title": "Tester",
            "meta": "Minta Kft. · Place not given · Work mode not stated",
            "score": 0,
            "salary": "650 000 Ft gross",
        }
    ]


def test_a_negative_score_stays_a_number(db):
    jobs = jobs_of(db, {"title": "Night shift"}, prefs=SHIFTS)
    (row,) = feed_out(result_of(jobs), SHIFTS, "score").jobs
    assert row.score == -3


def test_no_salary_is_null(db):
    (row,) = feed_out(result_of(jobs_of(db, {"title": "A"})), [], "score").jobs
    assert row.salary is None


def test_rows_follow_the_sort(db):
    jobs = jobs_of(
        db,
        {"title": "A", "facts": monthly(400_000)},
        {"title": "B", "facts": monthly(900_000)},
    )
    by = {s: [r.title for r in feed_out(result_of(jobs), [], s).jobs] for s in SORTS}
    assert by["score"] == ["A", "B"]
    assert by["salary"] == ["B", "A"]


def test_capped_after_the_cap(db, monkeypatch):
    monkeypatch.setattr(display, "FEED_LIST", 1)
    jobs = jobs_of(db, {"title": "A"}, {"title": "B"})
    out = feed_out(result_of(jobs), [], "score")
    assert ([r.title for r in out.jobs], out.capped) == (["A"], True)


def test_run_in_progress_is_passed_on(db):
    out = feed_out(result_of([], run_in_progress=True), [], "score")
    assert out.run_in_progress is True
