from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fountain_benchmark import run_fountain_trial

import pytest


BLOCKS = (b"alpha", b"bravo", b"charl", b"delta")


def test_clean_fountain_trial_recovers_systematic_generation() -> None:
    result = run_fountain_trial(
        BLOCKS, SimulatedChannel(seed=1), max_symbols=20, seed=9
    )
    assert result.recovered
    assert result.recovered_blocks == BLOCKS
    assert result.transmitted_symbols == len(BLOCKS)
    assert result.symbol_overhead == 1.0


def test_fountain_trial_recovers_under_seeded_packet_loss() -> None:
    result = run_fountain_trial(
        BLOCKS,
        SimulatedChannel(ChannelConfig(loss_probability=0.25), seed=44),
        max_symbols=100,
        seed=9,
    )
    assert result.recovered
    assert result.recovered_blocks == BLOCKS
    assert result.dropped_symbols > 0
    assert result.symbol_overhead >= 1.0


def test_corruption_is_rejected_and_symbol_budget_is_bounded() -> None:
    result = run_fountain_trial(
        BLOCKS,
        SimulatedChannel(ChannelConfig(corruption_probability=1.0), seed=44),
        max_symbols=7,
        seed=9,
    )
    assert not result.recovered
    assert result.transmitted_symbols == 7
    assert result.rejected_symbols == 7


def test_trial_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        run_fountain_trial((), SimulatedChannel(), max_symbols=5)
    with pytest.raises(ValueError):
        run_fountain_trial(BLOCKS, SimulatedChannel(), max_symbols=0)
