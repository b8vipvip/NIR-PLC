"""Bounded message fragmentation and reassembly over CRC-protected frames."""

from __future__ import annotations

import struct
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite
from time import monotonic

from nir_plc.framing import DEFAULT_MAX_PAYLOAD, Frame, FrameError, decode_frame, encode_frame

_FRAGMENT_HEADER = struct.Struct("!QIH")
MAX_SESSION_ID = 0xFFFFFFFFFFFFFFFF
MAX_FRAGMENT_COUNT = 0xFFFF
MAX_MESSAGE_ID = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class Fragment:
    message_id: int
    index: int
    count: int
    payload: bytes
    session_id: int = 0


def fragment_message(
    message_id: int,
    payload: bytes,
    *,
    fragment_payload_size: int,
    session_id: int = 0,
) -> tuple[Fragment, ...]:
    """Split a message into indexed fragments; an empty message has one fragment."""
    if not 0 <= session_id <= MAX_SESSION_ID:
        raise ValueError("session_id must fit in an unsigned 64-bit integer")
    if not 0 <= message_id <= MAX_MESSAGE_ID:
        raise ValueError("message_id must fit in an unsigned 32-bit integer")
    if fragment_payload_size < 1:
        raise ValueError("fragment_payload_size must be positive")

    count = max(1, (len(payload) + fragment_payload_size - 1) // fragment_payload_size)
    if count > MAX_FRAGMENT_COUNT:
        raise ValueError("message requires too many fragments")
    return tuple(
        Fragment(
            message_id=message_id,
            index=index,
            count=count,
            payload=payload[index * fragment_payload_size : (index + 1) * fragment_payload_size],
            session_id=session_id,
        )
        for index in range(count)
    )


def encode_fragment(fragment: Fragment, *, max_frame_payload: int = DEFAULT_MAX_PAYLOAD) -> bytes:
    """Encode a fragment using frame sequence as its fragment index."""
    if not 0 <= fragment.session_id <= MAX_SESSION_ID:
        raise FrameError("session_id must fit in an unsigned 64-bit integer")
    if not 0 <= fragment.message_id <= MAX_MESSAGE_ID:
        raise FrameError("message_id must fit in an unsigned 32-bit integer")
    if not 1 <= fragment.count <= MAX_FRAGMENT_COUNT:
        raise FrameError("fragment count is outside the supported range")
    if not 0 <= fragment.index < fragment.count:
        raise FrameError("fragment index is outside the message")
    payload = (
        _FRAGMENT_HEADER.pack(fragment.session_id, fragment.message_id, fragment.count)
        + fragment.payload
    )
    if len(payload) > max_frame_payload:
        raise FrameError(f"fragment exceeds configured frame payload maximum ({max_frame_payload})")
    return encode_frame(
        Frame(sequence=fragment.index, payload=payload),
        max_payload=max_frame_payload,
    )


def decode_fragment(data: bytes, *, max_frame_payload: int = DEFAULT_MAX_PAYLOAD) -> Fragment:
    """Validate a frame and extract its fragment metadata."""
    frame = decode_frame(data, max_payload=max_frame_payload)
    if len(frame.payload) < _FRAGMENT_HEADER.size:
        raise FrameError("fragment metadata is truncated")
    session_id, message_id, count = _FRAGMENT_HEADER.unpack_from(frame.payload)
    if not 1 <= count <= MAX_FRAGMENT_COUNT:
        raise FrameError("fragment count is outside the supported range")
    if frame.sequence >= count:
        raise FrameError("fragment sequence is outside the declared message")
    return Fragment(
        message_id=message_id,
        index=frame.sequence,
        count=count,
        payload=frame.payload[_FRAGMENT_HEADER.size :],
        session_id=session_id,
    )


@dataclass(slots=True)
class _Assembly:
    count: int
    created_at: float
    fragments: dict[int, bytes] = field(default_factory=dict)
    size: int = 0


class ReassemblyError(ValueError):
    """Raised when fragments violate bounds or conflict with prior fragments."""


class MessageReassembler:
    """Reassemble out-of-order fragments under strict memory and count limits.

    A completed message is returned exactly once while its ID remains in the
    bounded completion cache. Identical in-flight duplicates are ignored;
    conflicting duplicates or inconsistent fragment counts are rejected.
    Incomplete messages expire after max_message_age_seconds and release
    their buffered memory. Call expire periodically when traffic is idle.
    """

    def __init__(
        self,
        *,
        max_message_bytes: int = 4 * 1024 * 1024,
        max_fragments: int = 4096,
        max_inflight_messages: int = 32,
        max_buffered_bytes: int = 16 * 1024 * 1024,
        max_completed_messages: int = 1024,
        max_message_age_seconds: float = 30.0,
        session_id: int = 0,
        max_frame_payload: int = DEFAULT_MAX_PAYLOAD,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if (
            min(
                max_message_bytes,
                max_fragments,
                max_inflight_messages,
                max_buffered_bytes,
                max_completed_messages,
            )
            < 1
        ):
            raise ValueError("reassembly limits must be positive")
        if not 0 <= session_id <= MAX_SESSION_ID:
            raise ValueError("session_id must fit in an unsigned 64-bit integer")
        if max_fragments > MAX_FRAGMENT_COUNT:
            raise ValueError("max_fragments exceeds protocol limit")
        if max_frame_payload < _FRAGMENT_HEADER.size:
            raise ValueError("max_frame_payload is too small for fragment metadata")
        if not isfinite(max_message_age_seconds) or max_message_age_seconds <= 0:
            raise ValueError("max_message_age_seconds must be finite and positive")
        self.session_id = session_id
        self.max_message_bytes = max_message_bytes
        self.max_fragments = max_fragments
        self.max_inflight_messages = max_inflight_messages
        self.max_buffered_bytes = max_buffered_bytes
        self.max_frame_payload = max_frame_payload
        self.max_message_age_seconds = max_message_age_seconds
        self._clock = clock
        self._assemblies: dict[int, _Assembly] = {}
        self._buffered_bytes = 0
        self._completed_order: deque[int] = deque()
        self._completed_ids: set[int] = set()
        self._max_completed_messages = max_completed_messages

    @property
    def buffered_bytes(self) -> int:
        return self._buffered_bytes

    @property
    def inflight_messages(self) -> int:
        return len(self._assemblies)

    @property
    def max_completed_messages(self) -> int:
        return self._max_completed_messages

    def discard(self, message_id: int) -> bool:
        """Discard an incomplete message and release its buffered memory."""
        assembly = self._assemblies.pop(message_id, None)
        if assembly is None:
            return False
        self._buffered_bytes -= assembly.size
        return True

    def expire(self, *, now: float | None = None) -> tuple[int, ...]:
        """Remove assemblies whose age reached the configured deadline.

        now exists for deterministic tests and event-loop integrations. Normal
        callers should omit it and use the monotonic clock configured at creation.
        """
        current = self._clock() if now is None else now
        if not isfinite(current):
            raise ValueError("expiry time must be finite")
        expired = tuple(
            message_id
            for message_id, assembly in self._assemblies.items()
            if current - assembly.created_at >= self.max_message_age_seconds
        )
        for message_id in expired:
            self.discard(message_id)
        return expired

    def _remember_completed(self, message_id: int) -> None:
        self._completed_ids.add(message_id)
        self._completed_order.append(message_id)
        if len(self._completed_order) > self._max_completed_messages:
            expired = self._completed_order.popleft()
            self._completed_ids.remove(expired)

    def add(self, encoded_frame: bytes) -> tuple[int, bytes] | None:
        self.expire()
        try:
            fragment = decode_fragment(encoded_frame, max_frame_payload=self.max_frame_payload)
        except FrameError as exc:
            raise ReassemblyError(str(exc)) from exc

        if fragment.session_id != self.session_id:
            raise ReassemblyError("fragment session_id does not match receiver session")
        if fragment.count > self.max_fragments:
            raise ReassemblyError("fragment count exceeds configured maximum")
        if len(fragment.payload) > self.max_message_bytes:
            raise ReassemblyError("fragment exceeds maximum message size")
        if fragment.message_id in self._completed_ids:
            return None

        assembly = self._assemblies.get(fragment.message_id)
        is_new_assembly = assembly is None
        if is_new_assembly:
            if len(self._assemblies) >= self.max_inflight_messages:
                raise ReassemblyError("in-flight message limit reached")
            assembly = _Assembly(count=fragment.count, created_at=self._clock())
        elif assembly.count != fragment.count:
            raise ReassemblyError("fragment count changed within a message")

        existing = assembly.fragments.get(fragment.index)
        if existing is not None:
            if existing != fragment.payload:
                raise ReassemblyError("conflicting duplicate fragment")
            return None

        new_size = assembly.size + len(fragment.payload)
        if new_size > self.max_message_bytes:
            raise ReassemblyError("message exceeds configured maximum size")
        if self._buffered_bytes + len(fragment.payload) > self.max_buffered_bytes:
            raise ReassemblyError("reassembly buffer limit reached")

        # Do not reserve an in-flight slot until every resource check has passed.
        if is_new_assembly:
            self._assemblies[fragment.message_id] = assembly
        assembly.fragments[fragment.index] = fragment.payload
        assembly.size = new_size
        self._buffered_bytes += len(fragment.payload)

        if len(assembly.fragments) != assembly.count:
            return None

        message = b"".join(assembly.fragments[index] for index in range(assembly.count))
        self._buffered_bytes -= assembly.size
        del self._assemblies[fragment.message_id]
        self._remember_completed(fragment.message_id)
        return fragment.message_id, message
