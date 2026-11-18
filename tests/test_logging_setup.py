"""The log file: plain text by default, one JSON object per line with
JOB_FINDER_LOG_FORMAT=json (for tools that read logs, e.g. jq or a log shipper)."""

import json
import logging

import pytest

from job_finder.config import load_settings
from job_finder.logging_setup import configure_logging


def _lines(tmp_path) -> list[str]:
    for handler in logging.getLogger("job_finder").handlers:
        handler.flush()
    return (tmp_path / "job-finder.log").read_text("utf-8").splitlines()


def test_text_is_the_default(tmp_path):
    configure_logging(tmp_path)
    logging.getLogger("job_finder.test").info("hello %s", "world")
    [line] = _lines(tmp_path)
    assert line.endswith("INFO job_finder.test: hello world")


def test_json_lines(tmp_path):
    configure_logging(tmp_path, log_format="json")
    log = logging.getLogger("job_finder.test")
    log.info("run %d done", 7, extra={"run_id": 7, "new": 3})
    try:
        raise ValueError("bad")
    except ValueError:
        log.exception("it failed")
    first, second = (json.loads(line) for line in _lines(tmp_path))
    assert first["level"] == "INFO"
    assert first["logger"] == "job_finder.test"
    assert first["message"] == "run 7 done"
    assert (first["run_id"], first["new"]) == (7, 3)
    assert first["time"].startswith("20") and "T" in first["time"]
    assert second["level"] == "ERROR"
    assert "ValueError: bad" in second["exception"]


def test_json_keeps_accents_and_odd_values(tmp_path):
    configure_logging(tmp_path, log_format="json")
    logging.getLogger("job_finder.test").warning(
        "Hálózati mérnök", extra={"path": tmp_path}
    )
    [line] = _lines(tmp_path)
    assert "Hálózati mérnök" in line  # not \\u escapes
    assert json.loads(line)["path"] == str(tmp_path)


def test_setting_reads_the_env():
    assert load_settings({}).log_format == "text"
    assert load_settings({"JOB_FINDER_LOG_FORMAT": "JSON"}).log_format == "json"
    with pytest.raises(ValueError, match="JOB_FINDER_LOG_FORMAT"):
        load_settings({"JOB_FINDER_LOG_FORMAT": "xml"})
