"""Application-level metrics; never confuse PHY rate with delivered goodput."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from statistics import fmean


@dataclass(frozen=True, slots=True)
class TransferMetrics:
    offered_bytes: int
    delivered_bytes: int
    elapsed_seconds: float
    attempts: int
    successful_deliveries: int
    latency_samples_ms: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if self.offered_bytes < 0 or self.delivered_bytes < 0:
            raise ValueError("byte counters cannot be negative")
        if self.delivered_bytes > self.offered_bytes:
            raise ValueError("delivered bytes cannot exceed offered bytes")
        if self.elapsed_seconds <= 0:
            raise ValueError("elapsed_seconds must be positive")
        if self.attempts < 0 or self.successful_deliveries < 0:
            raise ValueError("attempt counters cannot be negative")
        if self.successful_deliveries > self.attempts:
            raise ValueError("successful deliveries cannot exceed attempts")
        if any(value < 0 for value in self.latency_samples_ms):
            raise ValueError("latency samples cannot be negative")

    @property
    def goodput_bps(self) -> float:
        """Delivered application payload bits per second."""
        return self.delivered_bytes * 8 / self.elapsed_seconds

    @property
    def delivery_ratio(self) -> float:
        """Delivered/offered application bytes, in [0, 1]."""
        if self.offered_bytes == 0:
            return 1.0
        return self.delivered_bytes / self.offered_bytes

    @property
    def attempt_success_ratio(self) -> float:
        if self.attempts == 0:
            return 1.0
        return self.successful_deliveries / self.attempts

    def latency_percentile_ms(self, percentile: float) -> float | None:
        """Nearest-rank percentile; None when no latency samples were collected."""
        if not 0 < percentile <= 100:
            raise ValueError("percentile must be in (0, 100]")
        if not self.latency_samples_ms:
            return None
        ordered = sorted(self.latency_samples_ms)
        rank = max(1, ceil(percentile / 100 * len(ordered)))
        return ordered[rank - 1]

    @property
    def mean_latency_ms(self) -> float | None:
        if not self.latency_samples_ms:
            return None
        return fmean(self.latency_samples_ms)
