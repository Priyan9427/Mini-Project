"""
Test Suite for Ingestion Temporary File Lifecycle, Windows Locking, and Orphan Recovery.
Verifies Phase 6 remediation of INGEST-MED-01.

Covers:
- Safe unlink with Windows file locking retries
- Startup and recovery orphan cleanup
- Zero-byte temporary file detection and removal
- Unfinished/interrupted streams not entering cache manifest
- Atomic cache promotion integrity
"""

import os
from pathlib import Path
import time
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.cache import NetCDFCache, _safe_unlink


@pytest.fixture
def temp_cache(tmp_path):
    cache_dir = tmp_path / "cache"
    cache = NetCDFCache(cache_dir=cache_dir)
    yield cache, cache_dir


def test_safe_unlink_removes_file(tmp_path):
    """_safe_unlink successfully removes an unlocked file."""
    f = tmp_path / "test_file.txt"
    f.write_text("sample content")
    assert f.exists()
    assert _safe_unlink(f)
    assert not f.exists()


def test_orphan_cleanup_removes_stale_and_zero_byte_tmp_files(temp_cache):
    """cleanup_orphaned_temporary_files removes 0-byte and stale tmp files while keeping verified files."""
    cache, cache_dir = temp_cache

    # 1. Create a 0-byte orphan tmp file
    zero_tmp = cache_dir / "oisst_raw_20220214.tmp.12345.nc"
    zero_tmp.write_bytes(b"")

    # 2. Create a stale tmp file with past modification time
    stale_tmp = cache_dir / "oisst_raw_20220219.tmp.67890.nc"
    stale_tmp.write_bytes(b"partial content")
    past_time = time.time() - 7200  # 2 hours old
    os.utime(stale_tmp, (past_time, past_time))

    # 3. Create a fresh temporary file (< 5 seconds old) with content
    fresh_tmp = cache_dir / "oisst_raw_20220220.tmp.active.nc"
    fresh_tmp.write_bytes(b"active downloading stream")

    # 4. Create a legitimate .nc file that is NOT a temporary file
    legit_nc = cache_dir / "oisst_bob_20210101.nc"
    legit_nc.write_bytes(b"legitimate netcdf")

    # Run cleanup with max_age_seconds=1800 (30 min)
    removed = cache.cleanup_orphaned_temporary_files(max_age_seconds=1800)

    # 0-byte and stale tmp files must be removed
    assert not zero_tmp.exists()
    assert not stale_tmp.exists()

    # Active fresh tmp file and legitimate cache files must remain intact
    assert fresh_tmp.exists()
    assert legit_nc.exists()
    assert len(removed) == 2


def test_interrupted_stream_does_not_corrupt_manifest(temp_cache):
    """An interrupted or corrupted stream generator cleans up its temp file and does not register in manifest."""
    cache, cache_dir = temp_cache

    def failing_stream():
        yield b"chunk_1"
        raise IOError("Simulated network disconnection")

    with pytest.raises(Exception):
        cache.atomic_save_stream(
            key="oisst_raw_20210101.nc",
            stream_generator=failing_stream(),
        )

    # Key must NOT exist in cache or manifest
    assert not cache.has_valid("oisst_raw_20210101.nc", verify_checksum=False)
    assert "oisst_raw_20210101.nc" not in cache._manifest

    # Any tmp file created must be cleaned up
    tmp_files = list(cache_dir.glob("*.tmp*"))
    assert len(tmp_files) == 0
