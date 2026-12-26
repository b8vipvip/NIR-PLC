"""Structural contracts and adapters for experimental FEC strategies."""

from __future__ import annotations

import struct
from typing import Protocol

from nir_plc.fountain import XorFountainDecoder, XorFountainEncoder, XorSymbol

FEC_GENERATION_HEADER = struct.Struct("!I")
MAX_GENERATION_ID = 0xFFFFFFFF


def encode_generation_symbol(generation_id: int, symbol: bytes) -> bytes:
    """Prefix an opaque FEC symbol with its unsigned 32-bit generation ID."""
    if not 0 <= generation_id <= MAX_GENERATION_ID:
        raise ValueError("generation_id must fit in an unsigned 32-bit integer")
    return FEC_GENERATION_HEADER.pack(generation_id) + symbol


def decode_generation_symbol(data: bytes) -> tuple[int, bytes]:
    """Extract a generation ID and opaque symbol, rejecting truncated metadata."""
    if len(data) < FEC_GENERATION_HEADER.size:
        raise ValueError("FEC generation metadata is truncated")
    generation_id = FEC_GENERATION_HEADER.unpack_from(data)[0]
    return generation_id, data[FEC_GENERATION_HEADER.size :]


class FecEncoder(Protocol):
    """Produce opaque, wire-ready symbols for one source generation."""

    @property
    def source_count(self) -> int: ...

    @property
    def block_size(self) -> int: ...

    def systematic_symbols(self) -> tuple[bytes, ...]: ...

    def next_symbol(self) -> bytes: ...


class FecDecoder(Protocol):
    """Incrementally consume wire-ready symbols and recover source blocks."""

    @property
    def source_count(self) -> int: ...

    @property
    def block_size(self) -> int: ...

    @property
    def rank(self) -> int: ...

    @property
    def complete(self) -> bool: ...

    def add(self, symbol: bytes) -> bool: ...

    def recover(self) -> tuple[bytes, ...]: ...


class FecStrategy(Protocol):
    """Factory contract separating a FEC algorithm from trial orchestration."""

    @property
    def name(self) -> str: ...

    def create_encoder(self, blocks: tuple[bytes, ...], *, seed: int) -> FecEncoder: ...

    def create_decoder(self, *, source_count: int, block_size: int) -> FecDecoder: ...


class _XorEncoderAdapter:
    def __init__(self, blocks: tuple[bytes, ...], *, seed: int) -> None:
        self._encoder = XorFountainEncoder(blocks, seed=seed)
        self._coefficient_bytes = (self._encoder.source_count + 7) // 8

    @property
    def source_count(self) -> int:
        return self._encoder.source_count

    @property
    def block_size(self) -> int:
        return len(self._encoder.blocks[0])

    def _encode(self, symbol: XorSymbol) -> bytes:
        return symbol.coefficient_mask.to_bytes(self._coefficient_bytes, "big") + symbol.payload

    def systematic_symbols(self) -> tuple[bytes, ...]:
        return tuple(self._encode(symbol) for symbol in self._encoder.systematic_symbols())

    def next_symbol(self) -> bytes:
        return self._encode(self._encoder.next_symbol())


class _XorDecoderAdapter:
    def __init__(self, *, source_count: int, block_size: int) -> None:
        self._decoder = XorFountainDecoder(source_count, block_size)
        self._coefficient_bytes = (source_count + 7) // 8
        self._block_size = block_size

    @property
    def source_count(self) -> int:
        return self._decoder.source_count

    @property
    def block_size(self) -> int:
        return self._decoder.block_size

    @property
    def rank(self) -> int:
        return self._decoder.rank

    @property
    def complete(self) -> bool:
        return self._decoder.complete

    def add(self, symbol: bytes) -> bool:
        expected_size = self._coefficient_bytes + self._block_size
        if len(symbol) != expected_size:
            raise ValueError("invalid XOR fountain symbol length")
        mask = int.from_bytes(symbol[: self._coefficient_bytes], "big")
        return self._decoder.add(XorSymbol(mask, symbol[self._coefficient_bytes :]))

    def recover(self) -> tuple[bytes, ...]:
        return self._decoder.recover()


class XorFountainStrategy:
    """Adapter exposing the experimental GF(2) fountain code via FEC contracts."""

    name = "xor-gf2-random-linear"

    def create_encoder(self, blocks: tuple[bytes, ...], *, seed: int) -> FecEncoder:
        return _XorEncoderAdapter(blocks, seed=seed)

    def create_decoder(self, *, source_count: int, block_size: int) -> FecDecoder:
        return _XorDecoderAdapter(source_count=source_count, block_size=block_size)



class SoftInformationDecoder(Protocol):
    """Optional decoder capability that consumes receiver soft information.

    Implementations must explicitly advertise support. The protocol does not
    prescribe an LLR format or claim that a given modem exposes such information.
    """

    @property
    def supports_soft_combining(self) -> bool: ...

    def add_soft_information(self, observation: bytes) -> bool: ...


class BoundedSoftCombiner:
    """Capability-gated adapter that forwards bounded incremental observations."""

    def __init__(
        self,
        decoder: SoftInformationDecoder,
        *,
        max_observations: int,
        max_observation_bytes: int,
    ) -> None:
        self._decoder = decoder
        self.max_observations = max_observations
        self.max_observation_bytes = max_observation_bytes
        self.observations_forwarded = 0
        self.bytes_forwarded = 0

    @property
    def remaining_observations(self) -> int:
        return self.max_observations - self.observations_forwarded

    def add(self, observation: bytes) -> bool:
        if not isinstance(observation, bytes) or not observation:
            raise ValueError("soft observation must be non-empty bytes")
        if len(observation) > self.max_observation_bytes:
            raise ValueError("soft observation exceeds configured byte limit")
        if self.remaining_observations == 0:
            return False
        accepted = self._decoder.add_soft_information(observation)
        self.observations_forwarded += 1
        self.bytes_forwarded += len(observation)
        return accepted


def create_soft_combiner(
    decoder: object,
    *,
    max_observations: int,
    max_observation_bytes: int = 65536,
) -> BoundedSoftCombiner | None:
    """Return a bounded adapter only when the decoder explicitly supports it."""
    if type(max_observations) is not int or not 1 <= max_observations <= 1_000_000:
        raise ValueError("max_observations must be an integer in [1, 1000000]")
    if type(max_observation_bytes) is not int or not 1 <= max_observation_bytes <= 16 * 1024 * 1024:
        raise ValueError("max_observation_bytes must be an integer in [1, 16777216]")
    if getattr(decoder, "supports_soft_combining", False) is not True:
        return None
    if not callable(getattr(decoder, "add_soft_information", None)):
        return None
    return BoundedSoftCombiner(
        decoder,  # type: ignore[arg-type]
        max_observations=max_observations,
        max_observation_bytes=max_observation_bytes,
    )
