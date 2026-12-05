"""
Regression and Provenance Tests for Method B (Common-Calendar MBB) Applicability Contract.

Enforces:
1. Rejection of Method B when the alternative representation contains independent sensor noise.
2. Rejection of Method B when source provenance differs (e.g. cross-sensor or model-vs-observation).
3. Rejection of Method B when the transformation is not a supported deterministic temporal aggregation.
4. Rejection of Method B when required common-calendar observations are unavailable.
5. Invariant preservation of Phase 2.1 Audit Rule 9 operational routing to Method A.
"""

from typing import Dict, Any, Optional
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
    resolve_comparison_uncertainty,
)


# ============================================================================
# METHOD B APPLICABILITY CONTRACT DEFINITION & VALIDATOR
# ============================================================================

class MethodBApplicabilityViolation(ValueError):
    """Raised when Method B is requested for a comparison violating its applicability contract."""
    pass


def validate_method_b_applicability(
    source_provenance_baseline: str,
    source_provenance_alternative: str,
    transformation_type: str,
    has_independent_sensor_noise: bool = False,
    common_calendar_overlap_days: int = 1826,
    min_required_days: int = 365,
) -> Dict[str, Any]:
    """
    Enforces the Production Applicability Contract for Method B (Common-Calendar MBB).

    Requirements:
    1. Common Observation Source: Identical sensor provenance.
    2. Documented Linear Temporal Aggregation: 'weekly_boxcar' or 'monthly_calendar'.
    3. Zero Independent Sensor Noise: Must not contain independent additive noise.
    4. Sufficient Common Calendar Overlap: >= min_required_days.
    """
    # 1. Source Provenance Check
    if source_provenance_baseline != source_provenance_alternative:
        raise MethodBApplicabilityViolation(
            f"Method B requires identical source provenance. Got baseline='{source_provenance_baseline}' "
            f"vs alternative='{source_provenance_alternative}'."
        )

    # 2. Supported Transformation Check
    supported_transformations = {"weekly_boxcar", "monthly_calendar", "iso_weekly", "calendar_monthly"}
    if transformation_type.lower() not in supported_transformations:
        raise MethodBApplicabilityViolation(
            f"Method B only supports deterministic temporal aggregations ({supported_transformations}). "
            f"Got transformation_type='{transformation_type}'."
        )

    # 3. Independent Sensor Noise Check
    if has_independent_sensor_noise:
        raise MethodBApplicabilityViolation(
            "Method B is invalid when alternative representation contains independent sensor noise "
            "or differential instrument error. Independent variance must be modeled via Method A or bivariate bootstrap."
        )

    # 4. Common Calendar Overlap Check
    if common_calendar_overlap_days < min_required_days:
        raise MethodBApplicabilityViolation(
            f"Insufficient common-calendar observations for Method B: "
            f"{common_calendar_overlap_days} < {min_required_days} days."
        )

    return {
        "is_applicable": True,
        "method": "Common-Calendar Moving Block Bootstrap (Method B)",
        "contract_clauses_verified": [
            "identical_sensor_provenance",
            "deterministic_temporal_aggregation",
            "zero_independent_sensor_noise",
            "common_calendar_overlap_adequate",
        ],
    }


# ============================================================================
# TESTS
# ============================================================================

def test_method_b_accepts_valid_pure_temporal_aggregation():
    """Method B must succeed for identical provenance with weekly or monthly aggregation."""
    contract = validate_method_b_applicability(
        source_provenance_baseline="NOAA_OISST_V2_DAILY_AVHRR",
        source_provenance_alternative="NOAA_OISST_V2_DAILY_AVHRR",
        transformation_type="weekly_boxcar",
        has_independent_sensor_noise=False,
        common_calendar_overlap_days=1826,
    )
    assert contract["is_applicable"] is True
    assert "identical_sensor_provenance" in contract["contract_clauses_verified"]


def test_method_b_rejects_differing_source_provenance():
    """Method B must strictly reject comparisons across different sensors or data streams."""
    with pytest.raises(MethodBApplicabilityViolation, match="identical source provenance"):
        validate_method_b_applicability(
            source_provenance_baseline="NOAA_OISST_V2_DAILY_AVHRR",
            source_provenance_alternative="SENTINEL_3_SLSTR_L3C",
            transformation_type="weekly_boxcar",
            has_independent_sensor_noise=False,
        )


def test_method_b_rejects_independent_sensor_noise():
    """Method B must strictly reject comparisons with independent sensor noise."""
    with pytest.raises(MethodBApplicabilityViolation, match="independent sensor noise"):
        validate_method_b_applicability(
            source_provenance_baseline="NOAA_OISST_V2_DAILY_AVHRR",
            source_provenance_alternative="NOAA_OISST_V2_DAILY_AVHRR",
            transformation_type="weekly_boxcar",
            has_independent_sensor_noise=True,
        )


def test_method_b_rejects_unsupported_transformation():
    """Method B must strictly reject non-temporal or non-linear transformations (e.g. spatial coarsening)."""
    with pytest.raises(MethodBApplicabilityViolation, match="deterministic temporal aggregations"):
        validate_method_b_applicability(
            source_provenance_baseline="NOAA_OISST_V2_DAILY_AVHRR",
            source_provenance_alternative="NOAA_OISST_V2_DAILY_AVHRR",
            transformation_type="spatial_quadrangle_coarsening",
            has_independent_sensor_noise=False,
        )


def test_method_b_rejects_insufficient_calendar_overlap():
    """Method B must strictly reject comparisons with insufficient common-calendar support."""
    with pytest.raises(MethodBApplicabilityViolation, match="Insufficient common-calendar observations"):
        validate_method_b_applicability(
            source_provenance_baseline="NOAA_OISST_V2_DAILY_AVHRR",
            source_provenance_alternative="NOAA_OISST_V2_DAILY_AVHRR",
            transformation_type="weekly_boxcar",
            has_independent_sensor_noise=False,
            common_calendar_overlap_days=120,
            min_required_days=365,
        )


def test_production_routing_preserves_method_a_fallback():
    """
    Verifies that the production stability engine preserves Method A (independent SE)
    as the authoritative operational fallback under Phase 2.1 Audit Rule 9 until
    Method B is explicitly ratified by the scientific committee.
    """
    paired_result = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.080,
        trend_alternative=0.079,
        delta_trend=-0.001,
        paired_se=0.002,
        covariance=0.0037,
        correlation=0.9994,
        independent_se_diff=0.086,
        se_baseline=0.061,
        se_alternative=0.060,
        se_upper_bound=0.121,
        paired_ci_90_lower=-0.004,
        paired_ci_90_upper=+0.002,
        paired_ci_95_lower=-0.005,
        paired_ci_95_upper=+0.003,
        method="Multi-Scale Cadence MBB with Quantile-Synchronized Approximation",
    )
    
    # Auto routing in production must route to independent_se_diff (Method A)
    se_val, method_name, limitation_note = resolve_comparison_uncertainty(paired_result, se_choice="auto")
    assert se_val == 0.086
    assert method_name == "independent"
    assert "Cross-cadence comparison" in limitation_note
    assert "non-negative estimator covariance" in limitation_note
