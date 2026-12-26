import json
import logging

import pytest

from nir_plc.observability import log_event, sanitize_event_value


def test_structured_event_is_json_and_redacts_sensitive_nested_fields(caplog) -> None:
    logger = logging.getLogger("nir_plc.test")
    caplog.set_level(logging.INFO, logger="nir_plc.test")

    log_event(
        logger,
        "worker.connected",
        session_id=42,
        authorization="Bearer top-secret-token",
        metadata={
            "api_key": "private-key-value",
            "peer": "node-a",
            "payload": b"private payload",
        },
        note="using ghp_abcdefghijklmnopqrstuvwxyz123456",
    )

    record = json.loads(caplog.records[-1].getMessage())
    rendered = caplog.records[-1].getMessage()
    assert record["event"] == "worker.connected"
    assert record["fields"]["session_id"] == 42
    assert record["fields"]["authorization"] == "[REDACTED_BYTES]"
    assert record["fields"]["metadata"]["api_key"] == "[REDACTED]"
    assert record["fields"]["metadata"]["payload"] == "[REDACTED]"
    assert record["fields"]["metadata"]["peer"] == "node-a"
    assert "[REDACTED]" in record["fields"]["note"]
    assert "top-secret-token" not in rendered
    assert "private-key-value" not in rendered
    assert "private payload" not in rendered
    assert "ghp_abcdefghijklmnopqrstuvwxyz123456" not in rendered


def test_sanitizer_redacts_bytes_and_unsupported_objects() -> None:
    class SecretLike:
        pass

    assert sanitize_event_value({"data": b"raw"})["data"] == "[REDACTED]"
    assert sanitize_event_value({"object": SecretLike()})["object"] == "[UNSERIALIZABLE:SecretLike]"


def test_log_event_rejects_empty_event_name() -> None:
    with pytest.raises(ValueError, match="event name"):
        log_event(logging.getLogger("nir_plc.test"), "  ")
