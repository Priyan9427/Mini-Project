"""
Tests for OISST ingestion pipeline, NOAA URL resolution, subsetting, and encoding preservation.
"""

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import OceanXSettings, get_data_dir
from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor, OISSTDownloadError
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def ingestor(tmp_path: Path) -> OISSTIngestor:
    cache = NetCDFCache(cache_dir=tmp_path / "cache")
    config = OceanXSettings(cache_dir=tmp_path / "cache")
    return OISSTIngestor(config=config, cache=cache)


def test_build_noaa_url(ingestor: OISSTIngestor):
    url = ingestor.build_noaa_url("2021-01-01")
    expected = (
        "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/"
        "v2.1/access/avhrr/202101/oisst-avhrr-v02r01.20210101.nc"
    )
    assert url == expected

    url2 = ingestor.build_noaa_url("2024-12-31")
    assert "202412/oisst-avhrr-v02r01.20241231.nc" in url2


def test_get_cache_key(ingestor: OISSTIngestor):
    bob_key = ingestor.get_cache_key("2021-01-01", subset_bob=True)
    raw_key = ingestor.get_cache_key("2021-01-01", subset_bob=False)

    assert bob_key == "oisst_bob_20210101.nc"
    assert raw_key == "oisst_raw_20210101.nc"


def test_estimate_storage_requirements(ingestor: OISSTIngestor):
    report = ingestor.estimate_storage_requirements(num_days=1826)
    assert report["num_days"] == 1826
    assert report["total_raw_global_gb"] > 2.5
    assert report["total_bob_subset_mb"] < 150.0


def test_fetch_day_mocked(ingestor: OISSTIngestor, tmp_path: Path):
    ds_synthetic = create_synthetic_oisst_dataset(
        num_days=1,
        lat_range=(-89.875, 89.875),
        lon_range=(0.125, 359.875),
    )
    temp_nc = tmp_path / "global_temp.nc"
    ds_synthetic.to_netcdf(temp_nc, engine="netcdf4")

    with open(temp_nc, "rb") as f:
        nc_bytes = f.read()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_content.return_value = [nc_bytes]
    ingestor._session.get = MagicMock(return_value=mock_resp)

    # Fetch day with Bay of Bengal extraction
    subset = ingestor.fetch_day("2021-01-01", extract_bob=True, use_cache=True)

    assert ingestor._session.get.call_count == 1
    assert "sst" in subset.data_vars
    assert "anom" in subset.data_vars
    assert "err" in subset.data_vars
    assert "ice" in subset.data_vars
    assert len(subset.lat) == 40
    assert len(subset.lon) == 40

    # Second fetch should hit cache (no additional HTTP call)
    cached_subset = ingestor.fetch_day("2021-01-01", extract_bob=True, use_cache=True)
    assert ingestor._session.get.call_count == 1
    assert cached_subset.sst.shape == subset.sst.shape


def test_fetch_day_http_error(ingestor: OISSTIngestor):
    mock_resp = MagicMock()
    mock_resp.status_code = 404
    mock_resp.reason = "Not Found"
    ingestor._session.get = MagicMock(return_value=mock_resp)

    with pytest.raises(OISSTDownloadError, match="HTTP 404"):
        ingestor.fetch_day("2099-01-01", extract_bob=True, use_cache=False)


@pytest.mark.real_noaa
def test_real_noaa_sample_variables_and_encoding_preservation(ingestor: OISSTIngestor):
    """Test using the real NOAA sample to verify full pipeline and encoding preservation."""
    sample_path = get_data_dir() / "raw_sample" / "oisst-avhrr-v02r01.20210101.nc"
    if not sample_path.exists():
        pytest.skip("Real raw sample not present in the repository data/raw_sample.")

    import netCDF4 as nc
    with xr.open_dataset(sample_path) as ds_real:
        bob = ingestor.fetch_day("2021-01-01", extract_bob=True, use_cache=True)
        assert bob.sst.shape == (1, 1, 40, 40)
        assert set(bob.data_vars.keys()) == {"sst", "anom", "err", "ice"}
        assert len(bob.lat) == 40
        assert len(bob.lon) == 40
        assert 26.0 < float(bob.sst.mean(skipna=True)) < 30.0

    # Inspect the cached NetCDF file directly via netCDF4 to verify raw encodings
    cached_path = ingestor.cache.get_path("oisst_bob_20210101.nc")
    assert cached_path.exists()
    
    with nc.Dataset(cached_path) as nc_cached:
        for var_name in ("sst", "anom", "err", "ice"):
            assert var_name in nc_cached.variables
            var = nc_cached.variables[var_name]
            assert var.dtype == np.int16
            assert var.getncattr("_FillValue") == -999
            assert var.getncattr("add_offset") == 0.0
            assert var.getncattr("scale_factor") == pytest.approx(0.01, abs=1e-4)


def test_fetch_official_land_sea_mask(ingestor: OISSTIngestor):
    """Test downloading or retrieving the official NOAA land-sea mask."""
    ancillary_file = get_data_dir() / "ancillary" / "lsmask.oisst.nc"
    if not ancillary_file.exists():
        pytest.skip("Official NOAA mask not present in the isolated data directory.")

    with open(ancillary_file, "rb") as f:
        file_bytes = f.read()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_content.return_value = [file_bytes]
    ingestor._session.get = MagicMock(return_value=mock_resp)

    # First fetch writes to cache
    mask_ds = ingestor.fetch_official_land_sea_mask(use_cache=True)
    assert "lsmask" in mask_ds.data_vars
    assert mask_ds.lsmask.shape == (1, 720, 1440)
    assert ingestor._session.get.call_count == 1

    # Second fetch should hit cache without network call
    mask_cached = ingestor.fetch_official_land_sea_mask(use_cache=True)
    assert mask_cached.lsmask.shape == (1, 720, 1440)
    assert ingestor._session.get.call_count == 1

