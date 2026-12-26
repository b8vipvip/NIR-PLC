"""Stable JSON representation for reproducible software benchmark results."""

from __future__ import annotations

import json
import platform
from dataclasses import asdict, dataclass
from typing import Any

from nir_plc.benchmark_statistics import RepeatedRunSummary, summary_as_dict
from nir_plc.metrics import TransferMetrics
from nir_plc.resource_measurement import ResourceMeasurement

REPORT_VERSION = 2


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    name: str
    seed: int
    channel: dict[str, float | int]
    metrics: TransferMetrics | None
    notes: str = ""
    resources: ResourceMeasurement | None = None
    failure_reason: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("benchmark case name cannot be empty")
        if type(self.seed) is not int or self.seed < 0:
            raise ValueError("benchmark seed must be a non-negative integer")
        if self.metrics is None and not self.failure_reason:
            raise ValueError("failed benchmark cases require a failure_reason")
        if self.metrics is not None and self.failure_reason is not None:
            raise ValueError("successful benchmark cases cannot have a failure_reason")


def build_benchmark_report(
    cases: tuple[BenchmarkCase, ...],
    *,
    project_version: str,
    metadata: dict[str, str] | None = None,
    summaries: dict[str, RepeatedRunSummary] | None = None,
) -> dict[str, Any]:
    """Build a JSON-compatible report preserving every run outcome and seed."""
    if not project_version.strip():
        raise ValueError("project_version cannot be empty")
    names = [case.name for case in cases]
    if len(names) != len(set(names)):
        raise ValueError("benchmark case names must be unique")

    summaries = summaries or {}
    if any(not name.strip() for name in summaries):
        raise ValueError("summary names cannot be empty")

    rendered_cases = []
    for case in cases:
        metrics = case.metrics
        rendered_metrics = None
        if metrics is not None:
            rendered_metrics = {
                "offered_bytes": metrics.offered_bytes,
                "delivered_bytes": metrics.delivered_bytes,
                "elapsed_seconds": metrics.elapsed_seconds,
                "goodput_bps": metrics.goodput_bps,
                "delivery_ratio": metrics.delivery_ratio,
                "attempts": metrics.attempts,
                "successful_deliveries": metrics.successful_deliveries,
                "attempt_success_ratio": metrics.attempt_success_ratio,
                "mean_latency_ms": metrics.mean_latency_ms,
                "p50_latency_ms": metrics.latency_percentile_ms(50),
                "p95_latency_ms": metrics.latency_percentile_ms(95),
                "p99_latency_ms": metrics.latency_percentile_ms(99),
            }
        rendered_cases.append(
            {
                "name": case.name,
                "seed": case.seed,
                "channel": dict(sorted(case.channel.items())),
                "notes": case.notes,
                "failure_reason": case.failure_reason,
                "resources": asdict(case.resources) if case.resources is not None else None,
                "metrics": rendered_metrics,
            }
        )

    return {
        "report_version": REPORT_VERSION,
        "project_version": project_version,
        "environment": {
            "python_version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
        },
        "metadata": dict(sorted((metadata or {}).items())),
        "cases": rendered_cases,
        "summaries": {
            name: summary_as_dict(summary) for name, summary in sorted(summaries.items())
        },
    }


def render_benchmark_report(report: dict[str, Any]) -> str:
    """Serialize a report deterministically for version control and CI artifacts."""
    if report.get("report_version") != REPORT_VERSION:
        raise ValueError("unsupported benchmark report version")
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"


def metrics_as_dict(metrics: TransferMetrics) -> dict[str, Any]:
    """Expose the raw metric dataclass fields for lightweight integrations."""
    return asdict(metrics)
