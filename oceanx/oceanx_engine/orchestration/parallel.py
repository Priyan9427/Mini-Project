"""
Parallel execution service for CPU-bound oceanographic tasks.

Manages a ProcessPoolExecutor across the application lifecycle:
- Configurable worker bounds
- Clean worker shutdown and exception propagation
- Windows spawn-safe top-level worker functions
- Benchmark comparison between sequential and parallel execution
"""

from concurrent.futures import Future, ProcessPoolExecutor, as_completed
import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional
import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level named constants
# ---------------------------------------------------------------------------
# Maximum worker processes when no explicit limit is given.
_DEFAULT_MAX_WORKERS: int = 4
# Minimum worker count — always run at least one worker.
_MIN_WORKERS: int = 1


def _worker_bootstrap_task(args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Top-level worker function for running Moving Block Bootstrap in an isolated process.
    Arguments and returns are plain NumPy/Python dict structures for Windows spawn compatibility.
    """
    from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
    from oceanx.oceanx_engine.analysis.contracts import BootstrapResult
    import pandas as pd

    y = np.array(args["y"], dtype=np.float64)
    rep_id = args["rep_id"]
    n_reps = args.get("n_replications", 200)
    seed = args.get("seed", 42)
    block_length = args.get("block_length", None)
    min_obs = args.get("min_observations", 30)

    if "timestamps" in args:
        timestamps = pd.to_datetime(args["timestamps"])
    else:
        timestamps = pd.date_range("2021-01-01", periods=len(y), freq="D")

    boot_res = run_moving_block_bootstrap(
        time_series=y,
        timestamps=timestamps,
        rep_id=rep_id,
        n_replications=n_reps,
        block_length=block_length,
        random_seed=seed,
        min_observations=min_obs,
        model_specification=args.get("model_specification", "model_a"),
    )
    return boot_res.model_dump()


def _worker_paired_task(args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Top-level worker function for paired bootstrap inference between two representations.
    """
    from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
    import pandas as pd

    y_base = np.array(args["y_base"], dtype=np.float64)
    y_alt = np.array(args["y_alt"], dtype=np.float64)
    base_id = args["base_id"]
    alt_id = args["alt_id"]
    n_reps = args.get("n_replications", 200)
    seed = args.get("seed", 42)
    block_len = args.get("block_length", None)
    min_obs = args.get("min_observations", 30)

    ts_base = pd.to_datetime(args["timestamps_base"]) if "timestamps_base" in args else pd.date_range("2021-01-01", periods=len(y_base), freq="D")
    ts_alt = pd.to_datetime(args["timestamps_alt"]) if "timestamps_alt" in args else pd.date_range("2021-01-01", periods=len(y_alt), freq="D")

    paired_res = compute_paired_trend_inference(
        series_baseline=y_base,
        timestamps_baseline=ts_base,
        series_alternative=y_alt,
        timestamps_alternative=ts_alt,
        baseline_id=base_id,
        alternative_id=alt_id,
        n_replications=n_reps,
        block_length=block_len,
        random_seed=seed,
        min_observations=min_obs,
        model_specification=args.get("model_specification", "model_a"),
    )
    return paired_res.model_dump()


class ParallelComputeService:
    """
    Managed parallel compute service providing bounded multiprocessing.
    """

    def __init__(self, max_workers: Optional[int] = None):
        cpu_count = os.cpu_count() or 1
        if max_workers is None:
            # Default bounded to min(_DEFAULT_MAX_WORKERS, cpu_count) to prevent memory saturation
            self.max_workers = max(_MIN_WORKERS, min(_DEFAULT_MAX_WORKERS, cpu_count))
        else:
            self.max_workers = max(_MIN_WORKERS, int(max_workers))

        self._executor: Optional[ProcessPoolExecutor] = None
        self._is_active = False

    def start(self) -> None:
        """Initialize the process pool executor."""
        if not self._is_active or self._executor is None:
            self._executor = ProcessPoolExecutor(max_workers=self.max_workers)
            self._is_active = True
            logger.info(f"ParallelComputeService initialized with {self.max_workers} worker processes.")

    def shutdown(self, wait: bool = True) -> None:
        """Gracefully terminate worker processes."""
        if self._executor is not None:
            self._executor.shutdown(wait=wait, cancel_futures=True)
            self._executor = None
            self._is_active = False
            logger.info("ParallelComputeService shut down cleanly.")

    def __enter__(self) -> "ParallelComputeService":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.shutdown(wait=True)

    def run_tasks_parallel(
        self,
        task_fn: Callable[[Dict[str, Any]], Dict[str, Any]],
        task_args_list: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Submit a bounded batch of tasks to the process pool and wait for all to complete.
        Exceptions raised by workers are propagated immediately.
        """
        if not self._is_active or self._executor is None:
            self.start()

        assert self._executor is not None
        futures: List[Future] = [self._executor.submit(task_fn, args) for args in task_args_list]

        results: List[Dict[str, Any]] = []
        for future in futures:
            # Re-raises worker exception if any occurred
            results.append(future.result())

        return results

    def run_tasks_sequential(
        self,
        task_fn: Callable[[Dict[str, Any]], Dict[str, Any]],
        task_args_list: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Execute tasks sequentially in the current process (for comparison or single-worker fallback).
        """
        return [task_fn(args) for args in task_args_list]


def benchmark_sequential_vs_parallel(
    n_tasks: int = 4,
    n_points: int = 1000,
    n_replications: int = 100,
    max_workers: int = 2,
) -> Dict[str, Any]:
    """
    Benchmark sequential vs parallel execution speed and verify numerical parity.
    """
    rng = np.random.default_rng(12345)
    t = np.linspace(0.0, 5.0, n_points)

    tasks: List[Dict[str, Any]] = []
    for i in range(n_tasks):
        trend_val = 0.05 + 0.01 * i
        y = 28.0 + trend_val * t + 1.2 * np.cos(2 * np.pi * t) + rng.normal(0, 0.2, n_points)
        tasks.append({
            "rep_id": f"BENCH_REP_{i}",
            "t": t.tolist(),
            "y": y.tolist(),
            "n_replications": n_replications,
            "seed": 42 + i,
            "block_length": 15,
        })

    # 1. Sequential run
    t0 = time.perf_counter()
    seq_results = [_worker_bootstrap_task(arg) for arg in tasks]
    t_seq = time.perf_counter() - t0

    # 2. Parallel run
    with ParallelComputeService(max_workers=max_workers) as service:
        t1 = time.perf_counter()
        par_results = service.run_tasks_parallel(_worker_bootstrap_task, tasks)
        t_par = time.perf_counter() - t1

    # Parity check
    max_diff = 0.0
    for s_res, p_res in zip(seq_results, par_results):
        diff = abs(s_res["trend_boot_mean"] - p_res["trend_boot_mean"])
        if diff > max_diff:
            max_diff = diff

    speedup = t_seq / max(1e-6, t_par)

    return {
        "n_tasks": n_tasks,
        "max_workers": max_workers,
        "sequential_duration_seconds": float(t_seq),
        "parallel_duration_seconds": float(t_par),
        "speedup_ratio": float(speedup),
        "max_pointwise_difference": float(max_diff),
        "numerical_parity_confirmed": bool(max_diff < 1e-6),
    }
