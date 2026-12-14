import io
import json
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from factories import (
    CV_LINES,
    ai_facts,
    card,
    make_pdf,
    sample_ad,
    sample_contact,
    sample_cv,
    sample_png,
    sample_tailor_answer,
    sample_tailored,
)
from pypdf import PdfWriter

from job_finder import cli, worker
from job_finder.config import Settings
from job_finder.cv.ai import CvInvalid
from job_finder.cv.model import ImportAnswer, MasterCV
from job_finder.cv.style import load_style
from job_finder.cv.tailored import JobPick, TailorAnswer
from job_finder.db.accounts import add_account, set_auto_approve, set_login, set_photo
from job_finder.db.cv import (
    approve,
    edit_field,
    get_cv,
    remove_item,
    save_draft,
    save_item,
)
from job_finder.db.decisions import add_decision
from job_finder.db.details import save_detail
from job_finder.db.extractions import log_ai_call, save_extraction
from job_finder.db.jobs import add_job, picked_jobs
from job_finder.db.postings import upsert_cards
from job_finder.db.preferences import get_form, list_preferences, save_form
from job_finder.db.requests import (
    Kind,
    claim_next,
    latest_request,
    queue_request,
    request_input,
    unsent_mirrors,
)
from job_finder.db.tailored import (
    get_tailored,
    save_tailored,
    set_status,
    tailored_for_decision,
)
from job_finder.extract.ai import ExtractorUnavailable, Usage
from job_finder.rank.form import FilterForm, FilterSuggestion
from job_finder.rank.ranker import Ranking
from job_finder.sources.base import AdDetail
from job_finder.worker import process_next, run_worker

NOW = datetime(2026, 10, 27, 9, 0).astimezone()
USAGE = Usage(1000, 200)


class FakeReader:
    model = "claude-opus-5-5"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[str] = []

    def read_cv(self, text: str) -> tuple[ImportAnswer, Usage]:
        self.calls.append("read")
        if self.error:
            raise self.error
        answer = ImportAnswer(
            language="hu", contact=sample_contact(), cv=sample_cv(), unsure=["goal"]
        )
        return answer, USAGE

    def translate_cv(self, cv: MasterCV, *, to: str) -> tuple[MasterCV, Usage]:
        self.calls.append(f"translate:{to}")
        if self.error:
            raise self.error
        skills = [
            cv.skills[0].model_copy(update={"name": "Linux (en)"}),
            *cv.skills[1:],
        ]
        return cv.model_copy(update={"goal": "In English.", "skills": skills}), USAGE

    def translate_texts(
        self, texts: list[list[str]], *, to: str
    ) -> tuple[list[list[str]], Usage]:
        self.calls.append(f"texts:{to}")
        if self.error:
            raise self.error
        return [[f"{line} ({to})" for line in lines] for lines in texts], USAGE

    def suggest_filters(self, cv: MasterCV) -> tuple[FilterSuggestion, Usage]:
        self.calls.append("filters")
        if self.error:
            raise self.error
        return FilterSuggestion(["rendszergazda"], ["angol", "klingon"]), USAGE


def _settings(tmp_path: Path, **changes) -> Settings:
    base = Settings(
        db_path=tmp_path / "jobs.db",
        log_dir=tmp_path / "logs",
        request_interval=5.0,
        retry_wait=30.0,
        discord_webhook_url=None,
        sources_path=tmp_path / "sources.toml",
        anthropic_api_key="test",
    )
    return replace(base, **changes)


def _import(db, pdf: bytes) -> tuple[int, int]:
    a = add_account(db, "a").id
    request_id = queue_request(
        db, a, "cv_import", at=NOW, input=pdf, input_name="cv.pdf"
    )
    db.commit()
    return a, request_id


def _calls(db) -> list[tuple[str, str]]:
    return [tuple(r) for r in db.execute("SELECT purpose, outcome FROM ai_calls")]


def test_import_makes_draft(db, tmp_path):
    a, request_id = _import(db, make_pdf(CV_LINES))
    reader = FakeReader()

    assert process_next(db, reader, _settings(tmp_path), now=NOW) is True

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("done", None)
    assert request.result_cv_id is not None
    stored = get_cv(db, a, request.result_cv_id)
    assert stored is not None
    assert (stored.status, stored.language, stored.origin) == ("draft", "hu", "import")
    assert stored.contact == sample_contact()
    assert stored.unsure == ["goal"]
    assert _calls(db) == [("cv_import", "ok")]
    assert request_input(db, request_id) is not None  # it goes on approval
    assert process_next(db, reader, _settings(tmp_path), now=NOW) is False


def test_scanned_pdf_fails_without_ai_call(db, tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(595, 842)
    out = io.BytesIO()
    writer.write(out)
    a, request_id = _import(db, out.getvalue())
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.scanned")
    assert reader.calls == []
    assert request_input(db, request_id) is None


def test_over_cap_refused(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-")
    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose="cv_import",
        model="claude-opus-5-5",
        prompt_version="v",
        outcome="ok",
        usage=Usage(1_000_000, 100_000),  # $6.00
        at=NOW,
    )
    db.commit()
    reader = FakeReader()

    while process_next(db, reader, _settings(tmp_path), now=NOW):
        pass

    statuses = db.execute("SELECT status, error FROM ai_requests").fetchall()
    assert [tuple(r) for r in statuses] == [("refused", "cv.error.cap")] * 2
    assert reader.calls == []


def test_stale_running_failed_on_start(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    claim_next(db, at=NOW)
    db.commit()

    assert (
        run_worker(
            db,
            _settings(tmp_path),
            once=True,
            reader=FakeReader(),
            tailor=FakeTailor(),
            style=STYLE,
            clock=lambda: NOW,  # the real clock would expire the test data
        )
        == 0
    )

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.restarted")


def test_translate_makes_other_language_draft(db, tmp_path):
    a = add_account(db, "a").id
    source = save_draft(
        db,
        a,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(db, a, source, at=NOW)
    queue_request(db, a, "cv_translate", at=NOW, source_cv_id=source)
    db.commit()
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_translate")
    assert request is not None and request.status == "done"
    assert request.result_cv_id is not None
    stored = get_cv(db, a, request.result_cv_id)
    assert stored is not None
    assert (stored.language, stored.origin, stored.status) == (
        "en",
        "translation",
        "draft",
    )
    assert stored.contact == sample_contact()
    assert stored.cv.goal == "In English."
    assert stored.unsure == [
        "skills[0].name"
    ]  # a renamed skill is for the author to confirm
    assert reader.calls == ["translate:en"]
    assert _calls(db) == [("cv_translate", "ok")]


def test_translate_of_a_draft_fails(db, tmp_path):
    a = add_account(db, "a").id
    source = save_draft(
        db,
        a,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    queue_request(db, a, "cv_translate", at=NOW, source_cv_id=source)
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_translate")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.source_gone")


def test_ai_invalid_logged_and_failed(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    reader = FakeReader(CvInvalid("stop_reason refusal", USAGE))

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.ai_invalid")
    assert _calls(db) == [("cv_import", "invalid")]


def test_api_down_failed(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    reason = "HTTP 400: Your credit balance is too low"
    reader = FakeReader(ExtractorUnavailable(reason, fatal=True, credit=True))

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.ai_down")
    rows = db.execute(
        "SELECT purpose, outcome, error, input_tokens, output_tokens FROM ai_calls"
    ).fetchall()
    assert [tuple(r) for r in rows] == [("cv_import", "error", reason, 0, 0)]


def test_worker_needs_api_key(tmp_path, capsys):
    s = _settings(tmp_path, anthropic_api_key=None)
    assert cli.main(["init"], settings=s) == 0
    assert cli.main(["worker", "--once"], settings=s) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_worker_refuses_old_schema(tmp_path, capsys, v3_db_path):
    s = _settings(tmp_path, db_path=v3_db_path)
    assert cli.main(["worker", "--once"], settings=s) == 2
    assert "job-finder init" in capsys.readouterr().err


def test_unexpected_error_fails_the_request_and_goes_on(db, tmp_path):
    a, request_id = _import(db, make_pdf(CV_LINES))
    queue_request(db, a, "cv_translate", at=NOW)  # no source: fails on its own
    db.commit()
    reader = FakeReader(RuntimeError("boom"))

    assert process_next(db, reader, _settings(tmp_path), now=NOW) is True

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.unexpected")
    assert request_input(db, request_id) is None
    assert process_next(db, reader, _settings(tmp_path), now=NOW) is True


def test_every_failed_import_drops_the_pdf(db, tmp_path):
    _a, request_id = _import(db, make_pdf(CV_LINES))
    reader = FakeReader(ExtractorUnavailable("HTTP 529", fatal=False))
    process_next(db, reader, _settings(tmp_path), now=NOW)
    assert request_input(db, request_id) is None


def test_refused_import_drops_the_pdf(db, tmp_path):
    _a, request_id = _import(db, make_pdf(CV_LINES))
    process_next(db, FakeReader(), _settings(tmp_path, ai_monthly_cap_usd=0.0), now=NOW)
    assert request_input(db, request_id) is None


def test_contact_in_body_blocks_translation(db, tmp_path):
    a = add_account(db, "a").id
    cv = sample_cv().model_copy(update={"goal": "Teszt Elek vagyok, rendszergazda."})
    source = save_draft(
        db,
        a,
        language="hu",
        origin="import",
        cv=cv,
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(db, a, source, at=NOW)
    queue_request(db, a, "cv_translate", at=NOW, source_cv_id=source)
    db.commit()
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_translate")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.contact_in_body")
    assert reader.calls == []


STYLE = load_style(Path("/nonexistent/cv-style.toml"))
RANKING = Ranking(score=1, hidden=False, reasons=())


class FakeTailor:
    model = "claude-sonnet-5-5"

    def __init__(self, *answers: TailorAnswer, on_call=None) -> None:
        self.answers = list(answers) or [sample_tailor_answer()]
        self.on_call = on_call
        self.problems: list[list[str]] = []
        self.ads: list[str] = []

    @property
    def calls(self) -> int:
        return len(self.problems)

    def tailor_cv(
        self, master, ad_text, *, language, sections, problems=(), banned=()
    ) -> tuple[TailorAnswer, Usage]:
        self.problems.append(list(problems))
        self.ads.append(ad_text)
        if self.on_call:
            self.on_call()
        index = min(len(self.problems), len(self.answers)) - 1
        return self.answers[index], USAGE


def _liked(
    db,
    *,
    ad: Literal["hu", "en"] = "hu",
    approved: tuple[Literal["hu", "en"], ...] = ("hu",),
):
    """An account with a liked posting (ad + facts) and approved master CVs."""
    a = add_account(db, "a").id
    upsert_cards(db, [card(1)], seen_on=NOW.date(), run_id=None)
    save_detail(
        db,
        1,
        AdDetail(text=sample_ad(ad), posted_on=None, valid_through=None, structured={}),
        fetched_at=NOW,
    )
    save_extraction(
        db,
        1,
        model="m",
        prompt_version="v",
        facts=ai_facts(skills_required=["Linux"], key_tasks=["support users"]),
        error=None,
        created_at=NOW,
    )
    decision = add_decision(db, a, 1, "like", RANKING, "ai", "abc", at=NOW)
    for language in approved:
        cv_id = save_draft(
            db,
            a,
            language=language,
            origin="import",
            cv=sample_cv(),
            contact=sample_contact(),
            unsure=[],
            at=NOW,
        )
        approve(db, a, cv_id, at=NOW)
    queue_request(db, a, "cv_tailor", at=NOW, decision_id=decision)
    db.commit()
    return a, decision


def _tailor(db, tmp_path, tailor, **changes):
    return process_next(
        db,
        FakeReader(),
        _settings(tmp_path, **changes),
        now=NOW,
        tailor=tailor,
        style=STYLE,
    )


def _status(db, a, kind: Kind = "cv_tailor"):
    request = latest_request(db, a, kind)
    assert request is not None
    return request.status, request.error


def test_tailor_makes_draft_with_pdf(db, tmp_path):
    a, decision = _liked(db)
    tailor = FakeTailor()

    assert _tailor(db, tmp_path, tailor) is True

    assert _status(db, a) == ("done", None)
    request = latest_request(db, a, "cv_tailor")
    assert request is not None and request.result_cv_id is None
    row = db.execute("SELECT id FROM tailored_cvs").fetchone()
    stored = get_tailored(db, a, row[0])
    assert stored is not None
    assert (stored.status, stored.pages, stored.problems, stored.has_pdf) == (
        "draft",
        1,
        [],
        True,
    )
    assert stored.decision_id == decision
    assert _calls(db) == [("cv_tailor", "ok")]


def test_auto_approve_approves_a_cv_with_no_problem(db, tmp_path):
    # 2026-12-14: "Approve CVs automatically" on: no red mark, no problem → approved.
    a, _ = _liked(db)
    set_auto_approve(db, a, True)
    db.commit()
    _tailor(db, tmp_path, FakeTailor())
    row = db.execute("SELECT id FROM tailored_cvs").fetchone()
    stored = get_tailored(db, a, row[0])
    assert stored is not None and stored.status == "approved" and stored.has_pdf


def test_auto_approve_leaves_a_cv_with_a_problem_for_the_author(db, tmp_path):
    a, _ = _liked(db)
    set_auto_approve(db, a, True)
    db.commit()
    answer = sample_tailor_answer().model_copy(
        update={"summary": "Egy team player vagyok."}
    )
    _tailor(db, tmp_path, FakeTailor(answer, answer))
    row = db.execute("SELECT id FROM tailored_cvs").fetchone()
    stored = get_tailored(db, a, row[0])
    assert stored is not None and stored.status == "draft"


def test_tailor_picks_the_section_set_by_the_job_lists_field(db, tmp_path):
    a, _ = _liked(db)
    db.execute(
        "UPDATE extractions SET facts = ?",
        (
            ai_facts(
                job_type="tanár",
                role_family=None,
                skills_required=["Linux"],
                key_tasks=["support users"],
            ).model_dump_json(),
        ),
    )
    db.commit()
    path = tmp_path / "cv-style.toml"
    path.write_text('[section_sets.academic]\nfields = ["education"]\n', "utf-8")

    process_next(
        db,
        FakeReader(),
        _settings(tmp_path),
        now=NOW,
        tailor=FakeTailor(),
        style=load_style(path),
    )

    assert _status(db, a) == ("done", None)
    row = db.execute("SELECT section_set FROM tailored_cvs").fetchone()
    assert row[0] == "academic"


def test_short_ad_fails_without_ai(db, tmp_path):
    a, _ = _liked(db)
    db.execute("UPDATE posting_details SET text = 'rovid'")
    db.commit()
    tailor = FakeTailor()
    _tailor(db, tmp_path, tailor)
    assert _status(db, a) == ("failed", "cv.error.ad_short")
    assert tailor.calls == 0


def test_no_master_in_language(db, tmp_path):
    a, _ = _liked(db, ad="en", approved=("hu",))
    tailor = FakeTailor()
    _tailor(db, tmp_path, tailor)
    assert _status(db, a) == ("failed", "cv.error.no_master_en")
    assert tailor.calls == 0


def test_new_claim_retried_once(db, tmp_path):
    a, _ = _liked(db)
    good = sample_tailor_answer()
    bad = good.model_copy(
        update={
            "experience": [
                JobPick(
                    source=1, bullets=["Hálózati hibákat kerestem Grafana segítségével"]
                ),
                *good.experience[1:],
            ]
        }
    )
    tailor = FakeTailor(bad, good)

    _tailor(db, tmp_path, tailor)

    assert tailor.calls == 2
    assert tailor.problems[0] == []
    assert any("Grafana" in p for p in tailor.problems[1])
    stored = get_tailored(
        db, a, db.execute("SELECT id FROM tailored_cvs").fetchone()[0]
    )
    assert stored is not None and stored.problems == []
    assert _calls(db) == [("cv_tailor", "ok")] * 2


def test_still_bad_after_retry_stored_with_problems(db, tmp_path):
    a, _ = _liked(db)
    answer = sample_tailor_answer().model_copy(
        update={"summary": "Egy team player vagyok."}
    )
    tailor = FakeTailor(answer, answer)

    _tailor(db, tmp_path, tailor)

    assert tailor.calls == 2
    assert _status(db, a) == ("done", None)
    stored = get_tailored(
        db, a, db.execute("SELECT id FROM tailored_cvs").fetchone()[0]
    )
    assert stored is not None and stored.status == "draft"
    assert "cv.problem.banned: team player" in stored.problems
    assert stored.has_pdf


def test_like_undone_while_writing(db, tmp_path):
    a, decision = _liked(db)

    def undo() -> None:
        db.execute("DELETE FROM decisions WHERE id = ?", (decision,))
        db.commit()

    queue_request(db, a, "cv_translate", at=NOW)
    db.commit()
    tailor = FakeTailor(on_call=undo)

    assert _tailor(db, tmp_path, tailor) is True

    assert db.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 0
    assert _tailor(db, tmp_path, tailor) is True  # the next request still runs
    assert _status(db, a, "cv_translate")[0] == "failed"


def _rendering(db, a, decision, *, bullets: int = 1, pdf: bytes | None = None):
    cv = sample_tailored()
    job = cv.experience[0].model_copy(
        update={
            "bullets": [
                f"Hosszú pontja a munkának, száma {n}. " + "Sok szöveg egy sorban. " * 8
                for n in range(bullets)
            ]
        }
    )
    cv = cv.model_copy(update={"experience": [job, *cv.experience[1:]]})
    tailored_id = save_tailored(
        db,
        a,
        decision,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=cv,
        problems=[],
        pdf=pdf,
        pages=3 if pdf else None,
        at=NOW,
    )
    set_status(db, tailored_id, "rendering", at=NOW)
    queue_request(db, a, "cv_render", at=NOW, tailored_id=tailored_id)
    db.commit()
    return tailored_id


def test_render_approves(db, tmp_path):
    a, decision = _liked(db)
    _tailor(db, tmp_path, FakeTailor())  # consume the tailor request
    db.execute("DELETE FROM tailored_cvs")
    tailored_id = _rendering(db, a, decision)

    _tailor(db, tmp_path, FakeTailor())

    assert _status(db, a, "cv_render") == ("done", None)
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.pages, stored.has_pdf) == ("approved", 1, True)
    assert stored.approved_at is not None
    assert _calls(db) == [("cv_tailor", "ok")]  # the render made no AI call


def test_render_too_long_back_to_draft(db, tmp_path):
    a, decision = _liked(db)
    _tailor(db, tmp_path, FakeTailor())
    db.execute("DELETE FROM tailored_cvs")
    tailored_id = _rendering(db, a, decision, bullets=40, pdf=b"%PDF-old")

    _tailor(db, tmp_path, FakeTailor())

    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.has_pdf, stored.pages) == ("draft", False, None)
    assert len(stored.problems) == 1
    assert stored.problems[0].startswith("cv.problem.too_long: ")
    assert _status(db, a, "cv_render") == ("done", None)


def test_cap_skips_render(db, tmp_path):
    a, decision = _liked(db)
    tailored_id = _rendering(db, a, decision)
    tailor = FakeTailor()

    while _tailor(db, tmp_path, tailor, ai_monthly_cap_usd=0.0):
        pass

    assert _status(db, a, "cv_render") == ("done", None)
    assert _status(db, a, "cv_tailor") == ("refused", "cv.error.cap")
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and stored.status == "approved"
    assert tailor.calls == 0


def test_expire_runs_at_start(db, tmp_path):
    a, decision = _liked(db)
    db.execute("DELETE FROM ai_requests")
    old = datetime(2026, 1, 1, 9, 0).astimezone()
    save_tailored(
        db,
        a,
        decision,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=sample_tailored(),
        problems=[],
        pdf=b"%PDF-x",
        pages=1,
        at=old,
    )
    db.commit()

    run_worker(
        db,
        _settings(tmp_path),
        once=True,
        reader=FakeReader(),
        tailor=FakeTailor(),
        style=STYLE,
        clock=lambda: NOW,  # the real clock would expire the test data
    )

    assert db.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 0


def test_render_crash_back_to_draft(db, tmp_path, monkeypatch):
    a, decision = _liked(db)
    db.execute("DELETE FROM ai_requests")
    tailored_id = _rendering(db, a, decision)

    def boom(*args, **kwargs):
        raise RuntimeError("typst")

    monkeypatch.setattr("job_finder.worker.render_pdf", boom)
    _tailor(db, tmp_path, FakeTailor())

    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.problems) == ("draft", ["cv.problem.render_failed"])
    assert _status(db, a, "cv_render") == ("failed", "cv.error.unexpected")


def test_render_failed_key_back_to_draft(db, tmp_path):
    a, decision = _liked(db, approved=())
    db.execute("DELETE FROM ai_requests")
    tailored_id = _rendering(db, a, decision)  # no approved master any more
    _tailor(db, tmp_path, FakeTailor())
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and stored.status == "draft"
    assert stored.problems == ["cv.problem.render_failed"]


def test_stale_rendering_back_to_draft_on_start(db, tmp_path):
    a, decision = _liked(db)
    db.execute("DELETE FROM ai_requests")
    stale = _rendering(db, a, decision)
    claim_next(db, at=NOW)  # the render request is now `running`
    db.commit()

    run_worker(
        db,
        _settings(tmp_path),
        once=True,
        reader=FakeReader(),
        tailor=FakeTailor(),
        style=STYLE,
        clock=lambda: NOW,  # the real clock would expire the test data
    )

    stored = get_tailored(db, a, stale)
    assert stored is not None
    assert (stored.status, stored.problems) == ("draft", ["cv.problem.render_failed"])


def test_queued_render_stays_rendering_on_start(db, tmp_path):
    a, decision = _liked(db)
    db.execute("DELETE FROM ai_requests")
    tailored_id = _rendering(db, a, decision)
    # run_worker will process it, so check the row before: it must not be reset.
    from job_finder.worker import reset_stale_renders

    assert reset_stale_renders(db, at=NOW) == 0
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and stored.status == "rendering"


def test_applied_like_gets_no_cv(db, tmp_path):
    a, decision = _liked(db)
    db.execute(
        "UPDATE decisions SET applied_at = ? WHERE id = ?", (NOW.isoformat(), decision)
    )
    db.commit()
    tailor = FakeTailor()
    _tailor(db, tmp_path, tailor)
    assert _status(db, a) == ("failed", "cv.error.already_sent")
    assert tailor.calls == 0


def test_applied_during_the_call_keeps_the_sent_cv(db, tmp_path):
    from job_finder.db.tailored import send

    a, decision = _liked(db)
    kept = save_tailored(
        db,
        a,
        decision,
        master_cv_id=None,
        language="hu",
        section_set="default",
        cv=sample_tailored(),
        problems=[],
        pdf=b"%PDF-1.4",
        pages=1,
        at=NOW,
    )
    set_status(db, kept, "approved", at=NOW)
    send(db, a, decision, at=NOW)
    db.commit()

    def apply_now():
        db.execute(
            "UPDATE decisions SET applied_at = ? WHERE id = ?",
            (NOW.isoformat(), decision),
        )
        db.commit()

    tailor = FakeTailor(on_call=apply_now)
    _tailor(db, tmp_path, tailor)
    assert _status(db, a) == ("failed", "cv.error.already_sent")
    stored = get_tailored(db, a, kept)
    assert stored is not None and stored.status == "sent"
    assert db.execute("SELECT count(*) FROM tailored_cvs").fetchone()[0] == 1


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE postings SET closed_at = '2026-10-26'",
        "UPDATE postings SET last_seen = '2026-10-19'",
    ],
)
def test_gone_job_fails_without_ai(db, tmp_path, change):
    # Review I4: expire() would delete this CV within the hour, so it isn't paid for.
    a, _ = _liked(db)
    db.execute(change)
    db.commit()
    tailor = FakeTailor()
    _tailor(db, tmp_path, tailor)
    assert _status(db, a) == ("failed", "cv.error.ad_gone")
    assert tailor.calls == 0


def _record_photos(monkeypatch) -> list[bytes | None]:
    """The photo each render_pdf call got; the real render still runs."""
    seen: list[bytes | None] = []
    real = worker.render_pdf

    def recording(*args, photo=None, **kwargs):
        seen.append(photo)
        return real(*args, photo=photo, **kwargs)

    monkeypatch.setattr("job_finder.worker.render_pdf", recording)
    return seen


def test_tailor_draft_has_photo(db, tmp_path, monkeypatch):
    a, _ = _liked(db)
    set_photo(db, a, sample_png(), at=NOW)
    db.commit()
    seen = _record_photos(monkeypatch)

    _tailor(db, tmp_path, FakeTailor())

    assert seen and seen[-1] == sample_png()


def test_no_photo_none(db, tmp_path, monkeypatch):
    _liked(db)
    seen = _record_photos(monkeypatch)

    _tailor(db, tmp_path, FakeTailor())

    assert seen and seen[-1] is None


def test_render_uses_latest_photo(db, tmp_path, monkeypatch):
    a, decision = _liked(db)
    set_photo(db, a, sample_png(), at=NOW)
    _tailor(db, tmp_path, FakeTailor())
    db.execute("DELETE FROM tailored_cvs")
    set_photo(db, a, sample_png(grey=40), at=NOW)
    _rendering(db, a, decision)
    seen = _record_photos(monkeypatch)

    _tailor(db, tmp_path, FakeTailor())

    assert seen == [sample_png(grey=40)]


def test_bad_photo_still_makes_cv(db, tmp_path, caplog):
    a, decision = _liked(db)
    _tailor(db, tmp_path, FakeTailor())
    db.execute("DELETE FROM tailored_cvs")
    set_photo(db, a, b"\xff\xd8\xff" + b"junk" * 10, at=NOW)
    tailored_id = _rendering(db, a, decision)

    _tailor(db, tmp_path, FakeTailor())

    stored = get_tailored(db, a, tailored_id)
    assert stored is not None
    assert (stored.status, stored.has_pdf) == ("approved", True)
    assert "photo unreadable" in caplog.text


def _record_headlines(monkeypatch) -> list[str | None]:
    """The headline each render_pdf call got; the real render still runs."""
    seen: list[str | None] = []
    real = worker.render_pdf

    def recording(*args, headline=None, **kwargs):
        seen.append(headline)
        return real(*args, headline=headline, **kwargs)

    monkeypatch.setattr("job_finder.worker.render_pdf", recording)
    return seen


def test_tailor_headline_from_ad_title(db, tmp_path, monkeypatch):
    _liked(db)
    db.execute("UPDATE postings SET title = 'Junior SOC Analyst (m/f/d)'")
    db.commit()
    seen = _record_headlines(monkeypatch)

    _tailor(db, tmp_path, FakeTailor())

    assert seen and seen[-1] == "Junior SOC Analyst"


def test_tailor_headline_from_answer(db, tmp_path, monkeypatch):
    _liked(db)
    db.execute("UPDATE postings SET title = 'Application Support Specialist'")
    db.commit()
    seen = _record_headlines(monkeypatch)
    answer = sample_tailor_answer().model_copy(
        update={"headline": "Alkalmazástámogatási specialista"}
    )

    _tailor(db, tmp_path, FakeTailor(answer))

    assert seen and seen[-1] == "Alkalmazástámogatási specialista"


def test_english_headline_on_hungarian_cv_gets_one_retry(db, tmp_path):
    # The headline can't be edited on the check screen, so this problem only asks
    # the AI once more; it is never stored (a stored problem blocks approval).
    a, decision = _liked(db)
    english = sample_tailor_answer().model_copy(
        update={"headline": "Application Support Specialist"}
    )
    hungarian = english.model_copy(
        update={"headline": "Alkalmazástámogatási specialista"}
    )
    tailor = FakeTailor(english, hungarian)

    _tailor(db, tmp_path, tailor)

    assert tailor.calls == 2
    assert any("headline" in p for p in tailor.problems[1])
    stored = tailored_for_decision(db, a, decision)
    assert (
        stored is not None and stored.cv.headline == "Alkalmazástámogatási specialista"
    )
    assert not any("headline" in p for p in stored.problems)


def test_english_headline_twice_is_saved_without_a_block(db, tmp_path):
    a, decision = _liked(db)
    english = sample_tailor_answer().model_copy(
        update={"headline": "Application Support Specialist"}
    )
    tailor = FakeTailor(english, english)

    _tailor(db, tmp_path, tailor)

    stored = tailored_for_decision(db, a, decision)
    assert stored is not None
    assert not any("headline" in p for p in stored.problems)


def test_tailor_sees_the_ad_title(db, tmp_path):
    # The ad's page text has no title, so the AI guessed one for the headline.
    _liked(db)
    db.execute("UPDATE postings SET title = 'Biztonságtechnikai rendszerintegrátor'")
    db.commit()
    tailor = FakeTailor()

    _tailor(db, tmp_path, tailor)

    assert tailor.ads[0].startswith("Title: Biztonságtechnikai rendszerintegrátor\n")


def test_render_headline_from_ad_title(db, tmp_path, monkeypatch):
    a, decision = _liked(db)
    _tailor(db, tmp_path, FakeTailor())
    db.execute("DELETE FROM tailored_cvs")
    db.execute("UPDATE postings SET title = 'Junior SOC Analyst (m/f/d)'")
    _rendering(db, a, decision)
    seen = _record_headlines(monkeypatch)

    _tailor(db, tmp_path, FakeTailor())

    assert seen == ["Junior SOC Analyst"]


# ---- Android step 15: cv_mirror ---------------------------------------------------


def _pair(db) -> tuple[int, int, int]:
    """An account with approved HU and EN CVs."""
    a = add_account(db, "a").id
    ids = []
    for language in ("hu", "en"):
        cv_id = save_draft(
            db,
            a,
            language=language,
            origin="import" if language == "hu" else "translation",
            cv=sample_cv(),
            contact=sample_contact(),
            unsure=[],
            at=NOW,
        )
        approve(db, a, cv_id, at=NOW)
        ids.append(cv_id)
    db.commit()
    return a, ids[0], ids[1]


def _edit_job(db, a: int, hu: int) -> None:
    values = {"title": "Rendszergazda", "tasks": ["Szerverek", "Mentések"]}
    save_item(db, a, hu, "experience[0]", values, at=NOW)
    db.commit()


def test_mirror_translates_into_the_other_language(db, tmp_path):
    a, hu, en = _pair(db)
    _edit_job(db, a, hu)
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None and (request.status, request.error) == ("done", None)
    other = get_cv(db, a, en)
    assert other is not None
    assert other.cv.experience[0].title == "Rendszergazda (en)"
    assert other.cv.experience[0].tasks == ["Szerverek (en)", "Mentések (en)"]
    assert reader.calls == ["texts:en"]
    assert _calls(db) == [("cv_mirror", "ok")]


def test_mirror_skips_a_field_edited_since(db, tmp_path):
    a, hu, en = _pair(db)
    _edit_job(db, a, hu)
    # The EN title is edited by hand before the worker runs: last write wins.
    edit_field(db, a, en, "experience[0].title", "Sysadmin", at=NOW)
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    other = get_cv(db, a, en)
    assert other is not None
    assert other.cv.experience[0].title == "Sysadmin"
    assert other.cv.experience[0].tasks == ["Szerverek (en)", "Mentések (en)"]


def test_mirror_after_a_removed_item_writes_nothing_wrong(db, tmp_path):
    a, hu, en = _pair(db)
    _edit_job(db, a, hu)
    remove_item(db, a, hu, "experience[0]")  # both lose it; [1] becomes [0]
    db.commit()
    before = get_cv(db, a, en)

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.mirror_moved")
    after = get_cv(db, a, en)
    assert before is not None and after is not None and after.cv == before.cv


def test_mirror_source_gone_fails(db, tmp_path):
    a, hu, en = _pair(db)
    _edit_job(db, a, hu)
    db.execute("DELETE FROM master_cvs WHERE id = ?", (en,))
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.source_gone")


def test_mirror_with_contact_details_fails_without_ai(db, tmp_path):
    a, hu, _ = _pair(db)
    save_item(db, a, hu, "experience[0]", {"title": "Írj: teszt@example.com"}, at=NOW)
    db.commit()
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.mirror_contact")
    assert reader.calls == []


def test_mirror_over_the_cap_is_refused(db, tmp_path):
    a, hu, _ = _pair(db)
    _edit_job(db, a, hu)
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path, ai_monthly_cap_usd=0.0), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None and request.status == "refused"
    assert reader.calls == []


def test_mirror_invalid_answer_fails(db, tmp_path):
    a, hu, _ = _pair(db)
    _edit_job(db, a, hu)
    reader = FakeReader(CvInvalid("shape", USAGE))

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.ai_invalid")


def test_mirror_into_a_moved_item_fails_instead(db, tmp_path):
    # I1: an empty `was` matches the item that moved into the path; the item check stops it.
    a = add_account(db, "a").id
    cv = sample_cv()
    third = cv.experience[1].model_copy(
        update={"employer": "Harmadik Bt.", "achievements": []}
    )
    second = cv.experience[1].model_copy(update={"achievements": []})
    cv = cv.model_copy(update={"experience": [cv.experience[0], second, third]})
    ids = []
    for language in ("hu", "en"):
        cv_id = save_draft(
            db,
            a,
            language=language,
            origin="import" if language == "hu" else "translation",
            cv=cv,
            contact=sample_contact(),
            unsure=[],
            at=NOW,
        )
        approve(db, a, cv_id, at=NOW)
        ids.append(cv_id)
    hu, en = ids
    save_item(db, a, hu, "experience[1]", {"achievements": ["Leltár"]}, at=NOW)
    remove_item(db, a, hu, "experience[0]")  # [2] (Harmadik) becomes [1] in both
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    after = get_cv(db, a, en)
    assert after is not None
    assert after.cv.experience[1].employer == "Harmadik Bt."
    assert after.cv.experience[1].achievements == []
    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.mirror_moved")


def test_mirror_contact_details_has_its_own_message(db, tmp_path):
    a, hu, _ = _pair(db)
    save_item(db, a, hu, "experience[0]", {"title": "Írj: teszt@example.com"}, at=NOW)
    db.commit()
    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)
    request = latest_request(db, a, "cv_mirror")
    assert request is not None and request.error == "cv.error.mirror_contact"


def test_mirror_queued_before_project_links_still_applies(db, tmp_path):
    # Final review, 2026-11-11: a mirror queued before the deploy holds a project's
    # copied fields without "url"; after it, the item never matched and failed for
    # good ("mirror_moved"), retry included.
    a, hu, _en = _pair(db)
    save_item(db, a, hu, "projects[0]", {"description": "Csapda"}, at=NOW)
    db.commit()
    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    raw = db.execute(
        "SELECT input FROM ai_requests WHERE id = ?", (request.id,)
    ).fetchone()[0]
    payload = json.loads(raw)
    for change in payload:
        if change.get("item"):
            change["item"].pop("url", None)
    db.execute(
        "UPDATE ai_requests SET input = ? WHERE id = ?",
        (json.dumps(payload).encode(), request.id),
    )
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    done = latest_request(db, a, "cv_mirror")
    assert done is not None and done.status == "done"


def _approved_account(db) -> tuple[int, int]:
    a = add_account(db, "a").id
    cv_id = save_draft(
        db,
        a,
        language="hu",
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(db, a, cv_id, at=NOW)
    queue_request(db, a, "filters_draft", at=NOW, source_cv_id=cv_id)
    db.commit()
    return a, cv_id


def test_filters_draft_saves_a_filled_form(db, tmp_path):
    a, _ = _approved_account(db)

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None and request.status == "done"
    form, state = get_form(db, a)
    assert state == "filled" and form is not None
    assert form.settlements == ("Budapest",)
    # The AI's job types become picked jobs in My searches, not form job types.
    assert form.job_types == ()
    assert picked_jobs(db, a) == ["system-administrator"]
    # "klingon" is dropped; the Hungarian CV's own language comes first
    assert form.languages == ("hungarian", "english")
    assert form.level == "medior"  # 13 months + 43 months
    assert list_preferences(db, a)  # the rows the form makes are saved too
    assert _calls(db) == [("filters_draft", "ok")]


class _ManyTypes(FakeReader):
    def suggest_filters(self, cv: MasterCV) -> tuple[FilterSuggestion, Usage]:
        self.calls.append("filters")
        types = [
            "rendszergazda",
            "helpdesk",
            "könyvelő",
            "ápoló",
            "pék",
            "szakács",
            "nincs ilyen munka",
            "villanyszerelő",
        ]
        return FilterSuggestion(types, []), USAGE


def test_filters_draft_picks_at_most_five_jobs(db, tmp_path):
    a, _ = _approved_account(db)

    process_next(db, _ManyTypes(), _settings(tmp_path), now=NOW)

    picked = picked_jobs(db, a)
    assert len(picked) == 5
    assert picked[:2] == ["system-administrator", "helpdesk"]


def test_filters_draft_keeps_jobs_already_picked(db, tmp_path):
    a, _ = _approved_account(db)
    add_job(db, a, "helpdesk")
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    assert picked_jobs(db, a) == ["helpdesk"]


def test_filters_draft_reader_error_leaves_the_account_empty(db, tmp_path):
    a, _ = _approved_account(db)
    reader = FakeReader(ExtractorUnavailable("HTTP 529", fatal=False))

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.ai_down")
    assert get_form(db, a) == (None, "empty")
    assert list_preferences(db, a) == []


def test_filters_draft_invalid_answer_leaves_the_account_empty(db, tmp_path):
    a, _ = _approved_account(db)

    process_next(db, FakeReader(CvInvalid("bad", USAGE)), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None and request.error == "cv.error.ai_invalid"
    assert get_form(db, a) == (None, "empty")
    assert _calls(db) == [("filters_draft", "invalid")]


def test_filters_draft_for_an_account_no_longer_empty_changes_nothing(db, tmp_path):
    a, _ = _approved_account(db)
    mine = FilterForm(job_types=("my own",))
    save_form(db, a, mine, "confirmed")
    db.commit()
    reader = FakeReader()

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None and request.status == "done"
    assert get_form(db, a) == (mine, "confirmed")
    assert reader.calls == []  # no call, no cost


def test_filters_draft_without_an_approved_cv_fails(db, tmp_path):
    a = add_account(db, "a").id
    queue_request(db, a, "filters_draft", at=NOW)
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.source_gone")
    assert get_form(db, a) == (None, "empty")


def test_filters_draft_counts_toward_the_monthly_cap(db, tmp_path):
    a, _ = _approved_account(db)
    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)
    again = queue_request(db, a, "filters_draft", at=NOW)
    db.commit()

    process_next(db, FakeReader(), _settings(tmp_path, ai_monthly_cap_usd=0.0), now=NOW)

    request = latest_request(db, a, "filters_draft")
    assert request is not None and request.id == again
    assert (request.status, request.error) == ("refused", "cv.error.cap")


def _spent_today(db, profile_id: int, input_tokens: int = 150_000) -> None:
    """Opus input tokens logged for the account today: 150k is $0.60."""
    log_ai_call(
        db,
        run_id=None,
        posting_id=None,
        purpose="cv_import",
        model="claude-opus-5-5",
        prompt_version="v",
        outcome="ok",
        usage=Usage(input_tokens, 0),
        at=NOW,
        profile_id=profile_id,
    )
    db.commit()


def test_over_daily_limit_refused(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    _spent_today(db, a)  # $0.60, over the $0.50 default
    reader = FakeReader()

    while process_next(db, reader, _settings(tmp_path), now=NOW):
        pass

    statuses = db.execute("SELECT status, error FROM ai_requests").fetchall()
    assert [tuple(r) for r in statuses] == [("refused", "cv.error.daily_limit")]
    assert reader.calls == []


def test_daily_limit_is_per_account(db, tmp_path):
    a, request_id = _import(db, make_pdf(CV_LINES))
    b = add_account(db, "b").id
    _spent_today(db, b)
    reader = FakeReader()

    while process_next(db, reader, _settings(tmp_path), now=NOW):
        pass

    row = db.execute("SELECT status FROM ai_requests WHERE id = ?", (request_id,))
    assert row.fetchone()[0] == "done"
    # the worker's own call is logged under the account that asked
    owners = db.execute("SELECT profile_id FROM ai_calls WHERE purpose = 'cv_import'")
    assert sorted(r[0] for r in owners) == sorted([a, b])


def test_monthly_cap_wins_over_daily_limit(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    _spent_today(db, a)

    while process_next(
        db, FakeReader(), _settings(tmp_path, ai_monthly_cap_usd=0.5), now=NOW
    ):
        pass

    statuses = db.execute("SELECT status, error FROM ai_requests").fetchall()
    assert [tuple(r) for r in statuses] == [("refused", "cv.error.cap")]


def test_zero_limit_refuses_ai_but_not_render(db, tmp_path):
    a, decision = _liked(db)
    tailored_id = _rendering(db, a, decision)
    tailor = FakeTailor()

    while _tailor(db, tmp_path, tailor, ai_daily_limit_usd=0.0):
        pass

    assert _status(db, a, "cv_render") == ("done", None)
    assert _status(db, a, "cv_tailor") == ("refused", "cv.error.daily_limit")
    stored = get_tailored(db, a, tailored_id)
    assert stored is not None and stored.status == "approved"
    assert tailor.calls == 0


def test_daily_limit_mirror_stays_retryable(db, tmp_path):
    a, hu, _ = _pair(db)
    _edit_job(db, a, hu)
    _spent_today(db, a)

    process_next(db, FakeReader(), _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_mirror")
    assert request is not None
    assert (request.status, request.error) == ("refused", "cv.error.daily_limit")
    assert [r.id for r in unsent_mirrors(db, a, final=())] == [request.id]


def test_daily_limit_refuses_when_the_request_would_cross_it(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    _spent_today(db, a, 122_500)  # $0.49: an import (~$0.03) would pass $0.50
    reader = FakeReader()

    while process_next(db, reader, _settings(tmp_path), now=NOW):
        pass

    statuses = db.execute("SELECT status, error FROM ai_requests").fetchall()
    assert [tuple(r) for r in statuses] == [("refused", "cv.error.daily_limit")]
    assert reader.calls == []


def test_daily_limit_lets_a_request_that_fits(db, tmp_path):
    a, request_id = _import(db, make_pdf(CV_LINES))
    _spent_today(db, a, 100_000)  # $0.40

    while process_next(db, FakeReader(), _settings(tmp_path), now=NOW):
        pass

    row = db.execute("SELECT status FROM ai_requests WHERE id = ?", (request_id,))
    assert row.fetchone()[0] == "done"


def test_monthly_cap_counts_the_request_too(db, tmp_path):
    a, _ = _import(db, make_pdf(CV_LINES))
    _spent_today(db, a, 122_500)  # $0.49 of a $0.50 cap

    while process_next(
        db,
        FakeReader(),
        _settings(tmp_path, ai_monthly_cap_usd=0.5, ai_daily_limit_usd=5.0),
        now=NOW,
    ):
        pass

    statuses = db.execute("SELECT status, error FROM ai_requests").fetchall()
    assert [tuple(r) for r in statuses] == [("refused", "cv.error.cap")]


def test_expected_usd_has_every_ai_kind():
    from job_finder.worker import AI_KINDS, expected_usd

    assert all(expected_usd(kind) > 0 for kind in AI_KINDS)


def _refused(
    db, account: int, kind: Kind, *, at: datetime, error: str = "cv.error.daily_limit"
) -> int:
    from job_finder.db.requests import finish_request

    request_id = queue_request(
        db, account, kind, at=at, input=b"[]" if kind == "cv_mirror" else None
    )
    finish_request(db, request_id, "refused", at=at, error=error)
    db.commit()
    return request_id


def _queued(db, kind: str) -> list[int]:
    rows = db.execute(
        "SELECT id FROM ai_requests WHERE kind = ? AND status = 'queued'", (kind,)
    )
    return [r[0] for r in rows]


def test_mirror_refused_for_the_limit_is_resent_the_next_day(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    old = _refused(db, a, "cv_mirror", at=NOW - timedelta(days=1))
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 1
    [new] = _queued(db, "cv_mirror")
    assert request_input(db, new) == b"[]"
    assert request_input(db, old) is None


def test_mirror_refused_today_waits(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "cv_mirror", at=NOW - timedelta(hours=1))
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 0
    assert _queued(db, "cv_mirror") == []


def test_resend_runs_once(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "cv_mirror", at=NOW - timedelta(days=1))
    _refused(db, a, "filters_draft", at=NOW - timedelta(days=1))
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 2
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 0
    assert len(_queued(db, "cv_mirror")) == 1
    assert len(_queued(db, "filters_draft")) == 1


def test_mirror_failed_for_another_reason_waits_for_retry(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "cv_mirror", at=NOW - timedelta(days=1), error="cv.error.cap")
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 0
    assert _queued(db, "cv_mirror") == []


def test_filters_draft_refused_is_resent_while_the_form_is_empty(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "filters_draft", at=NOW - timedelta(days=1))
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 1
    assert len(_queued(db, "filters_draft")) == 1


def test_filters_draft_refused_is_not_resent_once_the_form_was_saved(db, tmp_path):
    from job_finder.db.preferences import save_form
    from job_finder.rank.form import FilterForm
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "filters_draft", at=NOW - timedelta(days=1))
    save_form(db, a, FilterForm(remote_ok=True), "confirmed")
    db.commit()
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 0
    assert _queued(db, "filters_draft") == []


def test_resend_skips_an_account_still_over_its_limit(db, tmp_path):
    from job_finder.worker import resend_refused

    a = add_account(db, "anna").id
    _refused(db, a, "cv_mirror", at=NOW - timedelta(days=1))
    _spent_today(db, a)  # $0.60 today
    assert resend_refused(db, _settings(tmp_path), now=NOW) == 0
    assert _queued(db, "cv_mirror") == []


# --- Tailored CVs on the owner's subscription (JOB_FINDER_FREE_CV_LOGINS) ---


def _free_tailor(db, tmp_path, tailor, free_tailor, **changes):
    return process_next(
        db,
        FakeReader(),
        _settings(tmp_path, free_cv_logins=("me@example.com",), **changes),
        now=NOW,
        tailor=tailor,
        style=STYLE,
        free_tailor=free_tailor,
    )


def test_free_login_cv_goes_to_the_subscription(db, tmp_path):
    a, _ = _liked(db)
    set_login(db, "a", "Me@Example.com")
    tailor, free = FakeTailor(), FakeTailor()

    assert _free_tailor(db, tmp_path, tailor, free) is True

    assert _status(db, a) == ("done", None)
    assert (free.calls, tailor.calls) == (1, 0)


def test_other_login_cv_stays_on_the_api(db, tmp_path):
    a, _ = _liked(db)
    set_login(db, "a", "tester@example.com")
    tailor, free = FakeTailor(), FakeTailor()

    assert _free_tailor(db, tmp_path, tailor, free) is True

    assert _status(db, a) == ("done", None)
    assert (free.calls, tailor.calls) == (0, 1)


def test_free_login_cv_is_not_stopped_by_the_daily_limit(db, tmp_path):
    a, _ = _liked(db)
    set_login(db, "a", "me@example.com")
    free = FakeTailor()

    _free_tailor(db, tmp_path, FakeTailor(), free, ai_daily_limit_usd=0.0)

    assert _status(db, a) == ("done", None)
    assert free.calls == 1


def test_free_login_cv_still_stops_at_the_monthly_cap(db, tmp_path):
    a, _ = _liked(db)
    set_login(db, "a", "me@example.com")
    _spent_today(db, a)  # $0.60
    free = FakeTailor()

    _free_tailor(db, tmp_path, FakeTailor(), free, ai_monthly_cap_usd=0.5)

    assert _status(db, a) == ("refused", "cv.error.cap")
    assert free.calls == 0
