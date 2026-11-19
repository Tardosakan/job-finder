from pathlib import Path

from kinds import kind_of, skipped_by_default


def test_pure_function_test_is_unit():
    assert (
        kind_of(Path("tests/test_places.py"), "from x import y", ["capsys"]) == "unit"
    )


def test_db_fixture_makes_it_integration():
    assert (
        kind_of(Path("tests/test_backup.py"), "", ["db", "tmp_path"]) == "integration"
    )


def test_real_web_app_in_source_makes_it_integration():
    source = "c = TestClient(app)"
    assert kind_of(Path("tests/test_api.py"), source, []) == "integration"


def test_subprocess_makes_it_integration():
    source = "import subprocess"
    assert kind_of(Path("tests/test_entry_point.py"), source, []) == "integration"


def test_folders_win():
    assert kind_of(Path("tests/e2e/test_feed.py"), "open_db(", ["db"]) == "e2e"
    assert kind_of(Path("tests/performance/test_speed.py"), "", []) == "performance"


def test_kind_reads_parts_below_tests_only():
    assert kind_of(Path("/x/e2e/repo/tests/test_pay.py"), "", []) == "unit"
    assert kind_of(Path("/x/performance/tests/test_pay.py"), "", []) == "unit"
    assert kind_of(Path("/x/repo/tests/e2e/test_feed.py"), "", []) == "e2e"


def test_a_sign_inside_a_string_is_not_a_sign():
    assert kind_of(Path("tests/test_x.py"), 'TEXT = "open_db("', []) == "unit"


def test_a_longer_name_is_not_a_sign():
    source = "def test_build_does_not_connect():\n    pass\n"
    assert kind_of(Path("tests/test_x.py"), source, []) == "unit"


def test_cli_main_makes_it_integration():
    source = "from job_finder import cli\n\ndef test_x():\n    cli.main(['runs'])\n"
    assert kind_of(Path("tests/test_x.py"), source, []) == "integration"


def test_known_labels():
    here = Path(__file__).parent
    for name, kind in [
        ("test_email_alerts.py", "unit"),
        ("test_kinds.py", "unit"),
        ("test_sources_cli.py", "integration"),
    ]:
        path = here / name
        assert kind_of(path, path.read_text("utf-8"), []) == kind, name


E2E_ITEM = Path("/r/tests/e2e/test_phone.py")


def test_e2e_skipped_by_default():
    assert skipped_by_default("e2e", E2E_ITEM, "", [Path("/r")]) is True


def test_a_marker_expression_decides_itself():
    assert skipped_by_default("e2e", E2E_ITEM, "e2e", []) is False
    assert skipped_by_default("e2e", E2E_ITEM, "unit", []) is False


def test_a_named_e2e_file_or_folder_runs():
    assert skipped_by_default("e2e", E2E_ITEM, "", [E2E_ITEM]) is False
    assert skipped_by_default("e2e", E2E_ITEM, "", [Path("/r/tests/e2e")]) is False


def test_naming_the_tests_folder_still_skips_e2e():
    assert skipped_by_default("e2e", E2E_ITEM, "", [Path("/r/tests")]) is True


def test_other_kinds_never_skipped():
    path = Path("/r/tests/test_pay.py")
    assert skipped_by_default("unit", path, "", []) is False
    assert skipped_by_default("integration", path, "", []) is False
