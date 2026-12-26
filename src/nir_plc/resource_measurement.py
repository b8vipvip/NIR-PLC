"""Local software resource measurements for reproducible benchmark runs."""

from __future__ import annotations

import time
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class ResourceMeasurement:
    wall_seconds: float
    process_cpu_seconds: float
    peak_traced_memory_bytes: int


def measure_call(
    function: Callable[..., T],
    *args: Any,
    **kwargs: Any,
) -> tuple[T, ResourceMeasurement]:
    """Measure one call's wall/CPU time and Python traced peak memory.

    This helper starts and stops tracemalloc itself. It refuses to interfere with
    an existing process-wide tracing session. The memory value is Python traced
    allocations, not RSS, native-library memory, or total system memory.
    """
    if tracemalloc.is_tracing():
        raise RuntimeError("cannot measure while another tracemalloc session is active")

    tracemalloc.start()
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    try:
        result = function(*args, **kwargs)
        wall_seconds = time.perf_counter() - wall_start
        process_cpu_seconds = time.process_time() - cpu_start
        _, peak_memory = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    return result, ResourceMeasurement(
        wall_seconds=wall_seconds,
        process_cpu_seconds=process_cpu_seconds,
        peak_traced_memory_bytes=peak_memory,
    )
