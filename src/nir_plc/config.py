"""Versioned, validated runtime configuration for protocol experiments."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from collections.abc import Mapping
from math import isfinite

from nir_plc.arq import SelectiveRepeatARQ
from nir_plc.framing import DEFAULT_MAX_PAYLOAD
from nir_plc.transport import MAX_FRAGMENT_COUNT, MAX_SESSION_ID, MessageReassembler

CONFIG_SCHEMA_VERSION = 1
MIN_FRAGMENT_METADATA_BYTES = 14


@dataclass(frozen=True, slots=True)
class ProtocolConfig:
    """Validated bounds shared by the software transport and ARQ simulator."""

    schema_version: int = CONFIG_SCHEMA_VERSION
    session_id: int = 0
    max_frame_payload: int = DEFAULT_MAX_PAYLOAD
    max_message_bytes: int = 4 * 1024 * 1024
    max_fragments: int = 4096
    max_inflight_messages: int = 32
    max_buffered_bytes: int = 16 * 1024 * 1024
    max_completed_messages: int = 1024
    max_message_age_seconds: float = 30.0
    max_retries: int = 5
    window_size: int = 16

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != CONFIG_SCHEMA_VERSION:
            raise ValueError(f"unsupported protocol config schema version: {self.schema_version}")
        self._require_int("session_id", self.session_id, 0, MAX_SESSION_ID)
        self._require_int(
            "max_frame_payload",
            self.max_frame_payload,
            MIN_FRAGMENT_METADATA_BYTES,
            DEFAULT_MAX_PAYLOAD,
        )
        self._require_int("max_message_bytes", self.max_message_bytes, 1)
        self._require_int("max_fragments", self.max_fragments, 1, MAX_FRAGMENT_COUNT)
        self._require_int("max_inflight_messages", self.max_inflight_messages, 1)
        self._require_int("max_buffered_bytes", self.max_buffered_bytes, 1)
        self._require_int("max_completed_messages", self.max_completed_messages, 1)
        self._require_int("max_retries", self.max_retries, 0)
        self._require_int("window_size", self.window_size, 1)
        if isinstance(self.max_message_age_seconds, bool) or not isinstance(
            self.max_message_age_seconds, (int, float)
        ):
            raise ValueError("max_message_age_seconds must be a finite positive number")
        if not isfinite(self.max_message_age_seconds) or self.max_message_age_seconds <= 0:
            raise ValueError("max_message_age_seconds must be a finite positive number")

    @staticmethod
    def _require_int(name: str, value: object, minimum: int, maximum: int | None = None) -> None:
        if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
            suffix = f" and at most {maximum}" if maximum is not None else ""
            raise ValueError(f"{name} must be an integer of at least {minimum}{suffix}")

    def to_dict(self) -> dict[str, int | float]:
        """Return the complete versioned config as JSON-compatible scalar fields."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize deterministically for checked-in experiment configuration."""
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, allow_nan=False) + "\n"

    @classmethod
    def from_dict(cls, value: Mapping[str, object]) -> ProtocolConfig:
        """Load a config with defaults for omitted fields and reject unknown keys."""
        if not isinstance(value, Mapping):
            raise ValueError("protocol config must be a JSON object")
        allowed = set(cls.__dataclass_fields__)
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown protocol config keys: {', '.join(sorted(unknown))}")
        if "schema_version" not in value:
            raise ValueError("schema_version is required")
        try:
            return cls(**dict(value))
        except TypeError as exc:
            raise ValueError(f"invalid protocol config fields: {exc}") from exc

    @classmethod
    def from_json(cls, value: str) -> ProtocolConfig:
        """Parse JSON and apply the same strict schema/version validation."""
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid protocol config JSON: {exc.msg}") from exc
        if not isinstance(decoded, dict):
            raise ValueError("protocol config JSON must contain an object")
        return cls.from_dict(decoded)

    def create_reassembler(self) -> MessageReassembler:
        """Construct a reassembler using the validated transport resource limits."""
        return MessageReassembler(
            session_id=self.session_id,
            max_frame_payload=self.max_frame_payload,
            max_message_bytes=self.max_message_bytes,
            max_fragments=self.max_fragments,
            max_inflight_messages=self.max_inflight_messages,
            max_buffered_bytes=self.max_buffered_bytes,
            max_completed_messages=self.max_completed_messages,
            max_message_age_seconds=float(self.max_message_age_seconds),
        )

    def create_arq(self) -> SelectiveRepeatARQ:
        """Construct a bounded selective-repeat simulator from validated limits."""
        return SelectiveRepeatARQ(window_size=self.window_size, max_retries=self.max_retries)
