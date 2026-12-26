import pytest

from nir_plc.arq import DeliveryError, StopAndWaitARQ
from nir_plc.channel import ChannelConfig, SimulatedChannel


def test_seeded_channel_is_reproducible() -> None:
    config = ChannelConfig(loss_probability=0.35, corruption_probability=0.2)
    first = SimulatedChannel(config, seed=1234)
    second = SimulatedChannel(config, seed=1234)
    packets = [bytes([index]) * 16 for index in range(40)]
    assert [first.transmit(packet) for packet in packets] == [
        second.transmit(packet) for packet in packets
    ]


def test_burst_loss_has_configured_consecutive_drops() -> None:
    channel = SimulatedChannel(
        ChannelConfig(burst_loss_probability=1.0, burst_length=4), seed=1
    )
    assert [channel.transmit(b"x") for _ in range(4)] == [None] * 4
    assert channel.dropped == 4


def test_arq_recovers_after_transient_losses() -> None:
    channel = SimulatedChannel(ChannelConfig(loss_probability=0.5), seed=7)
    sender = StopAndWaitARQ(max_retries=20)
    result = sender.send(b"reliable payload", channel)
    assert result.payload == b"reliable payload"
    assert result.attempts == result.retransmissions + 1
    assert result.sequence == 0


def test_arq_never_delivers_corrupt_data_and_has_bounded_retries() -> None:
    channel = SimulatedChannel(ChannelConfig(corruption_probability=1.0), seed=9)
    sender = StopAndWaitARQ(max_retries=2)
    with pytest.raises(DeliveryError, match="after 3 attempts"):
        sender.send(b"must not be delivered", channel)
    assert channel.transmitted == 3
    assert channel.corrupted == 3


def test_arq_rejects_invalid_configuration() -> None:
    with pytest.raises(ValueError):
        StopAndWaitARQ(max_retries=-1)
    with pytest.raises(ValueError):
        SimulatedChannel(ChannelConfig(burst_length=0))
