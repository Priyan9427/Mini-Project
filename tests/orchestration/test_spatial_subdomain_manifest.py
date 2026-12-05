"""Manifest and evidence-validator contract tests for explicit spatial subdomains.

A subdomain is not a resolution change and not an implicit bounding-box edit. It
must appear as its own one-factor alternative with a distinct representation ID,
an explicit ``spatial_subdomain`` comparison, and a warning-level comparability
finding that records the restricted-support estimand.
"""

from __future__ import annotations

import pytest

from oceanx.oceanx_engine.evidence.schemas import build_configs_from_legacy_map
from oceanx.oceanx_engine.evidence.validator import (
    ScientificEvidenceValidator,
    ValidationOutcome,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.representation.subdomain import (
    SpatialSubdomainValidationError,
    format_spatial_subdomain_rep_id,
)

BASELINE_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
SUBDOMAIN_BBOX = {"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0}
SUB_ID = format_spatial_subdomain_rep_id(SUBDOMAIN_BBOX)


def _subdomain_manifest(*, subdomains=None, temporal=None, spatial=None, sampling=None):
    return build_experiment_manifest(
        experiment_id="exp_subdomain_contract",
        name="Subdomain Contract",
        start_date="2021-01-01",
        end_date="2025-12-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        temporal_resolutions=[] if temporal is None else temporal,
        spatial_resolutions=[] if spatial is None else spatial,
        sampling_densities=[] if sampling is None else sampling,
        spatial_subdomains=[SUBDOMAIN_BBOX] if subdomains is None else subdomains,
    )


def _validated_alternative(manifest, alt_id: str):
    baseline, alternatives = build_configs_from_legacy_map(manifest.representations)
    return ScientificEvidenceValidator().validate(alternatives[alt_id], baseline=baseline)


def _finding_ids(result) -> set[str]:
    return {finding.rule_id for finding in result.findings}


def test_subdomain_manifest_is_a_distinct_one_factor_alternative():
    manifest = _subdomain_manifest()

    assert set(manifest.representations) == {"REP_0", SUB_ID}
    assert len(manifest.comparisons) == 1
    comparison = manifest.comparisons[0]
    assert comparison.comparison_id == f"REP_0_vs_{SUB_ID}"
    assert comparison.changed_dimension == "spatial_subdomain"
    assert "bounding_box" not in comparison.fixed_dimensions
    assert comparison.fixed_dimensions["spatial_resolution"] == 0.25
    assert "area-weighted" in comparison.expected_comparability

    alternative = manifest.representations[SUB_ID].representation
    assert alternative.bounding_box == SUBDOMAIN_BBOX
    assert alternative.dimension_role == "spatial_subdomain"
    assert alternative.spatial_resolution == 0.25
    assert alternative.temporal_resolution == "daily"


def test_subdomain_rep_id_is_deduplicated_and_config_is_deterministic():
    first = _subdomain_manifest(subdomains=[SUBDOMAIN_BBOX, dict(SUBDOMAIN_BBOX)])
    second = _subdomain_manifest()
    assert len(first.representations) == 2
    assert first.representations[SUB_ID].model_dump() == second.representations[SUB_ID].model_dump()


def test_subdomain_manifest_combines_with_canonical_alternatives():
    manifest = _subdomain_manifest(temporal=["weekly"], spatial=[0.50], sampling=[0.50])
    assert set(manifest.representations) == {"REP_0", "REP_1", "REP_3", "REP_SAMP_50", SUB_ID}
    changed = {c.comparison_id: c.changed_dimension for c in manifest.comparisons}
    assert changed[f"REP_0_vs_{SUB_ID}"] == "spatial_subdomain"
    assert changed["REP_0_vs_REP_1"] == "temporal_resolution"
    assert changed["REP_0_vs_REP_3"] == "spatial_resolution"
    assert changed["REP_0_vs_REP_SAMP_50"] == "sampling_density"


def test_manifest_rejects_invalid_subdomains():
    with pytest.raises(SpatialSubdomainValidationError) as exc:
        _subdomain_manifest(subdomains=[{**BASELINE_BBOX}])
    assert exc.value.code == "NOT_A_SUBDOMAIN"

    with pytest.raises(SpatialSubdomainValidationError) as exc:
        _subdomain_manifest(
            subdomains=[{"lat_min": 4.0, "lat_max": 8.0, "lon_min": 82.0, "lon_max": 88.0}]
        )
    assert exc.value.code == "NOT_NESTED"


def test_validator_accepts_explicit_nested_subdomain_as_warning():
    result = _validated_alternative(_subdomain_manifest(), SUB_ID)
    assert result.is_executable is True
    subdomain_findings = [
        f for f in result.findings if f.rule_id == "COMP_EXPLICIT_NESTED_SUBDOMAIN"
    ]
    assert len(subdomain_findings) == 1
    assert subdomain_findings[0].outcome is ValidationOutcome.WARNING
    assert subdomain_findings[0].details["estimand_scope"] == "nested_subdomain_area_weighted_mean"


def test_validator_rejects_implicit_bbox_change_without_role():
    manifest = _subdomain_manifest()
    baseline, alternatives = build_configs_from_legacy_map(manifest.representations)
    implicit = alternatives[SUB_ID].model_copy(update={"dimension_role": None})

    result = ScientificEvidenceValidator().validate(implicit, baseline=baseline)
    assert result.is_executable is False
    assert "COMP_CHANGED_SPATIAL_DOMAIN" in _finding_ids(result)


@pytest.mark.parametrize(
    ("bbox", "expected_rule"),
    [
        (
            {"lat_min": 4.0, "lat_max": 8.0, "lon_min": 82.0, "lon_max": 88.0},
            "COMP_SUBDOMAIN_NOT_NESTED",
        ),
        (
            {"lat_min": 5.1, "lat_max": 6.1, "lon_min": 82.0, "lon_max": 88.0},
            "COMP_SUBDOMAIN_NOT_GRID_ALIGNED",
        ),
    ],
)
def test_validator_rejects_subdomain_contract_violations(bbox: dict, expected_rule: str):
    manifest = _subdomain_manifest()
    baseline, alternatives = build_configs_from_legacy_map(manifest.representations)
    alternative = alternatives[SUB_ID]
    bad_spatial = alternative.representation.spatial.model_copy(
        update={"bounding_box": dict(bbox)}
    )
    bad_rep = alternative.representation.model_copy(update={"spatial": bad_spatial})
    bad = alternative.model_copy(update={"representation": bad_rep, "config_id": "cfg_bad_sub"})

    result = ScientificEvidenceValidator().validate(bad, baseline=baseline)
    assert result.is_executable is False
    assert expected_rule in _finding_ids(result)
