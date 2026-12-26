import pytest

from nir_plc.metrics import TransferMetrics


def test_goodput_is_based_on_delivered_application_bytes() -> None:
    metrics = TransferMetrics(
        offered_bytes=2_000,
        delivered_bytes=1_000,
        elapsed_seconds=2,
        attempts=12,
        successful_deliveries=10,
    )
    assert metrics.goodput_bps == 4_000
    assert metrics.delivery_ratio == 0.5
    assert metrics.attempt_success_ratio == pytest.approx(10 / 12)


def test_latency_nearest_rank_percentiles() -> None:
    metrics = TransferMetrics(
        offered_bytes=10,
        delivered_bytes=10,
        elapsed_seconds=1,
        attempts=1,
        successful_deliveries=1,
        latency_samples_ms=(9, 1, 5, 3, 7),
    )
    assert metrics.latency_percentile_ms(50) == 5
    assert metrics.latency_percentile_ms(99) == 9
    assert metrics.mean_latency_ms == 5


def test_metrics_reject_invalid_counters_and_percentiles() -> None:
    with pytest.raises(ValueError):
        TransferMetrics(1, 2, 1, 1, 1)
    metrics = TransferMetrics(1, 1, 1, 1, 1)
    with pytest.raises(ValueError):
        metrics.latency_percentile_ms(0)
    with pytest.raises(ValueError):
        TransferMetrics(1, 1, 0, 1, 1)
