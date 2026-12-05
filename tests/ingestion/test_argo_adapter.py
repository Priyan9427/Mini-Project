"""Unit and QC tests for the ARGO profiling float ingestion adapter."""

from pathlib import Path
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope, ObservationGeometry, SourceSystem


def _make_erddap_argo_nc(path: Path) -> Path:
    """Create a realistic ERDDAP CF ragged-array ARGO NetCDF fixture with edge cases."""
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2902768", "2902769"])),
            "cycle_number": (("profile",), np.array([12, 5])),
            "time": (("profile",), np.array(["2024-01-03T06:00:00", "2024-01-04T12:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.5, 12.0])),
            "longitude": (("profile",), np.array([84.5, 86.0])),
            "position_qc": (("profile",), np.array(["1", "1"])),
            "data_mode": (("profile",), np.array(["D", "R"])),
            "rowSize": (("profile",), np.array([5, 3])),
            # 8 obs total: profile 0 has 5 obs (incl 1 duplicate pressure, 1 QC=4 bad), profile 1 has 3 obs (incl 1 NaN, 1 out-of-bounds)
            "pres": (("obs",), np.array([2.0, 2.0, 15.0, 75.0, 150.0, 3.0, 60.0, 120.0])),
            "temp": (("obs",), np.array([28.4, 28.4, 27.9, 24.5, 18.0, 28.9, np.nan, 99.0])),
            "temp_qc": (("obs",), np.array(["1", "1", "4", "1", "1", "1", "1", "1"])),
            "pres_adjusted": (("obs",), np.array([2.05, 2.05, 15.0, 75.1, 150.2, np.nan, np.nan, np.nan])),
            "temp_adjusted": (("obs",), np.array([28.45, 28.45, 27.9, 24.55, 18.1, np.nan, np.nan, np.nan])),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1", "4", "1", "1", "9", "9", "9"])),
            "psal_adjusted": (("obs",), np.array([32.4, 32.4, 33.1, 34.8, 35.0, np.nan, np.nan, np.nan])),
            "psal_adjusted_qc": (("obs",), np.array(["1", "1", "4", "1", "1", "9", "9", "9"])),
        }
    )
    ds.to_netcdf(path)
    return path


def _make_gdac_argo_nc(path: Path) -> Path:
    """Create a standard Argo GDAC (N_PROF, N_LEVELS) multi-profile NetCDF fixture."""
    ds = xr.Dataset(
        data_vars={
            "PLATFORM_NUMBER": (("N_PROF",), np.array(["1902594"])),
            "CYCLE_NUMBER": (("N_PROF",), np.array([44])),
            "JULD": (("N_PROF",), np.array([27030.5])),  # days since 1950-01-01 -> 2024-01-03
            "LATITUDE": (("N_PROF",), np.array([8.5])),
            "LONGITUDE": (("N_PROF",), np.array([88.5])),
            "POSITION_QC": (("N_PROF",), np.array(["1"])),
            "DATA_MODE": (("N_PROF",), np.array(["A"])),
            "PRES": (("N_PROF", "N_LEVELS"), np.array([[1.5, 45.0, 180.0]])),
            "TEMP": (("N_PROF", "N_LEVELS"), np.array([[28.6, 26.2, 16.4]])),
            "TEMP_QC": (("N_PROF", "N_LEVELS"), np.array([["1", "1", "2"]])),
            "PRES_ADJUSTED": (("N_PROF", "N_LEVELS"), np.array([[1.5, 45.0, 180.0]])),
            "TEMP_ADJUSTED": (("N_PROF", "N_LEVELS"), np.array([[28.62, 26.21, 16.42]])),
            "TEMP_ADJUSTED_QC": (("N_PROF", "N_LEVELS"), np.array([["1", "1", "2"]])),
        }
    )
    ds.to_netcdf(path)
    return path


def test_erddap_argo_ingestion_qc_dedup_and_depth_separation(tmp_path):
    nc_path = _make_erddap_argo_nc(tmp_path / "argo_erddap.nc")
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))

    record, obs = ingestor.ingest_netcdf_files(
        [nc_path],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )

    assert record.source_system == SourceSystem.ARGO
    assert record.observation_geometry == ObservationGeometry.LAGRANGIAN_PROFILE
    assert record.depth_range.depth_scope == DepthScope.DEPTH_RESOLVED
    # Expected surviving: prof0 -> pres 2.05, 75.1, 150.2 (15.0 rejected QC=4, dup 2.05 dropped); prof1 -> pres 3.0 raw (1 NaN, 1 99.0 bounds)
    assert record.qc_accounting.total_raw_measurements == 8
    assert record.qc_accounting.accepted_measurements == 4
    assert record.qc_accounting.rejected_qc_measurements == 1
    assert record.qc_accounting.rejected_duplicate_records == 1
    assert record.qc_accounting.rejected_missing_or_nan == 1
    assert record.qc_accounting.rejected_physical_bounds == 1
    assert record.qc_accounting.adjusted_measurement_count == 3
    assert record.qc_accounting.raw_fallback_measurement_count == 1
    assert all(o.pressure_dbar != o.depth_m for o in obs)
    assert all(o.depth_method and "saunders_fofonoff_1976" in o.depth_method for o in obs)


def test_gdac_argo_schema_and_depth_slice_distinction(tmp_path):
    nc_path = _make_gdac_argo_nc(tmp_path / "argo_gdac.nc")
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))

    surf_rec, surf_obs = ingestor.ingest_netcdf_files([nc_path], depth_min_m=0.0, depth_max_m=5.0, allowed_roots=[tmp_path])
    sub_rec, sub_obs = ingestor.ingest_netcdf_files([nc_path], depth_min_m=30.0, depth_max_m=250.0, allowed_roots=[tmp_path])

    assert surf_rec.source_dataset_id != sub_rec.source_dataset_id
    assert surf_rec.depth_range.depth_scope == DepthScope.NEAR_SURFACE
    assert sub_rec.depth_range.depth_scope == DepthScope.SUBSURFACE
    assert len(surf_obs) == 1 and surf_obs[0].value == 28.62
    assert len(sub_obs) == 2


def test_erddap_argo_trajectory_index_indirection_multiple_cycles_per_float(tmp_path):
    """Ensure trajectory < profile ERDDAP .ncCF resolves platform_number via trajectoryIndex."""
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("trajectory",), np.array(["2909001"])),
            "trajectoryIndex": (("profile",), np.array([0, 0])),
            "cycle_number": (("profile",), np.array([10, 11])),
            "time": (("profile",), np.array(["2024-01-01T00:00:00", "2024-01-11T00:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.0, 10.2])),
            "longitude": (("profile",), np.array([85.0, 85.1])),
            "position_qc": (("profile",), np.array(["1", "1"])),
            "data_mode": (("profile",), np.array(["D", "D"])),
            "rowSize": (("profile",), np.array([1, 1])),
            "pres": (("obs",), np.array([4.0, 4.5])),
            "temp": (("obs",), np.array([28.1, 28.2])),
            "temp_qc": (("obs",), np.array(["1", "1"])),
        }
    )
    nc_path = tmp_path / "traj_indirection.nc"
    ds.to_netcdf(nc_path)
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    rec, obs = ingestor.ingest_netcdf_files([nc_path], allowed_roots=[tmp_path])
    assert rec.profile_count == 2
    assert rec.platform_or_station_count == 1
    assert [o.platform_or_station_id for o in obs] == ["2909001", "2909001"]
