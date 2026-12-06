"""
Tests for deterministic local NetCDF caching, SHA-256 checksum verification,
atomic replacement, and manifest corruption recovery.
"""

import json
from pathlib import Path
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox
from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError, NetCDFCache
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def temp_cache(tmp_path: Path) -> NetCDFCache:
    """Fixture providing an isolated temporary cache instance."""
    cache_dir = tmp_path / "cache"
    return NetCDFCache(cache_dir=cache_dir)


def test_cache_miss_and_atomic_save(temp_cache: NetCDFCache):
    key = "test_dataset_001.nc"
    assert not temp_cache.has_valid(key)

    ds = create_synthetic_oisst_dataset(num_days=1)
    saved_path = temp_cache.atomic_save_dataset(key, ds, source_url="https://example.com/test.nc")

    assert saved_path.exists()
    assert temp_cache.has_valid(key, verify_checksum=True)

    # Verify manifest entry
    meta = temp_cache.get_metadata(key)
    assert meta is not None
    assert meta["key"] == key
    assert meta["size_bytes"] > 0
    assert len(meta["sha256"]) == 64
    assert meta["source_url"] == "https://example.com/test.nc"


def test_cache_reopen_dataset(temp_cache: NetCDFCache):
    key = "oisst_sample.nc"
    ds_orig = create_synthetic_oisst_dataset(num_days=2)
    temp_cache.atomic_save_dataset(key, ds_orig)

    with temp_cache.open_dataset(key, verify_checksum=True) as ds_loaded:
        assert "sst" in ds_loaded.data_vars
        assert len(ds_loaded.time) == 2
        assert ds_loaded.lat.values.tolist() == ds_orig.lat.values.tolist()


def test_checksum_mismatch_detection_and_invalidation(temp_cache: NetCDFCache):
    key = "tampered_dataset.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    saved_path = temp_cache.atomic_save_dataset(key, ds)
    assert temp_cache.has_valid(key, verify_checksum=True)

    # Tamper with file content on disk
    with open(saved_path, "ab") as f:
        f.write(b"appended_byte_corruption")

    # has_valid should detect SHA-256 mismatch, invalidate, and delete file
    assert not temp_cache.has_valid(key, verify_checksum=True)
    assert not saved_path.exists()
    assert key not in temp_cache._manifest


def test_open_dataset_checksum_mismatch_raises(temp_cache: NetCDFCache):
    key = "tampered_open.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    saved_path = temp_cache.atomic_save_dataset(key, ds)

    # Modify manifest hash to induce mismatch
    temp_cache._manifest[key]["sha256"] = "0" * 64
    temp_cache._save_manifest()

    with pytest.raises(CacheCorruptionError, match="Checksum verification failed"):
        temp_cache.open_dataset(key, verify_checksum=True)


def test_corrupted_zero_byte_file_invalidation(temp_cache: NetCDFCache):
    key = "corrupted_zero_byte.nc"
    path = temp_cache.get_path(key)
    path.touch()

    assert not temp_cache.has_valid(key)
    assert not path.exists()


def test_corrupted_truncated_file_invalidation(temp_cache: NetCDFCache):
    key = "corrupted_truncated.nc"
    path = temp_cache.get_path(key)
    with open(path, "wb") as f:
        f.write(b"CDF\x01\x00\x00\x00truncated_unreadable")

    assert not temp_cache.has_valid(key)
    assert not path.exists()


def test_manifest_corruption_recovery(temp_cache: NetCDFCache):
    # Save a valid file first
    key = "valid_before_corrupt.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    temp_cache.atomic_save_dataset(key, ds)
    assert temp_cache.has_valid(key)

    # Corrupt manifest file with invalid JSON
    with open(temp_cache.manifest_file, "w", encoding="utf-8") as f:
        f.write("{invalid_json_garbage: 1234")

    # Re-instantiate cache; should quarantine corrupt manifest and rebuild from disk
    new_cache = NetCDFCache(cache_dir=temp_cache.cache_dir)
    assert new_cache.has_valid(key)
    meta = new_cache.get_metadata(key)
    assert meta is not None
    assert meta["rebuilt"] is True


def test_validate_cached_subset_config(temp_cache: NetCDFCache):
    key = "bob_subset_check.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    bbox = BoundingBox(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0)
    temp_cache.atomic_save_dataset(
        key,
        ds,
        extra_metadata={"bbox": bbox.model_dump(), "spatial_res": 0.25},
    )

    # Matching config passes
    assert temp_cache.validate_cached_subset_config(key, expected_bbox=bbox, expected_res=0.25)

    # Different bounding box fails
    other_bbox = BoundingBox(lat_min=10.0, lat_max=20.0, lon_min=80.0, lon_max=90.0)
    assert not temp_cache.validate_cached_subset_config(key, expected_bbox=other_bbox, expected_res=0.25)


def test_clear_cache(temp_cache: NetCDFCache):
    ds = create_synthetic_oisst_dataset(num_days=1)
    temp_cache.atomic_save_dataset("file1.nc", ds)
    temp_cache.atomic_save_dataset("file2.nc", ds)

    assert temp_cache.has_valid("file1.nc")
    assert temp_cache.has_valid("file2.nc")

    count = temp_cache.clear()
    assert count == 2
    assert not temp_cache.has_valid("file1.nc")
    assert not temp_cache.has_valid("file2.nc")


def test_rebuilt_manifest_followed_by_lookup_and_verification(temp_cache: NetCDFCache):
    """Test that rebuilt entries are tracked as unverified until verified."""
    key = "rebuild_track.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    temp_cache.atomic_save_dataset(key, ds)

    # Force manifest rebuild by deleting manifest file and reinstantiating cache
    temp_cache.manifest_file.unlink()
    rebuilt_cache = NetCDFCache(cache_dir=temp_cache.cache_dir)

    # Check unverified initial status
    meta = rebuilt_cache.get_metadata(key)
    assert meta is not None
    assert meta["rebuilt"] is True
    assert meta["verified"] is False

    # Lookup via has_valid verifies the checksum and dataset integrity
    assert rebuilt_cache.has_valid(key, verify_checksum=True)

    # Status should now be updated to verified=True
    meta_updated = rebuilt_cache.get_metadata(key)
    assert meta_updated["verified"] is True


def test_missing_manifest_entry_auto_indexed_on_valid_lookup(temp_cache: NetCDFCache):
    """Test that a valid file on disk without an entry in the manifest cannot be checksum-verified, but can be indexed on readability check."""
    key = "unmanifested.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    target_path = temp_cache.get_path(key)
    ds.to_netcdf(target_path, engine="netcdf4")

    # Ensure key is NOT in manifest
    assert key not in temp_cache._manifest

    # has_valid with verify_checksum=True MUST return False because no baseline checksum exists
    assert not temp_cache.has_valid(key, verify_checksum=True)

    # has_valid with verify_checksum=False validates readability and indexes into manifest
    assert temp_cache.has_valid(key, verify_checksum=False)
    assert key in temp_cache._manifest
    assert temp_cache._manifest[key]["netcdf_readable"] is True
    assert temp_cache._manifest[key]["checksum_verified"] is False


def test_manifest_entry_with_no_checksum_and_readable_netcdf(temp_cache: NetCDFCache):
    """
    Test scenario where a valid NetCDF file exists on disk and is listed in the manifest,
    but has sha256=None (missing checksum).
    - has_valid(verify_checksum=True) must return False (a missing checksum cannot be treated as verified).
    - open_dataset(verify_checksum=True) must raise CacheCorruptionError.
    - has_valid(verify_checksum=False) must return True (NetCDF readability is verified).
    - open_dataset(verify_checksum=False) must successfully return the dataset.
    """
    key = "no_checksum_readable.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    target_path = temp_cache.get_path(key)
    ds.to_netcdf(target_path, engine="netcdf4")

    # Manually create manifest entry without checksum
    temp_cache._manifest[key] = {
        "key": key,
        "filename": key,
        "size_bytes": target_path.stat().st_size,
        "sha256": None,
        "created_at": "2026-11-16T00:00:00Z",
        "source_url": None,
        "rebuilt": False,
        "checksum_verified": False,
        "netcdf_readable": False,
        "verified": False,
    }
    temp_cache._save_manifest()

    # A missing checksum cannot be treated as verified
    assert not temp_cache.has_valid(key, verify_checksum=True)
    with pytest.raises(CacheCorruptionError, match="manifest contains no recorded checksum"):
        temp_cache.open_dataset(key, verify_checksum=True)

    # But NetCDF readability check passes
    assert temp_cache.has_valid(key, verify_checksum=False)
    assert temp_cache._manifest[key]["netcdf_readable"] is True
    assert temp_cache._manifest[key]["checksum_verified"] is False

    # And open_dataset with verify_checksum=False succeeds
    with temp_cache.open_dataset(key, verify_checksum=False) as loaded_ds:
        assert "sst" in loaded_ds.data_vars



def test_modified_file_after_rebuild_detected_and_invalidated(temp_cache: NetCDFCache):
    """Test that modifying a file on disk after manifest rebuild is caught by checksum verification."""
    key = "tamper_after_rebuild.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)
    saved_path = temp_cache.atomic_save_dataset(key, ds)

    # Rebuild manifest
    temp_cache.manifest_file.unlink()
    rebuilt_cache = NetCDFCache(cache_dir=temp_cache.cache_dir)
    assert rebuilt_cache.get_metadata(key)["rebuilt"] is True

    # Tamper with the file on disk after the rebuild
    with open(saved_path, "ab") as f:
        f.write(b"tamper_after_rebuild_bytes")

    # Checksum verification against rebuilt manifest hash MUST detect mismatch
    assert not rebuilt_cache.has_valid(key, verify_checksum=True)
    assert not saved_path.exists()


def test_key_normalization_consistency(temp_cache: NetCDFCache):
    """Verify that keys with or without .nc extension operate on the identical cache entry."""
    key_bare = "test_key_bare"
    key_ext = "test_key_bare.nc"
    ds = create_synthetic_oisst_dataset(num_days=1)

    temp_cache.atomic_save_dataset(key_bare, ds)
    assert temp_cache.has_valid(key_bare)
    assert temp_cache.has_valid(key_ext)

    assert temp_cache.get_path(key_bare) == temp_cache.get_path(key_ext)
    assert temp_cache.get_metadata(key_bare) is not None
    assert temp_cache.get_metadata(key_ext) is not None


# ==============================================================================
# Security: Path Traversal Defect Tests (FINDING-004)
# ==============================================================================

def test_cache_path_traversal_parent_dir_rejected(temp_cache: NetCDFCache):
    """Parent directory traversal must be rejected for both POSIX and Windows separators."""
    traversal_keys = [
        "../../secret.nc",
        "../test.nc",
        "nested/../../outside.nc",
        "..\\..\\windows_traversal.nc",
        "..\\secret.nc",
        "nested\\..\\..\\outside.nc",
        "nested/..\\../mixed_separator.nc",
    ]
    for key in traversal_keys:
        with pytest.raises(ValueError, match="Path traversal detected"):
            temp_cache.get_path(key)


def test_cache_path_traversal_absolute_and_drive_qualified_rejected(temp_cache: NetCDFCache, tmp_path: Path):
    """Absolute, drive-qualified, drive-relative, and UNC paths must all be rejected."""
    outside_file = tmp_path / "outside_dir" / "evil.nc"
    traversal_keys = [
        str(outside_file.resolve()),
        "/absolute/path/file.nc",
        "C:\\Windows\\system32\\evil.nc",
        "C:relative_drive.nc",
        "\\\\server\\share\\evil.nc",
    ]
    for key in traversal_keys:
        with pytest.raises(ValueError, match="Path traversal detected"):
            temp_cache.get_path(key)


def test_cache_nested_valid_filename_allowed(temp_cache: NetCDFCache):
    """Nested subdirectories inside the cache directory are legitimately permitted."""
    nested_key = "sub_cadence/oisst_daily.nc"
    path = temp_cache.get_path(nested_key)
    assert path.is_relative_to(temp_cache.cache_dir.resolve())
    assert path.name == "oisst_daily.nc"
    assert "sub_cadence" in str(path)


def test_cache_normal_lookup_remains_inside(temp_cache: NetCDFCache):
    """Standard filenames resolve strictly within the configured cache directory."""
    path = temp_cache.get_path("oisst_bob_20210101.nc")
    assert path.parent == temp_cache.cache_dir.resolve()
    assert path.is_relative_to(temp_cache.cache_dir.resolve())


def test_cache_symlink_escape_rejected_if_outside(temp_cache: NetCDFCache, tmp_path: Path):
    """Symlink pointing outside the cache directory must be rejected upon resolution."""
    outside_dir = tmp_path / "symlink_target"
    outside_dir.mkdir(parents=True, exist_ok=True)
    symlink_dir = temp_cache.cache_dir / "evil_symlink"
    try:
        symlink_dir.symlink_to(outside_dir, target_is_directory=True)
        # Attempting to access file through symlink pointing outside
        with pytest.raises(ValueError, match="Path traversal detected"):
            temp_cache.get_path("evil_symlink/payload.nc")
    except OSError:
        # Symlink creation may require elevated privileges on Windows developer mode
        pytest.skip("Symlink creation not permitted in this Windows environment.")


