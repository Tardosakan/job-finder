"""English words on the subscription: after the reading, free, tried again when missed."""

import json

from factories import ai_facts
from test_extract_run import NOW, add_with_details

from job_finder.cv.ai import SubscriptionUnavailable
from job_finder.db.extractions import latest_facts, save_extraction
from job_finder.enrich import DetailStats, run_enrich
from job_finder.health import evaluate_enrich
from job_finder.translate import GROUP_SIZE, translate_pending

FACTS = ai_facts(key_tasks=["hívások fogadása"], skills_required=["könyvelés", "SAP"])


def read_ads(db, *numbers, facts=FACTS):
    ids = add_with_details(db, *numbers)
    for pid in ids:
        save_extraction(
            db,
            pid,
            model="m",
            prompt_version="v",
            facts=facts,
            error=None,
            created_at=NOW(),
        )
    db.commit()
    return ids


class FakeClaude:
    """Answers every ad; `fail` names the calls (from 0) without an answer."""

    def __init__(self, *, fail=(), change=lambda item: item):
        self.calls = []
        self.fail = fail
        self.change = change

    def __call__(self, system, message, schema):
        ads = json.loads(message)
        self.calls.append(ads)
        if len(self.calls) - 1 in self.fail:
            raise SubscriptionUnavailable("exit 1: login expired")
        items = [
            self.change(
                {
                    "id": ad["id"],
                    "title": "Clerk",
                    "key_tasks": ["Answering calls"],
                    "skills_required": ["bookkeeping", "SAP"],
                    "qualifications_required": [],
                }
            )
            for ad in ads
        ]
        return json.dumps({"ads": items})


def test_adds_the_words_and_changes_nothing_else(db):
    (pid,) = read_ads(db, 1)
    stats = translate_pending(db, FakeClaude(), limit=50)
    assert (stats.translated, stats.missed, stats.stopped) == (1, 0, None)
    facts = latest_facts(db, pid)
    assert facts is not None and facts.english is not None
    assert facts.english.title == "Clerk"
    assert facts.model_copy(update={"english": None}) == FACTS
    again = FakeClaude()
    translate_pending(db, again, limit=50)
    assert again.calls == []


def test_groups_and_limit(db):
    read_ads(db, *range(1, GROUP_SIZE + 6))
    claude = FakeClaude()
    assert translate_pending(db, claude, limit=GROUP_SIZE + 2).translated == (
        GROUP_SIZE + 2
    )
    assert [len(call) for call in claude.calls] == [GROUP_SIZE, 2]


def test_closed_ads_are_left_out(db):
    (pid,) = read_ads(db, 1)
    db.execute("UPDATE postings SET closed_at = '2026-10-18' WHERE id = ?", (pid,))
    claude = FakeClaude()
    translate_pending(db, claude, limit=50)
    assert claude.calls == []


def test_an_item_that_does_not_fit_waits(db):
    def lose_a_skill(item):
        return item | {"skills_required": ["SAP"]}

    (pid,) = read_ads(db, 1)
    stats = translate_pending(db, FakeClaude(change=lose_a_skill), limit=50)
    assert (stats.translated, stats.missed, stats.stopped) == (0, 1, None)
    facts = latest_facts(db, pid)
    assert facts is not None and facts.english is None


def test_an_answer_in_another_form_is_dropped(db):
    read_ads(db, 1)
    for answer in ("not json", "[]", '{"ads": ["x"]}', '{"ads": [{"id": 1}]}'):
        stats = translate_pending(db, lambda *_, a=answer: a, limit=50)
        assert (stats.translated, stats.missed) == (0, 1)


def test_one_failed_call_on_a_quiet_night_is_reported(db):
    read_ads(db, 1)
    stats = translate_pending(db, FakeClaude(fail=(0,)), limit=50)
    (problem,) = evaluate_enrich(
        DetailStats(), None, ai_enabled=True, translation=stats
    )
    assert (problem.level, problem.key) == ("warning", "not_translated")
    assert problem.values == {"missed": 1, "reason": "exit 1: login expired"}


def test_a_passing_error_goes_on_and_two_in_a_row_stop(db):
    read_ads(db, *range(1, 3 * GROUP_SIZE + 1))
    stopped = FakeClaude(fail=(0, 1))
    stats = translate_pending(db, stopped, limit=100)
    assert len(stopped.calls) == 2 and stats.missed == 3 * GROUP_SIZE
    stats = translate_pending(db, FakeClaude(fail=(0,)), limit=100)
    assert (stats.translated, stats.missed) == (2 * GROUP_SIZE, GROUP_SIZE)
    assert stats.stopped is None


def test_the_run_translates_only_when_asked(db):
    from job_finder.db.runs import start_run

    (pid,) = read_ads(db, 1)

    def run(**kwargs):
        run_id = start_run(db, started_at=NOW())
        return run_enrich(
            db,
            run_id,
            {},
            None,
            now=NOW,
            since=NOW().date(),
            max_details=50,
            **kwargs,
        )

    assert run().translation is None
    report = run(translate=FakeClaude())
    assert report.translation is not None and report.translation.translated == 1
    facts = latest_facts(db, pid)
    assert facts is not None and facts.english is not None
