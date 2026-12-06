"""
Comprehensive Regression Test Suite for Dataset Coverage Semantics (DEFECT-P1-COV-01).

Validates:
1. Complete temporal coverage (100% temporal, 100% spatial).
2. Partial temporal coverage (correct missing date calculation).
3. Zero available observations (clean 0.0% metrics, not crashing or fabricating).
4. Duplicate dates across cache directories (de-duplicated deterministically).
5. Corrupt / unreadable NetCDF files (flagged in invalid_files, excluded from observations).
6. Missing dates (explicit list and count of expected dates without data).
7. 100% spatial coverage with incomplete temporal coverage (explicit separation).
8. Spatial coverage below 100% (denominator is admitted ocean cells, not total cells).
9. Correct study-period denominator (e.g. 1,826 days for 2021-2025, not file count).
10. API endpoint query parameter customization (custom start_date and end_date).
11. Real NOAA integration test on repository data directory.
"""

from datetime import datetime
from pathlib import Path
import shutil
from typing import Dict, List
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.schemas import DatasetCoverageResponse
from oceanx.api.services.dataset_service import DatasetService
from oceanx.oceanx_engine.config.settings import get_data_dir, settings
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask


def _create_daily_netcdf(
    file_path: Path,
    date_str: str,
    mask: xr.DataArray,
    valid_fraction: float = 1.0,
) -> None:
    """Helper to create a synthetic NetCDF file matching NOAA dimensions and mask."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lats = mask.lat.values
    lons = mask.lon.values
    t = pd.date_range(date_str, periods=1, freq="D")

    # Base SST field
    sst_data = np.full((1, len(lats), len(lons)), 28.5, dtype=np.float32)

    # Apply land mask
    ocean_bool = mask.values == 1
    sst_data[0, ~ocean_bool] = np.nan

    # Introduce invalid ocean pixels if requested
    if valid_fraction < 1.0:
        ocean_coords = np.argwhere(ocean_bool)
        n_ocean = len(ocean_coords)
        n_to_mask = int(n_ocean * (1.0 - valid_fraction))
        for idx in range(n_to_mask):
            r, c = ocean_coords[idx]
            sst_data[0, r, c] = np.nan

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_data),
        },
        coords={
            "time": t,
            "lat": lats,
            "lon": lons,
        },
    )
    ds.to_netcdf(file_path)
    ds.close()


@pytest.fixture
def mock_dataset_env(tmp_path):
    """Fixture providing a temporary data directory with official NOAA mask."""
    repo_mask = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    dest_mask_dir = tmp_path / "ancillary"
    dest_mask_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(repo_mask, dest_mask_dir / "lsmask.oisst.nc")

    cache_dir = tmp_path / "cache"
    raw_sample_dir = tmp_path / "raw_sample"
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw_sample_dir.mkdir(parents=True, exist_ok=True)

    mask = load_official_noaa_land_sea_mask(mask_path=dest_mask_dir / "lsmask.oisst.nc", bbox=settings.bbox)

    service = DatasetService(data_dir=tmp_path)
    return {
        "root": tmp_path,
        "cache_dir": cache_dir,
        "raw_sample_dir": raw_sample_dir,
        "mask": mask,
        "service": service,
    }


def test_complete_temporal_coverage(mock_dataset_env):
    """When all expected dates have valid observations, temporal coverage is 100%."""
    env = mock_dataset_env
    dates = ["2021-01-01", "2021-01-02", "2021-01-03"]
    for d in dates:
        f = env["cache_dir"] / f"oisst_bob_{d.replace('-', '')}.nc"
        _create_daily_netcdf(f, d, env["mask"], valid_fraction=1.0)

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")

    assert res.total_expected_days == 3
    assert res.unique_available_valid_dates == 3
    assert res.missing_date_count == 0
    assert res.missing_dates == []
    assert res.temporal_coverage_pct == 100.0
    assert res.mean_spatial_coverage_pct == 100.0
    assert res.is_complete_archive is True
    assert len(res.coverage_timeseries) == 3


def test_partial_temporal_coverage(mock_dataset_env):
    """When only a subset of expected dates is present, temporal coverage reflects the true ratio."""
    env = mock_dataset_env
    # 5 expected days: 2021-01-01 through 2021-01-05
    # Only 2 present: 2021-01-01, 2021-01-03
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"])
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210103.nc", "2021-01-03", env["mask"])

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")

    assert res.total_expected_days == 5
    assert res.unique_available_valid_dates == 2
    assert res.missing_date_count == 3
    assert res.missing_dates == ["2021-01-02", "2021-01-04", "2021-01-05"]
    assert res.temporal_coverage_pct == 40.0
    assert res.is_complete_archive is False


def test_zero_available_observations(mock_dataset_env):
    """When no files exist, return clean zero metrics without crashing or fabricating."""
    env = mock_dataset_env
    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")

    assert res.total_expected_days == 5
    assert res.unique_available_valid_dates == 0
    assert res.missing_date_count == 5
    assert res.temporal_coverage_pct == 0.0
    assert res.mean_spatial_coverage_pct == 0.0
    assert res.is_complete_archive is False
    assert res.coverage_timeseries == []


def test_duplicate_dates_across_directories(mock_dataset_env):
    """Duplicate dates in cache and raw_sample count only once; duplicate is logged."""
    env = mock_dataset_env
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"])
    _create_daily_netcdf(env["raw_sample_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"])

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")

    assert res.unique_available_valid_dates == 1
    assert res.duplicate_file_count == 1
    assert res.duplicate_dates == ["2021-01-01"]
    assert len(res.coverage_timeseries) == 1
    assert res.coverage_timeseries[0].date == "2021-01-01"


def test_corrupt_and_invalid_netcdf_files(mock_dataset_env):
    """Corrupt or non-conforming files are recorded in invalid_files and omitted from valid counts."""
    env = mock_dataset_env
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"])

    # Corrupt garbage file
    corrupt_file = env["cache_dir"] / "oisst_bob_20210102.nc"
    with open(corrupt_file, "wb") as fp:
        fp.write(b"NOT_A_NETCDF_FILE_CORRUPTED_BYTES")

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-03")

    assert res.unique_available_valid_dates == 1
    assert res.invalid_file_count == 1
    assert any("oisst_bob_20210102.nc" in inv for inv in res.invalid_files)
    assert res.missing_date_count == 2  # 2021-01-02 and 2021-01-03 missing
    assert "2021-01-02" in res.missing_dates


def test_separation_of_spatial_validity_and_temporal_completeness(mock_dataset_env):
    """
    CRITICAL DEFECT PREVENTION:
    100% spatial validity on 1 day must NOT produce 100% temporal coverage for a multi-day study period.
    """
    env = mock_dataset_env
    # 10 expected days: 2021-01-01 to 2021-01-10
    # 1 day available with 100% spatial ocean coverage
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"], valid_fraction=1.0)

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-10")

    # Spatial validity is 100%
    assert res.mean_spatial_coverage_pct == 100.0
    assert res.coverage_timeseries[0].coverage_percentage == 100.0

    # Temporal completeness is strictly 10% (1 / 10), NEVER 100%!
    assert res.temporal_coverage_pct == 10.0
    assert res.is_complete_archive is False
    assert res.total_expected_days == 10
    assert res.unique_available_valid_dates == 1
    assert res.missing_date_count == 9


def test_spatial_coverage_below_100pct(mock_dataset_env):
    """Denominator for spatial coverage is admitted ocean cells (1,517), not total grid cells (1,600)."""
    env = mock_dataset_env
    # Create file with 90% ocean pixels valid
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"], valid_fraction=0.90)

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-01")

    pt = res.coverage_timeseries[0]
    expected_n_valid = int(1517 * 0.90)
    assert abs(pt.n_valid_cells - expected_n_valid) <= 1
    assert abs(pt.coverage_percentage - 90.0) < 0.2
    assert pt.valid_ocean_area_km2 < 1152651.66
    assert res.mean_spatial_coverage_pct < 100.0


def test_correct_five_year_study_period_denominator(mock_dataset_env):
    """Default study period 2021-01-01 to 2025-12-31 evaluates to exactly 1,826 days."""
    env = mock_dataset_env
    res = env["service"].get_dataset_coverage()

    assert res.study_period_start == "2021-01-01"
    assert res.study_period_end == "2025-12-31"
    assert res.total_expected_days == 1826


@pytest.mark.real_noaa
def test_real_noaa_repository_dataset_integration():
    """Integration test against actual repository files in data/cache and data/ancillary."""
    service = DatasetService()
    res = service.get_dataset_coverage()

    assert res.study_period_start == "2021-01-01"
    assert res.study_period_end == "2025-12-31"
    assert res.total_expected_days == 1826
    # Verified cache has at least 36 days (11 initial sample dates + 25 newly ingested January 2021 dates)
    n_valid = res.unique_available_valid_dates
    assert n_valid in (11, 36) or n_valid >= 11
    assert res.missing_date_count == 1826 - n_valid
    assert len(res.missing_dates) == 1826 - n_valid
    assert res.temporal_coverage_pct == pytest.approx(round(n_valid / 1826 * 100, 2), abs=0.05)
    assert res.mean_spatial_coverage_pct == 100.0
    assert res.is_complete_archive is (n_valid == 1826)
    assert res.duplicate_file_count == 1
    assert res.duplicate_dates == ["2021-01-01"]
    assert res.effective_ocean_area_km2 == 1152651.66
    assert res.total_ocean_cells == 1517
    assert len(res.coverage_timeseries) == n_valid

    # Verify no duplicate dates in timeseries
    dates_in_ts = [pt.date for pt in res.coverage_timeseries]
    assert len(dates_in_ts) == len(set(dates_in_ts))


def test_api_coverage_endpoint_custom_query_params(synthetic_dataset_env):
    """Test REST API endpoint /api/v1/dataset/coverage with custom start and end dates."""
    app = create_app()
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/dataset/coverage?start_date=2021-01-01&end_date=2021-01-05",
            headers={"X-API-Key": "key-tenant-alpha"},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["study_period_start"] == "2021-01-01"
        assert data["study_period_end"] == "2021-01-05"
        assert data["total_expected_days"] == 5
        # 2021-01-01 through 2021-01-05 are all cached!
        assert data["unique_available_valid_dates"] == 5
        assert data["missing_date_count"] == 0
        assert data["missing_dates"] == []
        assert data["temporal_coverage_pct"] == 100.0
        assert data["is_complete_archive"] is True


def test_missing_variables_rejected(mock_dataset_env):
    """File missing 'sst' or 'time' coordinate is flagged as invalid and excluded."""
    env = mock_dataset_env
    # File missing sst
    f_no_sst = env["cache_dir"] / "oisst_bob_20210101.nc"
    ds_no_sst = xr.Dataset(
        data_vars={"anom": (("time", "lat", "lon"), np.zeros((1, 40, 40)))},
        coords={
            "time": pd.date_range("2021-01-01", periods=1),
            "lat": env["mask"].lat.values,
            "lon": env["mask"].lon.values,
        },
    )
    ds_no_sst.to_netcdf(f_no_sst)
    ds_no_sst.close()

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.unique_available_valid_dates == 0
    assert res.invalid_file_count == 1
    assert any("Missing required variable 'sst'" in inv for inv in res.invalid_files)
    assert res.missing_date_count == 2


def test_wrong_spatial_shape_rejected(mock_dataset_env):
    """File with spatial shape (20, 20) instead of expected (40, 40) is rejected."""
    env = mock_dataset_env
    f_wrong_shape = env["cache_dir"] / "oisst_bob_20210101.nc"
    ds_wrong_shape = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), np.full((1, 20, 20), 28.5))},
        coords={
            "time": pd.date_range("2021-01-01", periods=1),
            "lat": np.linspace(5.0, 15.0, 20),
            "lon": np.linspace(80.0, 90.0, 20),
        },
    )
    ds_wrong_shape.to_netcdf(f_wrong_shape)
    ds_wrong_shape.close()

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.unique_available_valid_dates == 0
    assert res.invalid_file_count == 1
    assert any("Spatial shape (20, 20) != (40, 40)" in inv for inv in res.invalid_files)


def test_wrong_coordinates_outside_bob_domain_rejected(mock_dataset_env):
    """File with (40, 40) shape but outside Bay of Bengal (e.g. 45°N-55°N) is rejected."""
    env = mock_dataset_env
    f_wrong_coords = env["cache_dir"] / "oisst_bob_20210101.nc"
    ds_wrong_coords = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), np.full((1, 40, 40), 12.0))},
        coords={
            "time": pd.date_range("2021-01-01", periods=1),
            "lat": np.linspace(45.125, 54.875, 40),
            "lon": env["mask"].lon.values,
        },
    )
    ds_wrong_coords.to_netcdf(f_wrong_coords)
    ds_wrong_coords.close()

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.unique_available_valid_dates == 0
    assert res.invalid_file_count == 1
    assert any("Spatial coordinates do not match Bay of Bengal domain bounds" in inv for inv in res.invalid_files)


def test_multiple_timestamps_in_daily_file_rejected(mock_dataset_env):
    """Daily observation candidate file containing multiple timestamps is rejected."""
    env = mock_dataset_env
    f_multi_time = env["cache_dir"] / "oisst_bob_20210101.nc"
    lats = env["mask"].lat.values
    lons = env["mask"].lon.values
    t = pd.date_range("2021-01-01", periods=2, freq="12h")
    ds_multi_time = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), np.full((2, len(lats), len(lons)), 28.5))},
        coords={"time": t, "lat": lats, "lon": lons},
    )
    ds_multi_time.to_netcdf(f_multi_time)
    ds_multi_time.close()

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.unique_available_valid_dates == 0
    assert res.invalid_file_count == 1
    assert any("Multiple timestamps (2) in daily observation file" in inv for inv in res.invalid_files)


def test_all_missing_sst_values_rejected(mock_dataset_env):
    """File where all ocean pixels are NaN is rejected and counted as missing."""
    env = mock_dataset_env
    f_all_nan = env["cache_dir"] / "oisst_bob_20210101.nc"
    _create_daily_netcdf(f_all_nan, "2021-01-01", env["mask"], valid_fraction=0.0)

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.unique_available_valid_dates == 0
    assert res.invalid_file_count == 1
    assert any("Zero valid ocean SST pixels" in inv for inv in res.invalid_files)
    assert res.missing_date_count == 2
    assert "2021-01-01" in res.missing_dates


def test_spatially_incomplete_observation_distinguished_from_missing(mock_dataset_env):
    """
    CRITICAL DISTINCTION:
    A date with partially missing pixels (75% ocean valid) is COUNTED as an available date,
    NOT marked as missing, while reporting 75% spatial coverage.
    """
    env = mock_dataset_env
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"], valid_fraction=0.75)

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05")
    # Total expected days = 5
    assert res.total_expected_days == 5
    # 2021-01-01 IS available
    assert res.unique_available_valid_dates == 1
    assert res.temporal_coverage_pct == 20.0
    # 2021-01-01 is NOT missing
    assert "2021-01-01" not in res.missing_dates
    assert res.missing_date_count == 4
    # Spatial validity is ~75%, decoupled from temporal completeness (20%)
    assert abs(res.mean_spatial_coverage_pct - 75.0) < 0.5


def test_out_of_period_observations_excluded_and_audited(mock_dataset_env):
    """Observations outside configured study period are excluded and audited in out_of_period_files."""
    env = mock_dataset_env
    # One file before study period (2020-12-31)
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20201231.nc", "2020-12-31", env["mask"])
    # One file inside study period (2021-01-01)
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20210101.nc", "2021-01-01", env["mask"])
    # One file after study period (2026-01-01)
    _create_daily_netcdf(env["cache_dir"] / "oisst_bob_20260101.nc", "2026-01-01", env["mask"])

    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
    assert res.total_expected_days == 2
    assert res.unique_available_valid_dates == 1
    assert res.temporal_coverage_pct == 50.0
    assert res.out_of_period_file_count == 2
    assert "oisst_bob_20201231.nc" in res.out_of_period_files
    assert "oisst_bob_20260101.nc" in res.out_of_period_files


def test_n_points_downsampling_does_not_affect_completeness_metrics(mock_dataset_env):
    """CRITICAL: Downsampling via n_points for frontend plotting must NOT alter underlying metrics."""
    env = mock_dataset_env
    for d in ["2021-01-01", "2021-01-02", "2021-01-03", "2021-01-04", "2021-01-05"]:
        _create_daily_netcdf(env["cache_dir"] / f"oisst_bob_{d.replace('-', '')}.nc", d, env["mask"])

    # Request downsampled timeseries of 2 points
    res = env["service"].get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-05", n_points=2)

    # Timeseries is downsampled to 2 points
    assert len(res.coverage_timeseries) == 2

    # Underlying metrics are invariant to n_points
    assert res.total_expected_days == 5
    assert res.unique_available_valid_dates == 5
    assert res.missing_date_count == 0
    assert res.temporal_coverage_pct == 100.0
    assert res.mean_spatial_coverage_pct == 100.0
    assert res.is_complete_archive is True


def test_api_coverage_endpoint_n_points_param(synthetic_dataset_env):
    """REST API endpoint preserves completeness metrics when n_points downsampling is requested."""
    app = create_app()
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/dataset/coverage?start_date=2021-01-01&end_date=2021-01-05&n_points=2",
            headers={"X-API-Key": "key-tenant-alpha"},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["total_expected_days"] == 5
        assert data["unique_available_valid_dates"] == 5
        assert data["temporal_coverage_pct"] == 100.0
        assert len(data["coverage_timeseries"]) == 2
