import pytest

from nir_plc.transport import (
    Fragment,
    FrameError,
    MessageReassembler,
    ReassemblyError,
    encode_fragment,
    fragment_message,
)


def _wire_fragments(
    message_id: int, payload: bytes, chunk_size: int, *, session_id: int = 0
) -> list[bytes]:
    return [
        encode_fragment(fragment)
        for fragment in fragment_message(
            message_id, payload, fragment_payload_size=chunk_size, session_id=session_id
        )
    ]


def test_reassembles_out_of_order_fragments_and_ignores_duplicates() -> None:
    wire = _wire_fragments(17, b"the complete message", 4)
    receiver = MessageReassembler()
    assert receiver.add(wire[2]) is None
    assert receiver.add(wire[2]) is None
    assert receiver.add(wire[0]) is None
    assert receiver.add(wire[1]) is None
    assert receiver.add(wire[3]) is None
    assert receiver.add(wire[4]) == (17, b"the complete message")
    assert receiver.buffered_bytes == 0
    assert receiver.inflight_messages == 0


def test_completed_message_replay_is_suppressed() -> None:
    wire = _wire_fragments(21, b"deliver exactly once", 5)
    receiver = MessageReassembler()
    result = None
    for fragment in wire:
        result = receiver.add(fragment)
    assert result == (21, b"deliver exactly once")
    assert all(receiver.add(fragment) is None for fragment in wire)
    assert receiver.buffered_bytes == 0


def test_completed_message_cache_is_bounded() -> None:
    receiver = MessageReassembler(max_completed_messages=1)
    first = _wire_fragments(1, b"one", 8)[0]
    second = _wire_fragments(2, b"two", 8)[0]
    assert receiver.add(first) == (1, b"one")
    assert receiver.add(second) == (2, b"two")
    # The oldest ID has aged out of the bounded replay cache.
    assert receiver.add(first) == (1, b"one")


def test_empty_message_and_single_fragment_are_supported() -> None:
    empty = encode_fragment(fragment_message(1, b"", fragment_payload_size=8)[0])
    receiver = MessageReassembler()
    assert receiver.add(empty) == (1, b"")


def test_reassembly_enforces_memory_and_inflight_limits() -> None:
    receiver = MessageReassembler(
        max_message_bytes=4,
        max_buffered_bytes=4,
        max_inflight_messages=1,
    )
    first = _wire_fragments(1, b"abcdef", 3)
    second = _wire_fragments(2, b"xy", 1)
    assert receiver.add(first[0]) is None
    with pytest.raises(ReassemblyError, match="in-flight"):
        receiver.add(second[0])
    with pytest.raises(ReassemblyError, match="maximum"):
        receiver.add(first[1])
    assert receiver.discard(1)
    assert receiver.buffered_bytes == 0


def test_buffer_rejection_does_not_reserve_an_inflight_slot() -> None:
    receiver = MessageReassembler(max_buffered_bytes=1, max_inflight_messages=1)
    too_large = encode_fragment(Fragment(10, 0, 2, b"xx"))
    with pytest.raises(ReassemblyError, match="buffer limit"):
        receiver.add(too_large)
    assert receiver.inflight_messages == 0
    assert receiver.buffered_bytes == 0
    assert receiver.add(encode_fragment(Fragment(11, 0, 1, b"y"))) == (11, b"y")


def test_expired_incomplete_messages_release_memory_and_slots() -> None:
    now = [100.0]
    receiver = MessageReassembler(
        max_message_age_seconds=5.0,
        max_buffered_bytes=8,
        max_inflight_messages=1,
        clock=lambda: now[0],
    )
    first = _wire_fragments(31, b"abcdef", 3)
    second = _wire_fragments(32, b"xy", 1)
    assert receiver.add(first[0]) is None
    assert receiver.buffered_bytes == 3
    assert receiver.inflight_messages == 1

    now[0] = 104.99
    assert receiver.expire() == ()
    now[0] = 105.0
    assert receiver.expire() == (31,)
    assert receiver.buffered_bytes == 0
    assert receiver.inflight_messages == 0
    assert receiver.add(second[0]) is None


def test_add_expires_stale_messages_before_admitting_new_work() -> None:
    now = [0.0]
    receiver = MessageReassembler(
        max_message_age_seconds=2.0,
        max_inflight_messages=1,
        clock=lambda: now[0],
    )
    first = _wire_fragments(41, b"abcd", 2)
    second = _wire_fragments(42, b"xy", 1)
    assert receiver.add(first[0]) is None
    now[0] = 2.0
    assert receiver.add(second[0]) is None
    assert receiver.inflight_messages == 1
    assert receiver.buffered_bytes == 1


def test_duplicate_fragments_do_not_extend_message_deadline() -> None:
    now = [10.0]
    receiver = MessageReassembler(
        max_message_age_seconds=3.0,
        clock=lambda: now[0],
    )
    wire = _wire_fragments(51, b"abcdef", 3)
    assert receiver.add(wire[0]) is None
    now[0] = 12.0
    assert receiver.add(wire[0]) is None
    now[0] = 13.0
    assert receiver.expire() == (51,)
    assert receiver.buffered_bytes == 0


def test_expiry_rejects_non_finite_time_and_invalid_timeout() -> None:
    receiver = MessageReassembler()
    with pytest.raises(ValueError, match="finite"):
        receiver.expire(now=float("nan"))
    with pytest.raises(ValueError, match="finite and positive"):
        MessageReassembler(max_message_age_seconds=float("inf"))


def test_reassembly_rejects_conflicts_and_inconsistent_metadata() -> None:
    receiver = MessageReassembler()
    original = encode_fragment(Fragment(4, 0, 2, b"aa"))
    conflict = encode_fragment(Fragment(4, 0, 2, b"bb"))
    changed_count = encode_fragment(Fragment(4, 1, 3, b"cc"))
    assert receiver.add(original) is None
    with pytest.raises(ReassemblyError, match="conflicting"):
        receiver.add(conflict)
    with pytest.raises(ReassemblyError, match="count changed"):
        receiver.add(changed_count)


def test_fragmenter_and_reassembler_reject_invalid_bounds() -> None:
    with pytest.raises(ValueError):
        fragment_message(1, b"x", fragment_payload_size=0)
    with pytest.raises(ValueError):
        fragment_message(1 << 32, b"x", fragment_payload_size=1)
    with pytest.raises(ValueError):
        MessageReassembler(max_fragments=65536)
    with pytest.raises(ReassemblyError, match="fragment count"):
        MessageReassembler(max_fragments=1).add(encode_fragment(Fragment(9, 0, 2, b"x")))



def test_fragment_session_id_round_trips_and_isolates_replay_state() -> None:
    session_a = _wire_fragments(7, b"session A", 4, session_id=1001)
    session_b = _wire_fragments(7, b"session B", 4, session_id=2002)
    receiver_a = MessageReassembler(session_id=1001)
    receiver_b = MessageReassembler(session_id=2002)

    result_a = None
    for frame in session_a:
        result_a = receiver_a.add(frame)
    result_b = None
    for frame in session_b:
        result_b = receiver_b.add(frame)

    assert result_a == (7, b"session A")
    assert result_b == (7, b"session B")
    assert all(receiver_a.add(frame) is None for frame in session_a)
    assert all(receiver_b.add(frame) is None for frame in session_b)


def test_reassembler_rejects_foreign_session_before_reserving_state() -> None:
    foreign = _wire_fragments(8, b"foreign payload", 4, session_id=99)
    receiver = MessageReassembler(session_id=100)

    with pytest.raises(ReassemblyError, match="session_id"):
        receiver.add(foreign[0])

    assert receiver.inflight_messages == 0
    assert receiver.buffered_bytes == 0


def test_session_identifier_validates_unsigned_64_bit_bounds() -> None:
    with pytest.raises(ValueError, match="unsigned 64-bit"):
        fragment_message(1, b"x", fragment_payload_size=1, session_id=-1)
    with pytest.raises(ValueError, match="unsigned 64-bit"):
        MessageReassembler(session_id=1 << 64)
    with pytest.raises(FrameError, match="unsigned 64-bit"):
        encode_fragment(Fragment(1, 0, 1, b"x", session_id=1 << 64))
