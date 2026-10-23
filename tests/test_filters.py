"""hide_counts(): how many of the feed's jobs each hide rule hides, for Filters."""

from dataclasses import replace
from typing import Any, cast

from factories import ai_facts

from job_finder.extract.facts import Facts
from job_finder.rank.feed import FeedJob
from job_finder.rank.filters import hide_counts
from job_finder.rank.prefs import (
    Keywords,
    Preference,
    RoleFamilies,
    RoleFamilyOther,
)
from job_finder.rank.ranker import JobView, rank


def job(title: str, facts: Facts | None = None) -> FeedJob:
    view = JobView(
        posting_id=1,
        title=title,
        company=None,
        categories=(),
        tags=(),
        card_text="",
        salary_text=None,
        description=None,
        facts=facts or ai_facts(),
        facts_source="ai",
    )
    return FeedJob(cast(Any, None), view, rank(view, []))  # the row isn't read


def hide(word: str, pref_id: int, *, enabled: bool = True) -> Preference:
    return Preference(
        word,
        "skill",
        Keywords((word,), ("title",)),
        "hide",
        0,
        enabled=enabled,
        id=pref_id,
    )


def test_a_job_hidden_by_two_rules_counts_for_both():
    jobs = [job("Senior Java fejlesztő"), job("Java fejlesztő"), job("Helpdesk")]
    counts = hide_counts(jobs, [hide("senior", 1), hide("java", 2)])
    assert counts == {1: 1, 2: 2}


def test_an_off_rule_counts_what_it_would_hide():
    jobs = [job("Senior Java fejlesztő"), job("Senior PHP fejlesztő")]
    assert hide_counts(jobs, [hide("senior", 1, enabled=False)]) == {1: 2}


def test_only_hide_rules_get_a_count():
    boost = Preference("linux", "skill", Keywords(("linux",), ("title",)), "boost", 2)
    counts = hide_counts([job("Linux rendszergazda")], [replace(boost, id=5)])
    assert counts == {}


def test_a_rule_that_hides_nothing_counts_zero():
    assert hide_counts([job("Helpdesk")], [hide("senior", 1)]) == {1: 0}


def test_role_family_other_is_counted_against_the_enabled_families():
    families = Preference(
        "job types", "job_type", RoleFamilies(("IT support",)), "boost", 3, id=1
    )
    other = Preference("other job type", "job_type", RoleFamilyOther(), "hide", 0, id=2)
    jobs = [
        job("Helpdesk", ai_facts(role_family="IT support")),
        job("Bérszámfejtő", ai_facts(role_family="other", job_type="bérszámfejtő")),
        job("Card only", ai_facts(role_family=None)),  # unknown: not counted
    ]
    assert hide_counts(jobs, [families, other]) == {2: 1}
    # With the families list off there is nothing to be "other" than.
    off_list = replace(families, enabled=False)
    assert hide_counts(jobs, [off_list, other]) == {2: 0}
