"""Depth-sensitivity experiment on constructed mooring profiles whose trends are known."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    DepthScope,
    ObservationGeometry,
    PointProfileObservation,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
)

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_depth_sensitivity_experiment.py"
_spec = importlib.util.spec_from_file_location("run_depth_sensitivity_experiment", _SCRIPT)
exp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exp)

DAYS = pd.date_range("2016-01-01", "2020-12-31", freq="D")
# C/yr. 100 m is a decoy that no analysis depth may pick up.
TRUE_TRENDS = {20.0: 0.05, 80.0: -0.30, 100.0: 9.0}


def _mooring(trends=TRUE_TRENDS, days=DAYS):
    """Synthetic profiles: level mean + trend + annual cycle + small independent noise."""
    rng = np.random.default_rng(7)
    years = (days - days[0]).days.to_numpy() / 365.25
    var = SourceVariableSpec(name="TEMP", canonical_quantity="temperature", units="degree_Celsius")
    obs = []
    for depth, trend in trends.items():
        values = 28.0 - depth / 10.0 + trend * years + 0.8 * np.cos(2 * np.pi * years) + rng.normal(0, 0.05, len(days))
        obs += [
            PointProfileObservation(
                observation_id=f"{depth:g}:{i}", source_system=SourceSystem.RAMA, platform_or_station_id="8s67e",
                timestamp_utc=f"{day:%Y-%m-%d}T00:00:00Z", latitude=-8.0, longitude=67.0, depth_m=depth,
                variable_name="TEMP", value=float(v), units="degree_Celsius", qc_flag="1",
            )
            for i, (day, v) in enumerate(zip(days, values))
        ]
    times = (f"{days[0]:%Y-%m-%d}T00:00:00Z", f"{days[-1]:%Y-%m-%d}T00:00:00Z")
    record = SourceDatasetRecord(
        source_dataset_id="rama_synthetic", source_system=SourceSystem.RAMA, dataset_label="Synthetic mooring",
        observation_geometry=ObservationGeometry.FIXED_MOORING, variables=[var], primary_variable=var,
        depth_range=DepthRange(min_depth_m=min(trends), max_depth_m=max(trends), depth_scope=DepthScope.DEPTH_RESOLVED),
        spatial_extent=SpatialExtentSummary(lat_min=-8.0, lat_max=-8.0, lon_min=67.0, lon_max=67.0),
        temporal_extent=TemporalExtentSummary(
            start_utc=times[0], end_utc=times[1], unique_dates=len(days), expected_nominal_cadence="daily"
        ),
        qc_accounting=QCAccounting(qc_standard="test", total_raw_measurements=len(obs), accepted_measurements=len(obs)),
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.RAMA, provider="test", dataset_name="synthetic", combined_sha256="b" * 64
        ),
    )
    return obs, record


@pytest.fixture(scope="module")
def analysed():
    obs, record = _mooring()
    daily, slices = exp.daily_table(obs, record, depths=(20.0, 80.0))
    return daily, slices, exp.analyse(daily, pairs=((20.0, 80.0),), n_boot=60)


def test_known_trends_and_their_difference_are_recovered(analysed):
    _, _, result = analysed
    assert result["trends"]["20_m"]["trend_c_per_yr"] == pytest.approx(0.05, abs=0.01)
    assert result["trends"]["80_m"]["trend_c_per_yr"] == pytest.approx(-0.30, abs=0.01)
    # Deeper minus shallower.
    pair = result["pairs"]["80_m_minus_20_m"]
    assert pair["difference_c_per_yr"] == pytest.approx(-0.35, abs=0.015)
    assert pair["headline"]["excludes_zero"] is True


def test_each_slice_holds_one_sensor_and_keeps_the_production_gate(analysed):
    daily, slices, _ = analysed
    assert list(daily.columns) == [20.0, 80.0]
    assert len(daily) == 1827
    assert {s["validation_outcome"] for s in slices.values()} == {"UNSUPPORTED"}


def test_headline_is_the_widest_of_the_five_planned_methods(analysed):
    pair = analysed[2]["pairs"]["80_m_minus_20_m"]
    widths = {k: m["ci95"][1] - m["ci95"][0] for k, m in pair["error_models"].items()}
    assert set(widths) == {
        "hac_default", "hac_6_months", "hac_12_months", "bootstrap_auto_block", "bootstrap_12_month_block",
    }
    assert pair["error_models"]["hac_default"]["lags"] == 2
    assert pair["headline"]["error_model"] == max(widths, key=widths.get)


def test_a_missing_day_stops_the_run():
    obs, record = _mooring({20.0: 0.0, 80.0: 0.0}, DAYS[:40])
    obs = [o for o in obs if not (o.depth_m == 80.0 and o.timestamp_utc.startswith("2016-01-09"))]
    with pytest.raises(ValueError, match="80 m.*39 of 40"):
        exp.daily_table(obs, record, depths=(20.0, 80.0), days=DAYS[:40])


def test_settings_are_the_committed_plan():
    assert exp.DEPTHS_M == (20.0, 40.0, 60.0, 80.0, 120.0, 140.0, 500.0)
    assert exp.PAIRS_M == ((20.0, 80.0), (20.0, 140.0), (20.0, 500.0))
    assert (exp.LONG_LAGS, exp.LONG_BLOCK_MONTHS, exp.N_BOOTSTRAP, exp.SEED) == ((6, 12), 12, 5000, 42)
    assert exp.EXTRA_LAGS == (18, 24)
    assert exp.DAILY_LAGS == (90, 180, 365)


def _checks(**change):
    base = {
        "1_semiannual_cycle": [(0.2, [0.1, 0.3])],
        "2_longer_hac": [(0.2, [0.1, 0.3])],
        "3_leave_one_year_out": [(0.1, None), (0.3, None)],
        "4_daily_values": [(0.2, [0.1, 0.3])],
    }
    return {**base, **change}


@pytest.mark.parametrize(
    "excludes_zero, checks, expected",
    [
        (True, _checks(), "resolved, and not sensitive to the choices tested"),
        (False, _checks(), "not resolved"),
        (True, _checks(**{"1_semiannual_cycle": [(0.2, [-0.1, 0.5])]}), "resolved, but depends on: 1_semiannual_cycle"),
        (True, _checks(**{"3_leave_one_year_out": [(0.1, None), (-0.1, None)]}), "resolved, but depends on: 3_leave_one_year_out"),
        (True, _checks(**{"4_daily_values": [(-0.2, [-0.3, -0.1])]}), "resolved, but depends on: 4_daily_values"),
    ],
)
def test_reading_follows_the_planned_agreement_rule(excludes_zero, checks, expected):
    assert exp.reading(0.2, excludes_zero, checks) == expected


def test_too_narrow_warning_uses_persistence_at_or_below_the_measured_one():
    coverage = {0.5: 0.93, 0.7: 0.85, 0.9: 0.70}
    assert exp.interval_too_narrow(0.6, coverage) is False
    assert exp.interval_too_narrow(0.7, coverage) is True


def test_a_changed_input_file_is_refused(tmp_path):
    other = tmp_path / "other.nc"
    other.write_bytes(b"not the registered file")
    with pytest.raises(ValueError, match="SHA-256"):
        exp.load_observations(other)
