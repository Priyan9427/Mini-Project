"""O3/O6 regression tests — spatial-support qualification and UNSUPPORTED separation.

O3: a strictly nested subdomain remains eligible only when explicitly declared
as ``dimension_role='spatial_subdomain'``. The comparison must record both
bounding boxes, areas, nesting, and a different-estimand qualification. Any
other support change is incompatible.

O6: an analysis that cannot legitimately be performed (``UNSUPPORTED_ANALYSIS``)
is distinct from an executed-but-inconclusive comparison. It is excluded from
stability/instability evidence and surfaces as ``UNSUPPORTED`` throughout the
comparison, profile, and report contracts.
"""

from __future__ import annotations

from datetime import datetime, timezone

from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    AlternativeRunRecord,
    InvestigationRunOutcome,
)
from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.stability import (
    ComparisonCategory,
    FindingComparisonEngine,
    NormalizedFinding,
    build_multidimensional_stability_profile,
    normalize_alternative_run,
)
from oceanx.oceanx_engine.stability.normalizer import (
    assess_spatial_support,
    evaluate_comparison_eligibility,
)
from oceanx.oceanx_engine.stability.reporting import (
    build_controlled_investigation_report,
)

BASE_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
NESTED_BBOX = {"lat_min": 7.0, "lat_max": 13.0, "lon_min": 82.0, "lon_max": 88.0}
PARTIAL_BBOX = {"lat_min": 10.0, "lat_max": 20.0, "lon_min": 85.0, "lon_max": 95.0}
DISJOINT_BBOX = {"lat_min": 20.0, "lat_max": 30.0, "lon_min": 100.0, "lon_max": 110.0}


def _nf(
    rep_id: str,
    role: str,
    effect: float,
    *,
    bbox: dict | None = None,
    dimension_role: str | None = None,
    changed: list[str] | None = None,
    eligibility: str = "ELIGIBLE",
) -> NormalizedFinding:
    return NormalizedFinding(
        finding_id=f"f_{rep_id}",
        config_id=f"cfg_{rep_id}",
        rep_id=rep_id,
        role=role,  # type: ignore[arg-type]
        research_question="Does BoB SST warming persist across representations?",
        variables=["sst"],
        effect_estimate=effect,
        direction="warming" if effect > 0 else "cooling",
        confidence_interval_95=(effect - 0.01, effect + 0.01),
        p_value=0.001,
        statistical_significance=True,
        uncertainty_se=0.003,
        sample_size=365,
        analysis_method="harmonic_regression_hac_mbb",
        model_specification="model_a",
        evidence_configuration={
            "bounding_box": dict(bbox if bbox is not None else BASE_BBOX),
            "spatial_resolution_deg": 0.25,
            "temporal_aggregation": "daily",
            "sampling_density": 1.0,
            "depth_scope": "satellite_surface",
            "included_sources": ["noaa_oisst"],
        },
        changed_dimensions=list(changed or []),
        dimension_role=dimension_role,
        is_valid=eligibility == "ELIGIBLE",
        outcome_status="SUCCESS" if eligibility == "ELIGIBLE" else "UNSUPPORTED_ANALYSIS",
        comparison_eligibility=eligibility,  # type: ignore[arg-type]
        ineligibility_reason=None if eligibility == "ELIGIBLE" else "unsupported for test",
    )


def test_same_support_is_recorded_with_equal_areas():
    base = _nf("REP_0", "baseline", 0.030)
    alt = _nf("REP_SAME", "alternative", 0.031)
    support = assess_spatial_support(base, alt)
    assert support.relationship == "SAME_SUPPORT"
    assert support.nested is False
    assert support.changed_support is False
    assert support.baseline_bounding_box == BASE_BBOX
    assert support.baseline_area_km2 == support.alternative_area_km2


def test_nested_subdomain_is_eligible_only_with_explicit_role():
    base = _nf("REP_0", "baseline", 0.030)
    implicit = _nf("REP_IMPLICIT", "alternative", 0.031, bbox=NESTED_BBOX)
    elig, reason = evaluate_comparison_eligibility(base, implicit)
    assert elig == "INELIGIBLE_DOMAIN"
    assert "dimension_role='spatial_subdomain'" in (reason or "")

    explicit = _nf(
        "REP_NESTED",
        "alternative",
        0.031,
        bbox=NESTED_BBOX,
        dimension_role="spatial_subdomain",
        changed=["spatial_subdomain"],
    )
    elig, reason = evaluate_comparison_eligibility(base, explicit)
    assert elig == "ELIGIBLE", reason


def test_nested_subdomain_record_qualifies_estimand_and_is_not_pure_stability():
    base = _nf("REP_0", "baseline", 0.030)
    alt = _nf(
        "REP_NESTED",
        "alternative",
        0.031,
        bbox=NESTED_BBOX,
        dimension_role="spatial_subdomain",
        changed=["spatial_subdomain"],
    )
    rec = FindingComparisonEngine().compare(base, alt, paired_se_override=0.002)

    assert rec.is_valid_comparison is True
    assert rec.conclusion_category == ComparisonCategory.STABLE
    assert rec.spatial_support_relationship == "NESTED_SUBDOMAIN"
    assert rec.spatial_support_nested is True
    assert rec.baseline_bounding_box == BASE_BBOX
    assert rec.alternative_bounding_box == NESTED_BBOX
    assert rec.alternative_area_fraction_of_baseline is not None
    assert 0.35 < rec.alternative_area_fraction_of_baseline < 0.37
    assert "area-weighted regional mean" in (rec.estimand_qualification or "").lower()
    assert "Nested spatial subdomain" in rec.summary
    assert any("nested" in note.lower() for note in rec.coverage_notes)


def test_missing_bbox_without_declared_spatial_change_is_unknown_but_eligible():
    base = _nf("REP_0", "baseline", 0.030)
    alt = _nf("REP_NO_BBOX", "alternative", 0.031)
    alt = alt.model_copy(
        update={
            "evidence_configuration": {
                k: v for k, v in alt.evidence_configuration.items() if k != "bounding_box"
            }
        }
    )

    support = assess_spatial_support(base, alt)
    assert support.relationship == "UNKNOWN_SUPPORT"
    assert support.baseline_bounding_box == BASE_BBOX
    assert support.alternative_bounding_box is None
    assert "could not be independently verified" in (support.estimand_qualification or "").lower()

    elig, reason = evaluate_comparison_eligibility(base, alt)
    assert elig == "ELIGIBLE", reason

    rec = FindingComparisonEngine().compare(base, alt, paired_se_override=0.002)
    assert rec.is_valid_comparison is True
    assert rec.spatial_support_relationship == "UNKNOWN_SUPPORT"
    assert "could not be independently verified" in rec.summary.lower()
    assert any("unconfirmed" in note.lower() for note in rec.coverage_notes)


def test_declared_subdomain_without_bbox_is_incompatible():
    base = _nf("REP_0", "baseline", 0.030)
    alt = _nf(
        "REP_DECLARED_NO_BBOX",
        "alternative",
        0.031,
        dimension_role="spatial_subdomain",
        changed=["spatial_subdomain"],
    )
    alt = alt.model_copy(
        update={
            "evidence_configuration": {
                k: v for k, v in alt.evidence_configuration.items() if k != "bounding_box"
            }
        }
    )
    support = assess_spatial_support(base, alt)
    assert support.relationship == "INCOMPATIBLE_SUPPORT"
    elig, reason = evaluate_comparison_eligibility(base, alt)
    assert elig == "INELIGIBLE_DOMAIN"
    assert "nesting" in (reason or "").lower()


def test_declared_subdomain_without_any_bbox_is_incompatible():
    """A declared subdomain cannot fall back to SAME_SUPPORT when both bboxes are absent."""
    base = _nf("REP_0", "baseline", 0.030)
    alt = _nf(
        "REP_DECLARED_NO_ANY_BBOX",
        "alternative",
        0.031,
        dimension_role="spatial_subdomain",
        changed=["spatial_subdomain"],
    )
    no_bbox = {
        "evidence_configuration": {
            k: v for k, v in base.evidence_configuration.items() if k != "bounding_box"
        }
    }
    base = base.model_copy(update=no_bbox)
    alt = alt.model_copy(update=no_bbox)

    support = assess_spatial_support(base, alt)
    assert support.relationship == "INCOMPATIBLE_SUPPORT"
    assert support.changed_support is True
    assert "neither configuration provides a valid bounding box" in (support.reason or "")

    elig, reason = evaluate_comparison_eligibility(base, alt)
    assert elig == "INELIGIBLE_DOMAIN"
    assert "nesting" in (reason or "").lower()

    rec = FindingComparisonEngine().compare(base, alt)
    assert rec.is_valid_comparison is False
    assert rec.spatial_support_relationship == "INCOMPATIBLE_SUPPORT"


def test_partial_overlap_and_disjoint_support_are_incompatible():
    base = _nf("REP_0", "baseline", 0.030)
    for label, bbox in (("partial", PARTIAL_BBOX), ("disjoint", DISJOINT_BBOX)):
        alt = _nf(
            f"REP_{label}",
            "alternative",
            0.031,
            bbox=bbox,
            dimension_role="spatial_subdomain",
            changed=["spatial_subdomain"],
        )
        support = assess_spatial_support(base, alt)
        assert support.relationship == "INCOMPATIBLE_SUPPORT", label
        elig, reason = evaluate_comparison_eligibility(base, alt)
        assert elig == "INELIGIBLE_DOMAIN", label
        assert "not a strictly nested subdomain" in (reason or "").lower()

    rec = FindingComparisonEngine().compare(base, alt)
    assert rec.conclusion_category == ComparisonCategory.MISSING_OR_INELIGIBLE
    assert rec.is_valid_comparison is False
    assert rec.spatial_support_relationship == "INCOMPATIBLE_SUPPORT"


def _unsupported_run() -> AlternativeRunRecord:
    now = datetime.now(timezone.utc).isoformat()
    return AlternativeRunRecord(
        run_id="run_unsupported",
        investigation_id="inv_o6",
        rep_id="REP_UNSUPPORTED",
        role="alternative",
        config_id="cfg_unsupported",
        config_version=1,
        config_hash="hash_unsupported",
        changed_dimensions=["spatial_scale"],
        outcome_status=InvestigationRunOutcome.UNSUPPORTED_ANALYSIS,
        error_message="Subsurface depth-resolved TOST on gridded NOAA OISST is unsupported.",
        started_at_utc=now,
        completed_at_utc=now,
    )


def test_unsupported_run_is_not_missing_or_inconclusive():
    base = _nf("REP_0", "baseline", 0.030)
    alt = normalize_alternative_run(_unsupported_run(), base)

    assert alt.comparison_eligibility == "UNSUPPORTED"
    assert alt.ineligibility_reason and "unsupported" in alt.ineligibility_reason.lower()
    assert alt.outcome_status == "UNSUPPORTED_ANALYSIS"

    rec = FindingComparisonEngine().compare(base, alt, run_record=_unsupported_run())
    assert rec.eligibility == "UNSUPPORTED"
    assert rec.conclusion_category == ComparisonCategory.UNSUPPORTED
    assert rec.approved_stability_status == "UNSUPPORTED"
    assert rec.is_valid_comparison is False
    assert "Unsupported comparison" in rec.summary


def test_profile_excludes_unsupported_from_stability_evidence():
    base = _nf("REP_0", "baseline", 0.030)
    run = _unsupported_run()
    alt = normalize_alternative_run(run, base)
    rec = FindingComparisonEngine().compare(base, alt, run_record=run)
    alt_for_profile = alt.model_copy(
        update={
            "evidence_configuration": {
                **base.evidence_configuration,
                "spatial_resolution_deg": 0.50,
            }
        }
    )

    profile = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_UNSUPPORTED": alt_for_profile},
        comparisons=[rec],
        investigation_id="inv_o6",
    )
    assert profile.overall_finding_status == "UNSUPPORTED"
    assert profile.unsupported_count == 1
    assert profile.valid_comparisons_count == 0
    assert profile.failed_or_ineligible_count == 0
    assert profile.dimension_profiles["spatial_scale"].rating == "UNSUPPORTED"
    assert any("UNSUPPORTED" in w and "excluded" in w for w in profile.warnings)


def test_unsupported_is_excluded_from_rsi_coverage_and_score():
    base = _nf("REP_0", "baseline", 0.030)
    stable_alt = _nf("REP_STABLE", "alternative", 0.031)
    run = _unsupported_run()
    unsupported_alt = normalize_alternative_run(run, base)
    stable_rec = FindingComparisonEngine().compare(base, stable_alt, paired_se_override=0.002)
    unsupported_rec = FindingComparisonEngine().compare(base, unsupported_alt, run_record=run)

    def _stable_result(rep_id: str) -> StabilityClassificationResult:
        return StabilityClassificationResult(
            baseline_id="REP_0",
            alternative_id=rep_id,
            delta_trend=0.001,
            prot_threshold=0.010,
            status=StabilityStatus.STABLE,
            paired_ci_90=(-0.001, 0.003),
            paired_ci_95=(-0.002, 0.004),
            tost_p_value=0.01,
            is_directional_reversal=False,
            justification="O6 RSI exclusion test",
        )

    only_stable = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_STABLE": stable_alt},
        comparisons=[stable_rec],
        investigation_id="inv_o6_rsi_stable",
        rsi_stability_inputs={"REP_STABLE": _stable_result("REP_STABLE")},
    )
    mixed = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_STABLE": stable_alt, "REP_UNSUPPORTED": unsupported_alt},
        comparisons=[stable_rec, unsupported_rec],
        investigation_id="inv_o6_rsi_mixed",
        rsi_stability_inputs={
            "REP_STABLE": _stable_result("REP_STABLE"),
            "REP_UNSUPPORTED": _stable_result("REP_UNSUPPORTED"),
        },
    )

    assert only_stable.rsi_result is not None and mixed.rsi_result is not None
    assert mixed.unsupported_count == 1
    assert mixed.rsi_result.valid_representations_count == 1
    assert mixed.rsi_result.coverage_ratio == 1.0
    assert abs(mixed.rsi_result.rsi_final - only_stable.rsi_result.rsi_final) < 1e-12


def test_report_preserves_unsupported_boundary():
    base = _nf("REP_0", "baseline", 0.030)
    run = _unsupported_run()
    alt = normalize_alternative_run(run, base)
    rec = FindingComparisonEngine().compare(base, alt, run_record=run)
    alt_for_profile = alt.model_copy(
        update={
            "evidence_configuration": {
                **base.evidence_configuration,
                "spatial_resolution_deg": 0.50,
            }
        }
    )
    profile = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_UNSUPPORTED": alt_for_profile},
        comparisons=[rec],
        investigation_id="inv_o6_report",
    )

    from oceanx.oceanx_engine.orchestration.investigation_contracts import (
        AnalysisProcedureLock,
        BaselineFindingRecord,
        ControlledInvestigationResult,
        SchedulePolicy,
        ScheduleProgressSnapshot,
    )

    now = datetime.now(timezone.utc).isoformat()
    baseline_rec = BaselineFindingRecord(
        finding_id="f_rep0",
        investigation_id="inv_o6_report",
        research_question=base.research_question,
        target_variables=["sst"],
        dataset_identifiers={"source_dataset_ids": ["noaa_oisst"]},
        evidence_configuration=base.evidence_configuration,
        statistical_parameters={"model_specification": "model_a"},
        analysis_method=base.analysis_method,
        effect_estimate={"effective_trend_degC_per_yr": base.effect_estimate},
        uncertainty_information={"bootstrap_se": base.uncertainty_se},
        sample_size={"n_timesteps": 365},
        temporal_and_spatial_coverage={},
        finding_direction="warming",
        created_at_utc=now,
    )
    baseline_run = AlternativeRunRecord(
        run_id="run_rep0",
        investigation_id="inv_o6_report",
        rep_id="REP_0",
        role="baseline",
        config_id="cfg_REP_0",
        config_version=1,
        config_hash="hash_rep0",
        changed_dimensions=[],
        outcome_status=InvestigationRunOutcome.SUCCESS,
        stability_status="BASELINE_REFERENCE",
        effect_estimate=base.effect_estimate,
        sample_size=365,
        started_at_utc=now,
    )
    inv = ControlledInvestigationResult(
        investigation_id="inv_o6_report",
        name="O6 Unsupported Report",
        research_question=base.research_question,
        tenant_id="default",
        status="COMPLETED",
        execution_mode="sequential",
        baseline_config_id="cfg_REP_0",
        alternative_config_ids=[run.config_id],
        analysis_lock=AnalysisProcedureLock(lock_sha256="lock"),
        schedule_policy=SchedulePolicy(),
        progress=ScheduleProgressSnapshot(total_runs=2, completed_runs=2),
        baseline_finding=baseline_rec,
        runs=[baseline_run, run],
        overall_stability="UNSUPPORTED",
        is_synthetic=True,
        global_seed=42,
        created_at_utc=now,
    )
    structured, markdown = build_controlled_investigation_report(inv, profile)
    section7 = structured["7_stability_classification"]
    assert section7["overall_finding_status"] == "UNSUPPORTED"
    assert section7["unsupported_count"] == 1
    assert section7["rsi_score"] is None
    assert section7["rsi_source"] == "unavailable"
    assert "RSI Option A**: `not available`" in markdown
    assert "RSI Recomputed From Profile**: `not available`" in markdown
    assert section7["baseline_run"]["rep_id"] == "REP_0"
    assert section7["baseline_run"]["stability_status"] == "BASELINE_REFERENCE"
    assert section7["run_outcome_counts"] == {"SUCCESS": 1, "UNSUPPORTED_ANALYSIS": 1}
    assert section7["overall_status_explanation"]
    assert any("not a stability verdict" in line for line in section7["interpretation"])
    assert "BASELINE_REFERENCE (reference run; not a comparison)" in markdown
    assert "**Interpretation**" in markdown
    assert "UNSUPPORTED Comparisons" in markdown
    assert "UNSUPPORTED" in profile.rendered_summary
