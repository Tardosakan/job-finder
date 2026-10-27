from datetime import datetime

import pytest
from factories import sample_contact, sample_cv

from job_finder.cv.paths import BadPath, get_at, remove_at, set_at, valid_paths
from job_finder.db.accounts import add_account
from job_finder.db.cv import (
    CvLanguage,
    account_cvs,
    approve,
    approved_cv,
    edit_field,
    get_cv,
    remove_item,
    save_draft,
)
from job_finder.db.requests import (
    checkpoint_wal,
    claim_next,
    drop_pdfs,
    queue_request,
    request_input,
)

NOW = datetime(2026, 10, 27, 9, 0).astimezone()


def _draft(db, profile_id: int, *, language: CvLanguage = "hu", unsure=()) -> int:
    return save_draft(
        db,
        profile_id,
        language=language,
        origin="import",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=list(unsure),
        at=NOW,
    )


def test_paths_get_set_remove():
    cv = sample_cv()
    assert get_at(cv, "experience[1].end") == "2023-02"
    assert get_at(cv, "goal") == cv.goal

    changed = set_at(cv, "experience[0].tasks", ["Egy", "Kettő"])
    assert changed.experience[0].tasks == ["Egy", "Kettő"]
    assert set_at(cv, "goal", "").goal is None
    assert cv.experience[0].tasks != ["Egy", "Kettő"]  # a new model, the old one kept

    assert len(remove_at(cv, "projects[0]").projects) == 0

    with pytest.raises(BadPath):
        set_at(cv, "experience[9].end", "2020")
    with pytest.raises(BadPath):
        set_at(cv, "skills[0].level", "guru")
    with pytest.raises(BadPath):
        set_at(cv, "experience[0].start", "05/2021")
    with pytest.raises(BadPath):
        remove_at(cv, "goal")
    with pytest.raises(BadPath):
        get_at(cv, "nonsense")

    assert valid_paths(cv, ["skills[1].level", "skills[5].level", "x"]) == [
        "skills[1].level"
    ]


def test_save_draft_replaces_draft(db):
    a = add_account(db, "a").id
    _draft(db, a)
    second = _draft(db, a, unsure=["goal"])
    assert [c.id for c in account_cvs(db, a)] == [second]
    stored = get_cv(db, a, second)
    assert stored is not None
    assert (stored.status, stored.unsure, stored.contact) == (
        "draft",
        ["goal"],
        sample_contact(),
    )


def test_other_account_gets_none(db):
    a, b = add_account(db, "a").id, add_account(db, "b").id
    cv_id = _draft(db, a)

    assert get_cv(db, b, cv_id) is None
    assert edit_field(db, b, cv_id, "goal", "Hacked") is None
    assert remove_item(db, b, cv_id, "projects[0]") is None
    assert approve(db, b, cv_id, at=NOW) is None

    stored = get_cv(db, a, cv_id)
    assert stored is not None
    assert (stored.status, stored.cv) == ("draft", sample_cv())


def test_edit_clears_unsure_path(db):
    a = add_account(db, "a").id
    cv_id = _draft(db, a, unsure=["goal", "skills[1].level"])
    stored = edit_field(db, a, cv_id, "skills[1].level", "basic")
    assert stored is not None
    assert stored.cv.skills[1].level == "basic"
    assert stored.unsure == ["goal"]


def test_remove_shifts_unsure_indexes(db):
    a = add_account(db, "a").id
    cv = sample_cv()
    cv = cv.model_copy(update={"projects": cv.projects * 3})
    cv_id = save_draft(
        db,
        a,
        language="hu",
        origin="import",
        cv=cv,
        contact=sample_contact(),
        unsure=["projects[2].name", "projects[0].end", "goal"],
        at=NOW,
    )
    stored = remove_item(db, a, cv_id, "projects[0]")
    assert stored is not None
    assert len(stored.cv.projects) == 2
    assert stored.unsure == ["projects[1].name", "goal"]


def test_contact_edit(db):
    a = add_account(db, "a").id
    cv_id = _draft(db, a)
    stored = edit_field(db, a, cv_id, "contact.phone", "+36 30 000 0000")
    assert stored is not None
    assert stored.contact.phone == "+36 30 000 0000"
    with pytest.raises(BadPath):
        edit_field(db, a, cv_id, "contact.shoe_size", "42")


def test_approve_replaces_old_and_drops_pdfs(db):
    a = add_account(db, "a").id
    pdf = queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-1")
    db.execute("UPDATE ai_requests SET status = 'done' WHERE id = ?", (pdf,))
    old = _draft(db, a)
    approve(db, a, old, at=NOW)
    new = _draft(db, a, unsure=["goal"])

    stored = approve(db, a, new, at=NOW)

    assert stored is not None
    assert (stored.status, stored.unsure) == ("approved", [])
    assert stored.approved_at is not None
    assert get_cv(db, a, old) is None
    assert [c.id for c in account_cvs(db, a)] == [new]
    approved = approved_cv(db, a, "hu")
    assert approved is not None and approved.id == new
    assert approved_cv(db, a, "en") is None
    assert request_input(db, pdf) is None
    again = approve(db, a, new, at=NOW)
    assert again is not None and again.status == "approved"


def test_account_cvs_order(db):
    a = add_account(db, "a").id
    en_draft = _draft(db, a, language="en")
    hu = _draft(db, a)
    approve(db, a, hu, at=NOW)
    hu_draft = _draft(db, a)
    assert [c.id for c in account_cvs(db, a)] == [hu, hu_draft, en_draft]


def test_approve_keeps_the_pdf_of_an_open_upload(db):
    a = add_account(db, "a").id
    old = _draft(db, a)
    finished = queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-old")
    claim_next(db, at=NOW)
    db.execute("UPDATE ai_requests SET status = 'done' WHERE id = ?", (finished,))
    waiting = queue_request(db, a, "cv_import", at=NOW, input=b"%PDF-new")

    approve(db, a, old, at=NOW)

    assert request_input(db, finished) is None
    assert request_input(db, waiting) == b"%PDF-new"


def test_dropped_pdf_leaves_no_copy_in_the_wal(tmp_path):
    from job_finder.db import open_db

    path = tmp_path / "w.db"
    worker = open_db(path)  # a long-lived connection, like the worker's
    web = open_db(path)
    marker = b"%PDF-" + b"SECRET-MARKER-" * 2000
    with web:
        request_id = queue_request(
            web, _account(web), "cv_import", at=NOW, input=marker
        )
    with web:
        web.execute(
            "UPDATE ai_requests SET status = 'failed' WHERE id = ?", (request_id,)
        )
        drop_pdfs(web, 1)
    checkpoint_wal(web)

    for file in tmp_path.iterdir():
        assert b"SECRET-MARKER" not in file.read_bytes(), file.name
    worker.close()
    web.close()


def _account(conn) -> int:
    return add_account(conn, "a").id
