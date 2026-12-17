"""The short texts on applied jobs (job_finder.brief, docs/plan-saved-search.md)."""

import json
from datetime import datetime, timedelta

import pytest
from factories import card

from job_finder.brief import RETRY_AFTER, BriefWriter, read_brief
from job_finder.cv.ai import SubscriptionUnavailable
from job_finder.db.accounts import add_account
from job_finder.db.briefs import Brief, brief_of
from job_finder.db.decisions import add_decision, mark_applied
from job_finder.db.details import save_detail
from job_finder.db.postings import upsert_cards
from job_finder.rank.ranker import Ranking
from job_finder.sources.base import AdDetail

NOW = datetime(2026, 12, 17, 12, 0).astimezone()
ME = "me@example.com"
GOOD = {
    "company_hu": "Munkaerő-közvetítő.",
    "company_en": "A recruitment agency.",
    "job_hu": "Felhasználók támogatása.",
    "job_en": "Supporting  users.",
}


class FakeAsk:
    def __init__(self, *answers: dict | str | Exception) -> None:
        self.answers = list(answers)
        self.ads: list[dict] = []

    def __call__(self, system: str, message: str, schema: dict) -> str:
        self.ads.append(json.loads(message))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


@pytest.fixture
def applied(db):
    """My jobs 1 and 2 applied (2 later), 3 only saved."""
    me = add_account(db, "me", login=ME).id
    upsert_cards(db, [card(n) for n in (1, 2, 3)], seen_on=NOW.date(), run_id=None)
    for n in (1, 2, 3):
        detail = AdDetail(
            text=f"ad {n}", posted_on=None, valid_through=None, structured={}
        )
        save_detail(db, n, detail, fetched_at=NOW)
        ranking = Ranking(score=1, hidden=False, reasons=())
        decision = add_decision(db, me, n, "like", ranking, "ai", "x", at=NOW)
        if n < 3:
            mark_applied(db, me, decision, at=NOW + timedelta(minutes=n), by="hand")
    db.commit()
    return db


def test_writes_every_applied_job_newest_first(applied):
    ask = FakeAsk(GOOD)
    writer = BriefWriter(ask)
    assert writer.write_next(applied, [ME], now=NOW)
    assert writer.write_next(applied, [ME], now=NOW)
    assert not writer.write_next(applied, [ME], now=NOW)
    assert [ad["ad"] for ad in ask.ads] == ["ad 2", "ad 1"]
    assert brief_of(applied, 1) == Brief(
        "Munkaerő-közvetítő.",
        "A recruitment agency.",
        "Felhasználók támogatása.",
        "Supporting users.",
    )
    assert brief_of(applied, 3) is None


@pytest.mark.parametrize("logins", [[], ["other@example.com"]])
def test_only_the_plan_owners_jobs(applied, logins):
    ask = FakeAsk(GOOD)
    assert not BriefWriter(ask).write_next(applied, logins, now=NOW)
    assert ask.ads == []


def test_the_subscription_is_asked_once_an_hour_while_down(applied):
    ask = FakeAsk(SubscriptionUnavailable("limit"), GOOD)
    writer = BriefWriter(ask)
    assert not writer.write_next(applied, [ME], now=NOW)
    assert not writer.write_next(applied, [ME], now=NOW + timedelta(minutes=5))
    assert len(ask.ads) == 1
    assert writer.write_next(applied, [ME], now=NOW + RETRY_AFTER)
    assert brief_of(applied, 2) is not None


def test_a_job_with_two_bad_answers_is_left_and_the_next_is_written(applied):
    ask = FakeAsk("not json", "[]", GOOD)
    writer = BriefWriter(ask)
    for _ in range(3):
        assert writer.write_next(applied, [ME], now=NOW)
    assert not writer.write_next(applied, [ME], now=NOW)
    assert brief_of(applied, 2) is None
    assert brief_of(applied, 1) is not None


def test_an_ad_silent_about_the_company_has_no_company():
    brief = read_brief(json.dumps(GOOD | {"company_hu": "", "company_en": " "}))
    assert brief is not None
    assert (brief.company_hu, brief.company_en) == (None, None)


@pytest.mark.parametrize(
    "change", [{"job_hu": ""}, {"job_en": " "}, {"company_en": ""}, {"job_hu": None}]
)
def test_a_half_answer_is_refused(change):
    assert read_brief(json.dumps(GOOD | change)) is None
