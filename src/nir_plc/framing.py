"""Versioned frame encoding with strict length and CRC validation."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

MAGIC = b"NIRP"
VERSION = 1
_HEADER = struct.Struct("!4sBBII")
_CRC = struct.Struct("!I")
DEFAULT_MAX_PAYLOAD = 65_535
MAX_SEQUENCE = (1 << 32) - 1


class FrameError(ValueError):
    """Raised when a frame is malformed or fails integrity validation."""


@dataclass(frozen=True, slots=True)
class Frame:
    sequence: int
    payload: bytes
    flags: int = 0


def encode_frame(frame: Frame, *, max_payload: int = DEFAULT_MAX_PAYLOAD) -> bytes:
    """Encode one frame. CRC32 covers the complete header and payload."""
    if not 0 <= frame.sequence <= MAX_SEQUENCE:
        raise FrameError("sequence must fit in an unsigned 32-bit integer")
    if not 0 <= frame.flags <= 0xFF:
        raise FrameError("flags must fit in an unsigned 8-bit integer")
    if len(frame.payload) > max_payload:
        raise FrameError(f"payload exceeds configured maximum ({max_payload})")

    header = _HEADER.pack(MAGIC, VERSION, frame.flags, frame.sequence, len(frame.payload))
    body = header + frame.payload
    return body + _CRC.pack(zlib.crc32(body) & 0xFFFFFFFF)


def decode_frame(data: bytes, *, max_payload: int = DEFAULT_MAX_PAYLOAD) -> Frame:
    """Decode exactly one frame; reject truncation, trailing bytes and corruption."""
    minimum_size = _HEADER.size + _CRC.size
    if len(data) < minimum_size:
        raise FrameError("frame is shorter than the minimum header and CRC")

    magic, version, flags, sequence, payload_length = _HEADER.unpack_from(data)
    if magic != MAGIC:
        raise FrameError("invalid frame magic")
    if version != VERSION:
        raise FrameError(f"unsupported frame version: {version}")
    if payload_length > max_payload:
        raise FrameError(f"payload exceeds configured maximum ({max_payload})")

    expected_size = _HEADER.size + payload_length + _CRC.size
    if len(data) != expected_size:
        raise FrameError("frame length does not match declared payload length")

    body = data[: -_CRC.size]
    (received_crc,) = _CRC.unpack_from(data, len(body))
    calculated_crc = zlib.crc32(body) & 0xFFFFFFFF
    if received_crc != calculated_crc:
        raise FrameError("CRC32 mismatch")

    payload = data[_HEADER.size : _HEADER.size + payload_length]
    return Frame(sequence=sequence, payload=payload, flags=flags)
