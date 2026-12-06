"""
Regression tests for HIGH-02: Deterministic dataset coverage summary cache.
Covers cold computation, warm hit (0 NetCDF opens), invalidation on manifest/file
changes, corruption/partial-write rejection, timestamp validation, and concurrency.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import tracemalloc
from typing import Any, Dict
import netCDF4
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.api.services import dataset_service as dataset_service_mod
from oceanx.api.services.dataset_service import DatasetService
from oceanx.oceanx_engine.config.settings import get_data_dir, settings
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _write_nc_day(path: Path, internal_date: str, mask: xr.DataArray, temp_c: float = 28.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lats = mask.lat.values
    lons = mask.lon.values
    t = pd.date_range(internal_date, periods=1, freq="D")
    sst = np.full((1, len(lats), len(lons)), temp_c, dtype=np.float32)
    sst[0, ~(mask.values == 1)] = np.nan
    ds = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), sst)},
        coords={"time": t, "lat": lats, "lon": lons},
    )
    ds.to_netcdf(path)
    ds.close()


def _write_manifest(cache_dir: Path) -> Dict[str, Any]:
    manifest = {}
    for nc in sorted(cache_dir.glob("*.nc")):
        if nc.is_file():
            manifest[nc.name] = {
                "filename": nc.name,
                "size_bytes": nc.stat().st_size,
                "sha256": _sha256_file(nc),
            }
    (cache_dir / "cache_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


@pytest.fixture
def isolated_cov_env(tmp_path: Path):
    anc_dir = tmp_path / "ancillary"
    cache_dir = tmp_path / "cache"
    raw_dir = tmp_path / "raw_sample"
    anc_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy(get_data_dir() / "ancillary" / "lsmask.oisst.nc", anc_dir / "lsmask.oisst.nc")
    mask = load_official_noaa_land_sea_mask(mask_path=anc_dir / "lsmask.oisst.nc", bbox=settings.bbox)

    for day in ("2021-01-01", "2021-01-02", "2021-01-03"):
        _write_nc_day(cache_dir / f"oisst_bob_{day.replace('-', '')}.nc", day, mask)
    _write_manifest(cache_dir)

    svc = DatasetService(data_dir=tmp_path)
    return {"root": tmp_path, "cache_dir": cache_dir, "mask": mask, "service": svc}


def test_cold_miss_and_warm_cache_hit_zero_netcdf_opens(isolated_cov_env, monkeypatch: pytest.MonkeyPatch):
    """Cold run opens each NetCDF once; repeated warm hit opens zero NetCDF files and matches live output."""
    svc: DatasetService = isolated_cov_env["service"]
    open_count = 0
    real_nc_ds = netCDF4.Dataset

    class _CountingNCModule:
        @staticmethod
        def Dataset(*args, **kwargs):
            nonlocal open_count
            open_count += 1
            return real_nc_ds(*args, **kwargs)

        def __getattr__(self, name: str):
            return getattr(netCDF4, name)

    monkeypatch.setattr(dataset_service_mod, "netCDF4", _CountingNCModule())

    cold = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-04")
    assert open_count == 3
    assert cold.unique_available_valid_dates == 3
    assert cold.missing_dates == ["2021-01-04"]

    open_count = 0
    warm = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-04")
    assert open_count == 0
    assert warm == cold

    # Slicing with n_points reuses cached full summary with zero NetCDF opens
    warm_sliced = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-04", n_points=2)
    assert open_count == 0
    assert len(warm_sliced.coverage_timeseries) == 2
    assert warm_sliced.unique_available_valid_dates == 3
    assert warm_sliced.missing_dates == ["2021-01-04"]


def test_cache_invalidated_by_manifest_addition_removal_size_and_mtime(
    isolated_cov_env, monkeypatch: pytest.MonkeyPatch
):
    """Any manifest hash change, file addition/removal, byte-size change, or mtime change invalidates cache."""
    svc: DatasetService = isolated_cov_env["service"]
    cache_dir: Path = isolated_cov_env["cache_dir"]
    mask: xr.DataArray = isolated_cov_env["mask"]

    base = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert base.unique_available_valid_dates == 3

    # 1. Manifest hash change invalidates cache even without changing .nc file bytes
    manifest_path = cache_dir / "cache_manifest.json"
    mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
    mdata["oisst_bob_20210101.nc"]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(mdata), encoding="utf-8")
    after_manifest = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert after_manifest.sample_checksums["oisst_bob_20210101.nc"] == "0" * 64

    # Restore real manifest
    _write_manifest(cache_dir)

    # 2. File addition invalidates cache
    day4 = cache_dir / "oisst_bob_20210104.nc"
    _write_nc_day(day4, "2021-01-04", mask)
    after_add = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert after_add.unique_available_valid_dates == 4

    # 3. File mtime change invalidates cache and triggers live NetCDF re-read
    old_st = day4.stat()
    os.utime(day4, ns=(old_st.st_atime_ns, old_st.st_mtime_ns + 5_000_000_000))
    open_hits = 0
    real_nc_ds = netCDF4.Dataset

    class _CountingMtimeNC:
        @staticmethod
        def Dataset(*a, **kw):
            nonlocal open_hits
            open_hits += 1
            return real_nc_ds(*a, **kw)

        def __getattr__(self, name: str):
            return getattr(netCDF4, name)

    monkeypatch.setattr(dataset_service_mod, "netCDF4", _CountingMtimeNC())
    _ = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert open_hits == 4
    monkeypatch.undo()

    # 4. Corrupting file size (truncating) -> invalid_file_count == 1
    day4.write_bytes(b"corrupt")
    after_corrupt = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert after_corrupt.unique_available_valid_dates == 3
    assert after_corrupt.invalid_file_count == 1

    # 5. File removal -> missing_date_count increases
    day4.unlink()
    after_remove = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert after_remove.unique_available_valid_dates == 3
    assert after_remove.invalid_file_count == 0
    assert after_remove.missing_dates == ["2021-01-04", "2021-01-05"]


def test_corrupted_tampered_and_partial_cache_rejected(isolated_cov_env):
    """Malformed JSON, tampered summary payload_sha256, or partial tmp files never serve stale data."""
    svc: DatasetService = isolated_cov_env["service"]
    cache_dir: Path = isolated_cov_env["cache_dir"]

    expected = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")
    cache_files = list((cache_dir / ".coverage_cache").glob("coverage_*.json"))
    assert len(cache_files) == 1
    cf = cache_files[0]

    # Case A: Tampered summary without updating payload_sha256
    data = json.loads(cf.read_text(encoding="utf-8"))
    data["summary"]["unique_available_valid_dates"] = 999
    cf.write_text(json.dumps(data), encoding="utf-8")
    recomputed_a = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")
    assert recomputed_a == expected

    # Case B: Truncated / partial JSON + stray tmp artifact
    cf.write_text("{truncated-partial-json", encoding="utf-8")
    (cf.parent / "coverage_orphan.tmp.123.json").write_text("{partial", encoding="utf-8")
    recomputed_b = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")
    assert recomputed_b == expected


def test_timestamp_mismatch_rejected_even_with_valid_filename(isolated_cov_env):
    """Timestamp validation remains authoritative on cache miss and recompute."""
    svc: DatasetService = isolated_cov_env["service"]
    cache_dir: Path = isolated_cov_env["cache_dir"]
    mask: xr.DataArray = isolated_cov_env["mask"]

    # File named 20210104 whose internal time says 2021-01-05 must be flagged invalid
    bad_file = cache_dir / "oisst_bob_20210104.nc"
    _write_nc_day(bad_file, "2021-01-05", mask)
    res = svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    assert res.invalid_file_count == 1
    assert any("Internal date '2021-01-05' does not match filename date '2021-01-04'" in m for m in res.invalid_files)
    assert res.unique_available_valid_dates == 3


def test_concurrent_coverage_requests_consistency(isolated_cov_env):
    """Concurrent requests race safely and all return identical validated coverage summaries."""
    svc: DatasetService = isolated_cov_env["service"]

    def _call(_idx: int):
        return svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-04")

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_call, range(12)))

    first = results[0]
    for r in results[1:]:
        assert r == first


def test_coverage_cache_timing_and_memory_profile(tmp_path: Path):
    """Measure cold vs warm duration and peak memory overhead on an isolated 30-day fixture."""
    anc_dir = tmp_path / "ancillary"
    cache_dir = tmp_path / "cache"
    anc_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(get_data_dir() / "ancillary" / "lsmask.oisst.nc", anc_dir / "lsmask.oisst.nc")
    mask = load_official_noaa_land_sea_mask(mask_path=anc_dir / "lsmask.oisst.nc", bbox=settings.bbox)

    for day_ts in pd.date_range("2021-02-01", "2021-03-02", freq="D"):
        d_str = day_ts.strftime("%Y-%m-%d")
        _write_nc_day(cache_dir / f"oisst_bob_{day_ts.strftime('%Y%m%d')}.nc", d_str, mask)
    _write_manifest(cache_dir)

    svc = DatasetService(data_dir=tmp_path)

    tracemalloc.start()
    t0 = time.perf_counter()
    cold = svc.get_dataset_coverage(start_date="2021-02-01", end_date="2021-03-02")
    cold_s = time.perf_counter() - t0
    _cur_cold, peak_cold = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    tracemalloc.start()
    t1 = time.perf_counter()
    warm = svc.get_dataset_coverage(start_date="2021-02-01", end_date="2021-03-02")
    warm_s = time.perf_counter() - t1
    _cur_warm, peak_warm = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert warm == cold
    assert cold.unique_available_valid_dates == 30
    assert warm_s < cold_s
    print(f"BENCH_30DAY cold_s={cold_s:.4f} warm_s={warm_s:.4f} peak_cold_kb={peak_cold/1024:.1f} peak_warm_kb={peak_warm/1024:.1f}")
