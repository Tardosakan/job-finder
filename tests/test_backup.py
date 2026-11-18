import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from factories import card

from job_finder.backup import BackupError, backup_database
from job_finder.db import open_db
from job_finder.db.postings import upsert_cards

TODAY = date(2026, 10, 19)


def postings_in(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT count(*) FROM postings").fetchone()[0]
    finally:
        conn.close()


def test_backup_creates_dated_copy_with_the_data(db, tmp_path):
    upsert_cards(db, [card(1), card(2)], seen_on=TODAY, run_id=None)
    db.commit()
    result = backup_database(db, tmp_path / "backups", today=TODAY, keep=14)
    assert result.path == tmp_path / "backups" / "job-finder-2026-10-19.db"
    assert postings_in(result.path) == 2
    assert result.removed == []


def test_backup_dir_created(db, tmp_path):
    target = tmp_path / "a" / "b"
    backup_database(db, target, today=TODAY, keep=14)
    assert target.is_dir()


def test_same_day_backup_replaces_file(db, tmp_path):
    out = tmp_path / "backups"  # tmp_path itself holds the live t.db of the db fixture
    backup_database(db, out, today=TODAY, keep=14)
    upsert_cards(db, [card(1)], seen_on=TODAY, run_id=None)
    db.commit()
    result = backup_database(db, out, today=TODAY, keep=14)
    assert postings_in(result.path) == 1
    assert sorted(p.name for p in out.iterdir()) == ["job-finder-2026-10-19.db"]


def test_rotation_keeps_newest_n_and_ignores_other_files(db, tmp_path):
    for days_ago in range(1, 6):
        (tmp_path / f"job-finder-{TODAY - timedelta(days=days_ago)}.db").write_bytes(
            b"old"
        )
    (tmp_path / "notes.txt").write_text("mine", "utf-8")
    (tmp_path / "job-finder-manual.db").write_bytes(b"mine")
    result = backup_database(db, tmp_path, today=TODAY, keep=3)
    kept = sorted(p.name for p in tmp_path.glob("job-finder-2026-*.db"))
    assert kept == [
        "job-finder-2026-10-17.db",
        "job-finder-2026-10-18.db",
        "job-finder-2026-10-19.db",
    ]
    assert sorted(p.name for p in result.removed) == [
        "job-finder-2026-10-14.db",
        "job-finder-2026-10-15.db",
        "job-finder-2026-10-16.db",
    ]
    assert (tmp_path / "notes.txt").exists()
    assert (tmp_path / "job-finder-manual.db").exists()


def test_backup_of_wal_database_is_complete(tmp_path):
    # Rows still in the WAL file (not checkpointed) must be in the copy too:
    # this is why a plain file copy is not good enough.
    live = open_db(tmp_path / "live.db")
    live.execute("PRAGMA wal_autocheckpoint = 0")
    upsert_cards(live, [card(n) for n in range(5)], seen_on=TODAY, run_id=None)
    live.commit()
    assert (tmp_path / "live.db-wal").stat().st_size > 0
    result = backup_database(live, tmp_path / "backups", today=TODAY, keep=14)
    live.close()
    assert postings_in(result.path) == 5


def test_no_partial_file_left_when_check_fails(db, tmp_path, monkeypatch):
    from job_finder import backup

    monkeypatch.setattr(backup, "_quick_check", lambda path: "page 3 is never used")
    out = tmp_path / "backups"
    with pytest.raises(BackupError, match="page 3 is never used"):
        backup_database(db, out, today=TODAY, keep=14)
    assert list(out.iterdir()) == []


def test_keep_must_be_at_least_one(db, tmp_path):
    with pytest.raises(ValueError):
        backup_database(db, tmp_path, today=TODAY, keep=0)


def test_backup_is_one_self_contained_file(db, tmp_path):
    result = backup_database(db, tmp_path / "backups", today=TODAY, keep=14)
    conn = sqlite3.connect(result.path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    finally:
        conn.close()
    assert sorted(p.name for p in result.path.parent.iterdir()) == [result.path.name]


def test_backup_is_readable_by_the_owner_only(db, tmp_path):
    # The DB holds personal data: 600, whatever the umask (the default makes 644).
    result = backup_database(db, tmp_path / "backups", today=TODAY, keep=14)
    assert result.path.stat().st_mode & 0o777 == 0o600


# ---- the restore drill: a backup really opens as the app's database


def test_drill_restores_the_newest_backup_and_counts_its_rows(db, tmp_path):
    from job_finder.backup import newest_backup, restore_drill
    from job_finder.db.migrate import LATEST_VERSION

    upsert_cards(db, [card(1), card(2)], seen_on=TODAY, run_id=None)
    db.commit()
    backups = tmp_path / "backups"
    backup_database(db, backups, today=TODAY - timedelta(days=1), keep=5)
    newest = backup_database(db, backups, today=TODAY, keep=5).path
    assert newest_backup(backups) == newest

    result = restore_drill(newest, tmp_path / "drill")

    assert result.ok
    assert result.integrity == "ok"
    assert result.schema == LATEST_VERSION
    assert result.counts["postings"] == postings_in(newest) > 0
    assert set(result.counts) >= {"profiles", "postings", "decisions"}
    # The drill works on a copy and leaves nothing behind.
    assert not any((tmp_path / "drill").iterdir())
    assert newest.read_bytes()  # the backup itself is untouched


def test_drill_of_a_damaged_backup_is_not_ok(db, tmp_path):
    from job_finder.backup import restore_drill

    path = backup_database(db, tmp_path / "backups", today=TODAY, keep=5).path
    data = bytearray(path.read_bytes())
    data[100:4000] = b"\x00" * 3900  # wipe the schema pages
    path.write_bytes(bytes(data))

    result = restore_drill(path, tmp_path / "drill")

    assert not result.ok
    assert result.problem


def test_no_backup_yet(tmp_path):
    from job_finder.backup import newest_backup

    assert newest_backup(tmp_path / "none") is None
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "notes.txt").write_text("x")
    assert newest_backup(tmp_path / "b") is None
