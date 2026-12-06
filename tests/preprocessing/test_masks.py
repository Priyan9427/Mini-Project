"""
Tests for separate geographic ocean mask, valid SST mask, and analysis mask.
Tests time-varying missing observations vs permanent land cells.
"""

from pathlib import Path
import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, get_data_dir
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, VariableError
from oceanx.oceanx_engine.preprocessing.masks import (
    load_official_noaa_land_sea_mask,
    create_geographic_ocean_mask,
    create_valid_sst_mask,
    create_analysis_mask,
    calculate_grid_cell_coverage,
    calculate_geographic_ocean_fraction,
    calculate_area_weighted_coverage,
    calculate_coverage_fraction,
    verify_pilot_coverage,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_mask_separation_static():
    ds = create_synthetic_oisst_dataset(include_land_cells=True)
    geo_mask = create_geographic_ocean_mask(ds, use_official_mask=False)
    valid_mask = create_valid_sst_mask(ds)
    analysis_mask = create_analysis_mask(geo_mask, valid_mask)

    assert geo_mask.name == "geographic_ocean_mask"
    assert valid_mask.name == "valid_sst_mask"
    assert analysis_mask.name == "analysis_mask"

    # For static clean dataset with no transient cloud holes, all valid ocean cells are in analysis mask
    assert int(analysis_mask.isel(time=0).sum().values) == int(geo_mask.sum().values)
    assert calculate_coverage_fraction(analysis_mask.isel(time=0)) > 0.85


def test_missing_ocean_observation_vs_permanent_land():
    """
    Test scenario where an ocean cell is temporarily unobserved (cloud gap) on Day 1.
    - Permanent land must be False on both days in geographic, valid, and analysis masks.
    - Cloud-gap ocean cell must be True in geographic mask, but False in valid & analysis mask on Day 1.
    """
    ds = create_synthetic_oisst_dataset(
        num_days=2,
        include_land_cells=True,
        time_varying_ocean_missing=True,
    )

    geo_mask = create_geographic_ocean_mask(ds, use_official_mask=False)
    valid_mask = create_valid_sst_mask(ds)
    analysis_mask = create_analysis_mask(geo_mask, valid_mask)

    # In geographic mask, the cloud gap cell at lat 12.625, lon 85.625 is ocean
    cloud_cell_lat = 12.625
    cloud_cell_lon = 85.625

    assert bool(geo_mask.sel(lat=cloud_cell_lat, lon=cloud_cell_lon, method="nearest").values) is True

    # But in valid_mask and analysis_mask on Day 1, it is False
    valid_day1 = valid_mask.sel(time=ds.time.values[1]).sel(lat=cloud_cell_lat, lon=cloud_cell_lon, method="nearest")
    assert bool(valid_day1.values) is False

    analysis_day1 = analysis_mask.sel(time=ds.time.values[1]).sel(lat=cloud_cell_lat, lon=cloud_cell_lon, method="nearest")
    assert bool(analysis_day1.values) is False

    # On Day 0 (when cloud is clear), it is True in both valid and analysis mask
    valid_day0 = valid_mask.sel(time=ds.time.values[0]).sel(lat=cloud_cell_lat, lon=cloud_cell_lon, method="nearest")
    assert bool(valid_day0.values) is True

    analysis_day0 = analysis_mask.sel(time=ds.time.values[0]).sel(lat=cloud_cell_lat, lon=cloud_cell_lon, method="nearest")
    assert bool(analysis_day0.values) is True

    # Permanent land cell (lat 8.125, lon 80.625) is False in all masks on both days
    land_lat = 8.125
    land_lon = 80.625
    assert bool(geo_mask.sel(lat=land_lat, lon=land_lon, method="nearest").values) is False
    assert bool(valid_mask.sel(time=ds.time.values[0]).sel(lat=land_lat, lon=land_lon, method="nearest").values) is False
    assert bool(valid_mask.sel(time=ds.time.values[1]).sel(lat=land_lat, lon=land_lon, method="nearest").values) is False
    assert bool(analysis_mask.sel(time=ds.time.values[0]).sel(lat=land_lat, lon=land_lon, method="nearest").values) is False


@pytest.mark.real_noaa
def test_invariant_geographic_mask_across_real_noaa_samples():
    """Verify that real NOAA OISST samples across multiple dates have an identical geographic mask."""
    data_dir = get_data_dir()
    sample1 = data_dir / "raw_sample" / "oisst-avhrr-v02r01.20210101.nc"
    sample2 = data_dir / "raw_sample" / "oisst-avhrr-v02r01.20210701.nc"
    sample3 = data_dir / "raw_sample" / "oisst-avhrr-v02r01.20230101.nc"

    if not (sample1.exists() and sample2.exists() and sample3.exists()):
        pytest.skip("Multi-date real samples not present in the repository data/raw_sample.")

    from oceanx.oceanx_engine.preprocessing.spatial import extract_spatial_subset

    ds1 = extract_spatial_subset(xr.open_dataset(sample1))
    ds2 = extract_spatial_subset(xr.open_dataset(sample2))
    ds3 = extract_spatial_subset(xr.open_dataset(sample3))

    mask1 = create_geographic_ocean_mask(ds1)
    mask2 = create_geographic_ocean_mask(ds2)
    mask3 = create_geographic_ocean_mask(ds3)

    # Verify zero difference across dates
    assert np.array_equal(mask1.values, mask2.values)
    assert np.array_equal(mask1.values, mask3.values)
    assert int(mask1.sum().values) == 1517
    assert (mask1.size - int(mask1.sum().values)) == 83
    assert calculate_coverage_fraction(mask1) == pytest.approx(0.948125)


def test_pilot_threshold_verification():
    ds = create_synthetic_oisst_dataset()
    geo_mask = create_geographic_ocean_mask(ds, use_official_mask=False)
    valid_mask = create_valid_sst_mask(ds)
    analysis_mask = create_analysis_mask(geo_mask, valid_mask)

    assert verify_pilot_coverage(analysis_mask, threshold=0.50) is True

    # If 75% of domain is masked out (30 of 40 latitude bands), threshold check fails
    heavily_masked = analysis_mask.copy()
    if "time" in heavily_masked.dims:
        heavily_masked.values[:, :30, :] = False
    else:
        heavily_masked.values[:30, :] = False
    assert verify_pilot_coverage(heavily_masked, threshold=0.50) is False


def test_official_noaa_land_sea_mask_loading():
    """Verify loading and properties of the official NOAA PSL land-sea mask."""
    mask_file = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if not mask_file.exists():
        pytest.skip("Official NOAA mask not present in the isolated data directory.")

    geo_mask = load_official_noaa_land_sea_mask(mask_path=mask_file)
    assert geo_mask.name == "geographic_ocean_mask"
    assert geo_mask.shape == (40, 40)
    assert geo_mask.dtype == bool
    assert int(geo_mask.sum().values) == 1517
    assert (geo_mask.size - int(geo_mask.sum().values)) == 83
    assert geo_mask.attrs["authority"] == "NOAA PSL / NCEI"


@pytest.mark.real_noaa
def test_zero_divergence_official_noaa_mask_vs_oisst_missing_cells():
    """Verify that the official NOAA land-sea mask has 0 differing cells against real OISST samples."""
    data_dir = get_data_dir()
    mask_file = data_dir / "ancillary" / "lsmask.oisst.nc"
    sample_file = data_dir / "raw_sample" / "oisst-avhrr-v02r01.20210101.nc"
    if not (mask_file.exists() and sample_file.exists()):
        pytest.skip("Ancillary mask or raw sample file missing.")

    from oceanx.oceanx_engine.preprocessing.spatial import extract_spatial_subset

    official_mask = load_official_noaa_land_sea_mask(mask_path=mask_file)
    sample_ds = extract_spatial_subset(xr.open_dataset(sample_file))
    proxy_mask = create_geographic_ocean_mask(sample_ds, use_official_mask=False)

    diff = np.sum(official_mask.values != proxy_mask.values)
    assert diff == 0, f"Found {diff} differing cells between official NOAA mask and SST missing cells."


def test_coverage_calculations_distinction():
    """Verify distinct calculations for grid-cell coverage, geographic fraction, and area-weighted coverage."""
    mask_file = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if mask_file.exists():
        geo_mask = load_official_noaa_land_sea_mask(mask_path=mask_file)
    else:
        ds = create_synthetic_oisst_dataset(include_land_cells=True)
        geo_mask = create_geographic_ocean_mask(ds, use_official_mask=False)

    grid_cov = calculate_grid_cell_coverage(geo_mask)
    geo_frac = calculate_geographic_ocean_fraction(geo_mask)
    area_cov = calculate_area_weighted_coverage(geo_mask)

    assert grid_cov == pytest.approx(geo_frac)
    assert 0.0 < grid_cov <= 1.0
    assert 0.0 < area_cov <= 1.0
    # Because latitude cos(lat) decreases slightly as latitude increases from 5° to 15°N,
    # area-weighted coverage is slightly different from raw unweighted grid-cell coverage
    assert isinstance(area_cov, float)
    assert abs(grid_cov - area_cov) < 0.01  # Small physical divergence at low tropical latitudes


def test_empirical_proxy_metadata_and_scientific_limitations():
    """Verify that observational proxy explicitly records scientific limitation metadata."""
    ds = create_synthetic_oisst_dataset()
    proxy = create_geographic_ocean_mask(ds, use_official_mask=False)

    assert "scientific_limitation" in proxy.attrs
    assert "provenance" in proxy.attrs
    assert "observational proxy" in proxy.attrs["long_name"]


def test_singleton_time_removal():
    """Verify that singleton time dimension in raw NOAA mask is removed, yielding exactly (lat, lon)."""
    mask_file = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if not mask_file.exists():
        pytest.skip("Official NOAA mask not present in the isolated data directory.")

    # Inspect raw file has time dimension
    with xr.open_dataset(mask_file) as ds_raw:
        assert "time" in ds_raw.dims
        assert ds_raw.sizes["time"] == 1

    # Returned mask must have exactly (lat, lon)
    geo_mask = load_official_noaa_land_sea_mask(mask_path=mask_file)
    assert geo_mask.dims == ("lat", "lon")
    assert "time" not in geo_mask.dims
    assert geo_mask.shape == (40, 40)


def test_coordinate_mismatch_raises(tmp_path: Path):
    """Verify that incompatible grid coordinates raise CoordinateError."""
    # 1. Mask file with shifted non-standard cell centers (5.0, 5.25... instead of 5.125, 5.375...)
    lats_shifted = np.arange(5.0, 15.0, 0.25, dtype=np.float32)
    lons_shifted = np.arange(80.0, 90.0, 0.25, dtype=np.float32)
    shifted_ds = xr.Dataset(
        data_vars={"lsmask": (("lat", "lon"), np.ones((len(lats_shifted), len(lons_shifted)), dtype=np.float32))},
        coords={"lat": lats_shifted, "lon": lons_shifted},
    )
    shifted_path = tmp_path / "shifted_lsmask.nc"
    shifted_ds.to_netcdf(shifted_path)

    with pytest.raises(CoordinateError, match="latitude coordinates do not match expected regional grid cell centers"):
        load_official_noaa_land_sea_mask(mask_path=shifted_path)

    # 2. Passing a dataset with mismatched coordinates to create_geographic_ocean_mask
    mask_file = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if mask_file.exists():
        ds_mismatch = create_synthetic_oisst_dataset()
        ds_mismatch["lat"] = ds_mismatch["lat"] + 0.1  # Shift coordinates
        with pytest.raises(CoordinateError, match="latitude coordinates do not match"):
            create_geographic_ocean_mask(ds_mismatch, official_mask_path=mask_file, use_official_mask=True)


def test_unexpected_values_in_land_sea_mask_raises(tmp_path: Path):
    """Verify that mask values other than 0.0 or 1.0 (e.g. 0.5 or 2.0) raise VariableError."""
    lats = np.arange(5.125, 15.0, 0.25, dtype=np.float32)
    lons = np.arange(80.125, 90.0, 0.25, dtype=np.float32)
    corrupt_vals = np.ones((1, len(lats), len(lons)), dtype=np.float32)
    corrupt_vals[0, 5, 5] = 2.0  # Invalid non-binary value

    ds_corrupt = xr.Dataset(
        data_vars={"lsmask": (("time", "lat", "lon"), corrupt_vals)},
        coords={"time": [0], "lat": lats, "lon": lons},
    )
    corrupt_path = tmp_path / "corrupt_lsmask.nc"
    ds_corrupt.to_netcdf(corrupt_path)

    with pytest.raises(VariableError, match="Unexpected values detected in NOAA land-sea mask"):
        load_official_noaa_land_sea_mask(mask_path=corrupt_path)


@pytest.mark.real_noaa
def test_exact_alignment_with_valid_sst_mask():
    """Verify that geographic mask aligns exactly with valid_sst_mask to form analysis_mask."""
    data_dir = get_data_dir()
    mask_file = data_dir / "ancillary" / "lsmask.oisst.nc"
    sample_file = data_dir / "raw_sample" / "oisst-avhrr-v02r01.20210101.nc"
    if not (mask_file.exists() and sample_file.exists()):
        pytest.skip("Ancillary mask or raw sample file missing.")

    from oceanx.oceanx_engine.preprocessing.spatial import extract_spatial_subset

    sample_ds = extract_spatial_subset(xr.open_dataset(sample_file))
    geo_mask = load_official_noaa_land_sea_mask(mask_path=mask_file)
    valid_mask = create_valid_sst_mask(sample_ds)

    # geo_mask dims: (lat, lon)
    # valid_mask dims: (time, lat, lon)
    assert geo_mask.dims == ("lat", "lon")
    assert "time" in valid_mask.dims

    analysis_mask = create_analysis_mask(geo_mask, valid_mask)

    # Analysis mask has time, lat, lon and aligns coordinates
    assert set(analysis_mask.dims) == {"time", "lat", "lon"}
    assert np.allclose(analysis_mask.lat.values, geo_mask.lat.values)
    assert np.allclose(analysis_mask.lon.values, geo_mask.lon.values)
    assert int(analysis_mask.sum().values) == int(geo_mask.sum().values) == 1517


