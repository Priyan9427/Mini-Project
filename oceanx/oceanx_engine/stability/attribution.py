"""
OceanX Implementation 04 — Phase 4:
Multidimensional, Interaction, and Unattributed Instability Attribution Engine.

Identifies which evidence representation or composition dimensions are *associated*
with observed finding instability across the canonical representation dimensions:
- spatial_resolution   (legacy bucket: spatial_scale)
- temporal_resolution  (legacy bucket: temporal_scale)
- temporal_window
- depth_regime         (legacy bucket: depth)
- sampling_density
- observation_subset   (legacy bucket retained; a subset of observations)
- spatial_subdomain
- source_composition   (legacy bucket: source_dependency)

The legacy attribution bucket names are retained as public output keys for
backward compatibility; each evidence record also exposes the canonical
dimension identity. Spatial *resolution* and spatial *subdomain* are distinct
buckets and are never merged.

Enforces strict non-causal scientific language ("associated with", never "caused by")
especially for leave-one-source-out and observational sensitivity contrasts.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple
import numpy as np
from pydantic import BaseModel, Field

from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.representation.dimensions import (
    CANONICAL_TO_ATTRIBUTION_BUCKET,
    RepresentationDimension,
)
from oceanx.oceanx_engine.stability.comparator import (
    ComparisonCategory,
    FindingComparisonRecord,
)
from oceanx.oceanx_engine.stability.normalizer import NormalizedFinding


SUPPORTED_ATTRIBUTION_DIMENSIONS: Tuple[str, ...] = (
    "spatial_scale",
    "temporal_scale",
    "temporal_window",
    "depth",
    "sampling_density",
    "observation_subset",
    "spatial_subdomain",
    "source_dependency",
)

DIMENSION_DISPLAY_LABELS: Dict[str, str] = {
    "spatial_scale": "Spatial Resolution",
    "temporal_scale": "Temporal Resolution",
    "temporal_window": "Temporal Window / Season",
    "depth": "Depth Regime",
    "sampling_density": "Sampling Density",
    "observation_subset": "Observation Subset",
    "spatial_subdomain": "Spatial Subdomain",
    "source_dependency": "Source Composition",
    "interaction_effect": "Multi-Dimensional Interaction",
}

#: Legacy attribution bucket -> canonical representation dimension.
#:
#: This is the explicit backward-compatibility boundary. Values absent from this
#: table (notably the ambiguous ``spatial``/``temporal`` legacy buckets) are not
#: silently attributed.
_LEGACY_BUCKET_TO_CANONICAL: Dict[str, RepresentationDimension] = {
    bucket: dim for dim, bucket in CANONICAL_TO_ATTRIBUTION_BUCKET.items()
}
_LEGACY_BUCKET_TO_CANONICAL["observation_subset"] = (
    RepresentationDimension.SOURCE_COMPOSITION
)
_CANONICAL_TO_LEGACY_BUCKET: Dict[RepresentationDimension, str] = dict(
    CANONICAL_TO_ATTRIBUTION_BUCKET
)
#: ``observation_subset`` keeps its own legacy bucket even though its canonical
#: identity is source composition, so existing profile keys remain stable.
_CANONICAL_TO_LEGACY_BUCKET.setdefault(
    RepresentationDimension.SOURCE_COMPOSITION, "source_dependency"
)

#: Unambiguous hint names accepted from persisted records. ``spatial`` and
#: ``temporal`` are deliberately excluded because they cannot be resolved.
_LEGACY_HINT_TO_BUCKET: Dict[str, str] = {
    "spatial_resolution": "spatial_scale",
    "spatial_scale": "spatial_scale",
    "spatial_coarsening": "spatial_scale",
    "temporal_resolution": "temporal_scale",
    "temporal_scale": "temporal_scale",
    "temporal_aggregation": "temporal_scale",
    "temporal_window": "temporal_window",
    "depth": "depth",
    "depth_regime": "depth",
    "depth_layer": "depth",
    "sampling": "sampling_density",
    "sampling_density": "sampling_density",
    "observation_subset": "observation_subset",
    "spatial_subdomain": "spatial_subdomain",
    "subdomain": "spatial_subdomain",
    "composition": "source_dependency",
    "source": "source_dependency",
    "source_composition": "source_dependency",
    "source_dependency": "source_dependency",
}


def legacy_bucket_to_canonical(bucket: str) -> Optional[RepresentationDimension]:
    """Return the canonical dimension behind a legacy attribution bucket."""
    return _LEGACY_BUCKET_TO_CANONICAL.get(bucket)


def canonical_to_legacy_bucket(dimension: RepresentationDimension) -> str:
    """Return the legacy attribution bucket for a canonical dimension."""
    return _CANONICAL_TO_LEGACY_BUCKET[dimension]


class DimensionInstabilityEvidence(BaseModel):
    """Aggregated non-causal instability metrics associated with a single dimension."""

    dimension: str
    label: str
    canonical_dimension: Optional[str] = None
    tested_count: int = 0
    isolated_1d_count: int = 0
    multidimensional_count: int = 0
    unstable_or_flip_count: int = 0
    reversal_count: int = 0
    inconclusive_count: int = 0
    mean_abs_delta_effect: Optional[float] = None
    max_abs_delta_effect: Optional[float] = None
    relative_impact_weight: Optional[float] = None
    associated_rep_ids: List[str] = Field(default_factory=list)
    association_statement: str = ""


class InteractionAttribution(BaseModel):
    """Detected super-additive or emergent interaction across multiple simultaneously varied dimensions."""

    rep_id: str
    alternative_config_id: str
    dimensions: List[str]
    observed_delta: float
    expected_additive_delta: Optional[float] = None
    interaction_residual: Optional[float] = None
    emergent_instability: bool = False
    statement: str


class InstabilityAttributionReport(BaseModel):
    """Complete attribution report distinguishing 1D, multi-D, interaction, and unattributed instability."""

    attribution_mode: Literal[
        "none_observed",
        "one_dimensional",
        "multi_dimensional",
        "interaction_dominated",
        "unattributed",
    ]
    primary_associated_dimensions: List[str] = Field(default_factory=list)
    dimension_evidence: Dict[str, DimensionInstabilityEvidence] = Field(default_factory=dict)
    interaction_attributions: List[InteractionAttribution] = Field(default_factory=list)
    unattributed_rep_ids: List[str] = Field(default_factory=list)
    overall_statement: str
    causal_caveat: str = (
        "All attributions describe observational statistical association ('associated with'); "
        "neither scale-sensitivity contrasts nor leave-one-source-out comparisons imply physical causation."
    )


def resolve_fine_dimensions(
    baseline: NormalizedFinding,
    alternative: NormalizedFinding,
    comparison: Optional[FindingComparisonRecord] = None,
) -> List[str]:
    """Identify specific changed representation/composition dimensions between baseline and alternative."""
    b = baseline.evidence_configuration
    a = alternative.evidence_configuration
    dims: List[str] = []

    if (
        a.get("spatial_resolution_deg") is not None
        and b.get("spatial_resolution_deg") is not None
        and abs(float(a["spatial_resolution_deg"]) - float(b["spatial_resolution_deg"])) > 1e-6
    ):
        dims.append("spatial_scale")

    if (
        a.get("bounding_box") is not None
        and b.get("bounding_box") is not None
        and a["bounding_box"] != b["bounding_box"]
    ):
        dims.append("spatial_subdomain")

    if a.get("temporal_aggregation") and b.get("temporal_aggregation") and a["temporal_aggregation"] != b["temporal_aggregation"]:
        dims.append("temporal_scale")

    if (
        (a.get("temporal_windows") or []) != (b.get("temporal_windows") or [])
        or (a.get("seasonal_selections") or []) != (b.get("seasonal_selections") or [])
        or (a.get("start_date") and b.get("start_date") and (a["start_date"] != b["start_date"] or a.get("end_date") != b.get("end_date")))
    ):
        dims.append("temporal_window")

    if (
        (a.get("depth_scope") and b.get("depth_scope") and a["depth_scope"] != b["depth_scope"])
        or (a.get("vertical_layers") or []) != (b.get("vertical_layers") or [])
        or a.get("min_depth_m") != b.get("min_depth_m")
        or a.get("max_depth_m") != b.get("max_depth_m")
    ):
        dims.append("depth")

    b_samp = b.get("sampling_density")
    a_samp = a.get("sampling_density")
    if (
        (b_samp is not None and a_samp is not None and abs(float(b_samp) - float(a_samp)) > 1e-9)
        or (a.get("sampling_strategy") and b.get("sampling_strategy") and a["sampling_strategy"] != b["sampling_strategy"])
    ):
        dims.append("sampling_density")

    if (a.get("observation_subsets") or {}) != (b.get("observation_subsets") or {}):
        dims.append("observation_subset")

    if (
        sorted(a.get("included_sources") or []) != sorted(b.get("included_sources") or [])
        or sorted(a.get("excluded_sources") or []) != sorted(b.get("excluded_sources") or [])
        or (a.get("combination_mode") and b.get("combination_mode") and a["combination_mode"] != b["combination_mode"])
    ):
        dims.append("source_dependency")

    if not dims:
        raw_hints = list(alternative.changed_dimensions or (comparison.changed_dimensions if comparison else []))
        for h in raw_hints:
            key = str(h).strip().lower()
            mapped = _LEGACY_HINT_TO_BUCKET.get(key)
            if mapped is None:
                # Unknown or ambiguous legacy hint: attribute nothing rather
                # than silently choosing a resolution axis.
                continue
            if mapped not in dims:
                dims.append(mapped)

    return dims


class InstabilityAttributionEngine:
    """
    Identifies representation and composition dimensions associated with instability,
    including multi-dimensional interactions and explicit unattributed cases.
    """

    def __init__(self, *, prot_threshold: float = DEFAULT_PROT_THRESHOLD):
        self.prot_threshold = float(prot_threshold)

    def attribute(
        self,
        *,
        baseline: NormalizedFinding,
        alternatives_by_rep: Dict[str, NormalizedFinding],
        comparisons: Sequence[FindingComparisonRecord],
    ) -> InstabilityAttributionReport:
        # Map each comparison to resolved fine dimensions
        comp_dims: Dict[str, List[str]] = {}
        dim_buckets: Dict[str, List[FindingComparisonRecord]] = {d: [] for d in SUPPORTED_ATTRIBUTION_DIMENSIONS}
        isolated_signed_deltas: Dict[str, List[float]] = {d: [] for d in SUPPORTED_ATTRIBUTION_DIMENSIONS}
        isolated_statuses: Dict[str, List[ComparisonCategory]] = {d: [] for d in SUPPORTED_ATTRIBUTION_DIMENSIONS}

        unattributed: List[str] = []
        valid_unstable_cats = {
            ComparisonCategory.UNSTABLE,
            ComparisonCategory.WEAKENED,
            ComparisonCategory.DISAPPEARED,
            ComparisonCategory.DIRECTIONAL_REVERSAL,
            ComparisonCategory.DIFFERENTLY_EXPLAINED,
        }

        for comp in comparisons:
            alt_norm = alternatives_by_rep.get(comp.rep_id)
            dims = (
                resolve_fine_dimensions(baseline, alt_norm, comp)
                if alt_norm is not None
                else [
                    bucket
                    for bucket in (
                        _LEGACY_HINT_TO_BUCKET.get(str(h).strip().lower())
                        for h in comp.changed_dimensions
                    )
                    if bucket in SUPPORTED_ATTRIBUTION_DIMENSIONS
                ]
            )
            comp_dims[comp.rep_id] = dims

            if not comp.is_valid_comparison:
                continue

            if not dims:
                if comp.conclusion_category in valid_unstable_cats:
                    unattributed.append(comp.rep_id)
                continue

            for d in dims:
                if d in dim_buckets:
                    dim_buckets[d].append(comp)
            if len(dims) == 1 and dims[0] in isolated_signed_deltas and comp.delta_effect is not None:
                isolated_signed_deltas[dims[0]].append(float(comp.delta_effect))
                isolated_statuses[dims[0]].append(comp.conclusion_category)

        # Evaluate multi-dimensional interactions (observed joint vs marginal additive expectation)
        interactions: List[InteractionAttribution] = []
        for comp in comparisons:
            if not comp.is_valid_comparison or comp.delta_effect is None:
                continue
            dims = comp_dims.get(comp.rep_id, [])
            if len(dims) < 2:
                continue
            observed = float(comp.delta_effect)
            have_all_marginals = all(len(isolated_signed_deltas.get(d, [])) > 0 for d in dims)
            expected_add: Optional[float] = None
            residual: Optional[float] = None
            emergent = False

            if have_all_marginals:
                expected_add = float(sum(np.mean(isolated_signed_deltas[d]) for d in dims))
                residual = observed - expected_add
                marginals_all_stable = all(
                    all(st == ComparisonCategory.STABLE for st in isolated_statuses[d])
                    for d in dims
                )
                emergent = marginals_all_stable and (comp.conclusion_category in valid_unstable_cats)
                super_additive = abs(residual) >= self.prot_threshold and abs(observed) > abs(expected_add) * 1.20
                if emergent or super_additive:
                    interactions.append(
                        InteractionAttribution(
                            rep_id=comp.rep_id,
                            alternative_config_id=comp.alternative_config_id,
                            dimensions=dims,
                            observed_delta=observed,
                            expected_additive_delta=expected_add,
                            interaction_residual=residual,
                            emergent_instability=emergent,
                            statement=(
                                f"Joint variation across {' + '.join(dims)} in {comp.rep_id} exhibits "
                                f"{'emergent instability despite stable 1D marginals' if emergent else 'non-additive amplification'} "
                                f"(observed Delta={observed:+.4f} vs additive expectation {expected_add:+.4f}, residual={residual:+.4f} °C/yr)."
                            ),
                        )
                    )
            elif comp.conclusion_category in valid_unstable_cats:
                # Joint change is unstable but lacked single-axis marginals to decompose cleanly -> flag partially unattributed!
                if comp.rep_id not in unattributed:
                    unattributed.append(comp.rep_id)

        # Build per-dimension evidence records & relative weights across tested dimensions with valid comparisons
        dim_evidence: Dict[str, DimensionInstabilityEvidence] = {}
        active_means: Dict[str, float] = {}
        for d in SUPPORTED_ATTRIBUTION_DIMENSIONS:
            recs = dim_buckets[d]
            if not recs:
                continue
            abs_deltas = [abs(float(r.delta_effect)) for r in recs if r.delta_effect is not None]
            mean_abs = float(np.mean(abs_deltas)) if abs_deltas else None
            max_abs = float(np.max(abs_deltas)) if abs_deltas else None
            iso_cnt = sum(1 for r in recs if len(comp_dims.get(r.rep_id, [])) == 1)
            multi_cnt = sum(1 for r in recs if len(comp_dims.get(r.rep_id, [])) > 1)
            unst_cnt = sum(1 for r in recs if r.conclusion_category in valid_unstable_cats)
            rev_cnt = sum(1 for r in recs if r.conclusion_category == ComparisonCategory.DIRECTIONAL_REVERSAL)
            inc_cnt = sum(1 for r in recs if r.conclusion_category == ComparisonCategory.INCONCLUSIVE)

            if unst_cnt > 0 and mean_abs is not None:
                active_means[d] = mean_abs
            elif mean_abs is not None:
                active_means[d] = mean_abs

            src_extra = " Observational source-dependency association is strictly non-causal." if d == "source_dependency" else ""
            if unst_cnt > 0:
                stmt = (
                    f"Instability in {unst_cnt}/{len(recs)} comparison(s) is associated with {DIMENSION_DISPLAY_LABELS[d]} "
                    f"(mean |Delta|={mean_abs:.4f} °C/yr).{src_extra}"
                )
            elif inc_cnt > 0:
                stmt = (
                    f"Comparisons varying {DIMENSION_DISPLAY_LABELS[d]} yielded INCONCLUSIVE precision "
                    f"({inc_cnt}/{len(recs)}); instability cannot be ruled out.{src_extra}"
                )
            else:
                stmt = (
                    f"Evaluated variations along {DIMENSION_DISPLAY_LABELS[d]} remained practically equivalent "
                    f"(mean |Delta|={mean_abs:.4f} °C/yr).{src_extra}"
                    if mean_abs is not None
                    else f"{DIMENSION_DISPLAY_LABELS[d]} evaluated."
                )

            dim_evidence[d] = DimensionInstabilityEvidence(
                dimension=d,
                label=DIMENSION_DISPLAY_LABELS[d],
                canonical_dimension=(
                    legacy_bucket_to_canonical(d).value
                    if legacy_bucket_to_canonical(d) is not None
                    else None
                ),
                tested_count=len(recs),
                isolated_1d_count=iso_cnt,
                multidimensional_count=multi_cnt,
                unstable_or_flip_count=unst_cnt,
                reversal_count=rev_cnt,
                inconclusive_count=inc_cnt,
                mean_abs_delta_effect=mean_abs,
                max_abs_delta_effect=max_abs,
                associated_rep_ids=[r.rep_id for r in recs],
                association_statement=stmt,
            )

        denom = sum(active_means.values())
        for d, val in active_means.items():
            dim_evidence[d].relative_impact_weight = float(val / denom) if denom > 0 else float(1.0 / len(active_means))

        # Rank primary dimensions that exhibited actual instability / reversals
        unstable_dims = sorted(
            (ev for ev in dim_evidence.values() if ev.unstable_or_flip_count > 0),
            key=lambda e: (e.reversal_count, e.unstable_or_flip_count, e.mean_abs_delta_effect or 0.0),
            reverse=True,
        )
        primary_dims = [ev.dimension for ev in unstable_dims]

        any_unstable = any(c.is_valid_comparison and c.conclusion_category in valid_unstable_cats for c in comparisons)
        if interactions and (not primary_dims or any(i.emergent_instability for i in interactions)):
            mode = "interaction_dominated"
            stmt = "Observed finding instability is primarily associated with multi-dimensional interaction effects: " + " ".join(
                i.statement for i in interactions
            )
        elif unattributed and not unstable_dims:
            mode = "unattributed"
            stmt = (
                f"Instability observed in {', '.join(unattributed)}, but contributing dimensions could not be "
                "uniquely attributed (missing isolated 1D contrasts or unrecorded configuration difference)."
            )
        elif not any_unstable:
            mode = "none_observed"
            stmt = "No statistically established instability or conclusion flip observed across valid comparisons."
        elif len(primary_dims) == 1 and not interactions:
            mode = "one_dimensional"
            d0 = dim_evidence[primary_dims[0]]
            stmt = f"Observed instability is primarily associated with single-dimension variation in {d0.label}: {d0.association_statement}"
        else:
            mode = "multi_dimensional"
            top_labels = [dim_evidence[d].label for d in primary_dims]
            stmt = f"Observed instability is associated with multiple dimensions ({', '.join(top_labels)})."
            if interactions:
                stmt += " Additional non-additive interaction detected in " + ", ".join(i.rep_id for i in interactions) + "."

        joint_tested = any(c.is_valid_comparison and len(comp_dims.get(c.rep_id, [])) > 1 for c in comparisons)
        if len(dim_evidence) > 1 and not joint_tested:
            stmt += " Dimensions were changed one at a time, so an effect of changing them together cannot be ruled out."

        return InstabilityAttributionReport(
            attribution_mode=mode,
            primary_associated_dimensions=primary_dims,
            dimension_evidence=dim_evidence,
            interaction_attributions=interactions,
            unattributed_rep_ids=unattributed,
            overall_statement=stmt,
        )
