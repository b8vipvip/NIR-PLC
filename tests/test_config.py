import pytest

from nir_plc.config import CONFIG_SCHEMA_VERSION, ProtocolConfig


def test_protocol_config_defaults_and_json_round_trip_are_stable() -> None:
    config = ProtocolConfig()
    restored = ProtocolConfig.from_json(config.to_json())

    assert config.schema_version == CONFIG_SCHEMA_VERSION
    assert restored == config
    assert ProtocolConfig.from_dict(config.to_dict()) == config
    assert config.to_json() == restored.to_json()


def test_protocol_config_factories_apply_validated_runtime_bounds() -> None:
    config = ProtocolConfig(
        session_id=1234,
        max_message_bytes=8192,
        max_fragments=128,
        max_inflight_messages=4,
        max_buffered_bytes=16384,
        max_completed_messages=16,
        max_message_age_seconds=2.5,
        max_retries=7,
        window_size=8,
    )

    reassembler = config.create_reassembler()
    arq = config.create_arq()

    assert reassembler.session_id == 1234
    assert reassembler.max_message_bytes == 8192
    assert reassembler.max_fragments == 128
    assert reassembler.max_inflight_messages == 4
    assert reassembler.max_buffered_bytes == 16384
    assert reassembler.max_completed_messages == 16
    assert reassembler.max_message_age_seconds == 2.5
    assert arq.max_retries == 7
    assert arq.window_size == 8


def test_protocol_config_requires_version_and_rejects_unknown_keys() -> None:
    with pytest.raises(ValueError, match="schema_version is required"):
        ProtocolConfig.from_dict({"session_id": 5})
    with pytest.raises(ValueError, match="unsupported protocol config schema version"):
        ProtocolConfig.from_dict({"schema_version": 2})
    with pytest.raises(ValueError, match="unknown protocol config keys"):
        ProtocolConfig.from_dict({"schema_version": 1, "debug_mode": True})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("session_id", -1),
        ("session_id", 1 << 64),
        ("max_frame_payload", 13),
        ("max_frame_payload", 65536),
        ("max_message_bytes", 0),
        ("max_fragments", 65536),
        ("max_inflight_messages", 0),
        ("max_buffered_bytes", 0),
        ("max_completed_messages", 0),
        ("max_message_age_seconds", 0),
        ("max_message_age_seconds", float("inf")),
        ("max_message_age_seconds", float("nan")),
        ("max_retries", -1),
        ("window_size", 0),
    ],
)
def test_protocol_config_rejects_out_of_range_values(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        ProtocolConfig(**{field: value})


@pytest.mark.parametrize("field", ["schema_version", "session_id", "max_fragments", "max_retries"])
def test_protocol_config_rejects_booleans_for_integer_fields(field: str) -> None:
    with pytest.raises(ValueError):
        ProtocolConfig(**{field: True})


def test_protocol_config_json_must_be_an_object() -> None:
    with pytest.raises(ValueError, match="must contain an object"):
        ProtocolConfig.from_json("[]")
    with pytest.raises(ValueError, match="invalid protocol config JSON"):
        ProtocolConfig.from_json("{")
