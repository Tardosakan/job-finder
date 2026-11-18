import json
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal

LogFormat = Literal["text", "json"]

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
# Every attribute a plain LogRecord has: anything else came in through `extra=`.
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, logger, message, the `extra=` fields, and
    the traceback as `exception` (for jq or a log shipper; accents kept as they are)."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created).astimezone().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD and not key.startswith("_"):
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(
    log_dir: Path, *, verbose: bool = False, log_format: LogFormat = "text"
) -> None:
    """The file log (rotated, 5 × 1 MB) in `log_format`; warnings also on stderr as text,
    so the journal stays readable."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("job_finder")
    for handler in list(logger.handlers):  # configure_logging may run more than once
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False

    file_handler = RotatingFileHandler(
        log_dir / "job-finder.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(
        JsonFormatter() if log_format == "json" else logging.Formatter(_FORMAT)
    )
    stderr_handler = logging.StreamHandler()
    stderr_handler.setLevel(logging.WARNING)
    stderr_handler.setFormatter(logging.Formatter(_FORMAT))
    for handler in (file_handler, stderr_handler):
        logger.addHandler(handler)
