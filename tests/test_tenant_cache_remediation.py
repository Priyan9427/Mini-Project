"""
Tenant Isolation & NetCDF Cache Concurrency Remediation Regression Tests (P0).

Part 1: ARGO / RAMA cross-tenant raw cache isolation, legacy cache safety,
        path traversal rejection, and manifest ownership enforcement.
Part 2: NetCDF cache manifest thread + process concurrency, failure recovery,
        atomic writes, and no lost updates.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import json
import multiprocessing
from pathlib import Path
from typing import Dict, List
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.routes import sources as src_routes
from oceanx.api.services.multisource_service import MultisourceService
from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    MultisourceCache,
    MultisourceSecurityError,
    compute_sha256_bytes,
    sanitize_cache_key,
    validate_multisource_tenant_id,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def _build_argo_nc_bytes(tmp_path: Path, name: str = "argo_mock.nc", temp_val: float = 28.4) -> bytes:
    p = tmp_path / name
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2907777"])),
            "cycle_number": (("profile",), np.array([5])),
            "time": (("profile",), np.array(["2024-01-10T06:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.125])),
            "longitude": (("profile",), np.array([85.125])),
            "position_qc": (("profile",), np.array(["1"])),
            "data_mode": (("profile",), np.array(["D"])),
            "rowSize": (("profile",), np.array([2])),
            "pres": (("obs",), np.array([3.0, 50.0])),
            "temp": (("obs",), np.array([temp_val, 24.0])),
            "temp_qc": (("obs",), np.array(["1", "1"])),
            "pres_adjusted": (("obs",), np.array([3.0, 50.0])),
            "temp_adjusted": (("obs",), np.array([temp_val + 0.05, 24.05])),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1"])),
        }
    )
    ds.to_netcdf(p)
    data = p.read_bytes()
    p.unlink()
    return data


def _build_rama_nc_bytes(tmp_path: Path, name: str = "rama_mock.nc", temp_val: float = 28.1) -> bytes:
    p = tmp_path / name
    ds = xr.Dataset(
        data_vars={
            "TEMP": (("obs",), np.array([temp_val, temp_val + 0.1])),
            "TEMP_QC": (("obs",), np.array(["1", "1"])),
            "depth": (("obs",), np.array([1.0, 1.0])),
            "time": (("obs",), pd.date_range("2024-01-10", periods=2, freq="D").to_numpy()),
            "site_code": ((), "boboa_iso"),
            "latitude": ((), 15.0),
            "longitude": ((), 90.0),
        },
        coords={"obs": [0, 1]},
    )
    ds.to_netcdf(p)
    data = p.read_bytes()
    p.unlink()
    return data


class _MockStreamingResponse:
    def __init__(self, payload: bytes, url: str):
        self.status_code = 200
        self.url = url
        self.headers = {}
        self.text = ""
        self._payload = payload

    def iter_content(self, chunk_size: int = 65536):
        yield self._payload

    def close(self):
        pass


def _mp_cache_save_worker(args: tuple[str, str, int]) -> str:
    """Top-level picklable worker for spawn multiprocessing cache concurrency test."""
    cache_dir_str, key, day_offset = args
    cache = NetCDFCache(cache_dir=Path(cache_dir_str))
    ds = create_synthetic_oisst_dataset(start_date=f"2021-01-{1 + day_offset:02d}", num_days=1)
    cache.atomic_save_dataset(key, ds, source_url=f"https://example.org/{key}")
    return key


# ---------------------------------------------------------------------------
# PART 1: ARGO / RAMA Cross-Tenant Raw Cache Isolation Tests
# ---------------------------------------------------------------------------


def test_argo_and_rama_remote_cache_isolated_per_tenant_with_same_tenant_reuse(tmp_path: Path, monkeypatch) -> None:
    """
    1. Tenant A ingests ARGO & RAMA (remote download).
    2. Tenant B requests the identical parameters -> must NOT hit Tenant A's cache; fetches own isolated copy.
    3. Repeating for Tenant A reuses Tenant A's cache (download count stays 1 per tenant).
    4. Cross-tenant raw cache reads are denied.
    """
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    sources_dir = tmp_path / "sources"
    data_dir = tmp_path / "data"
    argo_payload_a = _build_argo_nc_bytes(tmp_path, "argo_a.nc", temp_val=28.2)
    argo_payload_b = _build_argo_nc_bytes(tmp_path, "argo_b.nc", temp_val=29.1)
    rama_payload_a = _build_rama_nc_bytes(tmp_path, "rama_a.nc", temp_val=27.5)
    rama_payload_b = _build_rama_nc_bytes(tmp_path, "rama_b.nc", temp_val=28.9)

    fetch_log: List[tuple[str, str]] = []

    def _mock_build_session(self: MultisourceCache):
        sess = MagicMock()

        def _get(url: str, **kwargs):
            tid = self.tenant_id or "none"
            fetch_log.append((tid, url))
            if "ArgoFloats" in url:
                payload = argo_payload_a if tid == "tenant_a" else argo_payload_b
            else:
                payload = rama_payload_a if tid == "tenant_a" else rama_payload_b
            return _MockStreamingResponse(payload, url)

        sess.get.side_effect = _get
        return sess

    monkeypatch.setattr(MultisourceCache, "_build_session", _mock_build_session)

    svc = MultisourceService(data_dir=data_dir, sources_dir=sources_dir)

    # Tenant A ingests ARGO -> fetched once, stored strictly under tenants/tenant_a/argo
    rec_a1 = svc.ingest_argo(mode="ifremer", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_a")
    assert any("cache_hit=False" in n for n in rec_a1.provenance.notes)
    argo_dir_a = sources_dir / "tenants" / "tenant_a" / "argo"
    assert argo_dir_a.exists() and list(argo_dir_a.glob("*.nc"))
    assert not list((sources_dir / "argo").glob("*.nc")) if (sources_dir / "argo").exists() else True

    # Tenant A repeats request -> cache hit (no second network download)
    rec_a2 = svc.ingest_argo(mode="ifremer", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_a")
    assert any("cache_hit=True" in n for n in rec_a2.provenance.notes)

    # Tenant B requests identical ARGO window -> MUST NOT reuse Tenant A's file; downloads its own isolated copy
    rec_b1 = svc.ingest_argo(mode="ifremer", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_b")
    assert any("cache_hit=False" in n for n in rec_b1.provenance.notes)
    argo_dir_b = sources_dir / "tenants" / "tenant_b" / "argo"
    assert argo_dir_b.exists() and list(argo_dir_b.glob("*.nc"))

    # Verify Tenant B cannot pass its identity to Tenant A's MultisourceCache directly
    cache_a = svc._get_tenant_argo_ingestor("tenant_a").cache
    cached_key_a = next(p.name for p in argo_dir_a.glob("*.nc"))
    with pytest.raises(MultisourceSecurityError, match="Cross-tenant"):
        cache_a.get_cached_file(cached_key_a, tenant_id="tenant_b")

    # Tenant B cannot ingest Tenant A's raw cached file via mode="local"
    with pytest.raises(MultisourceSecurityError, match="Cross-tenant"):
        svc.ingest_argo(
            mode="local",
            local_files=[str(argo_dir_a / cached_key_a)],
            tenant_id="tenant_b",
        )

    # RAMA: Tenant A ingest, Tenant A reuse, Tenant B isolated download + cross-tenant block
    r_a1 = svc.ingest_rama(feed="pmel_rama_hourly", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_a")
    r_a2 = svc.ingest_rama(feed="pmel_rama_hourly", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_a")
    r_b1 = svc.ingest_rama(feed="pmel_rama_hourly", start_date="2024-01-01", end_date="2024-01-15", tenant_id="tenant_b")
    assert any("cache_hit=False" in n for n in r_a1.provenance.notes)
    assert any("cache_hit=True" in n for n in r_a2.provenance.notes)
    assert any("cache_hit=False" in n for n in r_b1.provenance.notes)

    rama_dir_a = sources_dir / "tenants" / "tenant_a" / "rama"
    rama_key_a = next(p.name for p in rama_dir_a.glob("*.nc"))
    with pytest.raises(MultisourceSecurityError, match="Cross-tenant"):
        svc.ingest_rama(feed="local", local_files=[str(rama_dir_a / rama_key_a)], tenant_id="tenant_b")

    # Fetch counts: exactly 1 ARGO + 1 RAMA fetch per tenant = 4 fetches total
    assert len([x for x in fetch_log if x[0] == "tenant_a"]) == 2
    assert len([x for x in fetch_log if x[0] == "tenant_b"]) == 2


def test_cross_tenant_api_rejection_legacy_shared_exclusion_and_tampering(tmp_path: Path, monkeypatch) -> None:
    """
    Verify:
    - API HTTP 422 when Tenant B tries to read Tenant A's raw cached file or path traversal
    - Missing / traversal tenant IDs fail closed
    - Legacy shared files in sources/argo/source_cache_manifest.json are never exposed
    - Manipulated manifest ownership metadata cannot bypass cache isolation
    """
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    data_dir = tmp_path / "data"
    sources_dir = tmp_path / "sources"
    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_SOURCES_DIR", str(sources_dir))
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "exp.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "art"))
    monkeypatch.setenv("OCEANX_API_KEYS", "ka:tenant_a:researcher,kb:tenant_b:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None

    with TestClient(create_app()) as client:
        # Place Tenant A private raw file & legacy shared cached file (with legacy manifest)
        priv_a = sources_dir / "tenants" / "tenant_a" / "argo" / "tenant_a_secret.nc"
        priv_a.parent.mkdir(parents=True, exist_ok=True)
        priv_a.write_bytes(_build_argo_nc_bytes(tmp_path, "priv_a.nc"))

        legacy_file = sources_dir / "argo" / "legacy_shared.nc"
        legacy_file.parent.mkdir(parents=True, exist_ok=True)
        legacy_bytes = _build_argo_nc_bytes(tmp_path, "leg.nc")
        legacy_file.write_bytes(legacy_bytes)
        (sources_dir / "argo" / "source_cache_manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "sources-cache-v1",
                    "files": {
                        "legacy_shared.nc": {
                            "filename": "legacy_shared.nc",
                            "sha256": compute_sha256_bytes(legacy_bytes),
                        }
                    },
                }
            ),
            encoding="utf-8",
        )

        # Tenant B blocked from reading Tenant A's private cache file -> 422
        r_cross = client.post(
            "/api/v1/sources/ingest/argo",
            json={"mode": "local", "local_files": [str(priv_a)]},
            headers={"X-API-Key": "kb", "X-Tenant-ID": "tenant_b"},
        )
        assert r_cross.status_code == 422

        # Tenant B blocked from reading legacy manifested shared cache file -> 422
        r_leg = client.post(
            "/api/v1/sources/ingest/argo",
            json={"mode": "local", "local_files": [str(legacy_file)]},
            headers={"X-API-Key": "kb", "X-Tenant-ID": "tenant_b"},
        )
        assert r_leg.status_code == 422

        # Path traversal blocked -> 422
        r_trav = client.post(
            "/api/v1/sources/ingest/argo",
            json={"mode": "local", "local_files": [str(sources_dir / "tenants" / "tenant_b" / "argo" / ".." / ".." / "tenant_a" / "argo" / "tenant_a_secret.nc")]},
            headers={"X-API-Key": "kb", "X-Tenant-ID": "tenant_b"},
        )
        assert r_trav.status_code == 422

        # Tenant A CAN ingest its own tenant file
        r_ok = client.post(
            "/api/v1/sources/ingest/argo",
            json={"mode": "local", "local_files": [str(priv_a)]},
            headers={"X-API-Key": "ka", "X-Tenant-ID": "tenant_a"},
        )
        assert r_ok.status_code == 200

    # Invalid / missing tenant identities and cache key traversal fail closed
    for bad_tid in ("", "   ", None, "../evil", "a/b", "a\\b", "%2e%2e", "tenant a"):
        with pytest.raises(MultisourceSecurityError):
            validate_multisource_tenant_id(bad_tid)  # type: ignore[arg-type]
    for bad_key in ("../secret.nc", "a/b.nc", "..\\win.nc", ""):
        with pytest.raises(MultisourceSecurityError):
            sanitize_cache_key(bad_key)

    # Manifest metadata tampering cannot spoof ownership
    cache_t = MultisourceCache("argo", cache_dir=tmp_path / "tamper_cache", tenant_id="tenant_x")
    f_path = cache_t.cache_dir / "injected.nc"
    f_bytes = _build_argo_nc_bytes(tmp_path, "inj.nc")
    f_path.write_bytes(f_bytes)
    (cache_t.manifest_path).write_text(
        json.dumps(
            {
                "schema_version": "sources-cache-v1",
                "tenant_id": "tenant_y",  # swapped owner
                "files": {
                    "injected.nc": {
                        "filename": "injected.nc",
                        "sha256": compute_sha256_bytes(f_bytes),
                        "tenant_id": "tenant_y",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    assert cache_t.get_cached_file("injected.nc") is None

    # Unmanifested file inside tenant cache dir also rejected
    (cache_t.cache_dir / "unmanifested.nc").write_bytes(f_bytes)
    assert cache_t.get_cached_file("unmanifested.nc") is None

    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None


# ---------------------------------------------------------------------------
# PART 2: NetCDF Cache Manifest Concurrency Tests
# ---------------------------------------------------------------------------


def test_netcdf_cache_concurrent_threads_different_keys_no_lost_updates(tmp_path: Path) -> None:
    """Multiple threads using separate NetCDFCache instances preserve all entries without lost updates."""
    cache_dir = tmp_path / "nc_threads"
    keys = [f"oisst_bob_2021010{i + 1}.nc" for i in range(6)]
    datasets = [create_synthetic_oisst_dataset(start_date=f"2021-01-0{i + 1}", num_days=1) for i in range(6)]

    def _save_one(idx: int) -> str:
        # Distinct NetCDFCache instance per thread simulates concurrent workers sharing cache_dir
        local_cache = NetCDFCache(cache_dir=cache_dir)
        local_cache.atomic_save_dataset(keys[idx], datasets[idx], source_url=f"https://example.org/{keys[idx]}")
        return keys[idx]

    with ThreadPoolExecutor(max_workers=6) as pool:
        done = list(pool.map(_save_one, range(6)))
    assert len(done) == 6

    final_manifest = json.loads((cache_dir / "cache_manifest.json").read_text(encoding="utf-8"))
    assert set(final_manifest.keys()) == set(keys)

    reader = NetCDFCache(cache_dir=cache_dir)
    for k in keys:
        assert reader.has_valid(k, verify_checksum=True)


def test_netcdf_cache_concurrent_same_key_and_concurrent_reads_writes(tmp_path: Path) -> None:
    """Concurrent updates to the same key alongside concurrent readers never produce invalid JSON or lock failures."""
    cache_dir = tmp_path / "nc_same_and_rw"
    seed_cache = NetCDFCache(cache_dir=cache_dir)
    seed_cache.atomic_save_dataset("baseline.nc", create_synthetic_oisst_dataset(start_date="2021-02-01", num_days=1))

    target_key = "shared_day.nc"
    ds_payload = create_synthetic_oisst_dataset(start_date="2021-02-02", num_days=1)
    read_errors: List[Exception] = []

    def _writer(worker_id: int) -> None:
        c = NetCDFCache(cache_dir=cache_dir)
        for rep in range(3):
            c.atomic_save_dataset(target_key, ds_payload, extra_metadata={"writer": worker_id, "rep": rep})

    def _reader() -> None:
        c = NetCDFCache(cache_dir=cache_dir)
        for _ in range(8):
            try:
                assert c.has_valid("baseline.nc", verify_checksum=True)
                _ = c.get_metadata(target_key)
                raw = (cache_dir / "cache_manifest.json").read_text(encoding="utf-8")
                parsed = json.loads(raw)
                assert "baseline.nc" in parsed
            except Exception as exc:
                read_errors.append(exc)

    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = [pool.submit(_writer, 1), pool.submit(_writer, 2), pool.submit(_reader), pool.submit(_reader)]
        for fut in futs:
            fut.result()

    assert read_errors == []
    verif = NetCDFCache(cache_dir=cache_dir)
    assert verif.has_valid("baseline.nc", verify_checksum=True)
    assert verif.has_valid(target_key, verify_checksum=True)


def test_netcdf_cache_manifest_write_failure_preserves_prior_state_and_releases_lock(tmp_path: Path, monkeypatch) -> None:
    """Failed manifest write leaves prior disk manifest intact, cleans tmp file, and releases lock cleanly."""
    import oceanx.oceanx_engine.ingestion.cache as cache_mod

    cache_dir = tmp_path / "nc_fail"
    c = NetCDFCache(cache_dir=cache_dir)
    ds1 = create_synthetic_oisst_dataset(start_date="2021-03-01", num_days=1)
    c.atomic_save_dataset("existing.nc", ds1)
    before_raw = c.manifest_file.read_text(encoding="utf-8")

    real_replace = cache_mod.os.replace

    def _fail_manifest_replace(src, dst):
        if "cache_manifest.json" in str(dst):
            raise OSError("Simulated disk full during manifest os.replace")
        return real_replace(src, dst)

    monkeypatch.setattr(cache_mod.os, "replace", _fail_manifest_replace)

    ds2 = create_synthetic_oisst_dataset(start_date="2021-03-02", num_days=1)
    with pytest.raises(OSError, match="Simulated disk full"):
        c.atomic_save_dataset("new_fail.nc", ds2)

    # Prior manifest on disk is untouched and zero manifest.tmp.* leftovers exist
    assert c.manifest_file.read_text(encoding="utf-8") == before_raw
    assert not list(cache_dir.glob("manifest.tmp.*"))

    # Restore os.replace and confirm lock was released so subsequent save succeeds immediately
    monkeypatch.setattr(cache_mod.os, "replace", real_replace)
    c.atomic_save_dataset("after_recovery.nc", ds2)
    assert c.has_valid("existing.nc", verify_checksum=True)
    assert c.has_valid("after_recovery.nc", verify_checksum=True)


def test_netcdf_cache_multiprocess_spawn_concurrency(tmp_path: Path) -> None:
    """Separate spawn processes writing concurrently to the same cache_dir preserve all manifest entries."""
    cache_dir = tmp_path / "nc_multiprocess"
    # Pre-save 1 entry before spawning workers
    init_cache = NetCDFCache(cache_dir=cache_dir)
    init_cache.atomic_save_dataset("preexisting.nc", create_synthetic_oisst_dataset(start_date="2021-04-01", num_days=1))

    tasks = [
        (str(cache_dir), "mp_day1.nc", 1),
        (str(cache_dir), "mp_day2.nc", 2),
        (str(cache_dir), "mp_day3.nc", 3),
    ]
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=3, mp_context=ctx) as pool:
        results = list(pool.map(_mp_cache_save_worker, tasks))
    assert results == ["mp_day1.nc", "mp_day2.nc", "mp_day3.nc"]

    verif = NetCDFCache(cache_dir=cache_dir)
    manifest = json.loads(verif.manifest_file.read_text(encoding="utf-8"))
    assert {"preexisting.nc", "mp_day1.nc", "mp_day2.nc", "mp_day3.nc"}.issubset(set(manifest.keys()))
    for k in ("preexisting.nc", "mp_day1.nc", "mp_day2.nc", "mp_day3.nc"):
        assert verif.has_valid(k, verify_checksum=True)
