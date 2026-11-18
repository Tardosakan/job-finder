"""An account's picked jobs (the job list design) and the searches they make."""

import pytest

from job_finder.db.accounts import add_account
from job_finder.db.jobs import (
    MAX_ACCOUNT_JOBS,
    add_job,
    picked_jobs,
    remove_job,
    set_jobs,
)
from job_finder.db.searches import add_search, planned_searches
from job_finder.jobs import load_jobs, search_keywords


@pytest.fixture
def two(db):
    a = add_account(db, "anna", login="anna@example.com").id
    b = add_account(db, "bela", login="bela@example.com").id
    db.commit()
    return a, b


def test_add_lists_in_order_and_remove(db, two):
    a, _ = two
    add_job(db, a, "accountant")
    add_job(db, a, "system-administrator")
    assert picked_jobs(db, a) == ["accountant", "system-administrator"]
    assert remove_job(db, a, "accountant")
    assert not remove_job(db, a, "accountant")
    assert picked_jobs(db, a) == ["system-administrator"]


@pytest.mark.parametrize("job_id", ["no-such-job", ""])
def test_unknown_job_is_refused(db, two, job_id):
    with pytest.raises(ValueError, match="unknown"):
        add_job(db, two[0], job_id)


def test_duplicate_is_refused(db, two):
    add_job(db, two[0], "accountant")
    with pytest.raises(ValueError, match="duplicate"):
        add_job(db, two[0], "accountant")


def test_sixteenth_is_refused(db, two):
    ids = list(load_jobs())[:MAX_ACCOUNT_JOBS]
    set_jobs(db, two[0], ids)
    assert MAX_ACCOUNT_JOBS == 15
    with pytest.raises(ValueError, match="full"):
        add_job(db, two[0], list(load_jobs())[MAX_ACCOUNT_JOBS])


def test_set_jobs_replaces_and_drops_unknown(db, two):
    set_jobs(db, two[0], ["accountant", "nope", "nurse"])
    assert picked_jobs(db, two[0]) == ["accountant", "nurse"]
    set_jobs(db, two[0], ["nurse"])
    assert picked_jobs(db, two[0]) == ["nurse"]


def test_a_shared_job_is_searched_once_with_every_name(db, two):
    a, b = two
    add_job(db, a, "system-administrator")
    add_job(db, b, "system-administrator")
    add_search(db, a, "rendszergazda", max_pages=1)  # a CLI search with the same word
    planned = planned_searches(db)
    keywords = search_keywords(load_jobs()["system-administrator"])
    for keyword in keywords:
        assert planned.count(("profession", keyword, 2)) == 1, keyword
    assert len(planned) == len(set(planned))



def test_add_counts_under_the_write_lock(db, two, monkeypatch):
    # Two phones adding at once: the count must be read inside the write lock, so the
    # second add waits for the first's commit instead of seeing the same 14 jobs.
    import job_finder.db.jobs as jobs_module

    locked_at_count: list[bool] = []
    real = jobs_module.picked_jobs

    def counting(conn, profile_id):
        locked_at_count.append(conn.in_transaction)
        return real(conn, profile_id)

    monkeypatch.setattr(jobs_module, "picked_jobs", counting)
    add_job(db, two[0], "accountant")
    assert locked_at_count == [True]
