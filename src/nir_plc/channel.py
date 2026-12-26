"""Deterministic software-only packet channel for protocol experiments."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ChannelConfig:
    """Packet-level impairment model; probabilities are in the inclusive range [0, 1]."""

    loss_probability: float = 0.0
    corruption_probability: float = 0.0
    burst_loss_probability: float = 0.0
    burst_length: int = 1

    def __post_init__(self) -> None:
        for name in ("loss_probability", "corruption_probability", "burst_loss_probability"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.burst_length < 1:
            raise ValueError("burst_length must be at least 1")


class SimulatedChannel:
    """Seeded packet channel with independent loss, burst loss and bit corruption.

    The model intentionally operates at packet level. It is not a substitute for a
    frequency-selective PLC channel or measurements from real modem hardware.
    """

    def __init__(self, config: ChannelConfig | None = None, *, seed: int = 0) -> None:
        self.config = config or ChannelConfig()
        self._rng = random.Random(seed)
        self._burst_remaining = 0
        self.transmitted = 0
        self.dropped = 0
        self.corrupted = 0

    def transmit(self, packet: bytes) -> bytes | None:
        """Return received bytes, or None when the packet is erased."""
        self.transmitted += 1

        if self._burst_remaining:
            self._burst_remaining -= 1
            self.dropped += 1
            return None

        if self._rng.random() < self.config.burst_loss_probability:
            self._burst_remaining = self.config.burst_length - 1
            self.dropped += 1
            return None

        if self._rng.random() < self.config.loss_probability:
            self.dropped += 1
            return None

        if packet and self._rng.random() < self.config.corruption_probability:
            damaged = bytearray(packet)
            index = self._rng.randrange(len(damaged))
            damaged[index] ^= 1 << self._rng.randrange(8)
            self.corrupted += 1
            return bytes(damaged)

        return packet
