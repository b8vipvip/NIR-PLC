"""Deterministic repeated-run distributions and bootstrap confidence intervals."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from math import ceil, isfinite
from statistics import fmean, median

from nir_plc.metrics import TransferMetrics


@dataclass(frozen=True, slots=True)
class SampleDistribution:
    sample_count: int
    mean: float
    median: float
    p95: float
    minimum: float
    maximum: float


@dataclass(frozen=True, slots=True)
class RepeatedRunSummary:
    run_count: int
    successful_run_count: int
    failed_run_count: int
    goodput_bps: SampleDistribution | None
    delivery_ratio: SampleDistribution | None
    attempt_success_ratio: SampleDistribution | None
    p95_latency_ms: SampleDistribution | None
    goodput_mean_ci95: tuple[float, float] | None


def _validated_samples(samples: tuple[float, ...]) -> tuple[float, ...]:
    if not samples:
        raise ValueError("samples cannot be empty")
    if any(not isfinite(value) or value < 0 for value in samples):
        raise ValueError("samples must be finite and non-negative")
    return samples


def _nearest_rank(values: tuple[float, ...], percentile: float) -> float:
    ordered = sorted(values)
    return ordered[max(1, ceil(percentile * len(ordered))) - 1]


def bootstrap_mean_confidence_interval(
    samples: tuple[float, ...],
    *,
    confidence_level: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> tuple[float, float]:
    """Return a deterministic percentile bootstrap CI for the sample mean."""
    values = _validated_samples(samples)
    if not isfinite(confidence_level) or not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be finite and in (0, 1)")
    if type(resamples) is not int or not 100 <= resamples <= 100_000:
        raise ValueError("resamples must be an integer between 100 and 100000")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if len(values) == 1:
        return values[0], values[0]

    rng = random.Random(seed)
    estimates = tuple(
        fmean(rng.choice(values) for _ in range(len(values))) for _ in range(resamples)
    )
    tail = (1.0 - confidence_level) / 2.0
    return _nearest_rank(estimates, tail), _nearest_rank(estimates, 1.0 - tail)


def summarize_samples(samples: tuple[float, ...]) -> SampleDistribution:
    """Summarize a non-empty sample with mean, median, p95, min and max."""
    values = _validated_samples(samples)
    return SampleDistribution(
        sample_count=len(values),
        mean=fmean(values),
        median=median(values),
        p95=_nearest_rank(values, 0.95),
        minimum=min(values),
        maximum=max(values),
    )


def summarize_repeated_runs(
    runs: tuple[TransferMetrics | None, ...],
    *,
    seed: int = 0,
    bootstrap_resamples: int = 2000,
) -> RepeatedRunSummary:
    """Aggregate all run slots and explicitly count failed/incomplete outcomes."""
    if not runs:
        raise ValueError("at least one run outcome is required")
    completed = tuple(run for run in runs if run is not None)
    if not completed:
        return RepeatedRunSummary(
            run_count=len(runs),
            successful_run_count=0,
            failed_run_count=len(runs),
            goodput_bps=None,
            delivery_ratio=None,
            attempt_success_ratio=None,
            p95_latency_ms=None,
            goodput_mean_ci95=None,
        )

    goodput = tuple(run.goodput_bps for run in completed)
    delivery = tuple(run.delivery_ratio for run in completed)
    success = tuple(run.attempt_success_ratio for run in completed)
    latency = tuple(
        value for run in completed if (value := run.latency_percentile_ms(95)) is not None
    )
    interval = bootstrap_mean_confidence_interval(
        goodput,
        resamples=bootstrap_resamples,
        seed=seed,
    )
    return RepeatedRunSummary(
        run_count=len(runs),
        successful_run_count=len(completed),
        failed_run_count=len(runs) - len(completed),
        goodput_bps=summarize_samples(goodput),
        delivery_ratio=summarize_samples(delivery),
        attempt_success_ratio=summarize_samples(success),
        p95_latency_ms=summarize_samples(latency) if latency else None,
        goodput_mean_ci95=interval,
    )


def summary_as_dict(summary: RepeatedRunSummary) -> dict[str, object]:
    """Convert the summary into JSON-compatible dictionaries and arrays."""
    return asdict(summary)
