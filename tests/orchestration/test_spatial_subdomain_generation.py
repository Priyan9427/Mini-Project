"""Regression tests for spatial-subdomain candidates in the generation protocol.

Audit finding O2: subdomain bounding boxes were merged into the spatial-resolution
list, so every generated subdomain was named ``1D Spatial (…)`` and declared
``dimension_role="spatial_resolution"``. The evidence validator correctly rejects
a bounding-box change without ``dimension_role="spatial_subdomain"``, so every
requested subdomain was rejected as ``NOT_COMPARABLE``.

A subdomain is a distinct one-factor dimension. These tests pin that contract for
the generation protocol: explicit role, unchanged grid/cadence, accepted by the
validator, and no guaranteed-invalid 2D combinations.
"""

from __future__ import annotations

from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.representation.generators.protocol import (
    ControlledRepresentationGenerator,
    GenerationProtocolRequest,
)

BASELINE_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
SUBDOMAIN_BBOX = {"lat_min": 6.0, "lat_max": 14.0, "lon_min": 81.0, "lon_max": 89.0}


def _baseline() -> EvidenceConfigSpec:
    baseline = EvidenceConfigSpec(name="Subdomain Generation Baseline")
    assert baseline.representation.spatial.bounding_box == BASELINE_BBOX
    return baseline


def test_generated_subdomain_is_accepted_with_explicit_role():
    summary = ControlledRepresentationGenerator().generate(
        _baseline(),
        GenerationProtocolRequest(
            spatial_resolutions=[],
            spatial_subdomains=[SUBDOMAIN_BBOX],
            temporal_resolutions=[],
            sampling_densities=[],
            include_2d_combinations=False,
        ),
    )

    assert summary.generated_count == 1
    assert summary.rejected_count == 0
    assert summary.accepted_count == 1

    entry = summary.accepted[0]
    assert entry.config.dimension_role == "spatial_subdomain"
    assert "Spatial Subdomain" in entry.config.name

    spatial = entry.config.representation.spatial
    assert spatial.bounding_box == SUBDOMAIN_BBOX
    assert spatial.grid_resolution_deg == 0.25
    assert entry.config.representation.temporal.aggregation == "daily"

    finding_ids = {finding.rule_id for finding in entry.validation.findings}
    assert "COMP_EXPLICIT_NESTED_SUBDOMAIN" in finding_ids
    assert "COMP_CHANGED_SPATIAL_DOMAIN" not in finding_ids


def test_resolution_candidate_keeps_resolution_role():
    summary = ControlledRepresentationGenerator().generate(
        _baseline(),
        GenerationProtocolRequest(
            spatial_resolutions=[0.50],
            spatial_subdomains=[],
            temporal_resolutions=[],
            sampling_densities=[],
        ),
    )

    assert summary.rejected_count == 0
    assert summary.accepted_count == 1
    entry = summary.accepted[0]
    assert entry.config.dimension_role == "spatial_resolution"
    assert "1D Spatial (0.5°)" in entry.config.name
    assert entry.config.representation.spatial.grid_resolution_deg == 0.50


def test_subdomains_are_one_factor_only_and_do_not_create_invalid_2d_combinations():
    summary = ControlledRepresentationGenerator().generate(
        _baseline(),
        GenerationProtocolRequest(
            spatial_resolutions=[0.50],
            spatial_subdomains=[SUBDOMAIN_BBOX],
            temporal_resolutions=["monthly"],
            sampling_densities=[0.50],
            include_2d_combinations=True,
        ),
    )

    # Before the fix the subdomain was also multiplied into the 2D spatial
    # combinations with a combined role, which the validator always rejects.
    assert summary.rejected_count == 0
    subdomain_entries = [
        entry for entry in summary.accepted if entry.config.dimension_role == "spatial_subdomain"
    ]
    assert len(subdomain_entries) == 1
    assert summary.accepted_count == 7  # 4 one-factor + 3 two-factor combinations
