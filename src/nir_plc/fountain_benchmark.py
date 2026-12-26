"""Reproducible packet-erasure benchmark for the experimental XOR fountain code."""

from __future__ import annotations

from dataclasses import dataclass

from nir_plc.channel import SimulatedChannel
from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder
from nir_plc.framing import Frame, FrameError, decode_frame, encode_frame


@dataclass(frozen=True, slots=True)
class FountainTrialResult:
    source_count: int
    source_bytes: int
    transmitted_symbols: int
    received_symbols: int
    dropped_symbols: int
    rejected_symbols: int
    recovered_blocks: tuple[bytes, ...] | None

    @property
    def recovered(self) -> bool:
        return self.recovered_blocks is not None

    @property
    def symbol_overhead(self) -> float:
        if self.source_count == 0:
            return 0.0
        return self.transmitted_symbols / self.source_count


def run_fountain_trial(
    blocks: tuple[bytes, ...],
    channel: SimulatedChannel,
    *,
    max_symbols: int,
    seed: int = 0,
) -> FountainTrialResult:
    """Transmit systematic then rateless XOR symbols through a packet channel.

    Each symbol is framed with CRC32. Erased, malformed, corrupted, or
    inconsistent symbols are not supplied to the decoder. The symbol budget
    is finite; failure to recover within it is reported as an incomplete trial.
    """
    if not blocks:
        raise ValueError("blocks cannot be empty")
    if max_symbols < 1:
        raise ValueError("max_symbols must be positive")

    encoder = XorFountainEncoder(blocks, seed=seed)
    decoder = XorFountainDecoder(
        source_count=encoder.source_count,
        block_size=len(encoder.blocks[0]),
    )
    coefficient_bytes = (encoder.source_count + 7) // 8
    systematic = iter(encoder.systematic_symbols())
    transmitted = received = dropped = rejected = 0

    while transmitted < max_symbols and not decoder.complete:
        try:
            symbol = next(systematic)
        except StopIteration:
            symbol = encoder.next_symbol()

        symbol_payload = (
            symbol.coefficient_mask.to_bytes(coefficient_bytes, "big") + symbol.payload
        )
        wire_frame = encode_frame(Frame(sequence=transmitted, payload=symbol_payload))
        transmitted += 1
        candidate = channel.transmit(wire_frame)
        if candidate is None:
            dropped += 1
            continue

        received += 1
        try:
            frame = decode_frame(candidate)
            if len(frame.payload) != coefficient_bytes + decoder.block_size:
                raise FrameError("invalid fountain symbol payload length")
            mask = int.from_bytes(frame.payload[:coefficient_bytes], "big")
            from nir_plc.fountain import XorSymbol

            decoder.add(XorSymbol(mask, frame.payload[coefficient_bytes:]))
        except (FrameError, ValueError):
            rejected += 1

    return FountainTrialResult(
        source_count=encoder.source_count,
        source_bytes=sum(map(len, encoder.blocks)),
        transmitted_symbols=transmitted,
        received_symbols=received,
        dropped_symbols=dropped,
        rejected_symbols=rejected,
        recovered_blocks=decoder.recover() if decoder.complete else None,
    )
