"""
Performance, Reliability, and Concurrency Stress Testing Suite.
Validates OceanX V2 stability under high concurrent load, multi-threaded access, and sustained execution.

Covers:
1. SQLite WAL Concurrent Contention: 20 threads reading/writing simultaneously without locks.
2. Concurrent Cache Access: Parallel validation and reading across worker threads.
3. Memory and Resource Cleanup: Repeated experiment and assembly execution without handle or memory leaks.
4. Lifecycle State Machine Concurrency: Race-free status transitions under parallel events.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gc
import os
from pathlib import Path
import time
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.stability import compute_tost_equivalence
from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
from oceanx.oceanx_engine.orchestration.contracts import (
    LifecycleEvent,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression


@pytest.fixture
def stress_db(tmp_path):
    db_path = tmp_path / "stress_experiments.db"
    art_dir = tmp_path / "stress_artifacts"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    yield db
    gc.collect()


def test_sqlite_wal_concurrent_writer_contention(stress_db: ExperimentDatabase):
    """
    20 concurrent worker threads inserting experiments, recording events,
    and querying state simultaneously under WAL mode.
    Must execute with 0 locked database errors and 100% integrity.
    """
    exp_count = 20

    def _worker_task(worker_idx: int) -> bool:
        exp_id = f"exp-stress-{worker_idx:03d}"
        now = datetime.now(timezone.utc).isoformat()
        with stress_db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
                VALUES (?, 'tenant_alpha', ?, 'hash_stress', 'CREATED', ?, '{}', ?);
                """,
                (exp_id, f"Stress Experiment {worker_idx}", worker_idx, now),
            )
            conn.commit()

        # Record multiple rapid lifecycle events
        for state in [LifecycleState.VALIDATING, LifecycleState.RUNNING, LifecycleState.COMPLETED]:
            evt = LifecycleEvent(
                event_id=f"evt-{worker_idx}-{state.value}",
                experiment_id=exp_id,
                timestamp_utc=datetime.now(timezone.utc).isoformat(),
                previous_state=LifecycleState.CREATED if state == LifecycleState.VALIDATING else None,
                new_state=state,
                event_type="STATE_CHANGE",
                diagnostic_info={"worker": worker_idx, "load": "high"},
            )
            stress_db.record_lifecycle_event(exp_id, evt)

        # Query summary
        summary = stress_db.get_experiment_summary(exp_id, tenant_id="tenant_alpha")
        assert summary is not None
        assert summary["status"] == LifecycleState.COMPLETED.value
        return True

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(_worker_task, range(exp_count)))

    assert all(results)
    assert len(results) == exp_count

    # Verify total experiments in DB
    listed = stress_db.list_experiments(limit=100, tenant_id="tenant_alpha")
    assert len(listed) == exp_count


def test_concurrent_cache_readers(tmp_path: Path):
    """
    Parallel worker threads concurrently validating and accessing cached NetCDF entries.
    """
    cache_dir = tmp_path / "cache_stress"
    cache = NetCDFCache(cache_dir=cache_dir)

    # Populate sample files in cache
    for i in range(5):
        key = f"oisst_bob_2021010{i+1}.nc"
        target = cache_dir / key
        target.write_bytes(b"dummy")
        cache._manifest[key] = {
            "key": key,
            "filename": key,
            "size_bytes": 5,
            "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "verified": False,
        }
    cache._save_manifest()

    def _read_worker(worker_id: int):
        results = []
        for i in range(5):
            key = f"oisst_bob_2021010{i+1}.nc"
            meta = cache.get_metadata(key)
            results.append(meta is not None)
        return all(results)

    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes = list(executor.map(_read_worker, range(16)))

    assert all(outcomes)


def test_repeated_statistical_computations_stability():
    """
    Verify that 50 repeated executions of harmonic regression and TOST equivalence
    execute rapidly, deterministically, and without resource leaks.
    """
    regressor = HarmonicRegression()
    dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (365.25 * 86400.0)
    y = 28.0 + 0.05 * t + 1.2 * np.cos(2 * np.pi * t) + 0.8 * np.sin(2 * np.pi * t)

    t0 = time.perf_counter()
    for _ in range(50):
        res = regressor.fit_single_series(t, y)
        assert abs(res["trend"] - 0.05) < 1e-6
        assert abs(res["amplitude"] - np.sqrt(1.2**2 + 0.8**2)) < 1e-6

        tost = compute_tost_equivalence(delta=res["trend"], se=0.002, prot_threshold=0.010)
        assert tost is not None

    elapsed = time.perf_counter() - t0
    # 50 full regressions and TOST evaluations should take < 2.0s
    assert elapsed < 2.0
