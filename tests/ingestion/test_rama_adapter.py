"""Unit and QC tests for the RAMA & BOBOA moored buoy ingestion adapter."""

from pathlib import Path
import numpy as np
import pytest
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


# --- PMEL GTMBA daily files: layout, quality codes, and caller QC policy ---------------


def _make_pmel_daily_nccf(path: Path, flags, *, depth_on_timeseries: bool = False) -> Path:
    """PMEL daily file as ERDDAP ``.ncCF`` writes it (SYNTHETIC values).

    Station metadata lives on ``timeseries`` and ``rowSize`` maps each station to its
    rows. Two stations, split 1 + (n - 1), so a wrong row-to-station map is visible.
    """
    n = len(flags)
    start = np.datetime64("2015-01-01T12:00:00", "s")
    temp, qc = ("T_25", "QT_5025") if depth_on_timeseries else ("T_20", "QT_5020")
    data = {
        "station": (("timeseries",), np.array(["12n90e", "15n90e"])),
        "wmo_platform_code": (("timeseries",), np.array([23008, 23009])),
        "latitude": (("timeseries",), np.array([12.0, 15.0])),
        "longitude": (("timeseries",), np.array([90.0, 90.0])),
        "rowSize": (("timeseries",), np.array([1, n - 1])),
        "time": (("obs",), start + np.arange(n) * np.timedelta64(1, "D")),
        temp: (("obs",), np.full(n, 28.0)),
        qc: (("obs",), np.asarray(flags, dtype=float)),
    }
    data["depth"] = (("timeseries",), np.array([1.0, 1.5])) if depth_on_timeseries else (("obs",), np.full(n, 20.0))
    xr.Dataset(data_vars=data).to_netcdf(path)
    return path


def _rama(tmp_path: Path) -> RamaIngestor:
    return RamaIngestor(cache=MultisourceCache("rama", cache_dir=tmp_path / "cache"))


def test_pmel_daily_nccf_maps_rows_to_their_station(tmp_path):
    nc = _make_pmel_daily_nccf(tmp_path / "t.nc", [1, 1, 2])
    _, obs = _rama(tmp_path).ingest_netcdf_files([nc], allowed_roots=[tmp_path])
    assert [(o.platform_or_station_id, o.wmo_platform_code, o.latitude) for o in obs] == [
        ("12n90e", "23008", 12.0),
        ("15n90e", "23009", 15.0),
        ("15n90e", "23009", 15.0),
    ]


def test_pmel_daily_sst_nccf_reads_depth_stored_per_station(tmp_path):
    nc = _make_pmel_daily_nccf(tmp_path / "sst.nc", [1, 1, 1], depth_on_timeseries=True)
    _, obs = _rama(tmp_path).ingest_netcdf_files([nc], allowed_roots=[tmp_path])
    assert [o.depth_m for o in obs] == [1.0, 1.5, 1.5]


def test_pmel_daily_row_count_mismatch_is_refused(tmp_path):
    nc = _make_pmel_daily_nccf(tmp_path / "t.nc", [1, 1, 1])
    with xr.open_dataset(nc) as ds:
        broken = ds.load().assign(rowSize=(("timeseries",), np.array([1, 1])))
    broken.to_netcdf(tmp_path / "broken.nc")
    with pytest.raises(ValueError, match="rowSize"):
        _rama(tmp_path).ingest_netcdf_files([tmp_path / "broken.nc"], allowed_roots=[tmp_path])


def test_pmel_daily_uses_pmel_quality_codes(tmp_path):
    """PMEL: 1 highest, 2 default, 3 adjusted; 4 lower quality and 5 failed are bad."""
    nc = _make_pmel_daily_nccf(tmp_path / "t.nc", [1, 2, 3, 4, 5, 0, -9])
    record, obs = _rama(tmp_path).ingest_netcdf_files([nc], allowed_roots=[tmp_path])
    qa = record.qc_accounting
    assert [(o.qc_flag, o.qc_state, o.is_adjusted) for o in obs] == [
        ("1", "ACCEPTED_DOCUMENTED", False),
        ("2", "ACCEPTED_DOCUMENTED", False),
        ("3", "ACCEPTED_DOCUMENTED", True),
    ]
    assert qa.rejected_qc_measurements == 2
    assert qa.rejected_qc_unavailable == 2
    assert qa.qc_state_counts["QC_UNKNOWN"] == 1  # -9 asks the user to contact PMEL
    assert qa.qc_flag_counts["-9"] == 1
    assert qa.accepted_qc_flags == ["1", "2", "3"]
    assert "PMEL" in qa.qc_standard


def test_oceansites_flag_3_stays_rejected(tmp_path):
    """The PMEL daily codes must not leak into OceanSITES (Reference Table 2) files."""
    nc = _make_oceansites_rama_nc(tmp_path / "os.nc")
    with xr.open_dataset(nc) as ds:
        changed = ds.load().assign(TEMP_QC=(("obs",), np.array([1, 3, 4, 1])))
    changed.to_netcdf(tmp_path / "os3.nc")
    record, obs = _rama(tmp_path).ingest_netcdf_files([tmp_path / "os3.nc"], allowed_roots=[tmp_path])
    assert [o.qc_flag for o in obs] == ["1"]
    assert record.qc_accounting.accepted_qc_flags == ["1", "2"]


def test_caller_flags_narrow_acceptance_and_are_accounted(tmp_path):
    nc = _make_oceansites_rama_nc(tmp_path / "os.nc")
    with xr.open_dataset(nc) as ds:
        changed = ds.load().assign(TEMP_QC=(("obs",), np.array([1, 2, 4, 1])))
    changed.to_netcdf(tmp_path / "os2.nc")
    record, obs = _rama(tmp_path).ingest_netcdf_files(
        [tmp_path / "os2.nc"], accepted_qc_flags={"1"}, allowed_roots=[tmp_path]
    )
    qa = record.qc_accounting
    assert [o.qc_flag for o in obs] == ["1"]
    assert qa.accepted_qc_flags == ["1"]
    assert qa.rejected_qc_measurements == 2  # flag 4, plus flag 2 excluded by the caller
    assert qa.total_raw_measurements == (
        qa.accepted_measurements + qa.rejected_qc_measurements + qa.rejected_missing_or_nan
    )


def test_caller_flags_narrow_pmel_daily_acceptance(tmp_path):
    nc = _make_pmel_daily_nccf(tmp_path / "t.nc", [1, 2, 3])
    record, obs = _rama(tmp_path).ingest_netcdf_files([nc], accepted_qc_flags={"1", "2"}, allowed_roots=[tmp_path])
    assert [o.qc_flag for o in obs] == ["1", "2"]
    assert record.qc_accounting.accepted_qc_flags == ["1", "2"]


@pytest.mark.parametrize("flags", [{"1", "3"}, {"0"}, {"9"}])
def test_caller_flags_cannot_admit_undocumented_or_bad_data(tmp_path, flags):
    nc = _make_oceansites_rama_nc(tmp_path / "os.nc")
    with pytest.raises(ValueError, match="accepted_qc_flags"):
        _rama(tmp_path).ingest_netcdf_files([nc], accepted_qc_flags=flags, allowed_roots=[tmp_path])
