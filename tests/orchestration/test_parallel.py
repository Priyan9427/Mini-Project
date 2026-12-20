"""
Unit tests for Parallel Execution Service and Multiprocessing Benchmarks.
"""

import pytest

from oceanx.oceanx_engine.orchestration.parallel import (
    ParallelComputeService,
    _worker_bootstrap_task,
    benchmark_sequential_vs_parallel,
)


def test_parallel_service_lifecycle():
    """Verify ParallelComputeService starts, cleans up, and handles context management."""
    service = ParallelComputeService(max_workers=2)
    assert not service._is_active
    assert service._executor is None

    service.start()
    assert service._is_active
    assert service._executor is not None

    service.shutdown(wait=True)
    assert not service._is_active
    assert service._executor is None

    # Context manager
    with ParallelComputeService(max_workers=2) as ctx_service:
        assert ctx_service._is_active
    assert not ctx_service._is_active


def _bad_test_task(args):
    """Module-level task that raises an error for Windows pickle compatibility."""
    raise ValueError("Intentional worker computation failure")


def test_worker_exception_propagation():
    """Verify that exceptions in worker processes are captured in the result dict."""
    with ParallelComputeService(max_workers=2) as service:
        results = service.run_tasks_parallel(_bad_test_task, [{"dummy": 1}], max_retries=0)
    assert len(results) == 1
    assert "Intentional worker computation failure" in results[0].get("error", "")


def test_sequential_vs_parallel_benchmark_parity():
    """
    Run benchmark_sequential_vs_parallel and verify:
    1. Both sequential and parallel runs complete successfully.
    2. Numerical outputs match bit-for-bit or within float precision (< 1e-6).
    """
    bench_res = benchmark_sequential_vs_parallel(
        n_tasks=2,
        n_points=200,
        n_replications=50,
        max_workers=2,
    )
    assert bench_res["n_tasks"] == 2
    assert bench_res["sequential_duration_seconds"] > 0
    assert bench_res["parallel_duration_seconds"] > 0
    assert bench_res["numerical_parity_confirmed"] is True
    assert bench_res["max_pointwise_difference"] < 1e-6
