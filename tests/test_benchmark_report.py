import json

import pytest

from nir_plc.benchmark_report import (
    BenchmarkCase,
    build_benchmark_report,
    render_benchmark_report,
)
from nir_plc.benchmark_statistics import summarize_repeated_runs
from nir_plc.metrics import TransferMetrics
from nir_plc.resource_measurement import ResourceMeasurement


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
    assert json.loads(first)["report_version"] == 2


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



def test_report_includes_per_run_resource_data_and_aggregate_distributions() -> None:
    case = BenchmarkCase(
        name="repeatable-case",
        seed=12,
        channel={"loss_probability": 0.1},
        metrics=_case("sample").metrics,
        resources=ResourceMeasurement(
            wall_seconds=0.25,
            process_cpu_seconds=0.2,
            peak_traced_memory_bytes=4096,
        ),
    )
    summary = summarize_repeated_runs((case.metrics, _case("sample-2", seed=13).metrics))

    report = build_benchmark_report(
        (case,),
        project_version="0.1.0",
        summaries={"repeatable-case": summary},
    )
    rendered = json.loads(render_benchmark_report(report))

    assert rendered["cases"][0]["seed"] == 12
    assert rendered["cases"][0]["resources"]["peak_traced_memory_bytes"] == 4096
    assert rendered["summaries"]["repeatable-case"]["run_count"] == 2
    assert len(rendered["summaries"]["repeatable-case"]["goodput_mean_ci95"]) == 2


def test_report_rejects_empty_summary_identity() -> None:
    summary = summarize_repeated_runs((_case("sample").metrics,))
    with pytest.raises(ValueError, match="summary names"):
        build_benchmark_report(
            (_case("present"),),
            project_version="0.1.0",
            summaries={" ": summary},
        )



def test_report_preserves_failed_run_seed_config_and_reason() -> None:
    failed = BenchmarkCase(
        name="lossy-seed-13",
        seed=13,
        channel={"loss_probability": 0.9},
        metrics=None,
        failure_reason="symbol budget exhausted before full recovery",
    )
    report = build_benchmark_report((failed,), project_version="0.1.0")
    rendered = json.loads(render_benchmark_report(report))

    assert rendered["cases"][0]["seed"] == 13
    assert rendered["cases"][0]["channel"]["loss_probability"] == 0.9
    assert rendered["cases"][0]["metrics"] is None
    assert "budget exhausted" in rendered["cases"][0]["failure_reason"]
