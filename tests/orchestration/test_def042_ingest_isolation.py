"""Focused tests for DEF-042 test-isolation hardening of scripts/ingest_oisst_multiyear.py."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from scripts import ingest_oisst_multiyear as ingest_mod


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _build_global_oisst_nc_bytes(date_str: str = "2024-06-15") -> bytes:
    """Create minimal CF-conforming OISST-like NetCDF bytes strictly for mocked HTTP download tests."""
    lats = np.arange(5.125, 15.0, 0.25, dtype=np.float32)
    lons = np.arange(80.125, 90.0, 0.25, dtype=np.float32)
    times = pd.date_range(date_str, periods=1, freq="D")
    shape = (1, len(lats), len(lons))
    rng = np.random.default_rng(1234)
    sst = (28.5 + rng.normal(0.0, 0.3, size=shape)).astype(np.float32)
    anom = (sst - 28.0).astype(np.float32)
    err = np.full(shape, 0.25, dtype=np.float32)
    ice = np.zeros(shape, dtype=np.float32)

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst),
            "anom": (("time", "lat", "lon"), anom),
            "err": (("time", "lat", "lon"), err),
            "ice": (("time", "lat", "lon"), ice),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )
    return bytes(ds.to_netcdf())


def test_def042_ingest_rejects_omitted_and_production_paths_before_any_writes(tmp_path: Path, monkeypatch):
    """Under isolation, omitted args and production/shared paths must fail before mkdir, download, or manifest writes."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.delenv("OCEANX_STAGING_DIR", raising=False)
    monkeypatch.delenv("OCEANX_CACHE_DIR", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)

    before_hashes = _snapshot_hashes()
    prod_staging_existed = (REPO_ROOT / "data" / "staging").exists()
    safe_staging = tmp_path / "safe_staging"
    safe_cache = tmp_path / "safe_cache"

    # 1. Omitted staging_dir / cache_dir cannot silently fall back to data/staging or data/cache
    with pytest.raises(RuntimeError, match="staging_dir must be explicitly supplied"):
        ingest_mod.MultiYearIngestionEngine()
    with pytest.raises(RuntimeError, match="cache_dir must be explicitly supplied"):
        ingest_mod.MultiYearIngestionEngine(staging_dir=safe_staging)
    with pytest.raises(RuntimeError, match="staging_dir must be explicitly supplied"):
        ingest_mod.MultiYearIngestionEngine(cache_dir=safe_cache)

    # Assert safe_staging / safe_cache were NOT even created when the sibling path check failed
    assert not safe_staging.exists()
    assert not safe_cache.exists()

    # 2. Explicit shared production paths fail closed before any writes
    for bad_cache in (
        REPO_ROOT / "data" / "cache",
        REPO_ROOT / "data" / "cache" / "sub",
        REPO_ROOT / "data" / "ancillary",
        REPO_ROOT / "data" / "sources",
        REPO_ROOT / "data",
    ):
        with pytest.raises(RuntimeError, match="Fail-closed test isolation violation"):
            ingest_mod.MultiYearIngestionEngine(staging_dir=safe_staging, cache_dir=bad_cache)
        assert not safe_staging.exists()

    with pytest.raises(RuntimeError, match="Fail-closed test isolation violation"):
        ingest_mod.MultiYearIngestionEngine(
            staging_dir=REPO_ROOT / "data" / "staging",
            cache_dir=safe_cache,
        )
    assert not safe_cache.exists()
    if not prod_staging_existed:
        assert not (REPO_ROOT / "data" / "staging").exists()

    # 3. Environment vars pointing at production data/ also fail closed
    monkeypatch.setenv("OCEANX_DATA_DIR", str(REPO_ROOT / "data"))
    with pytest.raises(RuntimeError, match="Fail-closed test isolation violation"):
        ingest_mod.MultiYearIngestionEngine()

    # 4. CLI invocation without isolated dirs or pointing at data/cache exits non-zero cleanly
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    env.pop("OCEANX_DATA_DIR", None)
    env.pop("OCEANX_CACHE_DIR", None)
    env.pop("OCEANX_STAGING_DIR", None)

    for extra_args in (
        ["--limit", "1"],
        ["--staging-dir", str(safe_staging), "--cache-dir", "data/cache", "--limit", "1"],
        ["--staging-dir", "data/staging", "--cache-dir", str(safe_cache), "--limit", "1"],
    ):
        proc = subprocess.run(
            [sys.executable, "scripts/ingest_oisst_multiyear.py", *extra_args],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0
        assert "Fail-closed test isolation violation" in (proc.stderr + proc.stdout)

    assert _snapshot_hashes() == before_hashes


def test_def042_ingest_explicit_temp_paths_and_read_only_audit_work_safely(tmp_path: Path, monkeypatch):
    """Explicit temp directories execute full batch staging/cache import/manifest writes completely isolated."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    before_hashes = _snapshot_hashes()

    iso_staging = tmp_path / "iso_staging"
    iso_cache = tmp_path / "iso_cache"
    nc_bytes = _build_global_oisst_nc_bytes("2024-06-15")

    class _FakeResp:
        status_code = 200
        reason = "OK"

        def iter_content(self, chunk_size: int = 65536):
            for idx in range(0, len(nc_bytes), chunk_size):
                yield nc_bytes[idx : idx + chunk_size]

    engine = ingest_mod.MultiYearIngestionEngine(
        staging_dir=iso_staging,
        cache_dir=iso_cache,
        max_workers=1,
        delay_seconds=0.0,
    )
    monkeypatch.setattr(engine.session, "get", lambda *args, **kwargs: _FakeResp())

    batch_summary = engine.run_ingestion_batch(start_date="2024-06-15", end_date="2024-06-15")
    assert batch_summary["batch_success"] == 1
    assert batch_summary["batch_failure"] == 0
    assert (iso_staging / "ingestion_state.json").exists()
    assert (iso_cache / "oisst_bob_20240615.nc").exists()
    assert (iso_cache / "cache_manifest.json").exists()

    manifest = json.loads((iso_cache / "cache_manifest.json").read_text(encoding="utf-8"))
    assert "oisst_bob_20240615.nc" in manifest
    assert manifest["oisst_bob_20240615.nc"]["checksum_verified"] is True

    # Read-only engine (--audit-only) neither creates dirs nor allows writes
    ro_staging = tmp_path / "ro_unused_staging"
    ro_engine = ingest_mod.MultiYearIngestionEngine(
        staging_dir=ro_staging,
        cache_dir=iso_cache,
        read_only=True,
    )
    assert not ro_staging.exists()
    audit = ro_engine.audit_archive_completeness(start_date="2024-06-15", end_date="2024-06-15")
    assert audit["present_in_cache"] == 1
    with pytest.raises(RuntimeError, match="read-only"):
        ro_engine.import_staged_to_production_cache()

    assert _snapshot_hashes() == before_hashes


def test_def042_ingest_preserves_production_defaults_when_isolation_disabled(tmp_path: Path, monkeypatch):
    """When test isolation is disabled, normal production defaults and explicit path configs remain preserved."""
    monkeypatch.setattr(ingest_mod, "is_test_isolation_enforced", lambda: False)
    monkeypatch.delenv("OCEANX_STAGING_DIR", raising=False)
    monkeypatch.delenv("OCEANX_CACHE_DIR", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)

    def_staging, def_cache = ingest_mod.resolve_ingestion_paths()
    assert def_staging == Path("data/staging")
    assert def_cache == Path("data/cache")

    custom_data = tmp_path / "prod_custom"
    monkeypatch.setenv("OCEANX_DATA_DIR", str(custom_data))
    env_staging, env_cache = ingest_mod.resolve_ingestion_paths()
    assert env_staging == custom_data / "staging"
    assert env_cache == custom_data / "cache"

    explicit_s = tmp_path / "exp_s"
    explicit_c = tmp_path / "exp_c"
    res_s, res_c = ingest_mod.resolve_ingestion_paths(staging_dir=explicit_s, cache_dir=explicit_c)
    assert (res_s, res_c) == (explicit_s, explicit_c)
