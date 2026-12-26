"""Reproducible packet-erasure benchmark for pluggable FEC strategies."""

from __future__ import annotations

from dataclasses import dataclass

from nir_plc.adaptive import AdaptiveRedundancyController
from nir_plc.channel import SimulatedChannel
from nir_plc.fec import (
    MAX_GENERATION_ID,
    FecStrategy,
    XorFountainStrategy,
    decode_generation_symbol,
    encode_generation_symbol,
)
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame


@dataclass(frozen=True, slots=True)
class FountainTrialResult:
    strategy_name: str
    generation_id: int
    source_count: int
    source_bytes: int
    transmitted_symbols: int
    received_symbols: int
    dropped_symbols: int
    rejected_symbols: int
    recovered_blocks: tuple[bytes, ...] | None
    adaptive_additional_symbols: int = 0

    @property
    def recovered(self) -> bool:
        return self.recovered_blocks is not None

    @property
    def symbol_overhead(self) -> float:
        if self.source_count == 0:
            return 0.0
        return self.transmitted_symbols / self.source_count

    @property
    def symbol_redundancy(self) -> int:
        """Number of transmitted symbols beyond the source generation size."""
        return max(0, self.transmitted_symbols - self.source_count)


def run_fountain_trial(
    blocks: tuple[bytes, ...],
    channel: SimulatedChannel,
    *,
    max_symbols: int,
    seed: int = 0,
    generation_id: int = 0,
    strategy: FecStrategy | None = None,
    adaptive_controller: AdaptiveRedundancyController | None = None,
) -> FountainTrialResult:
    """Transmit FEC symbols through a packet channel under a finite symbol budget.

    The selected strategy owns symbol encoding and decoding. This runner adds
    CRC32 framing, deterministic channel impairment, and common recovery metrics.
    Erased, malformed, corrupted, or inconsistent symbols are never delivered
    to the source-block result. A finite budget reports incomplete recovery.
    """
    if not blocks:
        raise ValueError("blocks cannot be empty")
    block_size = len(blocks[0])
    if block_size == 0 or any(len(block) != block_size for block in blocks):
        raise ValueError("source blocks must have the same non-zero length")
    if max_symbols < 1:
        raise ValueError("max_symbols must be positive")
    if not 0 <= generation_id <= MAX_GENERATION_ID:
        raise ValueError("generation_id must fit in an unsigned 32-bit integer")

    selected_strategy = strategy or XorFountainStrategy()
    if not selected_strategy.name.strip():
        raise ValueError("FEC strategy name cannot be empty")
    encoder = selected_strategy.create_encoder(blocks, seed=seed)
    decoder = selected_strategy.create_decoder(
        source_count=encoder.source_count,
        block_size=encoder.block_size,
    )
    if encoder.source_count != len(blocks):
        raise ValueError("FEC encoder source_count does not match input generation")
    if decoder.source_count != encoder.source_count or decoder.block_size != encoder.block_size:
        raise ValueError("FEC decoder dimensions do not match encoder")

    systematic = iter(encoder.systematic_symbols())
    transmitted = received = dropped = rejected = 0
    adaptive_additional_symbols = 0
    symbol_budget = max_symbols
    adaptive_planned = False

    while transmitted < symbol_budget and not decoder.complete:
        try:
            symbol_payload = next(systematic)
        except StopIteration:
            if adaptive_controller is not None and not adaptive_planned:
                plan = adaptive_controller.plan(
                    source_count=encoder.source_count,
                    decoder_rank=decoder.rank,
                    observed_received=received - rejected,
                    observed_erasures=dropped + rejected,
                )
                adaptive_additional_symbols = plan.additional_symbols
                symbol_budget = min(max_symbols, transmitted + adaptive_additional_symbols)
                adaptive_planned = True
                if transmitted >= symbol_budget:
                    break
            symbol_payload = encoder.next_symbol()

        generation_payload = encode_generation_symbol(generation_id, symbol_payload)
        wire_frame = encode_frame(Frame(sequence=transmitted, payload=generation_payload))
        transmitted += 1
        candidate = channel.transmit(wire_frame)
        if candidate is None:
            dropped += 1
            continue

        received += 1
        try:
            frame = decode_frame(candidate)
            received_generation, received_symbol = decode_generation_symbol(frame.payload)
            if received_generation != generation_id:
                rejected += 1
                continue
            decoder.add(received_symbol)
        except (FrameError, ValueError):
            rejected += 1

    return FountainTrialResult(
        strategy_name=selected_strategy.name,
        generation_id=generation_id,
        source_count=encoder.source_count,
        source_bytes=sum(map(len, blocks)),
        transmitted_symbols=transmitted,
        received_symbols=received,
        dropped_symbols=dropped,
        rejected_symbols=rejected,
        recovered_blocks=decoder.recover() if decoder.complete else None,
        adaptive_additional_symbols=adaptive_additional_symbols,
    )
