"""Controlled nested spatial-subdomain contract and materialization tests.

These tests pin the single definition of a valid subdomain: strictly nested,
native-grid-aligned, at least one cell per axis, and distinct from the baseline.
They also verify that materialization slices before area accounting, preserves
the official land-sea mask, and never mutates the baseline dataset.
"""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.representation.builder import (
    build_representation,
    slice_spatial_subdomain,
)
from oceanx.oceanx_engine.representation.contracts import RepresentationConfig
from oceanx.oceanx_engine.representation.subdomain import (
    SpatialSubdomainValidationError,
    bboxes_equal,
    format_spatial_subdomain_rep_id,
    infer_grid_edge_bbox,
    normalize_bbox,
    validate_spatial_subdomain_bbox,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset

BASELINE_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
SUBDOMAIN_BBOX = {"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0}


def _error_code(bbox: dict, baseline: dict = BASELINE_BBOX) -> str:
    with pytest.raises(SpatialSubdomainValidationError) as exc:
        validate_spatial_subdomain_bbox(bbox, baseline)
    return exc.value.code


# ---------------------------------------------------------------------------
# Pure contract
# ---------------------------------------------------------------------------

def test_normalize_bbox_rejects_missing_and_nonfinite_coordinates():
    assert _error_code({"lat_min": 5.0}) == "MISSING_KEYS"
    assert _error_code({**SUBDOMAIN_BBOX, "lat_min": float("nan")}) == "NONFINITE"


@pytest.mark.parametrize(
    ("bbox", "expected_code"),
    [
        ({"lat_min": 12.0, "lat_max": 6.0, "lon_min": 82.0, "lon_max": 88.0}, "INVERTED_OR_EMPTY"),
        ({"lat_min": 4.0, "lat_max": 8.0, "lon_min": 82.0, "lon_max": 88.0}, "NOT_NESTED"),
        ({**BASELINE_BBOX}, "NOT_A_SUBDOMAIN"),
        ({"lat_min": 5.1, "lat_max": 6.1, "lon_min": 82.0, "lon_max": 88.0}, "NOT_GRID_ALIGNED"),
    ],
)
def test_validation_rejects_each_contract_violation(bbox: dict, expected_code: str):
    assert _error_code(bbox) == expected_code


def test_valid_subdomain_and_bbox_equality():
    validated = validate_spatial_subdomain_bbox(SUBDOMAIN_BBOX, BASELINE_BBOX)
    assert validated == SUBDOMAIN_BBOX
    assert bboxes_equal(validated, SUBDOMAIN_BBOX)
    assert not bboxes_equal(validated, BASELINE_BBOX)
    assert bboxes_equal(normalize_bbox(BASELINE_BBOX), BASELINE_BBOX)


def test_rep_id_is_deterministic_and_negative_safe():
    assert (
        format_spatial_subdomain_rep_id(SUBDOMAIN_BBOX)
        == "REP_SUBDOMAIN_6p00_12p00_82p00_88p00"
    )
    negative = {"lat_min": -2.0, "lat_max": 2.0, "lon_min": 80.0, "lon_max": 84.0}
    assert format_spatial_subdomain_rep_id(negative).startswith("REP_SUBDOMAIN_m2p00_2p00")


def test_grid_edge_inference_uses_cell_boundaries():
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)
    inferred = infer_grid_edge_bbox(lats, lons)
    for key in ("lat_min", "lat_max", "lon_min", "lon_max"):
        assert inferred[key] == pytest.approx(BASELINE_BBOX[key])


# ---------------------------------------------------------------------------
# Materialization
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def synthetic_baseline() -> xr.Dataset:
    return create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=10)


def test_build_representation_slices_before_area_accounting(synthetic_baseline: xr.Dataset):
    baseline_sst = synthetic_baseline["sst"].values.copy()
    baseline_area = build_representation(synthetic_baseline, "REP_0")
    cfg = RepresentationConfig(
        id=format_spatial_subdomain_rep_id(SUBDOMAIN_BBOX),
        name="Nested subdomain",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        bounding_box=dict(SUBDOMAIN_BBOX),
        dimension_role="spatial_subdomain",
        description="controlled geographic restriction",
    )

    out = build_representation(synthetic_baseline, cfg.id, config=cfg)

    assert out.sizes["lat"] == 24
    assert out.sizes["lon"] == 24
    assert out.attrs["source_grid_shape"] == (40, 40)
    assert out.attrs["resulting_grid_shape"] == (24, 24)
    assert out.attrs["dimension_role"] == "spatial_subdomain"

    # Area accounting is recomputed for the restricted grid, not inherited.
    subdomain_area = float(out["cell_area_km2"].sum().values)
    assert out.attrs["total_geometric_area_km2"] == pytest.approx(subdomain_area)
    assert out.attrs["total_effective_ocean_area_km2"] < baseline_area.attrs[
        "total_effective_ocean_area_km2"
    ]

    # Official mask is preserved on the retained cells.
    full_mask = baseline_area["geographic_ocean_mask"].sel(
        lat=slice(6.0, 12.0), lon=slice(82.0, 88.0)
    )
    assert np.array_equal(
        out["geographic_ocean_mask"].values.astype(bool),
        full_mask.values.astype(bool),
    )

    # Baseline dataset is untouched.
    assert np.array_equal(
        synthetic_baseline["sst"].values,
        baseline_sst,
        equal_nan=True,
    )

    standalone = slice_spatial_subdomain(synthetic_baseline, SUBDOMAIN_BBOX)
    assert np.array_equal(out["sst"].values, standalone["sst"].values, equal_nan=True)


def test_build_representation_full_domain_bbox_is_not_a_slice(synthetic_baseline: xr.Dataset):
    cfg = RepresentationConfig(
        id="REP_FULL_BBOX",
        name="Full domain",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        bounding_box=dict(BASELINE_BBOX),
        description="explicit full-domain bbox",
    )
    out = build_representation(synthetic_baseline, cfg.id, config=cfg)
    assert out.sizes["lat"] == 40
    assert out.sizes["lon"] == 40


def test_build_representation_rejects_non_nested_bbox(synthetic_baseline: xr.Dataset):
    cfg = RepresentationConfig(
        id="REP_BAD_SUBDOMAIN",
        name="Outside domain",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        bounding_box={"lat_min": 4.0, "lat_max": 8.0, "lon_min": 82.0, "lon_max": 88.0},
        description="invalid",
    )
    with pytest.raises(SpatialSubdomainValidationError) as exc:
        build_representation(synthetic_baseline, cfg.id, config=cfg)
    assert exc.value.code == "NOT_NESTED"
