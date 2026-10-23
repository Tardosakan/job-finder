"""How many jobs each hide rule hides right now: the phone's Filters screen.

A rule that hides too much stands out by its count, without a list of hidden jobs to
scroll (docs/design/README.md, "No hidden-jobs view").
"""

from collections.abc import Sequence

from job_finder.rank.feed import FeedJob
from job_finder.rank.prefs import Preference, role_families
from job_finder.rank.ranker import rule_reason


def hide_counts(jobs: Sequence[FeedJob], prefs: Sequence[Preference]) -> dict[int, int]:
    """Per hide rule's id: how many of `jobs` it hides.

    jobs: the feed's undecided, listed jobs (`result.visible + result.hidden`).
    prefs: all of the profile's preferences. A switched-off rule is counted as if it
    were on ("would hide"); a job hidden by two rules counts for both. The wanted role
    families come from the enabled rules, as in rank().
    """
    wanted = role_families(prefs)
    return {
        pref.id: sum(rule_reason(pref, job.view, wanted) is not None for job in jobs)
        for pref in prefs
        if pref.action == "hide" and pref.id is not None
    }
