"""Regression coverage for serialized native NetCDF access in the multi-year ingestor.

netCDF4/HDF5 are not thread-safe. The download worker pool previously called
``xr.open_dataset()`` / ``to_netcdf()`` concurrently, which segfaulted the CI
process (exit 139) before the first day finished. HTTP downloads may stay
concurrent, but every native NetCDF section must run under one process-wide lock.
"""

from __future__ import annotations

from pathlib import Path
import threading

import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from scripts import ingest_oisst_multiyear as ingest_mod


def _build_oisst_nc_bytes(date_str: str) -> bytes:
    """Build minimal CF-conforming OISST-like NetCDF bytes for mocked HTTP tests."""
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


class _FakeResponse:
    status_code = 200
    reason = "OK"

    def __init__(self, payload: bytes):
        self._payload = payload

    def iter_content(self, chunk_size: int = 65536):
        for idx in range(0, len(self._payload), chunk_size):
            yield self._payload[idx : idx + chunk_size]


def test_ingestor_reuses_shared_process_wide_netcdf_lock():
    """The script must not create a second lock that bypasses other ingestion paths."""
    assert ingest_mod.NETCDF_IO_LOCK is NETCDF_IO_LOCK
    assert not hasattr(ingest_mod, "_NETCDF_IO_LOCK")


def test_ingest_batch_serializes_concurrent_netcdf_access(tmp_path: Path, monkeypatch):
    """Two download workers must never enter native NetCDF I/O simultaneously."""
    payloads = {
        "20210101": _build_oisst_nc_bytes("2021-01-01"),
        "20210102": _build_oisst_nc_bytes("2021-01-02"),
    }

    engine = ingest_mod.MultiYearIngestionEngine(
        staging_dir=tmp_path / "staging",
        cache_dir=tmp_path / "cache",
        max_workers=2,
        delay_seconds=0.0,
    )

    def fake_get(url, *args, **kwargs):
        for ymd, payload in payloads.items():
            if ymd in url:
                return _FakeResponse(payload)
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(engine.session, "get", fake_get)

    tracker = threading.Lock()
    active = 0
    max_active = 0
    second_entered = threading.Event()
    real_open_dataset = ingest_mod.xr.open_dataset

    def tracking_open_dataset(*args, **kwargs):
        nonlocal active, max_active
        with tracker:
            active += 1
            is_first = active == 1
            if active == 2:
                second_entered.set()
            max_active = max(max_active, active)
        if is_first:
            # With serialized native access no second worker can enter, so this
            # times out. Without the lock a second worker enters immediately and
            # max_active becomes greater than one.
            second_entered.wait(timeout=0.2)
        try:
            return real_open_dataset(*args, **kwargs)
        finally:
            with tracker:
                active -= 1

    monkeypatch.setattr(ingest_mod.xr, "open_dataset", tracking_open_dataset)

    write_active = 0
    max_write_active = 0
    second_writer_entered = threading.Event()
    real_to_netcdf = xr.Dataset.to_netcdf

    def tracking_to_netcdf(self, *args, **kwargs):
        nonlocal write_active, max_write_active
        with tracker:
            write_active += 1
            is_first_writer = write_active == 1
            if write_active == 2:
                second_writer_entered.set()
            max_write_active = max(max_write_active, write_active)
        if is_first_writer:
            # The second worker must block on the shared lock. Without write
            # serialization it enters immediately and max_write_active becomes 2.
            second_writer_entered.wait(timeout=0.2)
        try:
            return real_to_netcdf(self, *args, **kwargs)
        finally:
            with tracker:
                write_active -= 1

    monkeypatch.setattr(xr.Dataset, "to_netcdf", tracking_to_netcdf)

    summary = engine.run_ingestion_batch(start_date="2021-01-01", end_date="2021-01-02")

    assert summary["batch_success"] == 2
    assert summary["batch_failure"] == 0
    assert max_active == 1, "native NetCDF access was not serialized across workers"
    assert max_write_active == 1, "NetCDF writes were not serialized across workers"
