"""Seeded strategy-level regression comparing ARQ and FEC recovery."""

from nir_plc.arq import SelectiveRepeatARQ
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fountain_benchmark import run_fountain_trial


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
