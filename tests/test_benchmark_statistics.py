import pytest

from nir_plc.benchmark_statistics import (
    bootstrap_mean_confidence_interval,
    summarize_repeated_runs,
    summarize_samples,
)
from nir_plc.metrics import TransferMetrics


def _metrics(delivered: int, elapsed: float, latency: tuple[float, ...]) -> TransferMetrics:
    return TransferMetrics(
        offered_bytes=1000,
        delivered_bytes=delivered,
        elapsed_seconds=elapsed,
        attempts=10,
        successful_deliveries=delivered // 100,
        latency_samples_ms=latency,
    )


def test_repeated_run_summary_reports_distributions_and_seeded_interval() -> None:
    runs = (
        _metrics(500, 4.0, (1.0, 2.0, 3.0)),
        _metrics(750, 3.0, (2.0, 4.0, 6.0)),
        _metrics(1000, 2.0, (3.0, 6.0, 9.0)),
    )
    first = summarize_repeated_runs(runs, seed=42, bootstrap_resamples=500)
    second = summarize_repeated_runs(runs, seed=42, bootstrap_resamples=500)

    assert first == second
    assert first.run_count == 3
    assert first.successful_run_count == 3
    assert first.failed_run_count == 0
    assert first.goodput_bps.sample_count == 3
    assert first.goodput_bps.minimum == 1000.0
    assert first.goodput_bps.maximum == 4000.0
    assert first.delivery_ratio.mean == 0.75
    assert first.p95_latency_ms is not None
    assert first.p95_latency_ms.maximum == 9.0
    assert first.goodput_mean_ci95[0] <= first.goodput_bps.mean
    assert first.goodput_mean_ci95[1] >= first.goodput_bps.mean


def test_bootstrap_interval_is_deterministic_and_single_sample_is_exact() -> None:
    samples = (10.0, 20.0, 30.0, 40.0)
    assert bootstrap_mean_confidence_interval(
        samples, seed=7, resamples=300
    ) == bootstrap_mean_confidence_interval(samples, seed=7, resamples=300)
    assert bootstrap_mean_confidence_interval((12.5,)) == (12.5, 12.5)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"confidence_level": 0.0},
        {"confidence_level": 1.0},
        {"confidence_level": float("nan")},
        {"resamples": 99},
        {"resamples": 100001},
        {"seed": -1},
    ],
)
def test_bootstrap_rejects_invalid_parameters(kwargs) -> None:
    with pytest.raises(ValueError):
        bootstrap_mean_confidence_interval((1.0, 2.0), **kwargs)


def test_distribution_rejects_empty_negative_and_non_finite_samples() -> None:
    with pytest.raises(ValueError):
        summarize_samples(())
    with pytest.raises(ValueError):
        summarize_samples((1.0, -1.0))
    with pytest.raises(ValueError):
        summarize_samples((1.0, float("inf")))
    with pytest.raises(ValueError):
        summarize_repeated_runs(())



def test_repeated_run_summary_counts_failed_and_incomplete_runs() -> None:
    summary = summarize_repeated_runs(
        (_metrics(900, 1.0, (1.0, 2.0)), None, _metrics(700, 2.0, (3.0, 4.0))),
        seed=9,
        bootstrap_resamples=100,
    )

    assert summary.run_count == 3
    assert summary.successful_run_count == 2
    assert summary.failed_run_count == 1
    assert summary.goodput_bps is not None


def test_all_failed_runs_are_explicit_without_fabricated_metrics() -> None:
    summary = summarize_repeated_runs((None, None))

    assert summary.run_count == 2
    assert summary.successful_run_count == 0
    assert summary.failed_run_count == 2
    assert summary.goodput_bps is None
    assert summary.goodput_mean_ci95 is None
