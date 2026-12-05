"""
Tests for scientific validation invariants, grid spacing, units, encodings, and temporal cadence.
"""

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, StudyPeriod
from oceanx.oceanx_engine.ingestion.validation import (
    CoordinateError,
    VariableError,
    validate_coordinates,
    validate_variables,
    validate_spatial_subset,
    validate_temporal_subset,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_valid_synthetic_dataset_passes():
    ds = create_synthetic_oisst_dataset()
    validate_coordinates(ds)
    validate_variables(ds)


def test_all_four_variables_required():
    ds = create_synthetic_oisst_dataset()
    validate_variables(ds, required_vars=("sst", "anom", "err", "ice"))

    # Missing ice fails
    ds_no_ice = ds.drop_vars("ice")
    with pytest.raises(VariableError, match="Required variable 'ice' not present"):
        validate_variables(ds_no_ice, required_vars=("sst", "anom", "err", "ice"))


def test_invalid_units_raise_variable_error():
    # Corrupt units to Fahrenheit
    ds_bad_units = create_synthetic_oisst_dataset(corrupt_units=True)
    with pytest.raises(VariableError, match="has invalid units 'Fahrenheit'.*Expected Celsius"):
        validate_variables(ds_bad_units)


def test_corrupted_grid_resolution_raises():
    # Create dataset with non-0.25° grid spacing
    ds_bad_res = create_synthetic_oisst_dataset(corrupt_res=True)
    with pytest.raises(CoordinateError, match="Latitude grid spacing violates 0.25° resolution"):
        validate_coordinates(ds_bad_res, expected_res=0.25)


def test_missing_coordinate_raises():
    ds = create_synthetic_oisst_dataset()
    ds = ds.drop_vars("lat")
    with pytest.raises(CoordinateError, match="Required coordinate 'lat' missing"):
        validate_coordinates(ds)


def test_out_of_bounds_latitude_raises():
    ds = create_synthetic_oisst_dataset()
    ds["lat"] = np.linspace(0, 105, len(ds.lat))
    with pytest.raises(CoordinateError, match="Latitude values out of valid bounds"):
        validate_coordinates(ds)


def test_non_monotonic_latitude_raises():
    ds = create_synthetic_oisst_dataset()
    lats = ds.lat.values.copy()
    lats[5], lats[6] = lats[6], lats[5]
    ds["lat"] = lats
    with pytest.raises(CoordinateError, match="neither strictly ascending nor strictly descending"):
        validate_coordinates(ds)


def test_unphysical_sst_subfreezing_raises():
    ds = create_synthetic_oisst_dataset()
    ds["sst"].values[0, 0, 10, 10] = -10.0
    with pytest.raises(VariableError, match="physically impossible sub-freezing"):
        validate_variables(ds)


def test_unphysical_error_bounds_raises():
    ds = create_synthetic_oisst_dataset()
    ds["err"].values[0, 0, 10, 10] = 25.0  # Impossible error standard deviation
    with pytest.raises(VariableError, match="SST error standard deviation outside physical bounds"):
        validate_variables(ds)


def test_anomaly_substitution_detection():
    ds = create_synthetic_oisst_dataset(
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
        substitute_anomaly=True,
    )
    with pytest.raises(VariableError, match="SST Anomaly.*was substituted for raw SST"):
        validate_variables(ds, check_anomaly_confusion=True)


def test_spatial_subset_bounds_and_cell_centers():
    ds = create_synthetic_oisst_dataset(
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
    )
    bbox = BoundingBox(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0)
    validate_spatial_subset(ds, bbox, expected_res=0.25)


def test_spatial_subset_wrong_shape_raises():
    # Only 30 latitude cells instead of expected 40
    ds = create_synthetic_oisst_dataset(
        lat_range=(5.125, 12.375),
        lon_range=(80.125, 89.875),
    )
    bbox = BoundingBox(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0)
    with pytest.raises(CoordinateError, match="Extracted latitude count .* does not match expected 40"):
        validate_spatial_subset(ds, bbox)


def test_temporal_cadence_missing_dates_raises():
    times = [
        np.datetime64("2021-01-01T12:00:00"),
        np.datetime64("2021-01-02T12:00:00"),
        np.datetime64("2021-01-05T12:00:00"),  # Gaps: missing Jan 3 and Jan 4
    ]
    ds = create_synthetic_oisst_dataset(num_days=3)
    ds = ds.assign_coords(time=times)
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")

    with pytest.raises(CoordinateError, match="missing daily observation.*2021-01-03"):
        validate_temporal_subset(ds, period, check_cadence=True)


def test_temporal_duplicate_timestamps_raises():
    times = [
        np.datetime64("2021-01-01T12:00:00"),
        np.datetime64("2021-01-01T12:00:00"),  # Duplicate
    ]
    ds = create_synthetic_oisst_dataset(num_days=2)
    ds = ds.assign_coords(time=times)
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")

    with pytest.raises(CoordinateError, match="non-monotonic or identical timestamps"):
        validate_temporal_subset(ds, period, check_cadence=False)


def test_temporal_duplicate_calendar_dates_differing_hours_raises():
    """Verify that multiple timestamps belonging to the same calendar day fail validation even if hours differ."""
    times = [
        np.datetime64("2021-01-01T00:00:00"),
        np.datetime64("2021-01-01T12:00:00"),  # Same day, different hour (strictly ascending timestamps)
        np.datetime64("2021-01-02T12:00:00"),
    ]
    ds = create_synthetic_oisst_dataset(num_days=3)
    ds = ds.assign_coords(time=times)
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")

    with pytest.raises(CoordinateError, match="Duplicate observation detected for calendar date '2021-01-01'"):
        validate_temporal_subset(ds, period, check_cadence=False)


def test_unphysical_sst_excessive_heat_raises():
    ds = create_synthetic_oisst_dataset()
    ds["sst"].values[0, 0, 10, 10] = 52.0  # > 45.0°C
    with pytest.raises(VariableError, match="physically impossible extreme heat"):
        validate_variables(ds)


def test_unphysical_anomaly_bounds_raises():
    ds = create_synthetic_oisst_dataset()
    ds["anom"].values[0, 0, 10, 10] = 22.0  # > 15.0°C
    with pytest.raises(VariableError, match="SST anomaly contains values outside realistic bounds"):
        validate_variables(ds)


def test_unphysical_ice_bounds_raises():
    ds = create_synthetic_oisst_dataset()
    ds["ice"].values[0, 0, 10, 10] = 125.0  # > 100%
    with pytest.raises(VariableError, match="Sea ice concentration outside valid bounds"):
        validate_variables(ds)


def test_enforce_full_period_raises_when_incomplete():
    times = [
        np.datetime64("2021-01-01T12:00:00"),
        np.datetime64("2021-01-02T12:00:00"),
    ]
    ds = create_synthetic_oisst_dataset(num_days=2)
    ds = ds.assign_coords(time=times)
    period = StudyPeriod(start_date="2021-01-01", end_date="2025-12-31")

    with pytest.raises(CoordinateError, match="Dataset does not span complete study period"):
        validate_temporal_subset(ds, period, check_cadence=True, enforce_full_period=True)

