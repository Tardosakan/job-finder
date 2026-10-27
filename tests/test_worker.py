import io
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from factories import CV_LINES, make_pdf, sample_contact, sample_cv
from pypdf import PdfWriter

from job_finder import cli
from job_finder.config import Settings
from job_finder.cv.ai import CvInvalid
from job_finder.cv.model import ImportAnswer, MasterCV
from job_finder.db.accounts import add_account
from job_finder.db.cv import approve, get_cv, save_draft
from job_finder.db.extractions import log_ai_call
from job_finder.db.requests import (
    claim_next,
    latest_request,
    queue_request,
    request_input,
)
from job_finder.extract.ai import ExtractorUnavailable, Usage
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

    assert run_worker(db, _settings(tmp_path), once=True, reader=FakeReader()) == 0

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
    reader = FakeReader(ExtractorUnavailable("HTTP 529", fatal=False))

    process_next(db, reader, _settings(tmp_path), now=NOW)

    request = latest_request(db, a, "cv_import")
    assert request is not None
    assert (request.status, request.error) == ("failed", "cv.error.ai_down")
    assert _calls(db) == []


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
