"""Harmonisation contract tests: units, depth, time, space, provenance."""

from __future__ import annotations

import numpy as np
import pytest

from oceanx.oceanx_engine.ingestion.qc import QCState
from oceanx.oceanx_engine.ingestion.sources_contracts import PointProfileObservation, SourceSystem
from oceanx.oceanx_engine.multisource.harmonization import (
    BOB_BBOX,
    HarmonizationError,
    OisstDay,
    haversine_km,
    match_near_surface_to_oisst,
    nearest_grid_center,
    require_celsius,
)

# Must match the synthetic grid built in ``conftest.make_oisst_cache``.
OISST_LAT = np.array([10.125, 10.375, 10.625, 10.875])
OISST_LON = np.array([84.125, 84.375, 84.625, 84.875])


def _obs(
    *,
    obs_id: str = "argo:1:2:3",
    ts: str = "2024-01-03T06:00:00Z",
    lat: float = 10.5,
    lon: float = 84.5,
    depth: float = 2.0,
    value: float = 28.6,
    units: str = "degree_Celsius",
    qc_state: str = QCState.ACCEPTED_DOCUMENTED.value,
    source_file: str = "argo_TEST.nc",
    source_sha: str = "a" * 64,
) -> PointProfileObservation:
    return PointProfileObservation(
        observation_id=obs_id,
        source_system=SourceSystem.ARGO,
        platform_or_station_id="2902768",
        timestamp_utc=ts,
        latitude=lat,
        longitude=lon,
        depth_m=depth,
        depth_method="test",
        variable_name="temp_adjusted",
        value=value,
        units=units,
        qc_flag="1",
        qc_state=qc_state,
        data_mode="D",
        is_adjusted=True,
        source_file=source_file,
        source_sha256=source_sha,
    )


def _grid(day: str = "2024-01-03", fill: float = 28.0, units: str = "Celsius") -> OisstDay:
    return OisstDay(
        day=day,
        lat=OISST_LAT,
        lon=OISST_LON,
        sst=np.full((len(OISST_LAT), len(OISST_LON)), fill),
        units=units,
        source_file=f"oisst_bob_{day.replace('-', '')}.nc",
        source_sha256="b" * 64,
    )


# --------------------------------------------------------------------------
# Units
# --------------------------------------------------------------------------
@pytest.mark.parametrize("units", ["Celsius", "degree_Celsius", "degrees_C", "degC", "°C"])
def test_celsius_tokens_accepted(units):
    assert require_celsius(units, role="test") == "degree_Celsius"


@pytest.mark.parametrize("units", ["kelvin", "K", "fahrenheit", "", None, "unknown"])
def test_non_celsius_units_are_rejected_not_converted(units):
    with pytest.raises(HarmonizationError):
        require_celsius(units, role="test")


def test_kelvin_observations_are_not_silently_compared(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(units="kelvin", value=301.7)], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"units_not_celsius": 1}


# --------------------------------------------------------------------------
# Depth
# --------------------------------------------------------------------------
def test_depth_window_is_enforced(oisst_day):
    shallow = _obs(obs_id="a", depth=0.0)
    deep = _obs(obs_id="b", depth=50.0)
    pairs, rejected, _ = match_near_surface_to_oisst(
        [shallow, deep], {"2024-01-03": oisst_day}
    )
    assert [p.observation_id for p in pairs] == ["a"]
    assert rejected == {"outside_depth_window": 1}


def test_subsurface_is_not_averaged_into_surface(oisst_day):
    # A 50 m value at 14 degC must never be blended with a 28 degC satellite cell.
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(depth=50.0, value=14.0)], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert "outside_depth_window" in rejected


# --------------------------------------------------------------------------
# Time
# --------------------------------------------------------------------------
def test_missing_day_is_not_interpolated(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(ts="2024-01-05T06:00:00Z")], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"no_oisst_day": 1}


def test_same_day_match_succeeds(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(ts="2024-01-03T23:59:00Z")], {"2024-01-03": oisst_day}
    )
    assert len(pairs) == 1
    assert rejected == {}


# --------------------------------------------------------------------------
# Space
# --------------------------------------------------------------------------
def test_nearest_grid_center_snaps_to_half_degree_cell():
    lat, lon, i, j = nearest_grid_center(10.5, 84.5, OISST_LAT, OISST_LON)
    assert lat == pytest.approx(10.375)
    assert lon == pytest.approx(84.375)
    assert (i, j) == (1, 1)


def test_haversine_distance_is_physically_sane():
    # One degree of latitude near the equator is ~111 km.
    assert haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(111.19, abs=0.2)
    assert haversine_km(10.0, 80.0, 10.0, 80.0) == 0.0


def test_spatial_tolerance_rejects_distant_observations(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(lat=14.9, lon=89.9)], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"beyond_spatial_tolerance": 1}


def test_observations_outside_bay_of_bengal_are_rejected(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(lat=-8.0, lon=80.5)], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"outside_domain": 1}
    assert BOB_BBOX["lat_min"] == 5.0


# --------------------------------------------------------------------------
# QC / missingness
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "state",
    [
        QCState.REJECTED_DOCUMENTED.value,
        QCState.QC_UNAVAILABLE.value,
        QCState.QC_UNKNOWN.value,
        QCState.QC_METADATA_MALFORMED.value,
    ],
)
def test_only_documented_acceptance_is_usable(state, oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(qc_state=state)], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"qc_not_documented_accepted": 1}


def test_absent_qc_state_is_not_accepted(oisst_day):
    obs = _obs()
    obs.qc_state = None
    pairs, rejected, _ = match_near_surface_to_oisst([obs], {"2024-01-03": oisst_day})
    assert pairs == []
    assert rejected == {"qc_not_documented_accepted": 1}


def test_non_finite_observation_is_rejected(oisst_day):
    pairs, rejected, _ = match_near_surface_to_oisst(
        [_obs(value=float("nan"))], {"2024-01-03": oisst_day}
    )
    assert pairs == []
    assert rejected == {"non_finite_value_or_depth": 1}


def test_land_or_missing_oisst_cell_is_rejected():
    grid = OisstDay(
        day="2024-01-03",
        lat=OISST_LAT,
        lon=OISST_LON,
        sst=np.full((len(OISST_LAT), len(OISST_LON)), np.nan),
        units="Celsius",
        source_file="oisst_land.nc",
    )
    pairs, rejected, _ = match_near_surface_to_oisst([_obs()], {"2024-01-03": grid})
    assert pairs == []
    assert rejected == {"oisst_missing_or_land": 1}


# --------------------------------------------------------------------------
# Provenance retention
# --------------------------------------------------------------------------
def test_pair_preserves_original_identity_and_transformations(oisst_day):
    pairs, _, notes = match_near_surface_to_oisst(
        [_obs(obs_id="argo:2902768:12:5", source_file="real_argo.nc", source_sha="c" * 64)],
        {"2024-01-03": oisst_day},
    )
    assert len(pairs) == 1
    pair = pairs[0]
    assert pair.observation_id == "argo:2902768:12:5"
    assert pair.source_file == "real_argo.nc"
    assert pair.source_sha256 == "c" * 64
    assert pair.qc_state == QCState.ACCEPTED_DOCUMENTED.value
    assert pair.data_provenance == "DERIVED_OR_HARMONIZED_OBSERVATION"
    assert "qc_gate:ACCEPTED_DOCUMENTED_only" in pair.transformations
    assert "temporal:same_utc_day_no_interpolation" in pair.transformations
    assert pair.delta_c == pytest.approx(28.6 - 28.0, abs=1e-9)
    assert pair.distance_km < 25.0
    assert any("no interpolation" in n.lower() for n in notes)
