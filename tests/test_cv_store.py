import json
from datetime import datetime

import pytest
from factories import sample_contact, sample_cv

from job_finder.cv.paths import BadPath, get_at, remove_at, set_at, valid_paths
from job_finder.db.accounts import add_account
from job_finder.db.cv import (
    CvLanguage,
    account_cvs,
    add_item,
    approve,
    approved_cv,
    edit_field,
    get_cv,
    mirror_blocked,
    remove_item,
    save_draft,
    save_item,
)
from job_finder.db.requests import (
    checkpoint_wal,
    claim_next,
    drop_pdfs,
    latest_request,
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
    assert edit_field(db, b, cv_id, "goal", "Hacked", at=NOW) is None
    assert remove_item(db, b, cv_id, "projects[0]") is None
    assert approve(db, b, cv_id, at=NOW) is None

    stored = get_cv(db, a, cv_id)
    assert stored is not None
    assert (stored.status, stored.cv) == ("draft", sample_cv())


def test_edit_clears_unsure_path(db):
    a = add_account(db, "a").id
    cv_id = _draft(db, a, unsure=["goal", "skills[1].level"])
    stored = edit_field(db, a, cv_id, "skills[1].level", "basic", at=NOW)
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
    stored = edit_field(db, a, cv_id, "contact.phone", "+36 30 000 0000", at=NOW)
    assert stored is not None
    assert stored.contact.phone == "+36 30 000 0000"
    with pytest.raises(BadPath):
        edit_field(db, a, cv_id, "contact.shoe_size", "42", at=NOW)


def test_contact_birth_date_edit(db):
    a = add_account(db, "a").id
    cv_id = _draft(db, a)
    with pytest.raises(BadPath, match="contact.birth_date"):
        edit_field(db, a, cv_id, "contact.birth_date", "28/10/2002", at=NOW)
    stored = edit_field(db, a, cv_id, "contact.birth_date", "2002-10-28", at=NOW)
    assert stored is not None and stored.contact.birth_date == "2002-10-28"
    stored = edit_field(db, a, cv_id, "contact.driving_licence", "B", at=NOW)
    assert stored is not None and stored.contact.driving_licence == "B"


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


# ---- Android step 15: an edit in one approved CV reaches the other language ----


def _approved_pair(db, profile_id: int) -> tuple[int, int]:
    """Approved HU and EN CVs (the EN one's words differ from the sample)."""
    hu = _draft(db, profile_id, language="hu")
    approve(db, profile_id, hu, at=NOW)
    en_cv = set_at(sample_cv(), "experience[0].title", "Helpdesk assistant")
    en = save_draft(
        db,
        profile_id,
        language="en",
        origin="translation",
        cv=en_cv,
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    approve(db, profile_id, en, at=NOW)
    return hu, en


def _mirror_input(db, profile_id: int) -> list[dict] | None:
    request = latest_request(db, profile_id, "cv_mirror")
    if request is None:
        return None
    raw = request_input(db, request.id)
    assert raw is not None
    return json.loads(raw)


def test_save_item_copies_names_and_queues_words(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    job = {"employer": "Új Kft.", "title": "Rendszergazda"}
    stored = save_item(db, a, hu, "experience[0]", job, at=NOW)
    assert stored is not None
    assert stored.cv.experience[0].title == "Rendszergazda"
    other = get_cv(db, a, en)
    assert other is not None
    assert other.cv.experience[0].employer == "Új Kft."
    assert other.cv.experience[0].title == "Helpdesk assistant"  # until the worker
    request = latest_request(db, a, "cv_mirror")
    assert request is not None and request.source_cv_id == hu
    assert _mirror_input(db, a) == [
        {
            "path": "experience[0].title",
            "value": "Rendszergazda",
            "was": "Helpdesk assistant",
            "item": {
                "employer": "Új Kft.",
                "start": "2023-03",
                "end": None,
                "current": True,
            },
        }
    ]


def test_save_item_only_copied_fields_queues_nothing(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    save_item(db, a, hu, "experience[1]", {"start": "2021"}, at=NOW)
    other = get_cv(db, a, en)
    assert other is not None and other.cv.experience[1].start == "2021"
    assert _mirror_input(db, a) is None


def test_save_item_unchanged_queues_nothing(db):
    a = add_account(db, "a").id
    hu, _ = _approved_pair(db, a)
    save_item(db, a, hu, "experience[0]", {"title": "Helpdesk munkatárs"}, at=NOW)
    assert _mirror_input(db, a) is None


def test_save_item_bad_field(db):
    a = add_account(db, "a").id
    hu, _ = _approved_pair(db, a)
    with pytest.raises(BadPath):
        save_item(db, a, hu, "experience[0]", {"shoe_size": "42"}, at=NOW)


def test_draft_edit_stays_in_the_draft(db):
    a = add_account(db, "a").id
    _, en = _approved_pair(db, a)
    draft = _draft(db, a, language="hu")
    edit_field(db, a, draft, "experience[0].employer", "Más Kft.", at=NOW)
    other = get_cv(db, a, en)
    assert other is not None and other.cv.experience[0].employer == "Példa Kft."
    assert _mirror_input(db, a) is None


def test_one_language_mirrors_nothing(db):
    a = add_account(db, "a").id
    hu = _draft(db, a)
    approve(db, a, hu, at=NOW)
    stored = edit_field(db, a, hu, "experience[0].title", "Rendszergazda", at=NOW)
    assert stored is not None
    assert _mirror_input(db, a) is None


def test_edit_field_contact_is_copied(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    edit_field(db, a, hu, "contact.phone", "+36 30 000 0000", at=NOW)
    other = get_cv(db, a, en)
    assert other is not None and other.contact.phone == "+36 30 000 0000"
    assert _mirror_input(db, a) is None


def test_edit_field_words_are_queued(db):
    a = add_account(db, "a").id
    hu, _ = _approved_pair(db, a)
    edit_field(db, a, hu, "goal", "Hálózati mérnök szeretnék lenni.", at=NOW)
    assert _mirror_input(db, a) == [
        {
            "path": "goal",
            "value": "Hálózati mérnök szeretnék lenni.",
            "was": "Rendszergazda szeretnék lenni.",
            "item": None,
        }
    ]


def test_remove_item_removes_in_both(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    remove_item(db, a, en, "experience[1]")
    other = get_cv(db, a, hu)
    assert other is not None and len(other.cv.experience) == 1
    assert _mirror_input(db, a) is None


def test_add_item_dated_goes_first_in_both(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    job = {
        "title": "Rendszergazda",
        "employer": "Új Kft.",
        "start": "2025-01",
        "current": True,
        "tasks": ["Szerverek"],
    }
    stored = add_item(db, a, hu, "experience", job, at=NOW)
    assert stored is not None
    assert stored.cv.experience[0].title == "Rendszergazda"
    assert stored.cv.experience[0].achievements == []  # left out: empty
    other = get_cv(db, a, en)
    assert other is not None and len(other.cv.experience) == 3
    assert other.cv.experience[0].employer == "Új Kft."
    assert other.cv.experience[0].title == "Rendszergazda"  # the source text until then
    assert [c["path"] for c in _mirror_input(db, a) or []] == [
        "experience[0].title",
        "experience[0].tasks",
    ]


def test_add_item_goes_last_in_lists_without_dates(db):
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    add_item(db, a, hu, "skills", {"name": "Bash", "level": "basic"}, at=NOW)
    for cv_id in (hu, en):
        stored = get_cv(db, a, cv_id)
        assert stored is not None and stored.cv.skills[-1].name == "Bash"
    assert _mirror_input(db, a) == [
        {
            "path": "skills[2].name",
            "value": "Bash",
            "was": "Bash",
            "item": {"level": "basic"},
        }
    ]


def test_add_item_shifts_unsure_in_a_draft(db):
    a = add_account(db, "a").id
    cv_id = _draft(db, a, unsure=["experience[0].end", "goal"])
    job = {"title": "Rendszergazda", "employer": "Új Kft.", "start": "2025"}
    stored = add_item(db, a, cv_id, "experience", job, at=NOW)
    assert stored is not None
    assert stored.unsure == ["experience[1].end", "goal"]


def test_add_item_bad_section(db):
    a = add_account(db, "a").id
    hu, _ = _approved_pair(db, a)
    with pytest.raises(BadPath):
        add_item(db, a, hu, "goal", {"goal": "x"}, at=NOW)


def test_drop_pdfs_keeps_a_failed_mirror_for_retry(db):
    a = add_account(db, "a").id
    mirror = queue_request(db, a, "cv_mirror", at=NOW, input=b"[]")
    db.execute("UPDATE ai_requests SET status = 'failed' WHERE id = ?", (mirror,))
    drop_pdfs(db, a)
    assert request_input(db, mirror) == b"[]"


# ---- step 15 review fixes ----------------------------------------------------------


def test_misaligned_cvs_do_not_mirror(db):
    # C1: the EN CV has a skill the HU one lacks, so items no longer pair by index.
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    other = get_cv(db, a, en)
    assert other is not None
    extra = other.cv.model_copy(
        update={"skills": [*other.cv.skills, other.cv.skills[0]]}
    )
    db.execute(
        "UPDATE master_cvs SET cv = ? WHERE id = ?", (extra.model_dump_json(), en)
    )
    save_item(db, a, hu, "experience[0]", {"employer": "Új Kft."}, at=NOW)
    remove_item(db, a, hu, "skills[0]")
    after = get_cv(db, a, en)
    assert after is not None
    assert after.cv.experience[0].employer == "Példa Kft."
    assert len(after.cv.skills) == 3
    assert _mirror_input(db, a) is None
    assert mirror_blocked(db, a) == ("cv.mirror.misaligned", "")


def test_open_translation_draft_blocks_mirror(db):
    # I4: the EN draft waiting for its check was made before this edit.
    a = add_account(db, "a").id
    hu, en = _approved_pair(db, a)
    save_draft(
        db,
        a,
        language="en",
        origin="translation",
        cv=sample_cv(),
        contact=sample_contact(),
        unsure=[],
        at=NOW,
    )
    save_item(db, a, hu, "experience[0]", {"employer": "Új Kft."}, at=NOW)
    after = get_cv(db, a, en)
    assert after is not None and after.cv.experience[0].employer == "Példa Kft."
    assert mirror_blocked(db, a) == ("cv.mirror.draft_waiting", "en")


def test_aligned_pair_is_not_blocked(db):
    a = add_account(db, "a").id
    _approved_pair(db, a)
    assert mirror_blocked(db, a) is None


def test_change_carries_the_items_copied_fields(db):
    a = add_account(db, "a").id
    hu, _ = _approved_pair(db, a)
    save_item(db, a, hu, "experience[1]", {"achievements": ["Új leltár"]}, at=NOW)
    [change] = _mirror_input(db, a) or []
    assert change["item"] == {
        "employer": "Minta Zrt.",
        "start": "2022",
        "end": "2023-02",
        "current": False,
    }
