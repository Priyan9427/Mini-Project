"""Replacing a cache file while it is being read, and readers that lose that race.

Windows refuses to replace an open file (WinError 5 or 32). A save therefore holds
NETCDF_IO_LOCK around the swap, always outside the cache lock, and retries briefly.
A reader that sees the swap half way must not delete the new, valid entry.
"""

from __future__ import annotations

import os
from pathlib import Path
import threading
import time

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion import cache as cache_mod
from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError, NetCDFCache
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK

KEY = "day.nc"


def _ds(value: float = 1.0) -> xr.Dataset:
    return xr.Dataset({"sst": (("lat", "lon"), np.full((4, 4), value))}, coords={"lat": np.arange(4.0), "lon": np.arange(4.0)})


def _sharing_error(winerror: int | None) -> PermissionError:
    exc = PermissionError(13, "Access is denied")
    exc.winerror = winerror  # type: ignore[attr-defined]
    return exc


@pytest.fixture
def cache(tmp_path: Path) -> NetCDFCache:
    c = NetCDFCache(tmp_path / "cache")
    c.atomic_save_dataset(KEY, _ds(1.0))
    return c


def _assert_entry_intact(cache: NetCDFCache, value: float) -> None:
    path = cache.get_path(KEY)
    assert path.exists(), "a valid cache file was deleted"
    meta = NetCDFCache(cache.cache_dir).get_metadata(KEY)
    assert meta is not None, "a valid manifest entry was deleted"
    assert meta["sha256"] == NetCDFCache._calculate_sha256(path)
    assert float(cache.open_dataset(KEY)["sst"].max()) == value


def test_save_waits_for_a_reader_that_has_the_file_open(cache: NetCDFCache):
    opened = threading.Event()

    def reader():
        with NETCDF_IO_LOCK, xr.open_dataset(cache.get_path(KEY), engine="netcdf4") as ds:
            ds.load()
            opened.set()
            time.sleep(0.5)

    # Build the new file first, so the swap itself is what meets the reader.
    real_hash = cache._calculate_sha256
    started = []

    def hash_then_start_reader(path):
        digest = real_hash(path)
        if not started and ".tmp." in Path(path).name:
            started.append(threading.Thread(target=reader))
            started[0].start()
            assert opened.wait(30)
        return digest

    cache._calculate_sha256 = hash_then_start_reader  # type: ignore[method-assign]
    cache.atomic_save_dataset(KEY, _ds(2.0))
    started[0].join()
    _assert_entry_intact(cache, 2.0)


@pytest.mark.parametrize("winerror", [5, 32])
def test_replace_retries_windows_sharing_errors(cache: NetCDFCache, monkeypatch, winerror: int):
    real, calls = os.replace, []

    def flaky(src, dst):
        if Path(dst).name == KEY:
            calls.append(dst)
            if len(calls) <= 2:
                raise _sharing_error(winerror)
        return real(src, dst)

    monkeypatch.setattr(cache_mod.os, "replace", flaky)
    cache.atomic_save_dataset(KEY, _ds(2.0))
    assert len(calls) == 3
    _assert_entry_intact(cache, 2.0)


@pytest.mark.parametrize("winerror, retried", [(5, True), (19, False), (None, False)])
def test_replace_retry_is_bounded_and_limited_to_sharing_errors(cache: NetCDFCache, monkeypatch, winerror, retried):
    real, calls = os.replace, []

    def always_fails(src, dst):
        if Path(dst).name == KEY:
            calls.append(dst)
            raise _sharing_error(winerror)
        return real(src, dst)

    monkeypatch.setattr(cache_mod.os, "replace", always_fails)
    started = time.monotonic()
    with pytest.raises(PermissionError):
        cache.atomic_save_dataset(KEY, _ds(2.0))
    assert time.monotonic() - started < 10
    assert (1 < len(calls) <= 10) if retried else len(calls) == 1
    monkeypatch.setattr(cache_mod.os, "replace", real)
    assert not list(cache.cache_dir.glob("*.tmp.*"))
    _assert_entry_intact(cache, 1.0)


@pytest.mark.parametrize("operation", ["has_valid", "open_dataset"])
def test_reader_overtaken_by_a_save_keeps_the_new_entry(cache: NetCDFCache, operation: str):
    """The reader takes the old digest, the writer swaps the file, the reader hashes the new one."""
    writer = NetCDFCache(cache.cache_dir)
    real_hash = cache._calculate_sha256
    fired = []

    def hash_after_concurrent_save(path):
        if not fired:
            fired.append(True)
            writer.atomic_save_dataset(KEY, _ds(2.0))
        return real_hash(path)

    cache._calculate_sha256 = hash_after_concurrent_save  # type: ignore[method-assign]
    if operation == "has_valid":
        assert cache.has_valid(KEY) is True
    else:
        assert float(cache.open_dataset(KEY)["sst"].max()) == 2.0
    assert fired
    _assert_entry_intact(cache, 2.0)


@pytest.mark.parametrize("operation", ["has_valid", "open_dataset"])
def test_transient_open_failure_does_not_delete_a_valid_entry(cache: NetCDFCache, monkeypatch, operation: str):
    real, failures = xr.open_dataset, []

    def fails_once(*args, **kwargs):
        if not failures:
            failures.append(True)
            # What libnetcdf reports when Windows denies the open.
            raise OSError(-101, "NetCDF: HDF error")
        return real(*args, **kwargs)

    monkeypatch.setattr(cache_mod.xr, "open_dataset", fails_once)
    if operation == "has_valid":
        assert cache.has_valid(KEY) is True
    else:
        assert float(cache.open_dataset(KEY)["sst"].max()) == 1.0
    assert failures
    _assert_entry_intact(cache, 1.0)


def test_truly_corrupt_entry_is_still_removed(cache: NetCDFCache):
    path = cache.get_path(KEY)
    path.write_bytes(b"not a netcdf file")
    with pytest.raises(CacheCorruptionError):
        cache.open_dataset(KEY)
    assert not path.exists()
    assert cache.get_metadata(KEY) is None


def test_netcdf_lock_is_never_taken_while_holding_the_cache_lock(cache: NetCDFCache, monkeypatch, tmp_path: Path):
    """dataset_assembly takes NETCDF_IO_LOCK then the cache lock; the reverse order could deadlock."""
    inversions, acquisitions, unlocked_swaps = [], [], []

    class Spy:
        def __enter__(self):
            depths = getattr(cache_mod._CACHE_LOCK_DEPTH, "depths", {})
            acquisitions.append(True)
            if any(depths.values()) and not NETCDF_IO_LOCK._is_owned():
                inversions.append(True)
            NETCDF_IO_LOCK.acquire()
            return self

        def __exit__(self, *exc):
            NETCDF_IO_LOCK.release()

    real_replace = os.replace

    def checked_replace(src, dst):
        if Path(dst).suffix == ".nc" and not NETCDF_IO_LOCK._is_owned():
            unlocked_swaps.append(dst)
        return real_replace(src, dst)

    monkeypatch.setattr(cache_mod, "NETCDF_IO_LOCK", Spy())
    monkeypatch.setattr(cache_mod.os, "replace", checked_replace)

    cache.atomic_save_dataset(KEY, _ds(2.0))
    payload = cache.get_path(KEY).read_bytes()
    cache.atomic_save_stream("stream.nc", iter([payload]))
    assert cache.has_valid(KEY)
    cache.open_dataset(KEY)
    cache.get_path("stream.nc").write_bytes(payload[:-100])  # digest mismatch and unreadable
    assert not cache.has_valid("stream.nc")
    cache.get_path("empty.nc").write_bytes(b"")
    assert not cache.has_valid("empty.nc")
    cache.remove(KEY)
    source = tmp_path / "source.nc"
    source.write_bytes(payload)
    item = {"source": source, "sha256": NetCDFCache._calculate_sha256(source), "metadata": {"verified": True}}
    assert cache.import_files({"imported.nc": item}) == ["imported.nc"]

    assert acquisitions
    assert inversions == []
    assert unlocked_swaps == []
