import json

import pytest

from nir_plc.benchmark_report import (
    BenchmarkCase,
    build_benchmark_report,
    render_benchmark_report,
)
from nir_plc.metrics import TransferMetrics


def _case(name: str, seed: int = 12) -> BenchmarkCase:
    return BenchmarkCase(
        name=name,
        seed=seed,
        channel={"loss_probability": 0.1, "burst_length": 2},
        metrics=TransferMetrics(
            offered_bytes=1000,
            delivered_bytes=900,
            elapsed_seconds=0.5,
            attempts=12,
            successful_deliveries=9,
            latency_samples_ms=(2.0, 4.0, 6.0, 8.0),
        ),
    )


def test_report_contains_environment_seed_and_application_metrics() -> None:
    report = build_benchmark_report(
        (_case("lossy-link"),),
        project_version="0.1.0",
        metadata={"scenario": "home-100-simulator"},
    )
    case = report["cases"][0]
    assert case["seed"] == 12
    assert case["metrics"]["goodput_bps"] == 14_400
    assert case["metrics"]["delivery_ratio"] == 0.9
    assert case["metrics"]["p95_latency_ms"] == 8.0
    assert report["metadata"]["scenario"] == "home-100-simulator"


def test_report_serialization_is_deterministic_and_valid_json() -> None:
    report = build_benchmark_report((_case("case-b"), _case("case-a")), project_version="0.1.0")
    first = render_benchmark_report(report)
    second = render_benchmark_report(report)
    assert first == second
    assert json.loads(first)["report_version"] == 1


def test_report_rejects_duplicate_names_and_unsupported_versions() -> None:
    with pytest.raises(ValueError, match="unique"):
        build_benchmark_report((_case("duplicate"), _case("duplicate")), project_version="0.1.0")
    with pytest.raises(ValueError, match="unsupported"):
        render_benchmark_report({"report_version": 99})


def test_case_and_report_reject_invalid_identity() -> None:
    with pytest.raises(ValueError):
        _case(" ")
    with pytest.raises(ValueError):
        BenchmarkCase("case", -1, {}, TransferMetrics(0, 0, 1, 0, 0))
    with pytest.raises(ValueError):
        build_benchmark_report((), project_version=" ")
