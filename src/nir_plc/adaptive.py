"""Bounded deterministic repair-budget policies for experimental FEC."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True, slots=True)
class RedundancyPlan:
    source_count: int
    decoder_rank: int
    observed_received: int
    observed_erasures: int
    estimated_erasure_rate: float
    additional_symbols: int


@dataclass(frozen=True, slots=True)
class AdaptiveRedundancyController:
    """Estimate a bounded repair-symbol budget from rank deficit and erasures.

    This deliberately conservative policy is a reproducible software baseline,
    not a PHY-aware controller. It has no access to channel state beyond the
    caller-provided aggregate observations and always enforces a hard symbol cap.
    """

    safety_margin: float = 1.25
    max_erasure_rate: float = 0.95
    max_additional_symbols: int = 4096

    def __post_init__(self) -> None:
        if isinstance(self.safety_margin, bool) or not isinstance(
            self.safety_margin, (int, float)
        ):
            raise ValueError("safety_margin must be a finite number")
        if isinstance(self.max_erasure_rate, bool) or not isinstance(
            self.max_erasure_rate, (int, float)
        ):
            raise ValueError("max_erasure_rate must be a finite number")
        if not isfinite(self.safety_margin) or self.safety_margin < 1.0:
            raise ValueError("safety_margin must be finite and at least 1.0")
        if (
            not isfinite(self.max_erasure_rate)
            or not 0.0 <= self.max_erasure_rate < 1.0
        ):
            raise ValueError("max_erasure_rate must be finite and in [0, 1)")
        if type(self.max_additional_symbols) is not int or self.max_additional_symbols < 0:
            raise ValueError("max_additional_symbols must be a non-negative integer")

    def plan(
        self,
        *,
        source_count: int,
        decoder_rank: int,
        observed_received: int,
        observed_erasures: int,
    ) -> RedundancyPlan:
        """Return a deterministic repair budget; zero when the generation is complete."""
        values = (source_count, decoder_rank, observed_received, observed_erasures)
        if any(type(value) is not int for value in values):
            raise ValueError("counts and rank must be integers")
        if source_count < 1 or not 0 <= decoder_rank <= source_count:
            raise ValueError("decoder rank must be within a positive source generation")
        if observed_received < 0 or observed_erasures < 0:
            raise ValueError("observed packet counts cannot be negative")

        observed_total = observed_received + observed_erasures
        erasure_rate = observed_erasures / observed_total if observed_total else 0.0
        bounded_rate = min(erasure_rate, self.max_erasure_rate)
        deficit = source_count - decoder_rank
        if deficit == 0 or self.max_additional_symbols == 0:
            additional = 0
        else:
            expected = ceil(deficit / (1.0 - bounded_rate) * self.safety_margin)
            additional = min(expected, self.max_additional_symbols)

        return RedundancyPlan(
            source_count=source_count,
            decoder_rank=decoder_rank,
            observed_received=observed_received,
            observed_erasures=observed_erasures,
            estimated_erasure_rate=erasure_rate,
            additional_symbols=additional,
        )
