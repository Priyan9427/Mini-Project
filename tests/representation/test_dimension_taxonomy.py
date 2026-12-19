"""
P0-2 regression tests: canonical representation-dimension taxonomy.

Contract under test
-------------------
OceanX varies one fixed body of evidence along **seven** distinct scientific
dimensions. They must never be silently collapsed into one another, and the
ambiguous legacy buckets ``spatial`` / ``temporal`` must never be silently
resolved to a resolution axis.

Covers:
1. Seven canonical identities and deterministic aliases.
2. Ambiguous / unknown rejection (no default fallback).
3. Honest execution-capability reporting.
4. RSI sub-index isolation: ``temporal_window`` / ``spatial_subdomain`` never
   populate the temporal/spatial resolution sub-indices.
5. Attribution identity: grid resolution and bounding-box changes are distinct
   buckets; ambiguous hints attribute nothing.
6. Method B clause-3 routing only accepts ``temporal_resolution``.
7. Schema/persistence round-trip for all seven dimension roles.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.attribution import attribute_representation_effect
from oceanx.oceanx_engine.analysis.method_b_contract import (
    MethodBApplicabilityClause,
    evaluate_method_b_applicability,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.representation.contracts import RepresentationConfig
from oceanx.oceanx_engine.representation.dimensions import (
    AMBIGUOUS_LEGACY_DIMENSIONS,
    ATTRIBUTION_BUCKET_TO_CANONICAL,
    CANONICAL_TO_ATTRIBUTION_BUCKET,
    DIMENSION_CAPABILITIES,
    LEGACY_ALIASES,
    RSI_SUBINDEX_DIMENSIONS,
    UNRESOLVED_DIMENSION,
    AmbiguousLegacyDimension,
    DimensionExecutionCapability,
    DimensionResolutionError,
    RepresentationDimension,
    UnknownRepresentationDimension,
    capability_of,
    capability_report,
    resolve_ambiguous_legacy,
    resolve_dimension,
    resolve_dimensions,
    single_dimension_or_none,
    try_resolve_dimension,
)
from oceanx.oceanx_engine.stability.attribution import resolve_fine_dimensions
from oceanx.oceanx_engine.stability.normalizer import NormalizedFinding

CANONICAL_VALUES = {
    "spatial_resolution",
    "temporal_resolution",
    "sampling_density",
    "temporal_window",
    "spatial_subdomain",
    "depth_regime",
    "source_composition",
}


# ---------------------------------------------------------------------------
# 1. Canonical identities and aliases
# ---------------------------------------------------------------------------

def test_exactly_seven_canonical_dimensions():
    assert {d.value for d in RepresentationDimension} == CANONICAL_VALUES
    assert len(RepresentationDimension) == 7


@pytest.mark.parametrize("dimension", list(RepresentationDimension))
def test_canonical_values_resolve_to_themselves(dimension: RepresentationDimension):
    assert resolve_dimension(dimension) is dimension
    assert resolve_dimension(dimension.value) is dimension
    assert resolve_dimension(dimension.value.upper()) is dimension


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("spatial_scale", RepresentationDimension.SPATIAL_RESOLUTION),
        ("grid_resolution", RepresentationDimension.SPATIAL_RESOLUTION),
        ("temporal_scale", RepresentationDimension.TEMPORAL_RESOLUTION),
        ("temporal_aggregation", RepresentationDimension.TEMPORAL_RESOLUTION),
        ("sampling", RepresentationDimension.SAMPLING_DENSITY),
        ("seasonal_selection", RepresentationDimension.TEMPORAL_WINDOW),
        ("bounding_box", RepresentationDimension.SPATIAL_SUBDOMAIN),
        ("depth", RepresentationDimension.DEPTH_REGIME),
        ("source_dependency", RepresentationDimension.SOURCE_COMPOSITION),
        ("observation_subset", RepresentationDimension.SOURCE_COMPOSITION),
    ],
)
def test_unambiguous_aliases_resolve(
    alias: str, expected: RepresentationDimension
):
    assert resolve_dimension(alias) is expected


# ---------------------------------------------------------------------------
# 2. Ambiguity and unknown rejection (fail closed)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bucket", ["spatial", "temporal", " SPATIAL ", "Temporal"])
def test_ambiguous_legacy_buckets_raise(bucket: str):
    with pytest.raises(AmbiguousLegacyDimension):
        resolve_dimension(bucket)
    # Must not leak through a non-raising helper as a resolution axis.
    assert try_resolve_dimension(bucket) is None


@pytest.mark.parametrize(
    "name", ["", "grid", "resolution", "spatial_resolution_deg", "space", "temporal_window "]
)
def test_unknown_or_ill_formed_dimensions_do_not_resolve_to_a_default(name: str):
    # ``temporal_window `` (trailing space) is allowed; all others are unknown.
    if name.strip().lower() in LEGACY_ALIASES:
        assert resolve_dimension(name) is LEGACY_ALIASES[name.strip().lower()]
        return
    with pytest.raises(UnknownRepresentationDimension):
        resolve_dimension(name)
    assert try_resolve_dimension(name) is None


def test_all_resolution_errors_share_a_base_class():
    assert issubclass(AmbiguousLegacyDimension, DimensionResolutionError)
    assert issubclass(UnknownRepresentationDimension, DimensionResolutionError)
    assert issubclass(DimensionResolutionError, ValueError)


def test_ambiguous_bucket_requires_an_explicit_permitted_choice():
    assert (
        resolve_ambiguous_legacy(
            "spatial", as_dimension=RepresentationDimension.SPATIAL_SUBDOMAIN
        )
        is RepresentationDimension.SPATIAL_SUBDOMAIN
    )
    assert (
        resolve_ambiguous_legacy("spatial", as_dimension="spatial_resolution")
        is RepresentationDimension.SPATIAL_RESOLUTION
    )
    # A choice outside the bucket's option set is rejected.
    with pytest.raises(AmbiguousLegacyDimension):
        resolve_ambiguous_legacy(
            "spatial", as_dimension=RepresentationDimension.TEMPORAL_WINDOW
        )
    # Non-ambiguous names defer to strict resolution.
    assert (
        resolve_ambiguous_legacy("sampling", as_dimension=RepresentationDimension.SAMPLING_DENSITY)
        is RepresentationDimension.SAMPLING_DENSITY
    )


def test_ambiguous_buckets_are_not_aliases():
    for bucket in AMBIGUOUS_LEGACY_DIMENSIONS:
        assert bucket not in LEGACY_ALIASES


def test_resolve_dimensions_dedupes_and_preserves_order():
    resolved = resolve_dimensions(
        ["spatial_resolution", "temporal_resolution", "spatial_resolution"]
    )
    assert resolved == [
        RepresentationDimension.SPATIAL_RESOLUTION,
        RepresentationDimension.TEMPORAL_RESOLUTION,
    ]
    with pytest.raises(AmbiguousLegacyDimension):
        resolve_dimensions(["spatial"])
    assert resolve_dimensions(["spatial", "sampling"], strict=False) == [
        RepresentationDimension.SAMPLING_DENSITY
    ]


def test_single_dimension_or_none_requires_exactly_one_resolvable_dimension():
    assert (
        single_dimension_or_none(["temporal_resolution"])
        is RepresentationDimension.TEMPORAL_RESOLUTION
    )
    assert single_dimension_or_none(["spatial", "temporal"]) is None
    assert (
        single_dimension_or_none(["temporal_resolution", "spatial_resolution"]) is None
    )
    assert single_dimension_or_none([]) is None
    assert single_dimension_or_none(["not_a_dimension"]) is None


# ---------------------------------------------------------------------------
# 3. Execution capability is honest and exhaustive
# ---------------------------------------------------------------------------

def test_capability_map_is_exhaustive():
    assert set(DIMENSION_CAPABILITIES) == set(RepresentationDimension)


def test_capability_values_match_the_verified_engine_state():
    assert capability_of(
        RepresentationDimension.SPATIAL_RESOLUTION
    ) is DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    assert capability_of(
        RepresentationDimension.TEMPORAL_RESOLUTION
    ) is DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    assert capability_of(
        RepresentationDimension.SAMPLING_DENSITY
    ) is DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    assert capability_of(
        RepresentationDimension.TEMPORAL_WINDOW
    ) is DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    assert capability_of(
        RepresentationDimension.SPATIAL_SUBDOMAIN
    ) is DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    # Genuine ARGO/RAMA depth slices execute descriptively, so depth is partial.
    # Composition changes are validated but no path materializes one, so source
    # composition is schema only.
    assert capability_of(
        RepresentationDimension.DEPTH_REGIME
    ) is DimensionExecutionCapability.PARTIALLY_IMPLEMENTED
    # source_composition promoted to PARTIALLY_IMPLEMENTED: independence checks,
    # feasibility assessments and API routes are operational, though no comparison
    # executes end-to-end with the current data-insufficient archive.
    assert capability_of(
        RepresentationDimension.SOURCE_COMPOSITION
    ) is DimensionExecutionCapability.PARTIALLY_IMPLEMENTED


def test_capability_report_is_complete_and_json_safe():
    report = capability_report()
    assert set(report) == CANONICAL_VALUES
    assert set(report.values()) <= {
        "IMPLEMENTED_AND_EXECUTABLE",
        "PARTIALLY_IMPLEMENTED",
        "SCHEMA_ONLY",
        "UNSUPPORTED",
    }
    assert sum(1 for v in report.values() if v == "IMPLEMENTED_AND_EXECUTABLE") == 5
    # depth_regime + source_composition are both PARTIALLY_IMPLEMENTED
    assert sum(1 for v in report.values() if v == "PARTIALLY_IMPLEMENTED") == 2
    assert sum(1 for v in report.values() if v == "SCHEMA_ONLY") == 0
    assert sum(1 for v in report.values() if v == "UNSUPPORTED") == 0


# ---------------------------------------------------------------------------
# 4. RSI sub-index isolation
# ---------------------------------------------------------------------------

def _stable_result(rep_id: str, *, delta: float = 0.001) -> StabilityClassificationResult:
    return StabilityClassificationResult(
        alternative_id=rep_id,
        delta_trend=delta,
        status=StabilityStatus.STABLE,
        paired_ci_90=(-0.002, 0.002),
        paired_ci_95=(-0.003, 0.003),
        tost_p_value=0.01,
        is_directional_reversal=False,
        justification="unit-test fixture",
        uncertainty_method_selected="independent",
    )


def test_rsi_subindex_membership_is_exactly_three():
    assert set(RSI_SUBINDEX_DIMENSIONS) == {
        RepresentationDimension.TEMPORAL_RESOLUTION,
        RepresentationDimension.SPATIAL_RESOLUTION,
        RepresentationDimension.SAMPLING_DENSITY,
    }
    for dim in RSI_SUBINDEX_DIMENSIONS:
        assert dim.has_rsi_subindex is True
    for dim in set(RepresentationDimension) - set(RSI_SUBINDEX_DIMENSIONS):
        assert dim.has_rsi_subindex is False


@pytest.mark.parametrize(
    "dimension",
    ["temporal_window", "spatial_subdomain", "depth_regime", "source_composition", UNRESOLVED_DIMENSION],
)
def test_non_subindex_dimensions_never_populate_a_resolution_subindex(dimension: str):
    rep_id = "REP_X"
    rsi = compute_rsi(
        {rep_id: _stable_result(rep_id)},
        total_expected_reps=1,
        dimension_by_rep={rep_id: dimension},
    )
    assert rsi.rsi_temporal is None
    assert rsi.rsi_spatial is None
    assert rsi.rsi_sampling is None
    # The comparison still contributes to the overall mean.
    assert rsi.rsi_raw is not None and rsi.rsi_raw > 0.0


@pytest.mark.parametrize(
    ("dimension", "attribute"),
    [
        ("temporal_resolution", "rsi_temporal"),
        ("spatial_resolution", "rsi_spatial"),
        ("sampling_density", "rsi_sampling"),
    ],
)
def test_subindex_dimensions_populate_their_own_subindex(dimension: str, attribute: str):
    rep_id = "REP_Y"
    rsi = compute_rsi(
        {rep_id: _stable_result(rep_id)},
        total_expected_reps=1,
        dimension_by_rep={rep_id: dimension},
    )
    assert getattr(rsi, attribute) is not None
    others = {"rsi_temporal", "rsi_spatial", "rsi_sampling"} - {attribute}
    for other in others:
        assert getattr(rsi, other) is None


# ---------------------------------------------------------------------------
# 5. Attribution identity
# ---------------------------------------------------------------------------

def test_canonical_to_attribution_bucket_is_bijective():
    assert len(CANONICAL_TO_ATTRIBUTION_BUCKET) == 7
    assert len(set(CANONICAL_TO_ATTRIBUTION_BUCKET.values())) == 7
    assert set(CANONICAL_TO_ATTRIBUTION_BUCKET) == set(RepresentationDimension)
    for bucket, dimension in ATTRIBUTION_BUCKET_TO_CANONICAL.items():
        assert CANONICAL_TO_ATTRIBUTION_BUCKET[dimension] == bucket
    # Spatial resolution and spatial subdomain must be distinct buckets.
    assert (
        CANONICAL_TO_ATTRIBUTION_BUCKET[RepresentationDimension.SPATIAL_RESOLUTION]
        != CANONICAL_TO_ATTRIBUTION_BUCKET[RepresentationDimension.SPATIAL_SUBDOMAIN]
    )


_BASE_CFG = {
    "spatial_resolution_deg": 0.25,
    "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
    "temporal_aggregation": "daily",
    "temporal_windows": [],
    "seasonal_selections": [],
    "start_date": "2021-01-01",
    "end_date": "2025-12-31",
    "sampling_density": 1.0,
    "sampling_strategy": "stratified_observation",
    "observation_subsets": {},
    "included_sources": ["noaa_oisst"],
    "excluded_sources": [],
    "combination_mode": "single_source",
}


def _finding(role: str, cfg: dict, changed: list[str] | None = None) -> NormalizedFinding:
    return NormalizedFinding(
        finding_id=f"f_{role}",
        config_id=f"cfg_{role}",
        rep_id="REP_0" if role == "baseline" else "REP_A",
        role=role,
        research_question="q",
        evidence_configuration=cfg,
        changed_dimensions=changed or [],
    )


def test_grid_resolution_and_bbox_are_distinct_attribution_dimensions():
    baseline = _finding("baseline", dict(_BASE_CFG))

    grid_only = _finding(
        "alternative", {**_BASE_CFG, "spatial_resolution_deg": 0.50}
    )
    assert resolve_fine_dimensions(baseline, grid_only) == ["spatial_scale"]

    bbox_only = _finding(
        "alternative",
        {**_BASE_CFG, "bounding_box": {"lat_min": 0.0, "lat_max": 20.0, "lon_min": 75.0, "lon_max": 95.0}},
    )
    assert resolve_fine_dimensions(baseline, bbox_only) == ["spatial_subdomain"]

    both = _finding(
        "alternative",
        {
            **_BASE_CFG,
            "spatial_resolution_deg": 0.50,
            "bounding_box": {"lat_min": 0.0, "lat_max": 20.0, "lon_min": 75.0, "lon_max": 95.0},
        },
    )
    assert resolve_fine_dimensions(baseline, both) == [
        "spatial_scale",
        "spatial_subdomain",
    ]


def test_cadence_and_study_window_are_distinct_attribution_dimensions():
    baseline = _finding("baseline", dict(_BASE_CFG))

    cadence = _finding("alternative", {**_BASE_CFG, "temporal_aggregation": "weekly"})
    assert resolve_fine_dimensions(baseline, cadence) == ["temporal_scale"]

    window = _finding("alternative", {**_BASE_CFG, "start_date": "2022-01-01"})
    assert resolve_fine_dimensions(baseline, window) == ["temporal_window"]


def test_ambiguous_legacy_hints_attribute_nothing():
    baseline = _finding("baseline", {})
    for hint in ("spatial", "temporal"):
        alternative = _finding("alternative", {}, changed=[hint])
        assert resolve_fine_dimensions(baseline, alternative) == [], hint


def test_unambiguous_hints_are_attributed():
    baseline = _finding("baseline", {})
    assert resolve_fine_dimensions(
        baseline, _finding("alternative", {}, changed=["spatial_subdomain"])
    ) == ["spatial_subdomain"]
    assert resolve_fine_dimensions(
        baseline, _finding("alternative", {}, changed=["temporal_window"])
    ) == ["temporal_window"]


def test_explicit_canonical_dimension_is_not_overridden_by_sampling_fields():
    """A window/subdomain/depth/source intervention must not be relabelled as sampling."""
    cfg = {
        "representation": {
            "sampling_density": 0.75,
            "temporal_windows": [{"label": "DJF"}],
            "bounding_box": {"lat_min": 0.0, "lat_max": 20.0, "lon_min": 75.0, "lon_max": 95.0},
            "depth_scope": "surface",
            "included_sources": ["noaa_oisst"],
            "excluded_sources": [],
        }
    }
    for dimension in sorted(CANONICAL_VALUES):
        attribution = attribute_representation_effect(
            _stable_result("REP_A"),
            changed_dimension=dimension,
            evidence_cfg=cfg,
        )
        assert attribution.dimension == dimension


def test_legacy_sampling_identifier_still_infers_sampling_density():
    attribution = attribute_representation_effect(
        _stable_result("REP_SAMP_75"), changed_dimension=None
    )
    assert attribution.dimension == "sampling_density"


# ---------------------------------------------------------------------------
# 6. Method B clause-3 routing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dimension", sorted(CANONICAL_VALUES - {"temporal_resolution"}))
def test_method_b_clause3_rejects_every_non_temporal_dimension(dimension: str):
    evaluation = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_A",
        changed_dimension=dimension,
        se_choice_requested="method_b",
    )
    assert evaluation.is_permitted is False
    assert (
        MethodBApplicabilityClause.CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION.value
        in evaluation.clauses_failed
    )


def test_method_b_clause3_does_not_reject_temporal_resolution_on_that_clause():
    evaluation = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
    )
    assert (
        MethodBApplicabilityClause.CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION.value
        not in evaluation.clauses_failed
    )


# ---------------------------------------------------------------------------
# 7. Schema / persistence round-trip
# ---------------------------------------------------------------------------

def _config(dimension_role: str) -> RepresentationConfig:
    return RepresentationConfig(
        id="REP_0",
        name="round-trip",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        description="round-trip fixture",
        dimension_role=dimension_role,
    )


@pytest.mark.parametrize("role", ["baseline", *sorted(CANONICAL_VALUES)])
def test_representation_config_round_trips_every_canonical_role(role: str):
    original = _config(role)
    assert original.dimension_role == role
    restored = RepresentationConfig.model_validate_json(original.model_dump_json())
    assert restored.dimension_role == role
    assert restored == original


def test_representation_config_rejects_an_unknown_dimension_role():
    with pytest.raises(ValidationError):
        _config("spatial")  # ambiguous legacy bucket is not a persistable role
    with pytest.raises(ValidationError):
        _config("not_a_dimension")
