"""Bounded message fragmentation and reassembly over CRC-protected frames."""

from __future__ import annotations

import struct
from collections import deque
from collections.abc import Callable, Mapping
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

    def checkpoint(self) -> dict[str, object]:
        """Return a JSON-compatible snapshot preserving each assembly's remaining TTL.

        Monotonic timestamps are process-local and are deliberately not persisted.
        Expired assemblies are removed before the snapshot is produced.
        """
        now = self._clock()
        self.expire(now=now)
        assemblies: list[dict[str, object]] = []
        for message_id, assembly in sorted(self._assemblies.items()):
            age = now - assembly.created_at
            if age < 0:
                raise ValueError("reassembly clock moved backwards")
            remaining = self.max_message_age_seconds - age
            if remaining <= 0:
                continue
            assemblies.append(
                {
                    "message_id": message_id,
                    "count": assembly.count,
                    "remaining_ttl_seconds": remaining,
                    "fragments": [
                        {"index": index, "payload_hex": payload.hex()}
                        for index, payload in sorted(assembly.fragments.items())
                    ],
                }
            )
        return {
            "checkpoint_version": 1,
            "session_id": self.session_id,
            "assemblies": assemblies,
            "completed_ids": list(self._completed_order),
        }

    def restore_checkpoint(self, checkpoint: Mapping[str, object]) -> None:
        """Restore an untrusted JSON checkpoint transactionally into an empty receiver.

        Resource limits and session identity are taken from this receiver instance,
        never from the persisted data. Relative TTL is rebased onto the new monotonic
        clock so a restart cannot extend the original assembly deadline.
        """
        if self._assemblies or self._completed_order or self._buffered_bytes:
            raise ValueError("checkpoint restore requires an empty reassembler")
        if not isinstance(checkpoint, Mapping):
            raise ValueError("reassembly checkpoint must be an object")
        if set(checkpoint) != {
            "checkpoint_version",
            "session_id",
            "assemblies",
            "completed_ids",
        }:
            raise ValueError("reassembly checkpoint has unknown or missing fields")
        if (
            type(checkpoint["checkpoint_version"]) is not int
            or checkpoint["checkpoint_version"] != 1
        ):
            raise ValueError("unsupported reassembly checkpoint version")
        if type(checkpoint["session_id"]) is not int or checkpoint["session_id"] != self.session_id:
            raise ValueError("checkpoint session_id does not match receiver session")

        raw_assemblies = checkpoint["assemblies"]
        raw_completed = checkpoint["completed_ids"]
        if not isinstance(raw_assemblies, list) or not isinstance(raw_completed, list):
            raise ValueError("checkpoint assemblies and completed_ids must be arrays")
        if len(raw_assemblies) > self.max_inflight_messages:
            raise ValueError("checkpoint exceeds in-flight message limit")
        if len(raw_completed) > self._max_completed_messages:
            raise ValueError("checkpoint exceeds completed-message cache limit")

        completed_ids: list[int] = []
        for message_id in raw_completed:
            if type(message_id) is not int or not 0 <= message_id <= MAX_MESSAGE_ID:
                raise ValueError("checkpoint contains an invalid completed message ID")
            if message_id in completed_ids:
                raise ValueError("checkpoint contains duplicate completed message IDs")
            completed_ids.append(message_id)

        now = self._clock()
        if not isfinite(now):
            raise ValueError("reassembly clock must be finite")
        restored: dict[int, _Assembly] = {}
        restored_bytes = 0
        for item in raw_assemblies:
            if not isinstance(item, Mapping) or set(item) != {
                "message_id",
                "count",
                "remaining_ttl_seconds",
                "fragments",
            }:
                raise ValueError("checkpoint contains malformed assembly fields")
            message_id = item["message_id"]
            count = item["count"]
            remaining = item["remaining_ttl_seconds"]
            fragments = item["fragments"]
            if type(message_id) is not int or not 0 <= message_id <= MAX_MESSAGE_ID:
                raise ValueError("checkpoint contains an invalid message ID")
            if message_id in restored or message_id in completed_ids:
                raise ValueError("checkpoint contains duplicate or completed assembly IDs")
            if type(count) is not int or not 1 <= count <= self.max_fragments:
                raise ValueError("checkpoint fragment count exceeds configured limit")
            if (
                isinstance(remaining, bool)
                or not isinstance(remaining, (int, float))
                or not isfinite(remaining)
                or not 0 < remaining <= self.max_message_age_seconds
            ):
                raise ValueError("checkpoint remaining TTL is outside configured bounds")
            if not isinstance(fragments, list) or not 1 <= len(fragments) < count:
                raise ValueError("checkpoint fragments must describe an incomplete assembly")

            restored_fragments: dict[int, bytes] = {}
            assembly_size = 0
            for fragment in fragments:
                if not isinstance(fragment, Mapping) or set(fragment) != {
                    "index",
                    "payload_hex",
                }:
                    raise ValueError("checkpoint contains malformed fragment fields")
                index = fragment["index"]
                payload_hex = fragment["payload_hex"]
                if type(index) is not int or not 0 <= index < count:
                    raise ValueError("checkpoint fragment index is outside the message")
                if index in restored_fragments:
                    raise ValueError("checkpoint contains duplicate fragment indexes")
                if not isinstance(payload_hex, str):
                    raise ValueError("checkpoint fragment payload must be hexadecimal text")
                try:
                    payload = bytes.fromhex(payload_hex)
                except ValueError as exc:
                    raise ValueError("checkpoint fragment payload is not valid hex") from exc
                if payload.hex() != payload_hex:
                    raise ValueError("checkpoint fragment payload hex is not canonical")
                if len(payload) + _FRAGMENT_HEADER.size > self.max_frame_payload:
                    raise ValueError("checkpoint fragment exceeds configured frame payload")
                assembly_size += len(payload)
                if assembly_size > self.max_message_bytes:
                    raise ValueError("checkpoint message exceeds configured maximum size")
                restored_fragments[index] = payload

            restored_bytes += assembly_size
            if restored_bytes > self.max_buffered_bytes:
                raise ValueError("checkpoint exceeds reassembly buffer limit")
            age = self.max_message_age_seconds - float(remaining)
            restored[message_id] = _Assembly(
                count=count,
                created_at=now - age,
                fragments=restored_fragments,
                size=assembly_size,
            )

        # Commit only after every untrusted field and aggregate resource bound passed.
        self._assemblies = restored
        self._buffered_bytes = restored_bytes
        self._completed_order = deque(completed_ids)
        self._completed_ids = set(completed_ids)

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
