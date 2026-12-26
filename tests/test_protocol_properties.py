"""Deterministic generated tests for protocol framing and transport invariants."""

import random

import pytest

from nir_plc.fec import decode_generation_symbol, encode_generation_symbol
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame
from nir_plc.transport import (
    MessageReassembler,
    encode_fragment,
    fragment_message,
)


def test_seeded_frame_round_trips_cover_payload_flags_and_sequence_space() -> None:
    rng = random.Random(0x4E495250)

    for _ in range(250):
        payload = rng.randbytes(rng.randrange(0, 2049))
        frame = Frame(
            sequence=rng.randrange(0, 1 << 32),
            payload=payload,
            flags=rng.randrange(0, 256),
        )
        assert decode_frame(encode_frame(frame)) == frame


def test_seeded_single_bit_mutations_and_truncations_are_rejected() -> None:
    rng = random.Random(0xC2C32)
    original = encode_frame(Frame(sequence=0xFFFFFFFF, payload=rng.randbytes(512), flags=0xA5))

    for _ in range(80):
        mutated = bytearray(original)
        offset = rng.randrange(len(mutated))
        mutated[offset] ^= 1 << rng.randrange(8)
        with pytest.raises(FrameError):
            decode_frame(bytes(mutated))

    for cut in (0, 1, 4, 13, len(original) - 1):
        with pytest.raises(FrameError):
            decode_frame(original[:cut])


def test_seeded_fragment_permutations_and_duplicates_reassemble_exactly() -> None:
    rng = random.Random(0xF12A6)
    for case in range(40):
        payload = rng.randbytes(rng.randrange(0, 1025))
        chunk_size = rng.randrange(1, 129)
        message_id = rng.randrange(0, 1 << 32)
        session_id = rng.randrange(0, 1 << 64)
        fragments = fragment_message(
            message_id,
            payload,
            fragment_payload_size=chunk_size,
            session_id=session_id,
        )
        wire = [encode_fragment(fragment) for fragment in fragments]
        rng.shuffle(wire)

        receiver = MessageReassembler(
            session_id=session_id,
            max_message_bytes=2048,
            max_buffered_bytes=2048,
            max_fragments=2048,
        )
        completed = None
        deliveries = 0
        for encoded in wire:
            if rng.random() < 0.25:
                duplicate_result = receiver.add(encoded)
                if duplicate_result is not None:
                    completed = duplicate_result
                    deliveries += 1
            result = receiver.add(encoded)
            if result is not None:
                completed = result
                deliveries += 1

        assert completed == (message_id, payload), f"generated case {case}"
        assert deliveries == 1, f"generated case {case} delivered more than once"
        assert receiver.buffered_bytes == 0
        assert receiver.inflight_messages == 0
        assert all(receiver.add(encoded) is None for encoded in wire)


def test_seeded_generation_envelopes_round_trip_arbitrary_symbol_bytes() -> None:
    rng = random.Random(0x6E3E)
    for _ in range(100):
        generation_id = rng.randrange(0, 1 << 32)
        symbol = rng.randbytes(rng.randrange(0, 1025))
        assert decode_generation_symbol(encode_generation_symbol(generation_id, symbol)) == (
            generation_id,
            symbol,
        )
