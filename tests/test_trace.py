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
        TraceReplayChannel.from_jsonl('{"trace_version":1}\n{"index":1,"outcome":"pass"}\n')


def test_trace_rejects_invalid_corruption_event() -> None:
    with pytest.raises(ValueError):
        TraceEvent(index=0, outcome="corrupt", byte_index=0, bit_index=8)
    channel = TraceReplayChannel(
        (TraceEvent(index=0, outcome="corrupt", byte_index=5, bit_index=0),)
    )
    with pytest.raises(ValueError, match="outside"):
        channel.transmit(b"x")



def test_trace_replay_checkpoint_resumes_only_matching_trace() -> None:
    original = TraceReplayChannel(
        (
            TraceEvent(index=0, outcome="pass"),
            TraceEvent(index=1, outcome="drop"),
            TraceEvent(index=2, outcome="corrupt", byte_index=0, bit_index=1),
        )
    )
    assert original.transmit(b"abc") == b"abc"
    checkpoint = original.checkpoint()

    restored = TraceReplayChannel.from_jsonl(original.to_jsonl())
    restored.restore_checkpoint(checkpoint)
    assert restored.position == 1
    assert restored.transmit(b"abc") is None
    assert restored.transmit(b"abc") == b"\x60bc"

    different = TraceReplayChannel((TraceEvent(index=0, outcome="pass"),))
    with pytest.raises(ValueError, match="different trace"):
        different.restore_checkpoint(checkpoint)


def test_trace_checkpoint_restore_is_transactional_and_strict() -> None:
    channel = TraceReplayChannel((TraceEvent(index=0, outcome="pass"),))
    valid = channel.checkpoint()
    invalid = [
        {**valid, "unknown": 1},
        {**valid, "checkpoint_version": True},
        {**valid, "position": True},
        {**valid, "position": 2},
        {**valid, "trace_sha256": "0" * 64},
    ]

    for checkpoint in invalid:
        with pytest.raises(ValueError):
            channel.restore_checkpoint(checkpoint)
        assert channel.position == 0


@pytest.mark.parametrize(
    "content",
    [
        '{"trace_version":1,"trace_version":1}\n',
        '{"trace_version":1}\n{"index":true,"outcome":"pass"}\n',
        '{"trace_version":1}\n{"index":0,"outcome":"pass","extra":1}\n',
        '{"trace_version":1}\n{"index":0,"outcome":"corrupt","byte_index":0}\n',
        '{"trace_version":1}\n{"index":0,"outcome":"pass","byte_index":0,"bit_index":0}\n',
        '{"trace_version":1}\n{"index":0,"outcome":"pass","x":NaN}\n',
        '[]\n',
    ],
)
def test_trace_parser_rejects_duplicate_keys_non_finite_and_invalid_schema(content) -> None:
    with pytest.raises(ValueError):
        TraceReplayChannel.from_jsonl(content)


def test_trace_parser_enforces_byte_and_event_limits() -> None:
    content = (
        '{"trace_version":1}\n'
        '{"index":0,"outcome":"pass"}\n'
        '{"index":1,"outcome":"drop"}\n'
    )
    with pytest.raises(ValueError, match="byte limit"):
        TraceReplayChannel.from_jsonl(content, max_bytes=10)
    with pytest.raises(ValueError, match="event limit"):
        TraceReplayChannel.from_jsonl(content, max_events=1)
    with pytest.raises(ValueError, match="max_events"):
        TraceReplayChannel.from_jsonl(content, max_events=True)
    with pytest.raises(ValueError, match="event limit"):
        TraceReplayChannel(
            (TraceEvent(index=0, outcome="pass"), TraceEvent(index=1, outcome="drop")),
            max_events=1,
        )


def test_invalid_corruption_does_not_consume_trace_position() -> None:
    channel = TraceReplayChannel(
        (TraceEvent(index=0, outcome="corrupt", byte_index=4, bit_index=0),)
    )
    with pytest.raises(ValueError, match="outside"):
        channel.transmit(b"short")
    assert channel.position == 0
    with pytest.raises(ValueError, match="outside"):
        channel.transmit(b"short")
    assert channel.position == 0
