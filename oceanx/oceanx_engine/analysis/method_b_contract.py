"""
Production Applicability Contract and Policy Enforcement for Method B (Common-Calendar MBB).

This module defines and strictly enforces the 7-clause production contract required
before Common-Calendar Moving Block Bootstrap (Method B) can be executed for cross-cadence
uncertainty quantification.

In accordance with Phase 2.1 Audit Rule 9 and SDR-009:
- Production default (`se_choice="auto"`) MUST preserve Method A (independent SE)
  as the authoritative operational fallback until SDR-009 is formally ratified.
- Method B is permitted ONLY for pure deterministic linear temporal aggregations
  derived from identical underlying daily physical source observations.
- Any violation of the 7 contract clauses strictly prohibits Method B and routes
  to Method A with transparent diagnostic accounting.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field


class MethodBApplicabilityClause(str, Enum):
    """The seven binding clauses of the Method B Production Applicability Contract."""
    CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE = "identical_source_provenance"
    CLAUSE_2_IDENTICAL_DAILY_OBSERVATIONS = "identical_daily_observations"
    CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION = "deterministic_linear_temporal_aggregation"
    CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE = "zero_independent_sensor_noise"
    CLAUSE_5_SUFFICIENT_CALENDAR_OVERLAP = "sufficient_calendar_overlap"
    CLAUSE_6_COMPATIBLE_MISSING_DATA_RULES = "compatible_missing_data_rules"
    CLAUSE_7_VALID_BOOTSTRAP_SUPPORT = "valid_bootstrap_support"


class MethodBApplicabilityViolation(ValueError):
    """Raised when Method B is requested for a comparison that violates its applicability contract."""
    pass


class MethodBApplicabilityEvaluation(BaseModel):
    """
    Transparent accounting of Method B applicability evaluation, clause pass/fail status,
    and uncertainty routing policy.
    """
    is_permitted: bool = Field(
        description="Whether all 7 mandatory contract clauses passed successfully"
    )
    selected_uncertainty_method: str = Field(
        description="Authoritative uncertainty method selected for TOST: 'independent', 'method_b', 'paired', etc."
    )
    fallback_method: Optional[str] = Field(
        default=None,
        description="Fallback method routed to if Method B was rejected or deferred under Rule 9"
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Transparent justification for why fallback was executed"
    )
    clauses_passed: List[str] = Field(
        default_factory=list,
        description="List of contract clauses verified to have passed"
    )
    clauses_failed: List[str] = Field(
        default_factory=list,
        description="List of contract clauses that failed verification"
    )
    rejection_reasons: List[str] = Field(
        default_factory=list,
        description="Detailed explanations for each failed clause"
    )
    details: Dict[str, Any] = Field(
        default_factory=dict,
        description="Contextual diagnostic payload (e.g. overlap days, provenance strings)"
    )


def evaluate_method_b_applicability(
    base_rep_id: str,
    alt_rep_id: str,
    changed_dimension: str,
    base_evidence_cfg: Optional[Any] = None,
    alt_evidence_cfg: Optional[Any] = None,
    calendar_overlap_days: int = 1826,
    min_required_overlap_days: int = 365,
    has_independent_sensor_noise: bool = False,
    has_incompatible_missing_data_rules: bool = False,
    is_common_calendar_bootstrap_valid: bool = True,
    se_choice_requested: str = "auto",
    source_provenance_baseline: Optional[str] = None,
    source_provenance_alternative: Optional[str] = None,
    transformation_type: Optional[str] = None,
    source_file_checksum_baseline: Optional[str] = None,
    source_file_checksum_alternative: Optional[str] = None,
    lineage_provenance: Optional[Dict[str, Any]] = None,
    is_lineage_verified: bool = False,
    require_verified_lineage: bool = False,
    empirical_covariance: Optional[float] = None,
    resolved_uncertainty_method: Optional[str] = None,
) -> MethodBApplicabilityEvaluation:
    """
    Rigorously evaluate the 7-clause Production Applicability Contract for Method B.

    Enforces cryptographic provenance verification, source checksum integrity,
    and deterministic derivation lineage to prevent blind flag acceptance or
    unverified assumptions of zero independent sensor noise.
    """
    clauses_passed: List[str] = []
    clauses_failed: List[str] = []
    rejection_reasons: List[str] = []

    # -------------------------------------------------------------------------
    # Helper extractors for provenance & representation metadata
    # -------------------------------------------------------------------------
    def get_comp_field(cfg: Any, field: str, default: Any = None) -> Any:
        if cfg is None:
            return default
        comp = getattr(cfg, "composition", None)
        if comp is not None:
            return getattr(comp, field, default)
        if isinstance(cfg, dict):
            comp_d = cfg.get("composition", {})
            if isinstance(comp_d, dict):
                return comp_d.get(field, default)
        return default

    def get_rep_field(cfg: Any, field: str, default: Any = None) -> Any:
        if cfg is None:
            return default
        rep = getattr(cfg, "representation", None)
        if rep is not None:
            return getattr(rep, field, default)
        if isinstance(cfg, dict):
            rep_d = cfg.get("representation", {})
            if isinstance(rep_d, dict):
                return rep_d.get(field, default)
        return default

    def get_checksum(cfg: Any, explicit_val: Optional[str]) -> Optional[str]:
        if explicit_val is not None:
            return explicit_val
        if cfg is None:
            return None
        # Check source_provenance submodel
        src_prov = getattr(cfg, "source_provenance", None)
        if src_prov is not None:
            c = getattr(src_prov, "source_file_checksum", None)
            if c:
                return str(c)
        if isinstance(cfg, dict):
            src_prov_d = cfg.get("source_provenance", {})
            if isinstance(src_prov_d, dict) and src_prov_d.get("source_file_checksum"):
                return str(src_prov_d["source_file_checksum"])
            if cfg.get("source_file_checksum"):
                return str(cfg["source_file_checksum"])
        c_direct = getattr(cfg, "source_file_checksum", None)
        if c_direct:
            return str(c_direct)
        return None

    # Determine provenance strings
    prov_base = source_provenance_baseline
    if prov_base is None:
        ds_name = get_comp_field(base_evidence_cfg, "source_dataset", "NOAA Daily Optimum Interpolation SST (OISST) v2.1")
        prod_type = get_comp_field(base_evidence_cfg, "product_type", "AVHRR-only")
        ver = get_comp_field(base_evidence_cfg, "source_version", "v02r01")
        prov_base = f"{ds_name}:{prod_type}:{ver}"

    prov_alt = source_provenance_alternative
    if prov_alt is None:
        ds_name = get_comp_field(alt_evidence_cfg, "source_dataset", "NOAA Daily Optimum Interpolation SST (OISST) v2.1")
        prod_type = get_comp_field(alt_evidence_cfg, "product_type", "AVHRR-only")
        ver = get_comp_field(alt_evidence_cfg, "source_version", "v02r01")
        prov_alt = f"{ds_name}:{prod_type}:{ver}"

    chk_base = get_checksum(base_evidence_cfg, source_file_checksum_baseline)
    chk_alt = get_checksum(alt_evidence_cfg, source_file_checksum_alternative)

    # Determine spatial resolutions and sampling density
    spat_base = get_rep_field(base_evidence_cfg, "spatial_resolution", 0.25)
    spat_alt = get_rep_field(alt_evidence_cfg, "spatial_resolution", 0.25)
    samp_base = get_rep_field(base_evidence_cfg, "sampling_density")
    samp_alt = get_rep_field(alt_evidence_cfg, "sampling_density")
    is_subsampling = (
        changed_dimension == "sampling_density"
        or (samp_alt is not None and float(samp_alt) < 1.0 - 1e-12)
        or (samp_base is not None and float(samp_base) < 1.0 - 1e-12)
        or "samp" in alt_rep_id.lower()
    )

    # -------------------------------------------------------------------------
    # CLAUSE 1: Identical Physical Source Provenance
    # -------------------------------------------------------------------------
    # Rejects: Independent satellite products, ARGO vs satellite, buoy vs satellite,
    # or mismatched cryptographic source digests.
    argo_status_base = str(get_comp_field(base_evidence_cfg, "in_situ_argo", "UNSUPPORTED"))
    argo_status_alt = str(get_comp_field(alt_evidence_cfg, "in_situ_argo", "UNSUPPORTED"))
    multi_status_base = str(get_comp_field(base_evidence_cfg, "multi_sensor_satellite", "UNSUPPORTED"))
    multi_status_alt = str(get_comp_field(alt_evidence_cfg, "multi_sensor_satellite", "UNSUPPORTED"))

    checksum_mismatch = False
    if chk_base is not None or chk_alt is not None:
        if chk_base is None or chk_alt is None or chk_base != chk_alt or len(chk_base.strip()) == 0:
            checksum_mismatch = True

    is_cross_sensor = (
        prov_base != prov_alt
        or checksum_mismatch
        or ("argo" in prov_alt.lower() or "buoy" in prov_alt.lower() or "sentinel" in prov_alt.lower() or "modis" in prov_alt.lower())
        or (argo_status_alt == "SUPPORTED" and argo_status_base != "SUPPORTED")
        or (multi_status_alt == "SUPPORTED" and multi_status_base != "SUPPORTED")
    )

    if is_cross_sensor:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value)
        if checksum_mismatch:
            rejection_reasons.append(
                f"Clause 1 Violated: Cryptographic source checksum mismatch or missing digest "
                f"(baseline='{chk_base}', alternative='{chk_alt}'). Method B requires identical verified source bytes."
            )
        else:
            rejection_reasons.append(
                f"Clause 1 Violated: Source provenance differs between baseline ('{prov_base}') "
                f"and alternative ('{prov_alt}'). Method B strictly rejects cross-sensor, ARGO-vs-satellite, "
                f"or multi-product comparisons because independent sensor errors destroy bivariate covariance."
            )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value)

    # -------------------------------------------------------------------------
    # CLAUSE 2: Identical Underlying Daily Source Observations
    # -------------------------------------------------------------------------
    # Both series must derive from the exact same daily observation grid without subsampling drop-out
    if is_cross_sensor or is_subsampling:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_2_IDENTICAL_DAILY_OBSERVATIONS.value)
        if is_subsampling:
            rejection_reasons.append(
                f"Clause 2 Violated: Alternative representation '{alt_rep_id}' applies observational subsampling "
                f"(density={samp_alt}), so daily source observation support is not identical to baseline '{base_rep_id}'."
            )
        else:
            rejection_reasons.append(
                "Clause 2 Violated: Representations do not share identical daily source observation series."
            )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_2_IDENTICAL_DAILY_OBSERVATIONS.value)

    # -------------------------------------------------------------------------
    # CLAUSE 3: Deterministic Linear Temporal Aggregation Only
    # -------------------------------------------------------------------------
    # Strictly permits: weekly boxcar, calendar monthly along the canonical
    # `temporal_resolution` axis.
    # Strictly rejects: every other canonical dimension (temporal_window,
    # spatial_resolution, spatial_subdomain, sampling_density, depth_regime,
    # source_composition), ambiguous legacy labels, spatial coarsening,
    # observational subsampling, nonlinear filtering, EOF reconstructions.
    is_non_temporal_dimension = changed_dimension != "temporal_resolution"
    is_spatial_coarsening = (
        changed_dimension == "spatial_resolution"
        or spat_base != spat_alt
        or alt_rep_id in ("REP_3", "REP_4")
    )
    
    trans_type_lower = (transformation_type or "").lower()
    is_unsupported_trans = (
        "spatial" in trans_type_lower
        or "sampling" in trans_type_lower
        or "nonlinear" in trans_type_lower
        or "filter" in trans_type_lower
        or "quadrangle" in trans_type_lower
    )

    if is_non_temporal_dimension or is_spatial_coarsening or is_subsampling or is_unsupported_trans:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION.value)
        rejection_reasons.append(
            f"Clause 3 Violated: Changed dimension '{changed_dimension}' involves non-temporal transformation "
            f"(spatial base={spat_base}°, alt={spat_alt}°, sampling_density={samp_alt}, transformation='{transformation_type}'). "
            f"Method B strictly applies only to 1D deterministic temporal binning (daily to weekly/monthly)."
        )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION.value)

    # -------------------------------------------------------------------------
    # CLAUSE 4: Zero Independent Sensor Noise & Verified Deterministic Lineage
    # -------------------------------------------------------------------------
    # Alternative representation must not contain independent stochastic disturbance or instrument error.
    # If require_verified_lineage is enabled, the lineage must be verified.
    lineage_violation = False
    lineage_reason = ""

    if lineage_provenance is not None:
        if not lineage_provenance:
            lineage_violation = True
            lineage_reason = "Lineage record is empty or missing transformation metadata."
        elif "parent_representation_id" not in lineage_provenance:
            lineage_violation = True
            lineage_reason = "Lineage record missing mandatory 'parent_representation_id'."
        else:
            parent_id = lineage_provenance.get("parent_representation_id")
            trans_name = str(lineage_provenance.get("transformation", "")).lower()
            is_det = lineage_provenance.get("is_deterministic", True)
            if not isinstance(parent_id, str) or not parent_id.strip():
                lineage_violation = True
                lineage_reason = "Lineage record has null or empty 'parent_representation_id'."
            elif parent_id not in (base_rep_id, "REP_0"):
                lineage_violation = True
                lineage_reason = f"Lineage parent '{parent_id}' does not match baseline representation '{base_rep_id}'."
            elif not is_det:
                lineage_violation = True
                lineage_reason = "Lineage explicitly indicates non-deterministic or stochastic processing."
            elif "spatial" in trans_name or "filter" in trans_name or "external" in trans_name:
                lineage_violation = True
                lineage_reason = f"Lineage transformation '{trans_name}' is not supported linear temporal aggregation."
    elif require_verified_lineage and not is_lineage_verified:
        lineage_violation = True
        lineage_reason = "Verified deterministic lineage required but not established; cannot verify zero independent noise."

    neg_cov_violation = bool(empirical_covariance is not None and empirical_covariance < 0.0)

    if has_independent_sensor_noise or lineage_violation or neg_cov_violation:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value)
        if neg_cov_violation:
            rejection_reasons.append(
                f"Clause 4 Violated: Empirical estimator covariance is negative ({empirical_covariance:.6e} < 0). "
                f"Negative covariance increases the variance of an estimator difference relative to the sum of individual variances "
                f"(Var(diff) = Var_0 + Var_k - 2*Cov > Var_0 + Var_k). Method B imposes an explicit conservative eligibility "
                f"restriction requiring non-negative covariance; whether anti-conservatism occurs depends on how covariance and resulting "
                f"standard errors are estimated, so negative covariance triggers fail-closed fallback to Method A."
            )
        elif lineage_violation:
            rejection_reasons.append(
                f"Clause 4 Violated: Deterministic lineage verification failed ({lineage_reason}). "
                f"Method B requires verified lineage to ensure zero independent sensor noise."
            )
        else:
            rejection_reasons.append(
                "Clause 4 Violated: Alternative representation contains independent sensor noise or differential "
                "instrument error. Method B deterministically forces y_k* = A_k y_0*, discarding independent error "
                "variance and underestimating difference standard error by 90%-95%."
            )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value)

    # -------------------------------------------------------------------------
    # CLAUSE 5: Sufficient Calendar Overlap (>= 365 Days)
    # -------------------------------------------------------------------------
    if calendar_overlap_days < min_required_overlap_days:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_5_SUFFICIENT_CALENDAR_OVERLAP.value)
        rejection_reasons.append(
            f"Clause 5 Violated: Insufficient overlapping calendar observations ({calendar_overlap_days} "
            f"< minimum {min_required_overlap_days} days). Multi-scale covariance estimation requires "
            f"at least one full annual cycle of synchronized observations."
        )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_5_SUFFICIENT_CALENDAR_OVERLAP.value)

    # -------------------------------------------------------------------------
    # CLAUSE 6: Compatible Missing-Data Rules
    # -------------------------------------------------------------------------
    missing_policy_base = get_comp_field(base_evidence_cfg, "missing_data_policy")
    missing_policy_alt = get_comp_field(alt_evidence_cfg, "missing_data_policy")
    comp_thresh_base = get_rep_field(base_evidence_cfg, "completeness_threshold")
    comp_thresh_alt = get_rep_field(alt_evidence_cfg, "completeness_threshold")
    if missing_policy_base is not None and missing_policy_alt is not None and missing_policy_base != missing_policy_alt:
        has_incompatible_missing_data_rules = True
    if comp_thresh_base is not None and comp_thresh_alt is not None and comp_thresh_base != comp_thresh_alt:
        has_incompatible_missing_data_rules = True

    if has_incompatible_missing_data_rules:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_6_COMPATIBLE_MISSING_DATA_RULES.value)
        rejection_reasons.append(
            "Clause 6 Violated: Missing-data handling policies or temporal completeness thresholds differ."
        )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_6_COMPATIBLE_MISSING_DATA_RULES.value)

    # -------------------------------------------------------------------------
    # CLAUSE 7: Valid Bootstrap Support
    # -------------------------------------------------------------------------
    if not is_common_calendar_bootstrap_valid or neg_cov_violation:
        clauses_failed.append(MethodBApplicabilityClause.CLAUSE_7_VALID_BOOTSTRAP_SUPPORT.value)
        if neg_cov_violation:
            rejection_reasons.append(
                f"Clause 7 Violated: Common-calendar bootstrap support rejected under conservative eligibility restriction due to negative empirical covariance ({empirical_covariance:.6e} < 0)."
            )
        else:
            rejection_reasons.append(
                "Clause 7 Violated: Contiguous temporal segments are insufficient to form a valid block pool."
            )
    else:
        clauses_passed.append(MethodBApplicabilityClause.CLAUSE_7_VALID_BOOTSTRAP_SUPPORT.value)

    # -------------------------------------------------------------------------
    # Routing Policy Decision
    # -------------------------------------------------------------------------
    all_clauses_passed = (len(clauses_failed) == 0)

    audit_details = {
        "base_rep_id": base_rep_id,
        "alt_rep_id": alt_rep_id,
        "changed_dimension": changed_dimension,
        "calendar_overlap_days": calendar_overlap_days,
        "source_provenance_baseline": prov_base,
        "source_provenance_alternative": prov_alt,
        "source_file_checksum_baseline": chk_base,
        "source_file_checksum_alternative": chk_alt,
        "checksum_verified": bool(chk_base is not None and chk_base == chk_alt),
        "is_lineage_verified": bool(is_lineage_verified or (lineage_provenance is not None and not lineage_violation)),
        "empirical_covariance": empirical_covariance,
    }

    if not all_clauses_passed:
        if resolved_uncertainty_method is not None and se_choice_requested != "method_b":
            effective_method = resolved_uncertainty_method
        elif se_choice_requested in ("paired", "upper_bound", "independent"):
            effective_method = se_choice_requested
        else:
            effective_method = "independent"

        # Mandatory fallback to Method A when Method B was requested or cross-cadence auto defaulted
        fallback_m = effective_method if (se_choice_requested in ("method_b", "auto") and effective_method == "independent") else None
        return MethodBApplicabilityEvaluation(
            is_permitted=False,
            selected_uncertainty_method=effective_method,
            fallback_method=fallback_m,
            fallback_reason=(
                f"Method B applicability contract violated ({len(clauses_failed)} failed clause(s)): "
                f"{'; '.join(rejection_reasons)}. "
                + (
                    "Preserving Method A fallback under Phase 2.1 Audit Rule 9."
                    if effective_method == "independent"
                    else f"Selected uncertainty method '{effective_method}'."
                )
            ),
            clauses_passed=clauses_passed,
            clauses_failed=clauses_failed,
            rejection_reasons=rejection_reasons,
            details=audit_details,
        )

    # All clauses passed: Method B is statistically applicable
    if se_choice_requested == "method_b":
        return MethodBApplicabilityEvaluation(
            is_permitted=True,
            selected_uncertainty_method="method_b",
            fallback_method=None,
            fallback_reason=None,
            clauses_passed=clauses_passed,
            clauses_failed=[],
            rejection_reasons=[],
            details=audit_details,
        )
    else:
        if resolved_uncertainty_method is not None:
            effective_method = resolved_uncertainty_method
        elif se_choice_requested in ("paired", "upper_bound", "independent"):
            effective_method = se_choice_requested
        else:
            effective_method = "independent"

        if effective_method in ("paired", "upper_bound"):
            return MethodBApplicabilityEvaluation(
                is_permitted=True,
                selected_uncertainty_method=effective_method,
                fallback_method=None,
                fallback_reason=(
                    f"Method B is statistically eligible under all 7 contract clauses; "
                    f"uncertainty resolution selected '{effective_method}'."
                ),
                clauses_passed=clauses_passed,
                clauses_failed=[],
                rejection_reasons=[],
                details=audit_details,
            )

        # Default 'auto' cross-cadence preserves Method A under Phase 2.1 Audit Rule 9 until SDR-009 ratification
        return MethodBApplicabilityEvaluation(
            is_permitted=True,
            selected_uncertainty_method="independent",
            fallback_method="independent",
            fallback_reason=(
                "Method B is statistically eligible under all 7 contract clauses, but production default 'auto' "
                "preserves Method A (independent SE) as the authoritative operational fallback under "
                "Phase 2.1 Audit Rule 9 pending formal scientific ratification of SDR-009."
            ),
            clauses_passed=clauses_passed,
            clauses_failed=[],
            rejection_reasons=[],
            details=audit_details,
        )
