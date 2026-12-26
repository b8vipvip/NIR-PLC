"""Seeded strategy-level regression comparing ARQ and FEC recovery."""

import pytest

from nir_plc.arq import SelectiveRepeatARQ, StopAndWaitARQ
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fec import decode_generation_symbol, encode_generation_symbol
from nir_plc.fountain_benchmark import run_fountain_trial
from nir_plc.framing import Frame, decode_frame, encode_frame
from nir_plc.trace import TraceEvent, TraceReplayChannel


def test_seeded_lossy_arq_and_fec_both_preserve_application_payloads() -> None:
    blocks = (b"alpha", b"bravo", b"charl", b"delta")

    arq_result = SelectiveRepeatARQ(window_size=4, max_retries=20).send_many(
        blocks,
        SimulatedChannel(ChannelConfig(loss_probability=0.15), seed=31),
        SimulatedChannel(ChannelConfig(loss_probability=0.05), seed=32),
    )
    fec_result = run_fountain_trial(
        blocks,
        SimulatedChannel(ChannelConfig(loss_probability=0.15), seed=31),
        max_symbols=100,
        seed=33,
    )

    assert arq_result.payloads == blocks
    assert fec_result.recovered_blocks == blocks
    assert arq_result.attempts >= len(blocks)
    assert fec_result.transmitted_symbols >= len(blocks)
    assert fec_result.recovered


class _StaleGenerationThenPassChannel:
    def __init__(self, stale_generation_id: int) -> None:
        self.stale_generation_id = stale_generation_id
        self.calls = 0

    def transmit(self, wire_frame: bytes) -> bytes:
        self.calls += 1
        if self.calls > 1:
            return wire_frame
        frame = decode_frame(wire_frame)
        _, symbol = decode_generation_symbol(frame.payload)
        return encode_frame(
            Frame(
                sequence=frame.sequence,
                payload=encode_generation_symbol(self.stale_generation_id, symbol),
            )
        )


def test_generation_symbol_envelope_round_trips_and_checks_bounds() -> None:
    first = encode_generation_symbol(17, b"symbol-a")
    second = encode_generation_symbol(18, b"symbol-b")

    assert decode_generation_symbol(first) == (17, b"symbol-a")
    assert decode_generation_symbol(second) == (18, b"symbol-b")
    with pytest.raises(ValueError, match="unsigned 32-bit"):
        encode_generation_symbol(1 << 32, b"symbol")
    with pytest.raises(ValueError, match="truncated"):
        decode_generation_symbol(b"\x00\x01")


def test_trial_rejects_stale_generation_before_decoder_delivery() -> None:
    blocks = (b"alpha",)
    result = run_fountain_trial(
        blocks,
        _StaleGenerationThenPassChannel(stale_generation_id=9),
        max_symbols=4,
        generation_id=8,
        seed=4,
    )

    assert result.generation_id == 8
    assert result.rejected_symbols == 1
    assert result.transmitted_symbols == 2
    assert result.recovered_blocks == blocks


def test_stop_and_wait_retries_same_sequence_then_wraps_unsigned_32_bit() -> None:
    channel = TraceReplayChannel(
        (
            TraceEvent(index=0, outcome="drop"),
            TraceEvent(index=1, outcome="pass"),
            TraceEvent(index=2, outcome="pass"),
        )
    )
    sender = StopAndWaitARQ(first_sequence=0xFFFFFFFF, max_retries=1)

    last_sequence = sender.send(b"last sequence", channel)
    wrapped_sequence = sender.send(b"wrapped sequence", channel)

    assert last_sequence.sequence == 0xFFFFFFFF
    assert last_sequence.attempts == 2
    assert last_sequence.retransmissions == 1
    assert wrapped_sequence.sequence == 0
    assert wrapped_sequence.attempts == 1


def test_trial_rejects_generation_id_outside_unsigned_32_bit_range() -> None:
    with pytest.raises(ValueError, match="unsigned 32-bit"):
        run_fountain_trial(
            (b"alpha",),
            SimulatedChannel(seed=1),
            max_symbols=2,
            generation_id=1 << 32,
        )
