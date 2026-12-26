"""Experimental binary random-linear fountain coding primitive.

This deliberately small GF(2) implementation is for algorithm experiments and
benchmarks only. It is not RaptorQ, is not wire-compatible with a standard, and
must not be treated as a production FEC implementation.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class XorSymbol:
    """One linear equation over GF(2), with an opaque equal-length payload."""

    coefficient_mask: int
    payload: bytes


class XorFountainEncoder:
    """Generate systematic and seeded random XOR equations for one generation."""

    def __init__(self, blocks: tuple[bytes, ...], *, seed: int = 0) -> None:
        if not blocks:
            raise ValueError("a generation must contain at least one source block")
        block_size = len(blocks[0])
        if block_size == 0 or any(len(block) != block_size for block in blocks):
            raise ValueError("source blocks must have the same non-zero length")
        self.blocks = tuple(bytes(block) for block in blocks)
        self._rng = random.Random(seed)

    @property
    def source_count(self) -> int:
        return len(self.blocks)

    def systematic_symbols(self) -> tuple[XorSymbol, ...]:
        return tuple(
            XorSymbol(1 << index, block) for index, block in enumerate(self.blocks)
        )

    def next_symbol(self) -> XorSymbol:
        """Generate a non-zero random coefficient vector and its XOR payload."""
        mask = self._rng.getrandbits(self.source_count)
        while mask == 0:
            mask = self._rng.getrandbits(self.source_count)
        payload = bytearray(len(self.blocks[0]))
        for index, block in enumerate(self.blocks):
            if mask & (1 << index):
                for offset, value in enumerate(block):
                    payload[offset] ^= value
        return XorSymbol(mask, bytes(payload))


class XorFountainDecoder:
    """Incremental Gaussian-elimination decoder over GF(2)."""

    def __init__(self, source_count: int, block_size: int) -> None:
        if source_count < 1 or block_size < 1:
            raise ValueError("source_count and block_size must be positive")
        self.source_count = source_count
        self.block_size = block_size
        self._basis: dict[int, XorSymbol] = {}

    @property
    def rank(self) -> int:
        return len(self._basis)

    @property
    def complete(self) -> bool:
        return self.rank == self.source_count

    @staticmethod
    def _xor_payload(left: bytes, right: bytes) -> bytes:
        return bytes(a ^ b for a, b in zip(left, right, strict=True))

    def add(self, symbol: XorSymbol) -> bool:
        """Add a symbol; return True only when it increases matrix rank."""
        if symbol.coefficient_mask <= 0 or symbol.coefficient_mask >> self.source_count:
            raise ValueError("coefficient mask is outside this generation")
        if len(symbol.payload) != self.block_size:
            raise ValueError("symbol payload has the wrong block size")

        mask = symbol.coefficient_mask
        payload = symbol.payload
        new_pivot: int | None = None

        # Eliminate every existing pivot before choosing the highest remaining
        # column as the new pivot. Continue below a new pivot as well, so the
        # stored row is reduced against all previously known rows.
        for pivot in range(self.source_count - 1, -1, -1):
            if not (mask & (1 << pivot)):
                continue
            existing = self._basis.get(pivot)
            if existing is not None:
                mask ^= existing.coefficient_mask
                payload = self._xor_payload(payload, existing.payload)
            elif new_pivot is None:
                new_pivot = pivot

        if new_pivot is None:
            if any(payload):
                raise ValueError("inconsistent equation received")
            return False

        new_symbol = XorSymbol(mask, payload)
        # Remove the new pivot from older rows. Their own pivot columns remain
        # unchanged because the new row has no columns above new_pivot.
        for old_pivot, old in tuple(self._basis.items()):
            if old.coefficient_mask & (1 << new_pivot):
                self._basis[old_pivot] = XorSymbol(
                    old.coefficient_mask ^ mask,
                    self._xor_payload(old.payload, payload),
                )
        self._basis[new_pivot] = new_symbol
        return True

    def recover(self) -> tuple[bytes, ...]:
        if not self.complete:
            raise RuntimeError(
                f"generation incomplete: rank {self.rank}/{self.source_count}"
            )
        return tuple(self._basis[index].payload for index in range(self.source_count))
