"""Logging setup and secret redaction.

Secrets must never reach logs or API responses, so every record passes through
``SecretFilter`` before a handler formats it.
"""

from __future__ import annotations

import logging
import re

_SECRET_PATTERN = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]{8,})")


def redact(text: str) -> str:
    """Replace anything that looks like a credential with ``***``."""
    return _SECRET_PATTERN.sub("***", text)


class SecretFilter(logging.Filter):
    """Scrub credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            record.args = tuple(
                redact(a) if isinstance(a, str) else a for a in record.args
            )
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging once, with redaction applied."""
    root = logging.getLogger()
    if getattr(root, "_devora_configured", False):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    )
    handler.addFilter(SecretFilter())
    root.addHandler(handler)
    root.setLevel(level)
    root._devora_configured = True  # type: ignore[attr-defined]
