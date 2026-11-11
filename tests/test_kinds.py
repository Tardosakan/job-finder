from pathlib import Path

from kinds import kind_of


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
