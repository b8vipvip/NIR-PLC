"""Structured JSON events with safe-by-default secret and payload redaction."""

from __future__ import annotations

import json
import logging
import re
from math import isfinite
from collections.abc import Mapping
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(?:password|passwd|secret|token|authorization|api[_-]?key|private[_-]?key|"
    r"credential|cookie|payload|body|raw[_-]?data)",
    re.IGNORECASE,
)
_SECRET_VALUE = re.compile(
    r"(?i)(?:bearer\s+)[A-Za-z0-9._~+/=-]+|"
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,})\b|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"
)


def _redact_string(value: str) -> str:
    return _SECRET_VALUE.sub("[REDACTED]", value)


def sanitize_event_value(value: Any, *, key: str = "") -> Any:
    """Return JSON-safe data while redacting sensitive keys, tokens and bytes."""
    if _SENSITIVE_KEY.search(key):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {
            str(child_key): sanitize_event_value(child, key=str(child_key))
            for child_key, child in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_event_value(item) for item in value]
    if isinstance(value, bytes):
        return "[REDACTED_BYTES]"
    if isinstance(value, str):
        return _redact_string(value)
    if isinstance(value, float) and not isfinite(value):
        return "[NON_FINITE]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return f"[UNSERIALIZABLE:{type(value).__name__}]"


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    """Emit one deterministic JSON log record; payloads and secrets are never logged."""
    if not isinstance(event, str) or not event.strip():
        raise ValueError("event name cannot be empty")
    record = {
        "event": _redact_string(event),
        "fields": sanitize_event_value(fields),
    }
    logger.info("%s", json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False))
