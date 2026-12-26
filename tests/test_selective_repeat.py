import pytest

from nir_plc.arq import DeliveryError, SelectiveRepeatARQ
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.trace import TraceEvent, TraceReplayChannel


def test_windowed_arq_delivers_multiple_payloads_in_order() -> None:
    payloads = (b"one", b"two", b"three", b"four", b"five")
    sender = SelectiveRepeatARQ(window_size=3, max_retries=2)
    result = sender.send_many(
        payloads,
        SimulatedChannel(seed=1),
        SimulatedChannel(seed=2),
    )
    assert result.payloads == payloads
    assert result.attempts == len(payloads)
    assert result.retransmissions == 0
    assert result.duplicate_frames == 0


def test_windowed_arq_recovers_from_forward_and_reverse_loss() -> None:
    payloads = tuple(f"packet-{index}".encode() for index in range(12))
    sender = SelectiveRepeatARQ(window_size=4, max_retries=20)
    result = sender.send_many(
        payloads,
        SimulatedChannel(ChannelConfig(loss_probability=0.25), seed=11),
        SimulatedChannel(ChannelConfig(loss_probability=0.2), seed=22),
    )
    assert result.payloads == payloads
    assert result.retransmissions > 0
    assert result.acknowledgement_attempts >= len(payloads)


def test_lost_ack_causes_retransmission_but_not_duplicate_delivery() -> None:
    reverse = TraceReplayChannel(
        (
            TraceEvent(index=0, outcome="drop"),
            TraceEvent(index=1, outcome="pass"),
        )
    )
    result = SelectiveRepeatARQ(window_size=1, max_retries=1).send_many(
        (b"exactly once to application",),
        SimulatedChannel(seed=1),
        reverse,
    )
    assert result.payloads == (b"exactly once to application",)
    assert result.retransmissions == 1
    assert result.duplicate_frames == 1


def test_windowed_arq_has_bounded_failure_and_validates_configuration() -> None:
    sender = SelectiveRepeatARQ(window_size=2, max_retries=1)
    with pytest.raises(DeliveryError, match="unacknowledged"):
        sender.send_many(
            (b"never arrives",),
            SimulatedChannel(ChannelConfig(loss_probability=1.0), seed=1),
            SimulatedChannel(seed=2),
        )
    with pytest.raises(ValueError):
        SelectiveRepeatARQ(window_size=0)
    with pytest.raises(ValueError):
        SelectiveRepeatARQ(max_retries=-1)
