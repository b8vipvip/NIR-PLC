"""Versioned JSONL packet-outcome traces for deterministic regression tests.

These traces describe packet-level pass/drop/corrupt outcomes. They are not
waveform captures and cannot model a real PLC channel's frequency response.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

TraceOutcome = Literal["pass", "drop", "corrupt"]
TRACE_VERSION = 1


@dataclass(frozen=True, slots=True)
class TraceEvent:
    index: int
    outcome: TraceOutcome
    byte_index: int | None = None
    bit_index: int | None = None

    def __post_init__(self) -> None:
        if self.index < 0:
            raise ValueError("trace index cannot be negative")
        if self.outcome not in ("pass", "drop", "corrupt"):
            raise ValueError("unsupported trace outcome")
        if self.outcome == "corrupt":
            if self.byte_index is None or self.byte_index < 0:
                raise ValueError("corrupt events require a non-negative byte_index")
            if self.bit_index is None or not 0 <= self.bit_index <= 7:
                raise ValueError("corrupt events require bit_index in [0, 7]")
        elif self.byte_index is not None or self.bit_index is not None:
            raise ValueError("byte_index and bit_index are only valid for corrupt events")


class TraceReplayChannel:
    """Replay a finite, ordered packet impairment trace."""

    def __init__(self, events: tuple[TraceEvent, ...]) -> None:
        if any(event.index != index for index, event in enumerate(events)):
            raise ValueError("trace event indices must be contiguous and start at zero")
        self.events = events
        self.position = 0

    @classmethod
    def from_jsonl(cls, content: str) -> TraceReplayChannel:
        """Load a JSONL trace; first line must declare the trace version."""
        lines = [line for line in content.splitlines() if line.strip()]
        if not lines:
            raise ValueError("trace is empty")
        try:
            header = json.loads(lines[0])
        except json.JSONDecodeError as exc:
            raise ValueError("invalid trace header JSON") from exc
        if header != {"trace_version": TRACE_VERSION}:
            raise ValueError("unsupported or malformed trace header")

        events: list[TraceEvent] = []
        for expected_index, line in enumerate(lines[1:]):
            try:
                item = json.loads(line)
                event = TraceEvent(
                    index=item["index"],
                    outcome=item["outcome"],
                    byte_index=item.get("byte_index"),
                    bit_index=item.get("bit_index"),
                )
            except (KeyError, TypeError, json.JSONDecodeError) as exc:
                raise ValueError(f"invalid trace event at line {expected_index + 2}") from exc
            if event.index != expected_index:
                raise ValueError("trace event indices must be contiguous and start at zero")
            events.append(event)
        return cls(tuple(events))

    def to_jsonl(self) -> str:
        lines = [json.dumps({"trace_version": TRACE_VERSION}, sort_keys=True)]
        for event in self.events:
            item = {"index": event.index, "outcome": event.outcome}
            if event.byte_index is not None:
                item["byte_index"] = event.byte_index
            if event.bit_index is not None:
                item["bit_index"] = event.bit_index
            lines.append(json.dumps(item, sort_keys=True))
        return "\n".join(lines) + "\n"

    def transmit(self, packet: bytes) -> bytes | None:
        if self.position >= len(self.events):
            raise IndexError("packet trace exhausted")
        event = self.events[self.position]
        self.position += 1

        if event.outcome == "drop":
            return None
        if event.outcome == "pass":
            return packet
        if event.byte_index is None or event.byte_index >= len(packet):
            raise ValueError("corruption byte_index is outside the packet")
        damaged = bytearray(packet)
        damaged[event.byte_index] ^= 1 << event.bit_index
        return bytes(damaged)
