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


def test_orphan_cleanup_removes_stale_tmp_files_and_preserves_fresh(temp_cache):
    """cleanup_orphaned_temporary_files removes stale tmp files while preserving fresh live writers."""
    cache, cache_dir = temp_cache

    # 1. Create a stale 0-byte orphan tmp file (writer died before first chunk)
    zero_tmp = cache_dir / "oisst_raw_20220214.tmp.12345.nc"
    zero_tmp.write_bytes(b"")
    past_time = time.time() - 7200  # 2 hours old
    os.utime(zero_tmp, (past_time, past_time))

    # 2. Create a stale tmp file with past modification time
    stale_tmp = cache_dir / "oisst_raw_20220219.tmp.67890.nc"
    stale_tmp.write_bytes(b"partial content")
    os.utime(stale_tmp, (past_time, past_time))

    # 3. Create a fresh temporary file (< 5 seconds old) with content
    fresh_tmp = cache_dir / "oisst_raw_20220220.tmp.active.nc"
    fresh_tmp.write_bytes(b"active downloading stream")

    # 4. Create a fresh 0-byte temporary file: a live writer creates the file
    #    before writing its first chunk, so it must NOT be treated as an orphan.
    fresh_zero_tmp = cache_dir / "oisst_raw_20220221.tmp.juststarted.nc"
    fresh_zero_tmp.write_bytes(b"")

    # 5. Create a legitimate .nc file that is NOT a temporary file
    legit_nc = cache_dir / "oisst_bob_20210101.nc"
    legit_nc.write_bytes(b"legitimate netcdf")

    # Run cleanup with max_age_seconds=1800 (30 min)
    removed = cache.cleanup_orphaned_temporary_files(max_age_seconds=1800)

    # Stale tmp files must be removed
    assert not zero_tmp.exists()
    assert not stale_tmp.exists()

    # Fresh tmp files (including a fresh zero-byte live writer) and legitimate
    # cache files must remain intact.
    assert fresh_tmp.exists()
    assert fresh_zero_tmp.exists()
    assert legit_nc.exists()
    assert len(removed) == 2


def test_fresh_zero_byte_temp_file_survives_concurrent_cache_construction(temp_cache):
    """Constructing a second cache instance must not delete a live writer's fresh 0-byte temp file."""
    cache, cache_dir = temp_cache
    live_tmp = cache_dir / "oisst_bob_20210106.tmp.livewriter.nc"
    live_tmp.write_bytes(b"")

    # NetCDFCache.__init__ runs orphan cleanup under the cache lock. A concurrent
    # writer's fresh zero-byte temp file is not an orphan and must survive.
    NetCDFCache(cache_dir=cache_dir)
    assert live_tmp.exists()

    # Explicit cleanup before the orphan threshold must also preserve it.
    assert cache.cleanup_orphaned_temporary_files(max_age_seconds=1800) == []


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
