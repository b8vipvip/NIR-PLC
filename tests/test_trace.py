import pytest

from nir_plc.trace import TraceEvent, TraceReplayChannel


def test_trace_round_trip_and_replay() -> None:
    original = TraceReplayChannel(
        (
            TraceEvent(index=0, outcome="pass"),
            TraceEvent(index=1, outcome="drop"),
            TraceEvent(index=2, outcome="corrupt", byte_index=1, bit_index=2),
        )
    )
    restored = TraceReplayChannel.from_jsonl(original.to_jsonl())
    assert restored.transmit(b"abc") == b"abc"
    assert restored.transmit(b"abc") is None
    assert restored.transmit(b"abc") == b"afc"
    with pytest.raises(IndexError, match="exhausted"):
        restored.transmit(b"abc")


def test_trace_rejects_invalid_header_and_noncontiguous_indices() -> None:
    with pytest.raises(ValueError, match="header"):
        TraceReplayChannel.from_jsonl('{"trace_version":2}\n')
    with pytest.raises(ValueError, match="contiguous"):
        TraceReplayChannel.from_jsonl(
            '{"trace_version":1}\n{"index":1,"outcome":"pass"}\n'
        )


def test_trace_rejects_invalid_corruption_event() -> None:
    with pytest.raises(ValueError):
        TraceEvent(index=0, outcome="corrupt", byte_index=0, bit_index=8)
    channel = TraceReplayChannel(
        (TraceEvent(index=0, outcome="corrupt", byte_index=5, bit_index=0),)
    )
    with pytest.raises(ValueError, match="outside"):
        channel.transmit(b"x")
