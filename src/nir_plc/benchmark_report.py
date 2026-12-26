"""Stable JSON representation for reproducible software benchmark results."""

from __future__ import annotations

import json
import platform
from dataclasses import asdict, dataclass
from typing import Any

from nir_plc.metrics import TransferMetrics

REPORT_VERSION = 1


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    name: str
    seed: int
    channel: dict[str, float | int]
    metrics: TransferMetrics
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("benchmark case name cannot be empty")
        if self.seed < 0:
            raise ValueError("benchmark seed cannot be negative")


def build_benchmark_report(
    cases: tuple[BenchmarkCase, ...],
    *,
    project_version: str,
    metadata: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a JSON-compatible report with environment and full metric provenance."""
    if not project_version.strip():
        raise ValueError("project_version cannot be empty")
    names = [case.name for case in cases]
    if len(names) != len(set(names)):
        raise ValueError("benchmark case names must be unique")

    rendered_cases = []
    for case in cases:
        metrics = case.metrics
        rendered_cases.append(
            {
                "name": case.name,
                "seed": case.seed,
                "channel": dict(sorted(case.channel.items())),
                "notes": case.notes,
                "metrics": {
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
                },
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
    }


def render_benchmark_report(report: dict[str, Any]) -> str:
    """Serialize a report deterministically for version control and CI artifacts."""
    if report.get("report_version") != REPORT_VERSION:
        raise ValueError("unsupported benchmark report version")
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"


def metrics_as_dict(metrics: TransferMetrics) -> dict[str, Any]:
    """Expose the raw metric dataclass fields for lightweight integrations."""
    return asdict(metrics)
