"""
Logging configuration — console + rotating file handler.

Design:
  - Console: INFO level, colored via rich.
  - File:    DEBUG level, plain text, rotating (5 MB × 3 backups).
  - NEVER logs API secrets.
  - Redacts 'signature' parameter from any logged URL.
"""

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from rich.logging import RichHandler


# ---------------------------------------------------------------------------
# Signature redaction filter
# ---------------------------------------------------------------------------
_SIGNATURE_RE = re.compile(r"(signature=)[^&\s]+", re.IGNORECASE)
_SECRET_RE = re.compile(r"(api_secret|secret)[=:]\s*\S+", re.IGNORECASE)


class RedactSecretsFilter(logging.Filter):
    """Strip cryptographic signatures and secrets from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SIGNATURE_RE.sub(r"\1[REDACTED]", record.msg)
            record.msg = _SECRET_RE.sub(r"\1=[REDACTED]", record.msg)
        if record.args:
            new_args = []
            for arg in (record.args if isinstance(record.args, tuple) else (record.args,)):
                if isinstance(arg, str):
                    arg = _SIGNATURE_RE.sub(r"\1[REDACTED]", arg)
                    arg = _SECRET_RE.sub(r"\1=[REDACTED]", arg)
                new_args.append(arg)
            record.args = tuple(new_args)
        return True


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
def setup_logging(log_dir: Path, level: int = logging.DEBUG) -> logging.Logger:
    """
    Configure the 'trading_bot' logger with:
      - A RichHandler on stderr (INFO, colored)
      - A RotatingFileHandler in log_dir (DEBUG, plain text, 5 MB × 3)

    Returns the configured logger.
    """
    logger = logging.getLogger("trading_bot")
    logger.setLevel(level)

    # Avoid duplicate handlers on re-import
    if logger.handlers:
        return logger

    # --- Redaction filter (applied to both handlers) ---
    redact_filter = RedactSecretsFilter()

    # --- Console handler (Rich) ---
    console_handler = RichHandler(
        level=logging.INFO,
        show_time=True,
        show_path=False,
        markup=True,
        rich_tracebacks=True,
        tracebacks_show_locals=False,
    )
    console_handler.addFilter(redact_filter)
    logger.addHandler(console_handler)

    # --- File handler (rotating) ---
    log_file = log_dir / "trading_bot.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    file_handler.addFilter(redact_filter)
    logger.addHandler(file_handler)

    return logger
