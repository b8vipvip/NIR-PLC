import tracemalloc

import pytest

from nir_plc.resource_measurement import measure_call


def test_measure_call_returns_result_and_python_resource_provenance() -> None:
    result, measurement = measure_call(lambda size: bytearray(size), 4096)

    assert len(result) == 4096
    assert measurement.wall_seconds > 0
    assert measurement.process_cpu_seconds >= 0
    assert measurement.peak_traced_memory_bytes >= 4096


def test_measure_call_refuses_to_interfere_with_existing_tracemalloc_session() -> None:
    tracemalloc.start()
    try:
        with pytest.raises(RuntimeError, match="another tracemalloc"):
            measure_call(lambda: None)
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


def test_measure_call_stops_tracing_when_measured_function_raises() -> None:
    def fail() -> None:
        raise RuntimeError("expected failure")

    with pytest.raises(RuntimeError, match="expected failure"):
        measure_call(fail)
    assert not tracemalloc.is_tracing()
