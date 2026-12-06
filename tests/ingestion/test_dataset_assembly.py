"""
Unit tests for deterministic multi-year dataset assembly.
Verifies:
- Daily ingestion coordination and temporal concatenation.
- Monotonic chronological ordering.
- Application of geographic, observational, and analysis masks.
- Weekly and monthly aggregation integration.
- Time-varying missing observations across multiple cells and dates.
- Mask semantic preservation across temporal aggregation.
- Error handling on missing dates or invalid time intervals.
"""

from datetime import date, datetime
from unittest.mock import MagicMock
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.dataset_assembly import (
    assemble_multi_year_dataset,
    DatasetAssemblyError,
)
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


class MockOISSTIngestor:
    """Mock ingestor returning synthetic daily OISST datasets."""

    def __init__(self, fail_on_date: str = None, gap_date: str = None):
        self.fail_on_date = fail_on_date
        self.gap_date = gap_date

    def fetch_day(self, target_date: date, **kwargs) -> xr.Dataset:
        date_str = target_date.strftime("%Y-%m-%d")
        if self.fail_on_date and date_str == self.fail_on_date:
            raise RuntimeError(f"Simulated network download failure for {date_str}")

        # Return a single-day synthetic dataset with squeeze zlev
        ds = create_synthetic_oisst_dataset(
            start_date=date_str,
            num_days=1,
            include_land_cells=True,
        )
        ds_squeezed = ds.isel(zlev=0)

        # Inject transient ocean gaps on specific date
        if self.gap_date and date_str == self.gap_date:
            sst_vals = ds_squeezed["sst"].values.copy()
            # Cloud gap at (20, 20)
            sst_vals[0, 20, 20] = np.nan
            ds_squeezed["sst"].values = sst_vals

        return ds_squeezed


def test_assemble_multi_year_dataset_success():
    mock_ingestor = MockOISSTIngestor()
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2021-01-05",
        ingestor=mock_ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=False,  # Use synthetic mask for standalone test
    )

    # 5 daily timesteps
    assert len(ds.time) == 5
    # Strict monotonic chronological order
    assert np.all(np.diff(ds.time.values.astype(np.int64)) > 0)

    # Masks attached with correct dimensions
    assert "geographic_ocean_mask" in ds
    assert ds["geographic_ocean_mask"].dims == ("lat", "lon")
    assert ds["geographic_ocean_mask"].dtype == bool

    assert "valid_sst_mask" in ds
    assert ds["valid_sst_mask"].dims == ("time", "lat", "lon")
    assert ds["valid_sst_mask"].dtype == bool

    assert "analysis_mask" in ds
    assert ds["analysis_mask"].dims == ("time", "lat", "lon")
    assert ds["analysis_mask"].dtype == bool

    # Land cells must be masked with NaN
    geo_mask = ds["geographic_ocean_mask"].values
    land_cells_sst = ds["sst"].values[:, ~geo_mask]
    assert np.all(np.isnan(land_cells_sst))

    # Metadata verified
    assert ds.attrs["start_date"] == "2021-01-01"
    assert ds.attrs["end_date"] == "2021-01-05"
    assert ds.attrs["temporal_resolution"] == "daily"


def test_assemble_with_weekly_aggregation():
    mock_ingestor = MockOISSTIngestor()
    ds = assemble_multi_year_dataset(
        start_date="2021-01-04",
        end_date="2021-01-17",
        ingestor=mock_ingestor,
        temporal_resolution="weekly",
        apply_masks=True,
        use_official_mask=False,
    )

    # 14 days Monday-Sunday = exactly 2 W-MON weekly bins
    assert len(ds.time) == 2
    assert pd.to_datetime(ds.time.values[0]).strftime("%Y-%m-%d") == "2021-01-04"
    assert pd.to_datetime(ds.time.values[1]).strftime("%Y-%m-%d") == "2021-01-11"
    assert ds.attrs["temporal_resolution"] == "weekly"

    # Static mask must remain 2D boolean ('lat', 'lon'), NOT averaged
    assert ds["geographic_ocean_mask"].dims == ("lat", "lon")
    assert ds["geographic_ocean_mask"].dtype == bool

    # Time-dependent masks must be 3D boolean
    assert ds["valid_sst_mask"].dims == ("time", "lat", "lon")
    assert ds["valid_sst_mask"].dtype == bool
    assert ds["analysis_mask"].dims == ("time", "lat", "lon")
    assert ds["analysis_mask"].dtype == bool


def test_assemble_time_varying_missing_observations():
    """Verify time-dependent masks correctly track transient gaps across multiple dates."""
    mock_ingestor = MockOISSTIngestor(gap_date="2021-01-03")
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2021-01-05",
        ingestor=mock_ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=False,
    )

    geo_mask = ds["geographic_ocean_mask"]
    valid_mask = ds["valid_sst_mask"]
    analysis_mask = ds["analysis_mask"]

    # Cell (20, 20) is an ocean cell
    assert bool(geo_mask.values[20, 20]) is True

    # On day 2021-01-03 (index 2): cell (20, 20) is missing
    assert bool(valid_mask.values[2, 20, 20]) is False
    assert bool(analysis_mask.values[2, 20, 20]) is False
    assert np.isnan(ds["sst"].values[2, 20, 20])

    # On other days: cell (20, 20) is valid
    assert bool(valid_mask.values[0, 20, 20]) is True
    assert bool(analysis_mask.values[0, 20, 20]) is True
    assert np.isfinite(ds["sst"].values[0, 20, 20])


def test_assemble_invalid_date_range_raises():
    mock_ingestor = MockOISSTIngestor()
    with pytest.raises(DatasetAssemblyError, match="start_date.*cannot be after end_date"):
        assemble_multi_year_dataset(
            start_date="2022-01-01",
            end_date="2021-01-01",
            ingestor=mock_ingestor,
        )


def test_assemble_missing_date_raises():
    mock_ingestor = MockOISSTIngestor(fail_on_date="2021-01-03")
    with pytest.raises(DatasetAssemblyError, match="missing.*2021-01-03"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-05",
            ingestor=mock_ingestor,
            use_official_mask=False,
        )


def test_assemble_spatial_domain_slicing_and_mask_consistency(tmp_path):
    """
    Verify spatial_domain slices consistently in both fast-cached and per-day paths,
    normalizes descending coordinates, and attaches domain-matched masks/areas.
    """
    from pathlib import Path
    from oceanx.oceanx_engine.config.settings import BoundingBox, OceanXSettings
    from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
    from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas

    cache_dir = tmp_path / "cache_sub"
    cfg = OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False)
    cache = NetCDFCache(cache_dir=cache_dir)
    ingestor = OISSTIngestor(config=cfg, cache=cache)

    # Save 3 descending-lat daily NetCDFs covering 2024-02-28..2024-03-01 (leap year)
    for d in ("2024-02-28", "2024-02-29", "2024-03-01"):
        ds_day = create_synthetic_oisst_dataset(
            start_date=d,
            num_days=1,
            ascending_lat=False,
            include_land_cells=True,
        )
        key = ingestor.get_cache_key(d, subset_bob=True)
        cache.atomic_save_dataset(
            key=key,
            ds=ds_day,
            extra_metadata={"date": d, "bbox": cfg.bbox.model_dump(), "spatial_res": 0.25},
        )

    sub_bbox = BoundingBox(lat_min=7.0, lat_max=12.0, lon_min=82.0, lon_max=88.0)

    # 1. Fast cached assembly path
    ds_fast = assemble_multi_year_dataset(
        start_date="2024-02-28",
        end_date="2024-03-01",
        ingestor=ingestor,
        apply_masks=True,
        use_official_mask=False,
        spatial_domain=sub_bbox,
        allow_download=False,
        verify_checksum=True,
    )

    # 2. Per-day fetch path equivalence
    class _PerDayIngestor:
        config = cfg

        def fetch_day(self, target_date, **kwargs):
            return ingestor.fetch_day(target_date, **kwargs)

    # Assign outside the class body: a class-body ``cache = cache`` would be a
    # class-local name lookup and would not see the enclosing function local.
    _PerDayIngestor.cache = cache

    ds_per_day = assemble_multi_year_dataset(
        start_date="2024-02-28",
        end_date="2024-03-01",
        ingestor=_PerDayIngestor(),
        apply_masks=True,
        use_official_mask=False,
        spatial_domain=sub_bbox,
        allow_download=False,
        verify_checksum=True,
    )

    assert ds_fast["sst"].shape == (3, 1, 20, 24)
    assert ds_per_day["sst"].shape == (3, 1, 20, 24)
    # Canonical ascending lat orientation enforced
    assert np.all(np.diff(ds_fast.lat.values) > 0)
    assert ds_fast.lat.values[0] == pytest.approx(7.125, abs=0.01)
    assert ds_fast.lat.values[-1] == pytest.approx(11.875, abs=0.01)
    assert ds_fast.lon.values[0] == pytest.approx(82.125, abs=0.01)
    assert ds_fast.lon.values[-1] == pytest.approx(87.875, abs=0.01)
    # Leap year timestamp preserved
    assert [pd.Timestamp(t).strftime("%Y-%m-%d") for t in ds_fast.time.values] == [
        "2024-02-28",
        "2024-02-29",
        "2024-03-01",
    ]
    assert list(ds_fast.time.values) == list(ds_per_day.time.values)
    assert np.allclose(ds_fast["sst"].values, ds_per_day["sst"].values, equal_nan=True)
    assert np.array_equal(ds_fast["geographic_ocean_mask"].values, ds_per_day["geographic_ocean_mask"].values)

    # Verify masks & authalic cell areas match subdomain dimensions
    assert ds_fast["geographic_ocean_mask"].shape == (20, 24)
    areas = compute_exact_grid_cell_areas(ds_fast.lat.values, ds_fast.lon.values)
    assert areas.shape == (20, 24)


def test_parse_cf_time_units_and_reject_malformed(tmp_path):
    """Verify CF time parsing across non-1978 epochs, hour/second units, and explicit rejection of malformed units."""
    import netCDF4
    from oceanx.oceanx_engine.ingestion.dataset_assembly import parse_cf_time_variable

    nc_path = tmp_path / "cf_time_test.nc"
    with netCDF4.Dataset(nc_path, "w") as nc:
        nc.createDimension("time", 1)
        t_hours = nc.createVariable("time_hours", "f8", ("time",))
        t_hours.units = "hours since 2022-06-01 06:00:00"
        t_hours.calendar = "proleptic_gregorian"
        t_hours[:] = [6.0]

        t_bad = nc.createVariable("time_bad", "f8", ("time",))
        t_bad.units = "months since 2020-01-01"
        t_bad[:] = [1.0]

        t_missing = nc.createVariable("time_missing_units", "f8", ("time",))
        t_missing[:] = [10.0]

    with netCDF4.Dataset(nc_path, "r") as nc:
        parsed = parse_cf_time_variable(nc.variables["time_hours"], filename="cf_time_test.nc")
        assert parsed == [pd.Timestamp("2022-06-01 12:00:00")]

        with pytest.raises(DatasetAssemblyError, match="Unsupported or malformed CF time units"):
            parse_cf_time_variable(nc.variables["time_bad"], filename="cf_time_test.nc")

        with pytest.raises(DatasetAssemblyError, match="Missing or empty CF 'units'"):
            parse_cf_time_variable(nc.variables["time_missing_units"], filename="cf_time_test.nc")


def test_assemble_fast_path_detects_corrupt_truncated_and_checksum_tampered_files(tmp_path):
    """Verify fast cached assembly raises CacheCorruptionError on tampered checksums, 0-byte, and truncated files."""
    from oceanx.oceanx_engine.config.settings import OceanXSettings
    from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError, NetCDFCache

    cache_dir = tmp_path / "cache_corrupt"
    cfg = OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False)
    cache = NetCDFCache(cache_dir=cache_dir)
    ingestor = OISSTIngestor(config=cfg, cache=cache)

    dates = ("2021-01-01", "2021-01-02")
    for d in dates:
        ds_day = create_synthetic_oisst_dataset(start_date=d, num_days=1)
        key = ingestor.get_cache_key(d, subset_bob=True)
        cache.atomic_save_dataset(
            key=key,
            ds=ds_day,
            extra_metadata={"date": d, "bbox": cfg.bbox.model_dump(), "spatial_res": 0.25},
        )

    # 1. Tamper day-2 file to break SHA-256 while remaining readable NetCDF
    p2 = cache.get_path(ingestor.get_cache_key("2021-01-02", subset_bob=True))
    with open(p2, "ab") as fp:
        fp.write(b"\x00tamper")

    with pytest.raises(CacheCorruptionError, match="Checksum verification failed"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=ingestor,
            use_official_mask=False,
            allow_download=False,
            verify_checksum=True,
        )

    # 2. Replace day-2 with truncated unreadable bytes
    with open(p2, "wb") as fp:
        fp.write(b"CDF\x01corrupted_truncated")
    with pytest.raises(CacheCorruptionError, match="Corrupted|Checksum verification failed"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=ingestor,
            use_official_mask=False,
            allow_download=False,
            verify_checksum=False,
        )

    # 3. Replace day-2 with 0-byte empty file
    p2.write_bytes(b"")
    with pytest.raises(CacheCorruptionError, match="empty"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=ingestor,
            use_official_mask=False,
            allow_download=False,
            verify_checksum=True,
        )


def test_assemble_invalid_and_out_of_coverage_spatial_domains(tmp_path):
    """Verify invalid or out-of-coverage spatial domains raise explicit DatasetAssemblyError / CoordinateError."""
    from oceanx.oceanx_engine.config.settings import BoundingBox
    from oceanx.oceanx_engine.ingestion.validation import CoordinateError

    mock_ingestor = MockOISSTIngestor()

    with pytest.raises(DatasetAssemblyError, match="Invalid spatial_domain latitudes"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=mock_ingestor,
            spatial_domain=BoundingBox(lat_min=15.0, lat_max=5.0, lon_min=80.0, lon_max=90.0),
            use_official_mask=False,
        )

    with pytest.raises(DatasetAssemblyError, match="at least one 0.25° grid cell"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=mock_ingestor,
            spatial_domain=BoundingBox(lat_min=8.0, lat_max=8.1, lon_min=82.0, lon_max=84.0),
            use_official_mask=False,
        )

    with pytest.raises(CoordinateError, match="outside dataset coverage"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=mock_ingestor,
            spatial_domain=BoundingBox(lat_min=2.0, lat_max=10.0, lon_min=80.0, lon_max=90.0),
            use_official_mask=False,
        )


def test_exact_date_mismatch_rejected_in_cached_and_per_day_paths(tmp_path):
    """
    Verify both cached and per-day assembly paths reject NetCDF files whose internal timestamps
    are unique and match the day count but do not match the exact requested daily sequence.
    """
    from oceanx.oceanx_engine.config.settings import OceanXSettings
    from oceanx.oceanx_engine.ingestion.cache import NetCDFCache

    cache_dir = tmp_path / "date_mismatch_cache"
    cfg = OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False)
    cache = NetCDFCache(cache_dir=cache_dir)
    ingestor = OISSTIngestor(config=cfg, cache=cache)

    # Cached fast path: save valid file for 2021-01-02 carrying internal date 2021-01-05
    date_map = {
        "2021-01-01": "2021-01-01",
        "2021-01-02": "2021-01-05",
        "2021-01-03": "2021-01-03",
    }
    for fname_date, internal_date in date_map.items():
        ds_day = create_synthetic_oisst_dataset(start_date=internal_date, num_days=1, include_land_cells=True)
        cache.atomic_save_dataset(
            key=ingestor.get_cache_key(fname_date, subset_bob=True),
            ds=ds_day,
            extra_metadata={"date": fname_date, "bbox": cfg.bbox.model_dump(), "spatial_res": 0.25},
        )

    with pytest.raises(DatasetAssemblyError, match="Timestamp mismatch in cached file"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-03",
            ingestor=ingestor,
            use_official_mask=False,
            allow_download=False,
            verify_checksum=True,
        )

    # Per-day fetch path: mock ingestor returning 2021-01-01, 2021-01-05, 2021-01-03
    class _ShiftedPerDayIngestor:
        config = cfg

        def fetch_day(self, target_date, **kwargs):
            actual = date_map.get(target_date.strftime("%Y-%m-%d"), target_date.strftime("%Y-%m-%d"))
            return create_synthetic_oisst_dataset(start_date=actual, num_days=1, include_land_cells=True)

    with pytest.raises(DatasetAssemblyError, match="Timestamp mismatch in fetched day"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-03",
            ingestor=_ShiftedPerDayIngestor(),
            use_official_mask=False,
            allow_download=False,
        )

    # Per-day fetch path with swapped internal dates (2021-01-01 <-> 2021-01-02) must also fail
    swapped_map = {
        "2021-01-01": "2021-01-02",
        "2021-01-02": "2021-01-01",
        "2021-01-03": "2021-01-03",
    }

    class _SwappedPerDayIngestor:
        config = cfg

        def fetch_day(self, target_date, **kwargs):
            actual = swapped_map[target_date.strftime("%Y-%m-%d")]
            return create_synthetic_oisst_dataset(start_date=actual, num_days=1, include_land_cells=True)

    with pytest.raises(DatasetAssemblyError, match="Timestamp mismatch in fetched day"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-03",
            ingestor=_SwappedPerDayIngestor(),
            use_official_mask=False,
            allow_download=False,
        )

    # Cached duplicate internal date (two files both carry 2021-01-01) must fail
    dup_cache_dir = tmp_path / "dup_date_cache"
    dup_cfg = OceanXSettings(cache_dir=dup_cache_dir, allow_remote_downloads=False)
    dup_cache = NetCDFCache(cache_dir=dup_cache_dir)
    dup_ingestor = OISSTIngestor(config=dup_cfg, cache=dup_cache)
    for fname_date, internal_date in {"2021-01-01": "2021-01-01", "2021-01-02": "2021-01-01"}.items():
        ds_d = create_synthetic_oisst_dataset(start_date=internal_date, num_days=1, include_land_cells=True)
        dup_cache.atomic_save_dataset(
            key=dup_ingestor.get_cache_key(fname_date, subset_bob=True),
            ds=ds_d,
            extra_metadata={"date": fname_date, "bbox": dup_cfg.bbox.model_dump(), "spatial_res": 0.25},
        )
    with pytest.raises(DatasetAssemblyError, match="Timestamp mismatch in cached file"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=dup_ingestor,
            use_official_mask=False,
            allow_download=False,
            verify_checksum=True,
        )

    # Out-of-range date in per-day path (2021-01-10 outside 2021-01-01..2021-01-02)
    class _OutOfRangeIngestor:
        config = dup_cfg

        def fetch_day(self, target_date, **kwargs):
            d_use = "2021-01-10" if target_date.strftime("%Y-%m-%d") == "2021-01-02" else target_date.strftime("%Y-%m-%d")
            return create_synthetic_oisst_dataset(start_date=d_use, num_days=1, include_land_cells=True)

    with pytest.raises(DatasetAssemblyError, match="Timestamp mismatch in fetched day"):
        assemble_multi_year_dataset(
            start_date="2021-01-01",
            end_date="2021-01-02",
            ingestor=_OutOfRangeIngestor(),
            use_official_mask=False,
            allow_download=False,
        )

    # DatasetService.get_dataset_coverage must also flag filename-vs-internal date mismatches as invalid
    from pathlib import Path
    import shutil
    from oceanx.api.services.dataset_service import DatasetService
    from oceanx.oceanx_engine.config.settings import get_data_dir

    mask_src = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if mask_src.exists():
        ds_data_dir = tmp_path / "cov_data"
        (ds_data_dir / "ancillary").mkdir(parents=True, exist_ok=True)
        shutil.copy2(mask_src, ds_data_dir / "ancillary" / "lsmask.oisst.nc")
        shutil.copytree(cache_dir, ds_data_dir / "cache")
        cov = DatasetService(data_dir=ds_data_dir).get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")
        assert cov.invalid_file_count == 1
        assert any("oisst_bob_20210102.nc" in msg and "does not match filename date" in msg for msg in cov.invalid_files)
        assert cov.unique_available_valid_dates == 2


@pytest.mark.real_noaa
def test_real_1826_day_noaa_archive_exact_daily_sequence():
    """Verify the full 5-year 2021-2025 cached NOAA OISST archive passes exact daily timestamp validation."""
    from pathlib import Path
    from oceanx.oceanx_engine.config.settings import OceanXSettings
    from oceanx.oceanx_engine.ingestion.cache import NetCDFCache

    cache_dir = Path("data/cache")
    expected_dates = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    if not (cache_dir / "cache_manifest.json").exists() or not all(
        (cache_dir / f"oisst_bob_{d:%Y%m%d}.nc").exists() for d in expected_dates
    ):
        pytest.skip("Full 1,826-day NOAA local cache not present.")

    cfg = OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False)
    ingestor = OISSTIngestor(config=cfg, cache=NetCDFCache(cache_dir=cache_dir))
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        ingestor=ingestor,
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
        verify_checksum=True,
    )
    assert len(ds.time) == 1826
    expected = [d.strftime("%Y-%m-%d") for d in pd.date_range("2021-01-01", "2025-12-31", freq="D")]
    actual = [pd.Timestamp(t).strftime("%Y-%m-%d") for t in ds.time.values]
    assert actual == expected

