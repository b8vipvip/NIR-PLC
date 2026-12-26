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
        return tuple(XorSymbol(1 << index, block) for index, block in enumerate(self.blocks))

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
            raise RuntimeError(f"generation incomplete: rank {self.rank}/{self.source_count}")
        return tuple(self._basis[index].payload for index in range(self.source_count))


    def checkpoint(self) -> dict[str, object]:
        """Return a versioned JSON-compatible snapshot of the current decoder basis."""
        return {
            "checkpoint_version": 1,
            "source_count": self.source_count,
            "block_size": self.block_size,
            "basis": [
                {
                    "pivot": pivot,
                    "coefficient_mask": symbol.coefficient_mask,
                    "payload_hex": symbol.payload.hex(),
                }
                for pivot, symbol in sorted(self._basis.items())
            ],
        }

    @classmethod
    def from_checkpoint(cls, checkpoint: object) -> XorFountainDecoder:
        """Restore a decoder from untrusted JSON data without using pickle."""
        if not isinstance(checkpoint, dict):
            raise ValueError("decoder checkpoint must be an object")
        expected_keys = {"checkpoint_version", "source_count", "block_size", "basis"}
        if set(checkpoint) != expected_keys:
            raise ValueError("decoder checkpoint has missing or unknown fields")
        version = checkpoint["checkpoint_version"]
        source_count = checkpoint["source_count"]
        block_size = checkpoint["block_size"]
        basis = checkpoint["basis"]
        if type(version) is not int or version != 1:
            raise ValueError("unsupported decoder checkpoint version")
        if type(source_count) is not int or type(block_size) is not int:
            raise ValueError("checkpoint dimensions must be integers")
        if not 1 <= source_count <= 65535 or not 1 <= block_size <= 1024 * 1024:
            raise ValueError("checkpoint dimensions exceed supported bounds")
        decoder = cls(source_count, block_size)
        if not isinstance(basis, list) or len(basis) > source_count:
            raise ValueError("checkpoint basis must be a bounded list")
        seen_pivots: set[int] = set()
        for row in basis:
            if not isinstance(row, dict) or set(row) != {
                "pivot",
                "coefficient_mask",
                "payload_hex",
            }:
                raise ValueError("checkpoint basis row has missing or unknown fields")
            pivot = row["pivot"]
            mask = row["coefficient_mask"]
            payload_hex = row["payload_hex"]
            if type(pivot) is not int or type(mask) is not int:
                raise ValueError("checkpoint pivot and mask must be integers")
            if pivot in seen_pivots or not 0 <= pivot < source_count:
                raise ValueError("checkpoint contains duplicate or invalid pivot")
            if type(payload_hex) is not str:
                raise ValueError("checkpoint payload must be hexadecimal text")
            try:
                payload = bytes.fromhex(payload_hex)
            except ValueError as exc:
                raise ValueError("checkpoint payload is not valid hexadecimal") from exc
            if len(payload) != block_size:
                raise ValueError("checkpoint payload has the wrong block size")
            if mask <= 0 or mask >> source_count or not mask & (1 << pivot):
                raise ValueError("checkpoint coefficient mask is invalid for its pivot")
            seen_pivots.add(pivot)
            if decoder.add(XorSymbol(mask, payload)) is not True:
                raise ValueError("checkpoint contains a dependent or inconsistent basis row")
            if pivot not in decoder._basis:
                raise ValueError("checkpoint pivot does not match its reduced row")
        if set(decoder._basis) != seen_pivots:
            raise ValueError("checkpoint basis is not in canonical reduced form")
        return decoder
