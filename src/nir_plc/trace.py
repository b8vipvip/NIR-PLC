"""Versioned JSONL packet-outcome traces for deterministic regression tests.

These traces describe packet-level pass/drop/corrupt outcomes. They are not
waveform captures and cannot model a real PLC channel's frequency response.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

TraceOutcome = Literal["pass", "drop", "corrupt"]
TRACE_VERSION = 1
REPLAY_CHECKPOINT_VERSION = 1
DEFAULT_MAX_TRACE_BYTES = 64 * 1024 * 1024
DEFAULT_MAX_TRACE_EVENTS = 1_000_000


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_non_finite(value: str) -> object:
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


@dataclass(frozen=True, slots=True)
class TraceEvent:
    index: int
    outcome: TraceOutcome
    byte_index: int | None = None
    bit_index: int | None = None

    def __post_init__(self) -> None:
        if type(self.index) is not int or self.index < 0:
            raise ValueError("trace index must be a non-negative integer")
        if self.outcome not in ("pass", "drop", "corrupt"):
            raise ValueError("unsupported trace outcome")
        if self.outcome == "corrupt":
            if type(self.byte_index) is not int or self.byte_index < 0:
                raise ValueError("corrupt events require a non-negative byte_index")
            if type(self.bit_index) is not int or not 0 <= self.bit_index <= 7:
                raise ValueError("corrupt events require bit_index in [0, 7]")
        elif self.byte_index is not None or self.bit_index is not None:
            raise ValueError("byte_index and bit_index are only valid for corrupt events")


class TraceReplayChannel:
    """Replay a finite, ordered packet impairment trace with bounded import."""

    def __init__(
        self,
        events: tuple[TraceEvent, ...],
        *,
        max_events: int = DEFAULT_MAX_TRACE_EVENTS,
    ) -> None:
        if type(max_events) is not int or not 0 <= max_events <= DEFAULT_MAX_TRACE_EVENTS:
            raise ValueError("max_events must be an integer in [0, 1000000]")
        if len(events) > max_events:
            raise ValueError("trace exceeds configured event limit")
        if any(not isinstance(event, TraceEvent) for event in events):
            raise ValueError("trace events must be TraceEvent instances")
        if any(event.index != index for index, event in enumerate(events)):
            raise ValueError("trace event indices must be contiguous and start at zero")
        self.events = events
        self.max_events = max_events
        self.position = 0
        self._trace_sha256 = hashlib.sha256(self.to_jsonl().encode("utf-8")).hexdigest()

    @classmethod
    def from_jsonl(
        cls,
        content: str,
        *,
        max_bytes: int = DEFAULT_MAX_TRACE_BYTES,
        max_events: int = DEFAULT_MAX_TRACE_EVENTS,
    ) -> TraceReplayChannel:
        """Load strict JSONL, enforcing byte/event limits before event allocation."""
        if type(max_bytes) is not int or not 1 <= max_bytes <= DEFAULT_MAX_TRACE_BYTES:
            raise ValueError("max_bytes must be an integer in [1, 67108864]")
        if type(max_events) is not int or not 0 <= max_events <= DEFAULT_MAX_TRACE_EVENTS:
            raise ValueError("max_events must be an integer in [0, 1000000]")
        if not isinstance(content, str):
            raise ValueError("trace content must be text")
        try:
            encoded_size = len(content.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise ValueError("trace content is not valid UTF-8 text") from exc
        if encoded_size > max_bytes:
            raise ValueError("trace exceeds configured byte limit")

        lines = [line for line in content.splitlines() if line.strip()]
        if not lines:
            raise ValueError("trace is empty")

        def parse_object(line: str) -> dict[str, object]:
            try:
                item = json.loads(
                    line,
                    object_pairs_hook=_reject_duplicate_keys,
                    parse_constant=_reject_non_finite,
                )
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError("invalid trace JSON object") from exc
            if not isinstance(item, dict):
                raise ValueError("trace JSON lines must contain objects")
            return item

        header = parse_object(lines[0])
        if (
            set(header) != {"trace_version"}
            or type(header["trace_version"]) is not int
            or header["trace_version"] != TRACE_VERSION
        ):
            raise ValueError("unsupported or malformed trace header")
        event_lines = lines[1:]
        if len(event_lines) > max_events:
            raise ValueError("trace exceeds configured event limit")

        events: list[TraceEvent] = []
        for expected_index, line in enumerate(event_lines):
            try:
                item = parse_object(line)
                if set(item) not in (
                    {"index", "outcome"},
                    {"index", "outcome", "byte_index", "bit_index"},
                ):
                    raise ValueError("trace event has unknown or missing fields")
                event = TraceEvent(
                    index=item["index"],
                    outcome=item["outcome"],  # type: ignore[arg-type]
                    byte_index=item.get("byte_index"),  # type: ignore[arg-type]
                    bit_index=item.get("bit_index"),  # type: ignore[arg-type]
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"invalid trace event at line {expected_index + 2}") from exc
            if event.index != expected_index:
                raise ValueError("trace event indices must be contiguous and start at zero")
            events.append(event)
        return cls(tuple(events), max_events=max_events)

    def to_jsonl(self) -> str:
        lines = [json.dumps({"trace_version": TRACE_VERSION}, sort_keys=True)]
        for event in self.events:
            item = {"index": event.index, "outcome": event.outcome}
            if event.byte_index is not None:
                item["byte_index"] = event.byte_index
            if event.bit_index is not None:
                item["bit_index"] = event.bit_index
            lines.append(json.dumps(item, sort_keys=True, allow_nan=False))
        return "\n".join(lines) + "\n"

    def checkpoint(self) -> dict[str, object]:
        """Return a versioned replay cursor bound to this exact canonical trace."""
        return {
            "checkpoint_version": REPLAY_CHECKPOINT_VERSION,
            "trace_sha256": self._trace_sha256,
            "position": self.position,
        }

    def restore_checkpoint(self, checkpoint: Mapping[str, object]) -> None:
        """Restore a replay cursor transactionally, only for the same trace."""
        if not isinstance(checkpoint, Mapping) or set(checkpoint) != {
            "checkpoint_version",
            "trace_sha256",
            "position",
        }:
            raise ValueError("malformed trace replay checkpoint")
        version = checkpoint["checkpoint_version"]
        digest = checkpoint["trace_sha256"]
        position = checkpoint["position"]
        if type(version) is not int or version != REPLAY_CHECKPOINT_VERSION:
            raise ValueError("unsupported trace replay checkpoint version")
        if not isinstance(digest, str) or digest != self._trace_sha256:
            raise ValueError("trace replay checkpoint belongs to a different trace")
        if type(position) is not int or not 0 <= position <= len(self.events):
            raise ValueError("trace replay checkpoint position is outside the trace")
        self.position = position

    def transmit(self, packet: bytes) -> bytes | None:
        if not isinstance(packet, bytes):
            raise TypeError("trace replay packets must be bytes")
        if self.position >= len(self.events):
            raise IndexError("packet trace exhausted")
        event = self.events[self.position]

        if event.outcome == "drop":
            self.position += 1
            return None
        if event.outcome == "pass":
            self.position += 1
            return packet
        if event.byte_index is None or event.byte_index >= len(packet):
            raise ValueError("corruption byte_index is outside the packet")
        damaged = bytearray(packet)
        damaged[event.byte_index] ^= 1 << event.bit_index
        self.position += 1
        return bytes(damaged)
