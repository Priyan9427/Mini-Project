"""
Representation Finding Discrepancy Attribution Engine.

Identifies the representation dimension associated with any observed instability:
1. Temporal Resolution: Baseline Daily (REP_0) -> Weekly (REP_1) or Monthly (REP_2).
2. Spatial Resolution: Baseline 0.25° (REP_0) -> 0.50° (REP_3) or 1.00° (REP_4).

Implements single-factor attribution and experiment-level multidimensional decomposition:
- Temporal Impact: I_temporal = mean(|Delta_REP_1|, |Delta_REP_2|)
- Spatial Impact: I_spatial = mean(|Delta_REP_3|, |Delta_REP_4|)
- Dimension Weights: W_temporal = I_temporal / (I_temporal + I_spatial)
- Preserves unavailable comparisons without substituting zeros.
- Enforces strict non-causal interpretation caveats.
"""

import logging
from typing import Any, Dict, List, Literal, Optional, Tuple
import numpy as np

from oceanx.oceanx_engine.analysis.contracts import (
    AttributionResult,
    InteractionEffect,
    MultidimensionalAttributionResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.representation.dimensions import try_resolve_dimension

logger = logging.getLogger(__name__)


AttributionDimension = Literal[
    "temporal_resolution",
    "spatial_resolution",
    "sampling_density",
    "temporal_window",
    "spatial_subdomain",
    "depth_regime",
    "source_composition",
]

DIMENSION_MAPPING: Dict[str, Tuple[AttributionDimension, str, str]] = {
    "REP_1": ("temporal_resolution", "daily (0.25°)", "weekly (0.25°)"),
    "REP_2": ("temporal_resolution", "daily (0.25°)", "monthly (0.25°)"),
    "REP_3": ("spatial_resolution", "0.25° (daily)", "0.50° (daily)"),
    "REP_4": ("spatial_resolution", "0.25° (daily)", "1.00° (daily)"),
}


def _resolve_dimension_metadata(
    alt_id: str,
    changed_dimension: Optional[str] = None,
    evidence_cfg: Optional[Any] = None,
) -> Tuple[AttributionDimension, str, str]:
    """Resolve dimension tuple and human-readable baseline/alternative factor labels."""
    if alt_id in DIMENSION_MAPPING and changed_dimension is None and evidence_cfg is None:
        return DIMENSION_MAPPING[alt_id]

    rep_meta = getattr(evidence_cfg, "representation", None)
    if rep_meta is None and isinstance(evidence_cfg, dict):
        rep_meta = evidence_cfg.get("representation", evidence_cfg)

    def _get_field(name: str, default: Any = None) -> Any:
        if rep_meta is None:
            return default
        if isinstance(rep_meta, dict):
            return rep_meta.get(name, default)
        return getattr(rep_meta, name, default)

    if alt_id in DIMENSION_MAPPING and (changed_dimension in (None, DIMENSION_MAPPING[alt_id][0])):
        return DIMENSION_MAPPING[alt_id]

    dim = changed_dimension or _get_field("dimension_role")
    if dim is not None:
        _resolved = try_resolve_dimension(dim)
        if _resolved is not None:
            dim = _resolved.value
    # An explicit canonical dimension always wins over field-based inference, so a
    # spatial/temporal/window/subdomain/depth/source intervention is never
    # silently reclassified as sampling density.
    if dim in (None, "sampling_density") and (
        "samp" in alt_id.lower()
        or (
            _get_field("sampling_density") is not None
            and float(_get_field("sampling_density")) < 1.0
        )
    ):
        samp_d = _get_field("sampling_density")
        if samp_d is None and "samp_" in alt_id.lower():
            raw_tok = alt_id.lower().split("samp_", 1)[1].replace("p", ".")
            try:
                samp_d = float(raw_tok) / 100.0
            except ValueError:
                samp_d = None
        strat = _get_field("sampling_strategy") or "stratified_observation"
        pct_str = f"{float(samp_d):.0%}" if samp_d is not None else alt_id
        return ("sampling_density", "100% observations (daily 0.25°)", f"{pct_str} ({strat})")

    if dim == "temporal_resolution":
        t_res = str(_get_field("temporal_resolution") or "weekly")
        return ("temporal_resolution", "daily (0.25°)", f"{t_res} (0.25°)")
    if dim == "spatial_resolution":
        s_res = float(_get_field("spatial_resolution") or 0.50)
        return ("spatial_resolution", "0.25° (daily)", f"{s_res:.2f}° (daily)")
    if dim == "temporal_window":
        windows = _get_field("temporal_windows") or []
        seasons = _get_field("seasonal_selections") or []
        labels = [str(s) for s in seasons]
        for w in windows:
            labels.append(str(w.get("label", w)) if isinstance(w, dict) else str(w))
        return (
            "temporal_window",
            "full study period",
            ", ".join(labels) if labels else "restricted analysis window",
        )
    if dim == "spatial_subdomain":
        bbox = _get_field("bounding_box") or {}
        return ("spatial_subdomain", "full domain", f"subdomain {bbox}")
    if dim == "depth_regime":
        scope = _get_field("depth_scope") or "surface"
        layers = _get_field("vertical_layers") or []
        return ("depth_regime", "surface", f"{scope} (layers={layers})")
    if dim == "source_composition":
        included = _get_field("included_sources") or []
        excluded = _get_field("excluded_sources") or []
        return (
            "source_composition",
            "all sources included",
            f"included={included}, excluded={excluded}",
        )

    # COMB-DIM: Combined dimension changes (e.g. temporal_resolution + temporal_window)
    # cannot be attributed to a single axis. Return a special "multi_dimension" tuple
    # rather than raising, so the caller can record the comparison as multi-factor.
    return ("multi_dimension", "baseline", f"multi-factor alternative '{alt_id}'")


def attribute_representation_effect(
    stability_result: StabilityClassificationResult,
    changed_dimension: Optional[str] = None,
    evidence_cfg: Optional[Any] = None,
) -> AttributionResult:
    """
    Attribute an observed finding discrepancy to a single representation dimension.

    Returns a valid AttributionResult in all cases, including combined-dimension
    alternatives (COMB-DIM fix): those are labelled ``dimension='multi_dimension'``
    and their statement explains that attribution is not meaningful.
    """
    alt_id = stability_result.alternative_id
    dimension, factor_baseline, factor_alt = _resolve_dimension_metadata(
        alt_id,
        changed_dimension=changed_dimension,
        evidence_cfg=evidence_cfg,
    )
    delta = stability_result.delta_trend
    status = stability_result.status

    # COMB-DIM: multi-dimension alternatives cannot be attributed to a single axis.
    if dimension == "multi_dimension":
        return AttributionResult(
            baseline_id=stability_result.baseline_id,
            alternative_id=alt_id,
            dimension="multi_dimension",
            factor_level_baseline="baseline",
            factor_level_alternative=factor_alt,
            delta_trend=delta,
            stability_status=status,
            attribution_statement=(
                f"Cannot attribute to a single dimension: '{alt_id}' changes multiple "
                f"representation dimensions simultaneously (Delta = {delta:+.4f} °C/yr, "
                f"status = {status.value}). Record this as a multi-factor comparison; "
                f"single-factor attribution is not applicable here."
            ),
        )

    if status == StabilityStatus.STABLE:
        stmt = (
            f"The finding is STABLE under the {dimension} dimension. Modifying representation "
            f"from {factor_baseline} to {factor_alt} produces an empirically negligible trend shift "
            f"(Delta = {delta:+.4f} °C/yr) within the practical tolerance."
        )
    elif status == StabilityStatus.DIRECTIONAL_REVERSAL:
        stmt = (
            f"DIRECTIONAL REVERSAL ATTRIBUTED TO {dimension.upper()}: Shifting from {factor_baseline} to "
            f"{factor_alt} flips the scientific direction of the trend (Delta = {delta:+.4f} °C/yr). "
            f"The sign of the oceanographic effect depends qualitatively on this scale choice."
        )
    elif status == StabilityStatus.UNSTABLE:
        stmt = (
            f"FINDING INSTABILITY ATTRIBUTED TO {dimension.upper()}: Shifting from {factor_baseline} to "
            f"{factor_alt} induces a practically substantial discrepancy (Delta = {delta:+.4f} °C/yr) "
            f"exceeding the PROT threshold. The scientific conclusion is sensitive to this scale choice."
        )
    elif status == StabilityStatus.INCONCLUSIVE:
        stmt = (
            f"The impact of the {dimension} dimension is INCONCLUSIVE: Discrepancy Delta = {delta:+.4f} °C/yr "
            f"has confidence bounds spanning beyond the equivalence margin. Data precision is insufficient to rule out instability."
        )
    else:
        stmt = f"Comparison under {dimension} is INVALID due to data limitations or fit failure."

    logger.info(f"Attribution ({alt_id}): Dimension={dimension} -> {status.value}")

    return AttributionResult(
        baseline_id=stability_result.baseline_id,
        alternative_id=alt_id,
        dimension=dimension,
        factor_level_baseline=factor_baseline,
        factor_level_alternative=factor_alt,
        delta_trend=delta,
        stability_status=status,
        attribution_statement=stmt,
    )


_INSTABILITY_STATUSES = {StabilityStatus.UNSTABLE, StabilityStatus.DIRECTIONAL_REVERSAL}
_STABLE_INCONCLUSIVE = {StabilityStatus.STABLE, StabilityStatus.INCONCLUSIVE}

# Field names in a representation evidence config that map to canonical dimensions.
# A config with multiple such fields non-None signals a multi-dimension alternative.
_DIM_INDICATOR_FIELDS: Dict[str, str] = {
    "bounding_box": "spatial_subdomain",
    "spatial_resolution": "spatial_resolution",
    "temporal_resolution": "temporal_resolution",
    "sampling_density": "sampling_density",
    "temporal_windows": "temporal_window",
    "seasonal_selections": "temporal_window",
    "depth_scope": "depth_regime",
    "vertical_layers": "depth_regime",
    "included_sources": "source_composition",
    "excluded_sources": "source_composition",
}


def _get_field(cfg: Any, name: str) -> Any:
    """Return cfg[name] whether cfg is a dict or an object with attributes."""
    if cfg is None:
        return None
    if isinstance(cfg, dict):
        return cfg.get(name)
    rep = getattr(cfg, "representation", None)
    if rep is not None:
        cfg = rep
    return getattr(cfg, name, None) if not isinstance(cfg, dict) else cfg.get(name)


def _identify_changed_dimensions(evidence_cfg: Any) -> List[str]:
    """
    Identify all canonical dimensions an evidence config changes.

    Returns a deduplicated list of dimension names whose indicator fields are
    non-None and non-empty in this config.  An empty list means no dimension
    indicators were recognised (e.g. because the config is None or unstructured).
    """
    if evidence_cfg is None:
        return []
    seen: set = set()
    changed: List[str] = []
    for field, dim in _DIM_INDICATOR_FIELDS.items():
        val = _get_field(evidence_cfg, field)
        if val is None:
            continue
        # Sampling density: only changed if strictly < 1.0
        if field == "sampling_density":
            try:
                if float(val) >= 1.0:
                    continue
            except (TypeError, ValueError):
                continue
        # Lists / dicts: only changed if non-empty
        if isinstance(val, (list, dict)) and not val:
            continue
        if dim not in seen:
            seen.add(dim)
            changed.append(dim)
    return changed


def _detect_interaction_effects(
    stability_results: Dict[str, StabilityClassificationResult],
    unresolved_reps: List[str],
    canonical_reps: Dict[str, List[str]],
    canonical_deltas: Dict[str, List[float]],
    evidence_configs: Optional[Dict[str, Any]],
    dimension_by_rep: Optional[Dict[str, str]],
) -> List[InteractionEffect]:
    """
    Detect joint interaction effects: combined multi-dimension alternatives that are
    UNSTABLE or DIRECTIONAL_REVERSAL while every individually-tested component dimension
    is STABLE or INCONCLUSIVE.

    This is the Case C pattern: subdomain + spatial resolution together cause instability
    that neither causes alone.  The function reports the interaction without changing any
    dimension attribution — it surfaces the limitation so it appears in the result.

    Limitations
    -----------
    - Detection relies on the evidence_configs for the combined alternative to identify
      which dimensions it changes simultaneously.  If configs are not provided, only
      heuristic detection from the rep_id is possible.
    - Detection requires that individual dimension alternatives were actually tested.
      If only the combined alternative was registered, the interaction cannot be confirmed
      (the rep is flagged as POTENTIAL only via metadata, not as a confirmed interaction).
    - A MASKING_INTERACTION is only reported when the status of the combined alternative
      is UNSTABLE or DIRECTIONAL_REVERSAL.  INCONCLUSIVE combined results are not flagged.
    """
    if not evidence_configs:
        return []

    effects: List[InteractionEffect] = []

    for rep_id in unresolved_reps:
        res = stability_results.get(rep_id)
        if res is None or res.status == StabilityStatus.INVALID:
            continue
        if res.status not in _INSTABILITY_STATUSES:
            continue

        cfg = (evidence_configs or {}).get(rep_id)
        changed_dims = _identify_changed_dimensions(cfg)
        if len(changed_dims) < 2:
            # Single-dimension: should have been attributed, not in unresolved. Skip.
            continue

        # For each changed dimension, find the individually-tested rep (if any)
        individual_statuses: Dict[str, Optional[StabilityStatus]] = {}
        individual_deltas: Dict[str, Optional[float]] = {}
        for dim in changed_dims:
            reps_for_dim = canonical_reps.get(dim, [])
            if reps_for_dim:
                # Use the BEST individual result (closest to STABLE) for each dimension
                dim_results = [
                    stability_results[r] for r in reps_for_dim
                    if r in stability_results and stability_results[r] is not None
                ]
                if dim_results:
                    # Prefer STABLE over INCONCLUSIVE over UNSTABLE
                    order = {
                        StabilityStatus.STABLE: 0,
                        StabilityStatus.INCONCLUSIVE: 1,
                        StabilityStatus.DIRECTIONAL_REVERSAL: 2,
                        StabilityStatus.UNSTABLE: 3,
                        StabilityStatus.INVALID: 4,
                    }
                    best = min(dim_results, key=lambda r: order.get(r.status, 5))
                    individual_statuses[dim] = best.status
                    individual_deltas[dim] = abs(float(best.delta_trend)) if best.delta_trend is not None else None
                else:
                    individual_statuses[dim] = None
                    individual_deltas[dim] = None
            else:
                individual_statuses[dim] = None
                individual_deltas[dim] = None

        # Detect MASKING_INTERACTION: combined is UNSTABLE/REVERSAL, all tested individuals are STABLE/INCONCLUSIVE
        tested_individual_statuses = [s for s in individual_statuses.values() if s is not None]
        if not tested_individual_statuses:
            # No individual tests found — cannot confirm, skip
            continue

        all_individuals_stable_or_inconclusive = all(
            s in _STABLE_INCONCLUSIVE for s in tested_individual_statuses
        )

        if not all_individuals_stable_or_inconclusive:
            # At least one individual dimension also shows instability — not a masking interaction.
            # Could still be amplifying, but that is harder to detect and less important for Case C.
            continue

        combined_delta = abs(float(res.delta_trend)) if res.delta_trend is not None else 0.0
        indiv_sum = sum(d for d in individual_deltas.values() if d is not None)

        # Determine interaction type
        if res.status in _INSTABILITY_STATUSES and all_individuals_stable_or_inconclusive:
            interaction_type = "MASKING_INTERACTION"
        elif combined_delta > indiv_sum * 1.5 and indiv_sum > 0:
            interaction_type = "AMPLIFYING_INTERACTION"
        else:
            interaction_type = "MASKING_INTERACTION"

        # Build a human-readable description
        dim_list = ", ".join(changed_dims)
        indiv_summary = "; ".join(
            f"{d}={s.value if s else 'not_tested'}"
            for d, s in individual_statuses.items()
        )
        description = (
            f"Alternative {rep_id} simultaneously changes [{dim_list}] and is {res.status.value}, "
            f"but individual dimension tests show: {indiv_summary}. "
            f"The instability arises from the interaction of these changes, not from either alone. "
            f"Single-factor attribution cannot identify the responsible dimension. "
            f"This is the documented SDR-013 Case C pattern."
        )

        effects.append(InteractionEffect(
            combined_rep_id=rep_id,
            component_dimensions=changed_dims,
            combined_status=res.status,
            individual_statuses=individual_statuses,
            interaction_type=interaction_type,
            combined_delta=combined_delta,
            individual_deltas=individual_deltas,
            description=description,
        ))

    return effects


def compute_multidimensional_attribution(
    stability_results: Dict[str, StabilityClassificationResult],
    dimension_by_rep: Optional[Dict[str, str]] = None,
    evidence_configs: Optional[Dict[str, Any]] = None,
) -> MultidimensionalAttributionResult:
    """
    Compute multidimensional representation attribution.

    The legacy ``temporal_impact`` / ``spatial_impact`` / ``sampling_impact``
    summary fields remain limited to the three RSI-aligned buckets for backward
    compatibility. ``dimension_impacts`` additionally records the mean absolute
    divergence for every canonical dimension (all seven), and
    ``unresolved_rep_ids`` lists comparisons whose dimension is ambiguous,
    unknown, or multi-dimensional.
    """
    temporal_deltas: List[float] = []
    spatial_deltas: List[float] = []
    sampling_deltas: List[float] = []
    temporal_reps: List[str] = []
    spatial_reps: List[str] = []
    sampling_reps: List[str] = []
    canonical_deltas: Dict[str, List[float]] = {}
    canonical_reps: Dict[str, List[str]] = {}
    unresolved_reps: List[str] = []
    single_attrs: Dict[str, AttributionResult] = {}

    max_delta: float = -1.0
    max_rep: Optional[str] = None

    for rep_id, res in stability_results.items():
        if res is None or res.status == StabilityStatus.INVALID:
            continue

        delta_mag = abs(float(res.delta_trend))
        if not np.isfinite(delta_mag):
            continue

        if delta_mag > max_delta:
            max_delta = delta_mag
            max_rep = rep_id

        hint_dim = (dimension_by_rep or {}).get(rep_id)
        cfg_obj = (evidence_configs or {}).get(rep_id)
        try:
            dim_resolved, _, _ = _resolve_dimension_metadata(
                rep_id,
                changed_dimension=hint_dim,
                evidence_cfg=cfg_obj,
            )
            single_attrs[rep_id] = attribute_representation_effect(
                res,
                changed_dimension=dim_resolved,
                evidence_cfg=cfg_obj,
            )
        except ValueError:
            dim_resolved = hint_dim  # type: ignore[assignment]

        if dim_resolved == "temporal_resolution" or (
            dim_resolved is None and rep_id in ("REP_1", "REP_2")
        ):
            temporal_deltas.append(delta_mag)
            temporal_reps.append(rep_id)
        elif dim_resolved == "spatial_resolution" or (
            dim_resolved is None and rep_id in ("REP_3", "REP_4")
        ):
            spatial_deltas.append(delta_mag)
            spatial_reps.append(rep_id)
        elif dim_resolved == "sampling_density" or (
            dim_resolved is None and "samp" in rep_id.lower()
        ):
            sampling_deltas.append(delta_mag)
            sampling_reps.append(rep_id)

        # Canonical identity is tracked for every dimension, independent of the
        # three legacy RSI-aligned buckets above.
        resolved_canonical = (
            try_resolve_dimension(dim_resolved) if dim_resolved is not None else None
        )
        if resolved_canonical is None:
            if rep_id not in unresolved_reps:
                unresolved_reps.append(rep_id)
        else:
            canonical_deltas.setdefault(resolved_canonical.value, []).append(delta_mag)
            canonical_reps.setdefault(resolved_canonical.value, []).append(rep_id)

    has_temp = len(temporal_deltas) > 0
    has_spat = len(spatial_deltas) > 0
    has_samp = len(sampling_deltas) > 0

    i_temp = float(np.mean(temporal_deltas)) if has_temp else None
    i_spat = float(np.mean(spatial_deltas)) if has_spat else None
    i_samp = float(np.mean(sampling_deltas)) if has_samp else None

    w_temp: Optional[float] = None
    w_spat: Optional[float] = None
    w_samp: Optional[float] = None

    # Compute relative weights across evaluated dimensions preserving exact 1.05 dominance rule
    dim_entries: List[Tuple[str, float]] = []
    if has_temp and i_temp is not None:
        dim_entries.append(("temporal_aggregation", i_temp))
    if has_spat and i_spat is not None:
        dim_entries.append(("spatial_coarsening", i_spat))
    if has_samp and i_samp is not None:
        dim_entries.append(("sampling_density", i_samp))

    if not dim_entries:
        dom = "unavailable"
    elif len(dim_entries) == 1:
        dom, _ = dim_entries[0]
        if dom == "temporal_aggregation":
            w_temp = 1.0
        elif dom == "spatial_coarsening":
            w_spat = 1.0
        else:
            w_samp = 1.0
    else:
        denom = sum(v for _, v in dim_entries)
        if denom > 0:
            weights = {k: float(v / denom) for k, v in dim_entries}
        else:
            eq = float(1.0 / len(dim_entries))
            weights = {k: eq for k, _ in dim_entries}
        w_temp = weights.get("temporal_aggregation")
        w_spat = weights.get("spatial_coarsening")
        w_samp = weights.get("sampling_density")

        ranked = sorted(dim_entries, key=lambda kv: kv[1], reverse=True)
        top_dim, top_val = ranked[0]
        _, second_val = ranked[1]
        if top_val > second_val * 1.05:
            dom = top_dim
        else:
            dom = "co_equal"

    # Construct formal narrative statement (explicitly scoped to point-estimate |Delta_trend|)
    point_est_note = (
        " Point-estimate attribution reflects mean |Delta_trend| magnitudes across representations and "
        "is independent of inference SE width, Method A conservatism, or TOST INCONCLUSIVE status."
        " Shares cover only temporal, spatial-resolution and sampling changes. They do not show a cause, and the "
        "effect of combined changes is not assessed."
    )
    # ATT-GAP: Identify non-legacy dimensions and check if any exceeds the top legacy impact.
    _LEGACY_DIMS = {"temporal_resolution", "spatial_resolution", "sampling_density"}
    left_out_entries = [
        (dim, float(np.mean(deltas)))
        for dim, deltas in sorted(canonical_deltas.items())
        if dim not in _LEGACY_DIMS
    ]
    left_out = [
        f"{dim} (mean {val:.4f} °C/yr)" for dim, val in left_out_entries
    ]
    if left_out:
        point_est_note += f" Not included in the shares: {', '.join(left_out)}."
        # If a non-legacy dimension has the largest mean delta across ALL dimensions,
        # name it explicitly as the dominant effect in the note.
        top_legacy_val = max(
            (v for _, v in dim_entries), default=0.0
        ) if dim_entries else 0.0
        largest_non_legacy = max(left_out_entries, key=lambda x: x[1], default=None)
        if largest_non_legacy is not None and largest_non_legacy[1] > top_legacy_val * 1.05:
            point_est_note += (
                f" NOTE: '{largest_non_legacy[0]}' shows the largest mean delta "
                f"({largest_non_legacy[1]:.4f} °C/yr) across all evaluated dimensions; "
                f"it is not part of the RSI sub-index shares but dominates the effect."
            )
    if dim_entries and all(value < DEFAULT_PROT_THRESHOLD for _, value in dim_entries):
        point_est_note += (
            f" The means behind these shares are all below the {DEFAULT_PROT_THRESHOLD:.3f} °C/yr margin, so the shares "
            "divide differences too small to matter in practice."
        )
    if not has_samp:
        if dom == "temporal_aggregation":
            stmt = (
                f"The largest share of the observed point-estimate trend difference (|Delta_trend|) is associated with TEMPORAL AGGREGATION "
                f"(I_temporal = {i_temp:.4f} °C/yr, W_temporal = {w_temp * 100:.1f}%), "
                f"exceeding spatial coarsening impact (I_spatial = {f'{i_spat:.4f}' if i_spat is not None else 'N/A'} °C/yr). "
                f"Largest deviation observed in {max_rep} (|Delta| = {max_delta:.4f} °C/yr)."
                f"{point_est_note}"
            )
        elif dom == "spatial_coarsening":
            stmt = (
                f"The largest share of the observed point-estimate trend difference (|Delta_trend|) is associated with SPATIAL COARSENING "
                f"(I_spatial = {i_spat:.4f} °C/yr, W_spatial = {w_spat * 100:.1f}%), "
                f"exceeding temporal aggregation impact (I_temporal = {f'{i_temp:.4f}' if i_temp is not None else 'N/A'} °C/yr). "
                f"Largest deviation observed in {max_rep} (|Delta| = {max_delta:.4f} °C/yr)."
                f"{point_est_note}"
            )
        elif dom == "co_equal":
            stmt = (
                f"Both temporal aggregation and spatial coarsening show observed point-estimate trend differences of similar size "
                f"(I_temporal = {i_temp:.4f} °C/yr, I_spatial = {i_spat:.4f} °C/yr; co-equal weights ~50%). "
                f"Largest deviation observed in {max_rep} (|Delta| = {max_delta:.4f} °C/yr)."
                f"{point_est_note}"
            )
        else:
            stmt = "No valid representation comparisons available for multidimensional attribution."
    else:
        summary_parts = []
        if i_temp is not None and w_temp is not None:
            summary_parts.append(f"I_temporal = {i_temp:.4f} °C/yr ({w_temp * 100:.1f}%)")
        if i_spat is not None and w_spat is not None:
            summary_parts.append(f"I_spatial = {i_spat:.4f} °C/yr ({w_spat * 100:.1f}%)")
        if i_samp is not None and w_samp is not None:
            summary_parts.append(f"I_sampling = {i_samp:.4f} °C/yr ({w_samp * 100:.1f}%)")
        breakdown = "; ".join(summary_parts)
        label_map = {
            "temporal_aggregation": "TEMPORAL AGGREGATION",
            "spatial_coarsening": "SPATIAL COARSENING",
            "sampling_density": "SAMPLING DENSITY",
        }
        if dom in label_map:
            stmt = (
                f"The largest share of the observed point-estimate trend difference (|Delta_trend|) is associated with {label_map[dom]} ({breakdown}). "
                f"Largest deviation observed in {max_rep} (|Delta| = {max_delta:.4f} °C/yr)."
                f"{point_est_note}"
            )
        elif dom == "co_equal":
            stmt = (
                f"Evaluated representation dimensions show observed point-estimate trend differences of similar size ({breakdown}). "
                f"Largest deviation observed in {max_rep} (|Delta| = {max_delta:.4f} °C/yr)."
                f"{point_est_note}"
            )
        else:
            stmt = "No valid representation comparisons available for multidimensional attribution."

    logger.info(f"Multidimensional attribution: Dominant={dom} (I_temp={i_temp}, I_spat={i_spat}, I_samp={i_samp})")

    # --- Case C interaction detection ---
    # Detect joint interactions: multi-dimension alternatives that are UNSTABLE or REVERSAL
    # while every individually-tested dimension alternative is STABLE or INCONCLUSIVE.
    # These cannot be attributed to a single dimension; the instability arises only from
    # the simultaneous combination of changes.
    interaction_effects: List[InteractionEffect] = _detect_interaction_effects(
        stability_results=stability_results,
        unresolved_reps=unresolved_reps,
        canonical_reps=canonical_reps,
        canonical_deltas=canonical_deltas,
        evidence_configs=evidence_configs,
        dimension_by_rep=dimension_by_rep,
    )
    if interaction_effects:
        logger.warning(
            "Interaction effects detected: %s",
            [ie.combined_rep_id for ie in interaction_effects],
        )

    return MultidimensionalAttributionResult(
        temporal_impact=i_temp,
        spatial_impact=i_spat,
        sampling_impact=i_samp,
        weight_temporal=w_temp,
        weight_spatial=w_spat,
        weight_sampling=w_samp,
        dominant_dimension=dom,
        max_discrepancy_rep=max_rep,
        max_discrepancy_delta=max_delta if max_delta >= 0 else None,
        temporal_reps_evaluated=temporal_reps,
        spatial_reps_evaluated=spatial_reps,
        sampling_reps_evaluated=sampling_reps,
        dimension_impacts={
            dim: float(np.mean(vals)) for dim, vals in canonical_deltas.items()
        },
        dimension_reps_evaluated=canonical_reps,
        unresolved_rep_ids=unresolved_reps,
        single_attributions=single_attrs,
        attribution_statement=stmt,
        limitations=(
            "Measures point-estimate trend shift |Delta_trend| across evaluated representations; "
            "independent of inference SE width, Method A cross-cadence conservatism, or TOST INCONCLUSIVE classification. "
            "Observational representation sensitivity; does not imply physical causality. Spatio-temporal interactions unmodeled."
        ),
        interaction_effects=interaction_effects,
    )
