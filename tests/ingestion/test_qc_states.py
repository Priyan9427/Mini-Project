"""Explicit QC-state semantics for OceanX multisource evidence.

These tests pin the rule that matters most: an absent, unknown, or unparseable
QC flag must never be upgraded to "good quality".
"""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache
from oceanx.oceanx_engine.ingestion.qc import (
    ACCEPTED_FLAGS,
    REFERENCE_TABLE_2,
    REJECTED_FLAGS,
    QCState,
    assess_dataset_qc,
    classify_qc_flag,
    is_acceptable,
    states_from_flags,
)
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor


# --------------------------------------------------------------------------
# Reference Table 2 mapping
# --------------------------------------------------------------------------
@pytest.mark.parametrize("flag", ["1", "2", "1.0", " 1 ", b"1", np.str_("2")])
def test_documented_good_flags_are_accepted(flag):
    assert classify_qc_flag(flag) is QCState.ACCEPTED_DOCUMENTED
    assert is_acceptable(classify_qc_flag(flag)) is True


@pytest.mark.parametrize("flag", ["3", "4", "4.0", b"3"])
def test_documented_bad_flags_are_rejected(flag):
    assert classify_qc_flag(flag) is QCState.REJECTED_DOCUMENTED
    assert is_acceptable(classify_qc_flag(flag)) is False


@pytest.mark.parametrize("flag", ["0", "9", None, "", "   "])
def test_absent_or_no_qc_is_unavailable_not_accepted(flag):
    assert classify_qc_flag(flag) is QCState.QC_UNAVAILABLE
    assert is_acceptable(classify_qc_flag(flag)) is False


@pytest.mark.parametrize("flag", ["5", "6", "7", "8"])
def test_informational_flags_are_unknown_not_accepted(flag):
    assert classify_qc_flag(flag) is QCState.QC_UNKNOWN
    assert is_acceptable(classify_qc_flag(flag)) is False


@pytest.mark.parametrize("flag", ["x", "11", "good", "??", "-1"])
def test_unparseable_flags_are_malformed_not_accepted(flag):
    assert classify_qc_flag(flag) is QCState.QC_METADATA_MALFORMED
    assert is_acceptable(classify_qc_flag(flag)) is False


def test_reference_table_matches_published_values():
    assert ACCEPTED_FLAGS == frozenset({"1", "2"})
    assert REJECTED_FLAGS == frozenset({"3", "4"})
    assert REFERENCE_TABLE_2["1"] is QCState.ACCEPTED_DOCUMENTED
    assert REFERENCE_TABLE_2["4"] is QCState.REJECTED_DOCUMENTED
    assert REFERENCE_TABLE_2["9"] is QCState.QC_UNAVAILABLE
    assert REFERENCE_TABLE_2["8"] is QCState.QC_UNKNOWN


def test_dataset_assessment_refuses_silent_acceptance():
    # 5 fabricated "good" observations with no real flags recorded, only aggregate
    # counts: acceptance is not supported by documented evidence.
    summary = assess_dataset_qc(
        qc_flag_counts={},
        rejected_qc_measurements=0,
        accepted_measurements=5,
        total_raw_measurements=5,
    )
    assert summary["documented_acceptance_supported"] is False
    assert summary["overall_state"] == QCState.QC_UNAVAILABLE.value
    assert summary["qc_unavailable_count"] == 5


def test_states_from_flags_counts_each_state_once():
    counts = states_from_flags(["1", "2", "3", "0", "9", "5", "x"])
    assert counts["ACCEPTED_DOCUMENTED"] == 2
    assert counts["REJECTED_DOCUMENTED"] == 1
    assert counts["QC_UNAVAILABLE"] == 2
    assert counts["QC_UNKNOWN"] == 1
    assert counts["QC_METADATA_MALFORMED"] == 1


# --------------------------------------------------------------------------
# ARGO adapter: QC states are recorded, not fabricated
# --------------------------------------------------------------------------
def _argo_nc_with_qc(path, temp_qc, adjusted_qc, temp, adjusted, psal_qc=None):
    n = len(temp)
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2902768"])),
            "cycle_number": (("profile",), np.array([12])),
            "time": (("profile",), np.array(["2024-01-03T06:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.5])),
            "longitude": (("profile",), np.array([84.5])),
            "position_qc": (("profile",), np.array(["1"])),
            "data_mode": (("profile",), np.array(["D"])),
            "rowSize": (("profile",), np.array([n])),
            "pres": (("obs",), np.array([1.0 + 10.0 * i for i in range(n)])),
            "temp": (("obs",), np.asarray(temp, dtype=float)),
            "temp_qc": (("obs",), np.asarray(temp_qc)),
            "pres_adjusted": (("obs",), np.array([1.05 + 10.0 * i for i in range(n)])),
            "temp_adjusted": (("obs",), np.asarray(adjusted, dtype=float)),
            "temp_adjusted_qc": (("obs",), np.asarray(adjusted_qc)),
            "psal_adjusted": (("obs",), np.full(n, 34.5)),
            "psal_adjusted_qc": (("obs",), np.asarray(psal_qc or ["1"] * n)),
        }
    )
    ds.to_netcdf(path)
    return path


def test_argo_missing_adjusted_qc_is_not_endorsed(tmp_path):
    """Adjusted value present but adjusted QC blank => QC unavailable, not accepted."""
    nc = _argo_nc_with_qc(
        tmp_path / "argo_qc.nc",
        temp_qc=["9"],
        adjusted_qc=[" "],
        temp=[np.nan],
        adjusted=[28.4],
    )
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert record.qc_accounting.accepted_measurements == 0
    assert record.qc_accounting.rejected_qc_unavailable == 1
    assert record.qc_accounting.qc_state_counts["QC_UNAVAILABLE"] == 1
    assert obs == []


def test_argo_rejected_qc_is_documented_rejection(tmp_path):
    nc = _argo_nc_with_qc(
        tmp_path / "argo_qc.nc",
        temp_qc=["4"],
        adjusted_qc=["4"],
        temp=[28.4],
        adjusted=[28.4],
    )
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert record.qc_accounting.rejected_qc_measurements == 1
    assert record.qc_accounting.rejected_qc_unavailable == 0
    assert record.qc_accounting.qc_state_counts["REJECTED_DOCUMENTED"] == 1
    assert obs == []


def test_argo_accepted_observation_carries_explicit_qc_state(tmp_path):
    nc = _argo_nc_with_qc(
        tmp_path / "argo_qc.nc",
        temp_qc=["1"],
        adjusted_qc=["1"],
        temp=[28.4],
        adjusted=[28.45],
    )
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert len(obs) == 1
    assert obs[0].qc_state == QCState.ACCEPTED_DOCUMENTED.value
    assert obs[0].is_adjusted is True
    assert record.qc_accounting.qc_state_counts["ACCEPTED_DOCUMENTED"] == 1


def test_argo_non_finite_and_invalid_coordinates_are_counted(tmp_path):
    n = 2
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["1", "2"])),
            "cycle_number": (("profile",), np.array([1, 2])),
            "time": (("profile",), np.array(
                ["2024-01-03T06:00:00", "2024-01-04T06:00:00"], dtype="datetime64[s]"
            )),
            "latitude": (("profile",), np.array([np.nan, 10.5])),
            "longitude": (("profile",), np.array([84.5, 84.5])),
            "position_qc": (("profile",), np.array(["1", "1"])),
            "data_mode": (("profile",), np.array(["D", "D"])),
            "rowSize": (("profile",), np.array([1, 1])),
            "pres": (("obs",), np.array([1.0, 1.0])),
            "temp": (("obs",), np.array([28.0, 28.0])),
            "temp_qc": (("obs",), np.array(["1", "1"])),
            "pres_adjusted": (("obs",), np.array([1.0, 1.0])),
            "temp_adjusted": (("obs",), np.array([28.0, 28.0])),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1"])),
            "psal_adjusted": (("obs",), np.array([34.0, 34.0])),
            "psal_adjusted_qc": (("obs",), np.array(["1", "1"])),
        }
    )
    nc = tmp_path / "argo_badpos.nc"
    ds.to_netcdf(nc)
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert record.qc_accounting.total_raw_measurements == 2
    assert record.qc_accounting.rejected_missing_or_nan == 1
    assert record.qc_accounting.accepted_measurements == 1


# --------------------------------------------------------------------------
# RAMA adapter: absent QC variable is never acceptance
# --------------------------------------------------------------------------
def _boboa_nc(path, sst):
    ds = xr.Dataset(
        data_vars={
            "station_id": (("timeseries",), np.array(["BOBOA"])),
            "latitude": (("timeseries",), np.array([15.0])),
            "longitude": (("timeseries",), np.array([90.0])),
            "time": (("obs",), np.array(
                [f"2021-01-0{i + 1}T00:17:00" for i in range(len(sst))], dtype="datetime64[s]"
            )),
            "SST": (("obs",), np.asarray(sst, dtype=float)),
            "SSS": (("obs",), np.full(len(sst), 32.5)),
        }
    )
    ds.to_netcdf(path)
    return path


def test_rama_boboa_without_qc_variable_admits_nothing(tmp_path):
    nc = _boboa_nc(tmp_path / "boboa.nc", [27.9, 28.1, 28.0])
    ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert record.qc_accounting.total_raw_measurements == 3
    assert record.qc_accounting.accepted_measurements == 0
    assert record.qc_accounting.rejected_qc_unavailable == 3
    assert record.qc_accounting.qc_state_counts["QC_UNAVAILABLE"] == 3
    assert obs == []
    assert record.qc_accounting.qc_flag_counts.get("1", 0) == 0
    assert "no QC variable" in record.qc_accounting.qc_standard


def test_rama_oceansites_unknown_flag_is_not_accepted(tmp_path):
    ds = xr.Dataset(
        data_vars={
            "site_code": (("timeseries",), np.array(["8n90e"])),
            "wmo_platform_code": (("timeseries",), np.array(["53005"])),
            "latitude": (("timeseries",), np.array([8.0])),
            "longitude": (("timeseries",), np.array([90.0])),
            "rowSize": (("timeseries",), np.array([2])),
            "timeseriesIndex": (("obs",), np.array([0, 0])),
            "depth": (("obs",), np.array([1.0, 1.0])),
            "time": (("obs",), np.array(
                ["2024-01-01T00:00:00", "2024-01-01T01:00:00"], dtype="datetime64[s]"
            )),
            "TEMP": (("obs",), np.array([28.5, 28.6])),
            "TEMP_QC": (("obs",), np.array([5, 1])),
            "TEMP_DM": (("obs",), np.array(["D", "D"])),
        }
    )
    nc = tmp_path / "rama_hourly_qc.nc"
    ds.to_netcdf(nc)
    ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        allowed_roots=[tmp_path],
    )
    assert len(obs) == 1
    assert obs[0].qc_state == QCState.ACCEPTED_DOCUMENTED.value
    assert record.qc_accounting.rejected_qc_unavailable == 1
    assert record.qc_accounting.qc_state_counts["QC_UNKNOWN"] == 1


def test_rama_depth_window_exclusions_are_counted(tmp_path):
    nc = tmp_path / "rama_hourly_depth.nc"
    ds = xr.Dataset(
        data_vars={
            "site_code": (("timeseries",), np.array(["8n90e"])),
            "wmo_platform_code": (("timeseries",), np.array(["53005"])),
            "latitude": (("timeseries",), np.array([8.0])),
            "longitude": (("timeseries",), np.array([90.0])),
            "rowSize": (("timeseries",), np.array([3])),
            "timeseriesIndex": (("obs",), np.array([0, 0, 0])),
            "depth": (("obs",), np.array([1.0, 50.0, 200.0])),
            "time": (("obs",), np.array(
                ["2024-01-01T00:00:00"] * 3, dtype="datetime64[s]"
            )),
            "TEMP": (("obs",), np.array([28.5, 27.0, 14.0])),
            "TEMP_QC": (("obs",), np.array([1, 1, 1])),
            "TEMP_DM": (("obs",), np.array(["D", "D", "D"])),
        }
    )
    ds.to_netcdf(nc)
    ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        [nc],
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        depth_min_m=0.0,
        depth_max_m=5.0,
        allowed_roots=[tmp_path],
    )
    assert len(obs) == 1
    assert record.qc_accounting.excluded_outside_depth_window == 2
    assert (
        record.qc_accounting.accepted_measurements
        + record.qc_accounting.rejected_qc_measurements
        + record.qc_accounting.rejected_missing_or_nan
        + record.qc_accounting.rejected_physical_bounds
        + record.qc_accounting.rejected_duplicate_records
        + record.qc_accounting.rejected_qc_unavailable
        + record.qc_accounting.excluded_outside_depth_window
        == record.qc_accounting.total_raw_measurements
    )
