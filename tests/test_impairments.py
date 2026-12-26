import pytest

from nir_plc.impairments import (
    FrequencySelectiveChannel,
    FrequencySelectiveConfig,
    GilbertElliottChannel,
    GilbertElliottConfig,
    ImpulseNoiseChannel,
    ImpulseNoiseConfig,
)


def test_gilbert_elliott_channel_is_reproducible_and_tracks_state_counts() -> None:
    config = GilbertElliottConfig(
        good_to_bad_probability=0.15,
        bad_to_good_probability=0.35,
        good_state_loss_probability=0.0,
        bad_state_loss_probability=0.9,
    )
    first = GilbertElliottChannel(config, seed=2026)
    second = GilbertElliottChannel(config, seed=2026)
    packets = tuple(bytes([index % 256]) for index in range(500))

    first_outcomes = tuple(first.transmit(packet) for packet in packets)
    second_outcomes = tuple(second.transmit(packet) for packet in packets)

    assert first_outcomes == second_outcomes
    assert first.state == second.state
    assert first.dropped == second.dropped
    assert first.state_transitions == second.state_transitions
    assert first.good_state_packets + first.bad_state_packets == len(packets)
    assert first.transmitted == len(packets)


def test_gilbert_elliott_boundary_probabilities_force_state_and_loss() -> None:
    channel = GilbertElliottChannel(
        GilbertElliottConfig(
            good_to_bad_probability=1.0,
            bad_to_good_probability=0.0,
            good_state_loss_probability=0.0,
            bad_state_loss_probability=1.0,
        ),
        seed=1,
    )
    assert channel.transmit(b"first") == b"first"
    assert channel.state == "bad"
    assert channel.transmit(b"second") is None
    assert channel.dropped == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"good_to_bad_probability": -0.1},
        {"bad_to_good_probability": 1.1},
        {"good_state_loss_probability": float("nan")},
        {"initially_bad": 1},
    ],
)
def test_gilbert_elliott_rejects_invalid_configuration(kwargs) -> None:
    with pytest.raises(ValueError):
        GilbertElliottConfig(**kwargs)


def test_impulse_noise_has_a_hard_packet_duration_and_reproducible_outcomes() -> None:
    config = ImpulseNoiseConfig(
        arrival_probability=1.0,
        duration_packets=3,
        drop_probability=1.0,
        corruption_probability=0.0,
    )
    first = ImpulseNoiseChannel(config, seed=4)
    second = ImpulseNoiseChannel(config, seed=4)

    assert (
        [first.transmit(b"x") for _ in range(5)]
        == [second.transmit(b"x") for _ in range(5)]
        == [None, None, None, None, None]
    )
    assert first.impulse_events == 2
    assert first.impulse_affected_packets == 5
    assert first.dropped == 5
    assert first.impulse_active
    assert first.transmit(b"x") is None
    assert first.impulse_affected_packets == 6
    assert not first.impulse_active


def test_impulse_noise_can_corrupt_without_erasing() -> None:
    channel = ImpulseNoiseChannel(
        ImpulseNoiseConfig(
            arrival_probability=1.0,
            duration_packets=1,
            drop_probability=0.0,
            corruption_probability=1.0,
        ),
        seed=8,
    )
    received = channel.transmit(b"payload")
    assert received is not None
    assert received != b"payload"
    assert channel.corrupted == 1
    assert channel.dropped == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"arrival_probability": 2.0},
        {"duration_packets": 0},
        {"duration_packets": True},
        {"drop_probability": float("inf")},
    ],
)
def test_impulse_noise_rejects_invalid_configuration(kwargs) -> None:
    with pytest.raises(ValueError):
        ImpulseNoiseConfig(**kwargs)


def test_frequency_selectivity_depends_on_occupied_bands() -> None:
    channel = FrequencySelectiveChannel(
        FrequencySelectiveConfig(
            band_attenuation_db=(2.0, 18.0),
            max_supported_attenuation_db=10.0,
        )
    )
    assert channel.transmit(b"low", occupied_bands=(0,)) == b"low"
    assert channel.transmit(b"high", occupied_bands=(1,)) is None
    assert channel.dropped == 1


def test_frequency_response_varies_deterministically_over_packet_time() -> None:
    config = FrequencySelectiveConfig(
        band_attenuation_db=(10.0,),
        max_supported_attenuation_db=10.0,
        variation_amplitude_db=2.0,
        variation_period_packets=4,
    )
    first = FrequencySelectiveChannel(config)
    second = FrequencySelectiveChannel(config)
    first_values = tuple(first.attenuation_db(0, packet_index=i) for i in range(8))
    second_values = tuple(second.attenuation_db(0, packet_index=i) for i in range(8))

    assert first_values == second_values
    assert len(set(first_values)) > 1
    assert first_values[0] == first_values[4]


def test_frequency_channel_rejects_invalid_band_selection_and_config() -> None:
    channel = FrequencySelectiveChannel(
        FrequencySelectiveConfig((1.0,), max_supported_attenuation_db=10.0)
    )
    with pytest.raises(ValueError, match="cannot be empty"):
        channel.transmit(b"x", occupied_bands=())
    with pytest.raises(ValueError, match="outside"):
        channel.transmit(b"x", occupied_bands=(1,))
    with pytest.raises(ValueError, match="duplicates"):
        channel.transmit(b"x", occupied_bands=(0, 0))
    with pytest.raises(ValueError):
        FrequencySelectiveConfig((), max_supported_attenuation_db=1.0)
