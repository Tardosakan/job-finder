import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(log_dir: Path, *, verbose: bool = False) -> None:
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
    stderr_handler = logging.StreamHandler()
    stderr_handler.setLevel(logging.WARNING)
    for handler in (file_handler, stderr_handler):
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
