"""Unit and QC tests for the RAMA & BOBOA moored buoy ingestion adapter."""

from pathlib import Path
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope, ObservationGeometry, SourceSystem


def _make_oceansites_rama_nc(path: Path) -> Path:
    ds = xr.Dataset(
        data_vars={
            "site_code": (("timeseries",), np.array(["8s80.5e"])),
            "wmo_platform_code": (("timeseries",), np.array(["53005"])),
            "latitude": (("timeseries",), np.array([-8.0])),
            "longitude": (("timeseries",), np.array([80.5])),
            "rowSize": (("timeseries",), np.array([4])),
            "timeseriesIndex": (("obs",), np.array([0, 0, 0, 0])),
            "depth": (("obs",), np.array([1.0, 20.0, 100.0, 200.0])),
            "time": (("obs",), np.array([
                "2024-01-01T00:00:00",
                "2024-01-01T00:00:00",
                "2024-01-01T00:00:00",
                "2024-01-01T01:00:00",
            ], dtype="datetime64[s]")),
            "TEMP": (("obs",), np.array([28.5, 27.1, 21.4, np.nan])),
            "TEMP_QC": (("obs",), np.array([1, 1, 4, 1])),
            "TEMP_DM": (("obs",), np.array(["D", "D", "D", "R"])),
        }
    )
    ds.to_netcdf(path)
    return path


def _make_boboa_nc(path: Path) -> Path:
    ds = xr.Dataset(
        data_vars={
            "station_id": (("timeseries",), np.array(["BOBOA_90E_15N"])),
            "latitude": (("timeseries",), np.array([15.0])),
            "longitude": (("timeseries",), np.array([90.0])),
            "time": (("obs",), np.array([
                "2021-01-01T00:17:00",
                "2021-01-02T00:17:00",
                "2021-01-03T00:17:00",
            ], dtype="datetime64[s]")),
            "SST": (("obs",), np.array([27.95, np.nan, 28.10])),
            "SSS": (("obs",), np.array([32.1, np.nan, 32.3])),
        }
    )
    ds.to_netcdf(path)
    return path


def test_oceansites_rama_flags_outside_bob_and_rejects_bad_qc(tmp_path):
    nc_path = _make_oceansites_rama_nc(tmp_path / "rama_hourly.nc")
    ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))
    bob_bbox = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}

    record, obs = ingestor.ingest_netcdf_files([nc_path], requested_bbox=bob_bbox, allowed_roots=[tmp_path])

    assert record.source_system == SourceSystem.RAMA
    assert record.observation_geometry == ObservationGeometry.FIXED_MOORING
    assert record.qc_accounting.accepted_measurements == 2
    assert record.qc_accounting.rejected_qc_measurements == 1
    assert record.qc_accounting.rejected_missing_or_nan == 1
    # 8s80.5e (-8.0, 80.5) is genuinely outside Bay of Bengal [5..15N, 80..90E]
    assert record.spatial_extent.inside_requested_domain_count == 0
    assert record.spatial_extent.outside_requested_domain_count == 2
    assert any("OUTSIDE requested domain" in w for w in record.warnings)
    assert len(obs) == 2


def test_boboa_inside_bay_of_bengal_preserves_gaps(tmp_path):
    """BOBOA exposes no QC variable: finite values are QC_UNAVAILABLE, not accepted.

    Corrected scientific contract (was: finite in-range values were admitted with a
    fabricated ``"1"`` flag). The PMEL BOBOA product carries only ``SST``/``SSS``,
    so range/finite checks alone are **not** a documented QC decision. Those rows
    are excluded from analysis but accounted explicitly, and the genuine data gap
    on 2021-01-02 is still never fabricated.
    """
    nc_path = _make_boboa_nc(tmp_path / "boboa.nc")
    ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))
    bob_bbox = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}

    record, obs = ingestor.ingest_netcdf_files([nc_path], requested_bbox=bob_bbox, allowed_roots=[tmp_path])

    # 3 raw rows: 2 finite, 1 genuine gap.
    assert record.qc_accounting.total_raw_measurements == 3
    assert record.qc_accounting.rejected_missing_or_nan == 1  # Gap on 2021-01-02 never fabricated
    # No documented QC => no admission, but the rejection is explicitly accounted.
    assert record.qc_accounting.accepted_measurements == 0
    assert record.qc_accounting.rejected_qc_unavailable == 2
    assert record.qc_accounting.qc_state_counts["QC_UNAVAILABLE"] == 3
    assert "no QC variable" in record.qc_accounting.qc_standard
    assert len(obs) == 0
    # Because nothing is admitted, the domain summary cannot claim 2 inside-domain obs.
    assert record.spatial_extent.inside_requested_domain_count == 0
    assert record.depth_range.min_depth_m is None
