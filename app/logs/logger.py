"""Per-job logging."""

from __future__ import annotations

import logging
from pathlib import Path


def setup_job_logger(job_id: str, job_dir: str | Path, level: str = "INFO") -> logging.Logger:
    target_dir = Path(job_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"audio_transcriber.{job_id}")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    log_path = target_dir / "job.log"
    existing_paths = {
        getattr(handler, "baseFilename", None)
        for handler in logger.handlers
        if isinstance(handler, logging.FileHandler)
    }
    if str(log_path) not in existing_paths:
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


def close_job_logger(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)
