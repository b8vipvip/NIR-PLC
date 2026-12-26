"""Seeded packet-level PLC impairment abstractions.

These models support repeatable software experiments. They are not calibrated
waveform, OFDM, impedance, or real-world PLC channel simulators.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from math import isfinite, pi, sin


def _probability(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite probability in [0, 1]")
    if not isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a finite probability in [0, 1]")


@dataclass(frozen=True, slots=True)
class GilbertElliottConfig:
    """Two-state Markov loss model with independent per-state erasure rates."""

    good_to_bad_probability: float = 0.02
    bad_to_good_probability: float = 0.25
    good_state_loss_probability: float = 0.001
    bad_state_loss_probability: float = 0.8
    initially_bad: bool = False

    def __post_init__(self) -> None:
        for name in (
            "good_to_bad_probability",
            "bad_to_good_probability",
            "good_state_loss_probability",
            "bad_state_loss_probability",
        ):
            _probability(name, getattr(self, name))
        if type(self.initially_bad) is not bool:
            raise ValueError("initially_bad must be a boolean")


class GilbertElliottChannel:
    """Reproducible correlated packet-erasure channel."""

    def __init__(self, config: GilbertElliottConfig | None = None, *, seed: int = 0) -> None:
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self.config = config or GilbertElliottConfig()
        self._rng = random.Random(seed)
        self._bad = self.config.initially_bad
        self.transmitted = 0
        self.dropped = 0
        self.good_state_packets = 0
        self.bad_state_packets = 0
        self.state_transitions = 0

    @property
    def state(self) -> str:
        """Current state that will be used for the next packet."""
        return "bad" if self._bad else "good"

    def transmit(self, packet: bytes) -> bytes | None:
        self.transmitted += 1
        was_bad = self._bad
        if was_bad:
            self.bad_state_packets += 1
            dropped = self._rng.random() < self.config.bad_state_loss_probability
            transition_probability = self.config.bad_to_good_probability
        else:
            self.good_state_packets += 1
            dropped = self._rng.random() < self.config.good_state_loss_probability
            transition_probability = self.config.good_to_bad_probability

        if self._rng.random() < transition_probability:
            self._bad = not self._bad
            self.state_transitions += 1
        if dropped:
            self.dropped += 1
            return None
        return packet


@dataclass(frozen=True, slots=True)
class ImpulseNoiseConfig:
    """Packet abstraction for short impulsive-noise bursts."""

    arrival_probability: float = 0.01
    duration_packets: int = 3
    drop_probability: float = 0.5
    corruption_probability: float = 0.5

    def __post_init__(self) -> None:
        _probability("arrival_probability", self.arrival_probability)
        _probability("drop_probability", self.drop_probability)
        _probability("corruption_probability", self.corruption_probability)
        if type(self.duration_packets) is not int or not 1 <= self.duration_packets <= 1_000_000:
            raise ValueError("duration_packets must be an integer in [1, 1000000]")


class ImpulseNoiseChannel:
    """Apply bounded erasure/corruption effects during seeded impulse windows."""

    def __init__(self, config: ImpulseNoiseConfig | None = None, *, seed: int = 0) -> None:
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self.config = config or ImpulseNoiseConfig()
        self._rng = random.Random(seed)
        self._remaining = 0
        self.transmitted = 0
        self.dropped = 0
        self.corrupted = 0
        self.impulse_events = 0
        self.impulse_affected_packets = 0

    @property
    def impulse_active(self) -> bool:
        return self._remaining > 0

    def transmit(self, packet: bytes) -> bytes | None:
        self.transmitted += 1
        if self._remaining == 0 and self._rng.random() < self.config.arrival_probability:
            self._remaining = self.config.duration_packets
            self.impulse_events += 1

        if self._remaining == 0:
            return packet

        self._remaining -= 1
        self.impulse_affected_packets += 1
        if self._rng.random() < self.config.drop_probability:
            self.dropped += 1
            return None
        if packet and self._rng.random() < self.config.corruption_probability:
            damaged = bytearray(packet)
            index = self._rng.randrange(len(damaged))
            damaged[index] ^= 1 << self._rng.randrange(8)
            self.corrupted += 1
            return bytes(damaged)
        return packet


@dataclass(frozen=True, slots=True)
class FrequencySelectiveConfig:
    """Band attenuation and periodic drift for packet-level outage experiments.

    Each packet supplies the set of occupied abstract band indices. A packet is
    erased if any occupied band exceeds max_supported_attenuation_db. No waveform,
    subcarrier mapping, modulation, or physical attenuation is calculated.
    """

    band_attenuation_db: tuple[float, ...]
    max_supported_attenuation_db: float
    variation_amplitude_db: float = 0.0
    variation_period_packets: int = 100

    def __post_init__(self) -> None:
        if not self.band_attenuation_db:
            raise ValueError("at least one band attenuation is required")
        for value in self.band_attenuation_db:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
            ):
                raise ValueError("band attenuation values must be finite numbers")
        for name in ("max_supported_attenuation_db", "variation_amplitude_db"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
            ):
                raise ValueError(f"{name} must be a finite number")
        if self.variation_amplitude_db < 0:
            raise ValueError("variation_amplitude_db cannot be negative")
        if type(self.variation_period_packets) is not int or self.variation_period_packets < 1:
            raise ValueError("variation_period_packets must be a positive integer")


class FrequencySelectiveChannel:
    """Deterministic time-varying per-band packet-erasure abstraction."""

    def __init__(self, config: FrequencySelectiveConfig) -> None:
        self.config = config
        self.packet_index = 0
        self.transmitted = 0
        self.dropped = 0

    def attenuation_db(self, band_index: int, *, packet_index: int | None = None) -> float:
        if type(band_index) is not int or not 0 <= band_index < len(
            self.config.band_attenuation_db
        ):
            raise ValueError("occupied band index is outside the configured band set")
        index = self.packet_index if packet_index is None else packet_index
        if type(index) is not int or index < 0:
            raise ValueError("packet_index must be a non-negative integer")
        phase = (
            2.0
            * pi
            * (index % self.config.variation_period_packets)
            / (self.config.variation_period_packets)
        )
        band_phase = phase + band_index * pi / 4.0
        return self.config.band_attenuation_db[band_index] + (
            self.config.variation_amplitude_db * sin(band_phase)
        )

    def transmit(self, packet: bytes, *, occupied_bands: tuple[int, ...]) -> bytes | None:
        if not occupied_bands:
            raise ValueError("occupied_bands cannot be empty")
        if len(set(occupied_bands)) != len(occupied_bands):
            raise ValueError("occupied_bands cannot contain duplicates")
        self.transmitted += 1
        current_index = self.packet_index
        self.packet_index += 1
        maximum = max(
            self.attenuation_db(band, packet_index=current_index) for band in occupied_bands
        )
        if maximum > self.config.max_supported_attenuation_db:
            self.dropped += 1
            return None
        return packet
