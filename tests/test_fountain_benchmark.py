import pytest

from nir_plc.adaptive import AdaptiveRedundancyController
from nir_plc.channel import ChannelConfig, SimulatedChannel
from nir_plc.fec import XorFountainStrategy
from nir_plc.fountain_benchmark import run_fountain_trial

BLOCKS = (b"alpha", b"bravo", b"charl", b"delta")


def test_clean_fountain_trial_recovers_systematic_generation() -> None:
    result = run_fountain_trial(BLOCKS, SimulatedChannel(seed=1), max_symbols=20, seed=9)
    assert result.recovered
    assert result.recovered_blocks == BLOCKS
    assert result.transmitted_symbols == len(BLOCKS)
    assert result.symbol_overhead == 1.0
    assert result.symbol_redundancy == 0
    assert result.strategy_name == XorFountainStrategy.name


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
    with pytest.raises(ValueError, match="same non-zero length"):
        run_fountain_trial((b"a", b"bb"), SimulatedChannel(), max_symbols=2)


class _IdentityEncoder:
    def __init__(self, blocks: tuple[bytes, ...], *, seed: int) -> None:
        self._blocks = blocks
        self.source_count = len(blocks)
        self.block_size = len(blocks[0])

    def systematic_symbols(self) -> tuple[bytes, ...]:
        return self._blocks

    def next_symbol(self) -> bytes:
        raise AssertionError("identity strategy should not need repair symbols")


class _IdentityDecoder:
    def __init__(self, *, source_count: int, block_size: int) -> None:
        self.source_count = source_count
        self.block_size = block_size
        self._received: list[bytes] = []

    @property
    def rank(self) -> int:
        return len(self._received)

    @property
    def complete(self) -> bool:
        return self.rank == self.source_count

    def add(self, symbol: bytes) -> bool:
        if len(symbol) != self.block_size:
            raise ValueError("identity symbol has an invalid size")
        self._received.append(symbol)
        return True

    def recover(self) -> tuple[bytes, ...]:
        if not self.complete:
            raise RuntimeError("identity generation is incomplete")
        return tuple(self._received)


class _IdentityStrategy:
    name = "identity-test-double"

    def create_encoder(self, blocks: tuple[bytes, ...], *, seed: int) -> _IdentityEncoder:
        return _IdentityEncoder(blocks, seed=seed)

    def create_decoder(self, *, source_count: int, block_size: int) -> _IdentityDecoder:
        return _IdentityDecoder(source_count=source_count, block_size=block_size)


def test_trial_runner_accepts_a_structurally_compatible_fec_strategy() -> None:
    result = run_fountain_trial(
        BLOCKS,
        SimulatedChannel(seed=3),
        max_symbols=len(BLOCKS),
        strategy=_IdentityStrategy(),
    )

    assert result.recovered
    assert result.recovered_blocks == BLOCKS
    assert result.strategy_name == "identity-test-double"
    assert result.transmitted_symbols == len(BLOCKS)
    assert result.symbol_redundancy == 0


def test_xor_fec_strategy_exposes_wire_ready_symbol_bytes() -> None:
    strategy = XorFountainStrategy()
    encoder = strategy.create_encoder(BLOCKS, seed=11)
    decoder = strategy.create_decoder(
        source_count=encoder.source_count,
        block_size=encoder.block_size,
    )

    for symbol in encoder.systematic_symbols():
        decoder.add(symbol)

    assert decoder.complete
    assert decoder.recover() == BLOCKS



class _DropFirstTwoPackets:
    def __init__(self) -> None:
        self._calls = 0

    def transmit(self, data: bytes) -> bytes | None:
        self._calls += 1
        return None if self._calls <= 2 else data


def test_fountain_trial_uses_bounded_adaptive_repair_budget() -> None:
    controller = AdaptiveRedundancyController(
        safety_margin=1.25,
        max_erasure_rate=0.9,
        max_additional_symbols=5,
    )
    result = run_fountain_trial(
        BLOCKS,
        _DropFirstTwoPackets(),
        max_symbols=20,
        seed=17,
        adaptive_controller=controller,
    )

    assert result.adaptive_additional_symbols == 5
    assert result.transmitted_symbols <= len(BLOCKS) + 5
    assert result.transmitted_symbols > len(BLOCKS)
