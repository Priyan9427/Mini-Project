"""Unit and QC tests for the ARGO profiling float ingestion adapter."""

from pathlib import Path
import numpy as np
import pytest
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


# ---------------------------------------------------------------------------
# Pressure QC and documented-bad adjusted values (both parsers)
# ---------------------------------------------------------------------------

_SCHEMAS = ("erddap", "gdac")


def _write_levels(path: Path, schema: str, *, drop: tuple = (), **levels) -> Path:
    """Write one profile in either ARGO schema. ``levels`` overrides per-level columns."""
    n = len(levels["pres"])
    cols = {
        "pres": levels["pres"],
        "pres_qc": ["1"] * n,
        "temp": [28.0 - i for i in range(n)],
        "temp_qc": ["1"] * n,
        "pres_adjusted": levels["pres"],
        "pres_adjusted_qc": ["1"] * n,
        "temp_adjusted": [28.1 - i for i in range(n)],
        "temp_adjusted_qc": ["1"] * n,
    }
    cols.update(levels)
    cols = {k: np.array(v) for k, v in cols.items() if k not in drop}
    if schema == "erddap":
        data = {
            "platform_number": (("profile",), np.array(["2909001"])),
            "cycle_number": (("profile",), np.array([1])),
            "time": (("profile",), np.array(["2024-01-03T00:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.0])),
            "longitude": (("profile",), np.array([85.0])),
            "position_qc": (("profile",), np.array(["1"])),
            "data_mode": (("profile",), np.array(["D"])),
            "rowSize": (("profile",), np.array([n])),
        }
        data.update({k: (("obs",), v) for k, v in cols.items()})
    else:
        data = {
            "PLATFORM_NUMBER": (("N_PROF",), np.array(["2909001"])),
            "CYCLE_NUMBER": (("N_PROF",), np.array([1])),
            "JULD": (("N_PROF",), np.array([27030.0])),
            "LATITUDE": (("N_PROF",), np.array([10.0])),
            "LONGITUDE": (("N_PROF",), np.array([85.0])),
            "POSITION_QC": (("N_PROF",), np.array(["1"])),
            "DATA_MODE": (("N_PROF",), np.array(["D"])),
        }
        data.update({k.upper(): (("N_PROF", "N_LEVELS"), v[None, :]) for k, v in cols.items()})
    xr.Dataset(data_vars=data).to_netcdf(path)
    return path


def _ingest(tmp_path: Path, schema: str, **kwargs):
    nc = _write_levels(tmp_path / f"{schema}.nc", schema, **kwargs)
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    return ingestor.ingest_netcdf_files([nc], allowed_roots=[tmp_path])


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_bad_adjusted_pressure_flag_rejects_level_using_adjusted_pressure(tmp_path, schema):
    record, obs = _ingest(
        tmp_path, schema, pres=[10.0, 50.0, 100.0], pres_adjusted_qc=["1", "4", "3"]
    )
    assert [o.pressure_dbar for o in obs] == [10.0]
    assert record.qc_accounting.rejected_qc_measurements == 2


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_adjusted_pressure_is_judged_by_its_own_flag_not_the_raw_flag(tmp_path, schema):
    """A raw pressure flagged bad but corrected and re-flagged good stays usable."""
    _, obs = _ingest(
        tmp_path,
        schema,
        pres=[10.0, 50.0],
        pres_qc=["1", "4"],
        pres_adjusted=[10.0, 48.0],
        pres_adjusted_qc=["1", "1"],
    )
    assert [o.pressure_dbar for o in obs] == [10.0, 48.0]


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_raw_fallback_is_judged_by_raw_pressure_flag(tmp_path, schema):
    record, obs = _ingest(
        tmp_path,
        schema,
        pres=[10.0, 50.0],
        pres_qc=["1", "4"],
        pres_adjusted=[np.nan, np.nan],
        pres_adjusted_qc=[" ", " "],
        temp_adjusted=[np.nan, np.nan],
        temp_adjusted_qc=[" ", " "],
    )
    assert [(o.pressure_dbar, o.is_adjusted) for o in obs] == [(10.0, False)]
    assert record.qc_accounting.rejected_qc_measurements == 1


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_adjusted_pressure_without_own_flag_uses_raw_flag_and_is_disclosed(tmp_path, schema):
    """The cached ERDDAP files carry pres_qc but no pres_adjusted_qc."""
    record, obs = _ingest(
        tmp_path, schema, drop=("pres_adjusted_qc",), pres=[10.0, 50.0], pres_qc=["1", "4"]
    )
    assert [o.pressure_dbar for o in obs] == [10.0]
    assert any("pressure_qc:" in n and "raw_flag_for_adjusted_pressure=1" in n for n in record.provenance.notes)


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_absent_pressure_qc_keeps_level_but_is_never_silent(tmp_path, schema):
    record, obs = _ingest(tmp_path, schema, drop=("pres_qc", "pres_adjusted_qc"), pres=[10.0, 50.0])
    assert len(obs) == 2
    assert any("pressure_qc:" in n and "unavailable=2" in n for n in record.provenance.notes)
    assert any("no pressure QC" in w for w in record.warnings)


@pytest.mark.parametrize("schema", _SCHEMAS)
@pytest.mark.parametrize("flag", ["3", "4"])
@pytest.mark.parametrize("adjusted", [26.5, np.nan])
def test_documented_bad_adjusted_temperature_never_falls_back_to_raw(tmp_path, schema, flag, adjusted):
    """Argo writes FillValue with flag 4 for unadjustable data, so the missing case matters most."""
    record, obs = _ingest(
        tmp_path,
        schema,
        pres=[10.0, 50.0],
        temp_adjusted=[28.1, adjusted],
        temp_adjusted_qc=["1", flag],
        temp_qc=["1", "1"],
    )
    assert [o.pressure_dbar for o in obs] == [10.0]
    assert record.qc_accounting.rejected_qc_measurements == 1
    assert record.qc_accounting.raw_fallback_measurement_count == 0
    assert record.qc_accounting.qc_flag_counts == {"1": 1, flag: 1}


@pytest.mark.parametrize("schema", _SCHEMAS)
@pytest.mark.parametrize("adjusted,flag", [(np.nan, " "), (np.nan, "9"), (27.2, "0"), (27.2, " ")])
def test_raw_fallback_remains_when_adjustment_has_no_qc_decision(tmp_path, schema, adjusted, flag):
    _, obs = _ingest(
        tmp_path, schema, pres=[10.0], temp_adjusted=[adjusted], temp_adjusted_qc=[flag]
    )
    assert [(o.value, o.is_adjusted) for o in obs] == [(28.0, False)]


def test_erddap_request_includes_adjusted_pressure_flag(tmp_path):
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    url = ingestor.build_erddap_url("2024-01-01", "2024-01-31", 5.0, 15.0, 80.0, 90.0)
    assert "pres_adjusted_qc" in url


def test_cached_january_2024_counts_are_unchanged(tmp_path):
    """Real cached files: stricter QC must not move the published January 2024 accounting."""
    root = Path(__file__).resolve().parents[2] / "data" / "sources" / "argo"
    files = sorted(root.glob("argo_2024-01-01_2024-01-31_*.nc"))
    if len(files) != 3:
        pytest.skip("Cached January 2024 ARGO files are not present.")
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(files, allowed_roots=[root])
    qc = record.qc_accounting
    assert len(obs) == qc.accepted_measurements == 8152
    assert qc.rejected_qc_measurements == 11
    assert qc.rejected_duplicate_records == 1996
    assert qc.qc_flag_counts == {"1": 10148, "3": 8, "4": 3}


@pytest.mark.parametrize("schema", _SCHEMAS)
def test_accepted_qc_flags_narrow_temperature_acceptance(tmp_path, schema):
    """The flags reported in the accounting must be the flags actually applied."""
    nc = _write_levels(tmp_path / "n.nc", schema, pres=[10.0, 50.0], temp_adjusted_qc=["1", "2"])
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files([nc], allowed_roots=[tmp_path], accepted_qc_flags={"1"})
    assert [(o.pressure_dbar, o.qc_flag) for o in obs] == [(10.0, "1")]
    assert record.qc_accounting.accepted_qc_flags == ["1"]
    assert record.qc_accounting.rejected_qc_measurements == 1


@pytest.mark.parametrize("flags", [{"1", "3"}, {"0"}, {"9"}])
def test_accepted_qc_flags_can_never_widen_the_documented_set(tmp_path, flags):
    nc = _write_levels(tmp_path / "w.nc", "erddap", pres=[10.0])
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    with pytest.raises(ValueError, match="accepted_qc_flags"):
        ingestor.ingest_netcdf_files([nc], allowed_roots=[tmp_path], accepted_qc_flags=flags)
