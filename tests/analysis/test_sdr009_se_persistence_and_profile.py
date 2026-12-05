"""
SDR-009 Regression Tests: Cross-Cadence Standard-Error Persistence and Profile Recomputation.

Verifies:
A. Paired same-cadence comparisons retain paired_se through persistence and recomputation.
B. Cross-cadence independent comparisons retain effective_se (independent_se_diff) and are
   never overwritten by paired_se during profile recomputation without paired_result.
C. Repeated profile recomputation is idempotent across SE, TOST p-value, CI90/CI95, W90, RSI,
   and final stability classification.
D. SQLite persistence and fresh-engine reload preserve exact SE/TOST/RSI parity.
E. Legacy, incomplete, or contradictory SE metadata fails closed (INVALID / MISSING_DATA)
   without silently substituting paired_se or fabricating fallback SEs.
F. Profile recomputation never mutates source ControlledInvestigationResult or AlternativeRunRecord.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pytest

from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.orchestration import (
    AlternativeRunRecord,
    AnalysisProcedureLock,
    AnalysisSpecification,
    BaselineFindingRecord,
    ControlledInvestigationEngine,
    ControlledInvestigationResult,
    ExperimentDatabase,
    InvestigationRunOutcome,
    LifecycleState,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.representation.generators import (
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
)
from oceanx.oceanx_engine.stability import (
    FindingComparisonEngine,
    NormalizedFinding,
    analyze_controlled_investigation_stability,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _nf(
    rep_id: str,
    role: str,
    effect: float,
    uncertainty_se: float,
    *,
    temporal_agg: str = "daily",
    changed_dims: Optional[list[str]] = None,
    n_timesteps: int = 365,
) -> NormalizedFinding:
    return NormalizedFinding(
        finding_id=f"f_{rep_id}",
        config_id=f"cfg_{rep_id}",
        rep_id=rep_id,
        role=role,  # type: ignore[arg-type]
        research_question="Does BoB SST warming persist across representations?",
        variables=["sst"],
        effect_estimate=effect,
        direction="warming" if effect > 0 else "cooling",  # type: ignore[arg-type]
        confidence_interval_95=(effect - 1.96 * uncertainty_se, effect + 1.96 * uncertainty_se),
        p_value=0.01,
        statistical_significance=True,
        uncertainty_se=uncertainty_se,
        sample_size=n_timesteps,
        analysis_method="harmonic_regression_hac_mbb",
        evidence_configuration={
            "spatial_resolution_deg": 0.25,
            "temporal_aggregation": temporal_agg,
            "sampling_density": 1.0,
            "depth_scope": "satellite_surface",
            "included_sources": ["noaa_oisst"],
            "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        },
        changed_dimensions=changed_dims or [],
        is_valid=True,
    )


def _make_paired_result(
    *,
    rep_id: str = "REP_1",
    trend_baseline: float,
    trend_alternative: float,
    paired_se: float,
    independent_se_diff: float,
    method: str,
) -> PairedInferenceResult:
    delta = trend_alternative - trend_baseline
    eff_se = independent_se_diff if "Quantile-Synchronized" in method else paired_se
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=rep_id,
        trend_baseline=trend_baseline,
        trend_alternative=trend_alternative,
        delta_trend=delta,
        paired_se=paired_se,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=independent_se_diff,
        paired_ci_90_lower=delta - 1.6448536269514722 * eff_se,
        paired_ci_90_upper=delta + 1.6448536269514722 * eff_se,
        paired_ci_95_lower=delta - 1.959963984540054 * eff_se,
        paired_ci_95_upper=delta + 1.959963984540054 * eff_se,
        method=method,
        n_replications=200,
        random_seed=42,
    )


def _make_investigation(
    *,
    baseline_effect: float,
    baseline_se: float,
    alt_run: AlternativeRunRecord,
    alt_temporal_agg: str = "daily",
    prot_threshold: float = 0.010,
) -> tuple[ControlledInvestigationResult, Dict[str, EvidenceConfigSpec]]:
    ts = _now_iso()
    base_spec = _make_base_spec("2024-01-01", "2024-12-31", cfg_id="cfg_base")
    if alt_temporal_agg != "daily":
        alt_spec = TemporalRepresentationGenerator().build_config(base_spec, aggregation=alt_temporal_agg)
        alt_spec = alt_spec.model_copy(update={"config_id": alt_run.config_id})
    else:
        alt_spec = SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=0.50)
        alt_spec = alt_spec.model_copy(update={"config_id": alt_run.config_id})

    baseline_finding = BaselineFindingRecord(
        finding_id="f_rep0",
        investigation_id="inv_sdr009",
        research_question=base_spec.research_question,
        target_variables=["sst"],
        dataset_identifiers={"dataset_id": "noaa_oisst", "dataset_sha256": "sha_base"},
        evidence_configuration={
            "config_id": "cfg_base",
            "temporal_aggregation": "daily",
            "spatial_resolution_deg": 0.25,
            "sampling_density": 1.0,
            "depth_scope": "satellite_surface",
            "included_sources": ["noaa_oisst"],
            "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        },
        statistical_parameters={"prot_threshold": prot_threshold},
        finding_direction="warming",
        effect_estimate={"effective_trend_degC_per_yr": baseline_effect},
        uncertainty_information={
            "bootstrap_se": baseline_se,
            "bootstrap_ci_95_lower": baseline_effect - 1.96 * baseline_se,
            "bootstrap_ci_95_upper": baseline_effect + 1.96 * baseline_se,
            "hac_p_value": 0.001,
        },
        sample_size={"n_timesteps": 365},
    )
    baseline_run = AlternativeRunRecord(
        run_id="run_rep0",
        investigation_id="inv_sdr009",
        rep_id="REP_0",
        role="baseline",
        config_id="cfg_base",
        config_version=1,
        config_hash="h_base",
        outcome_status=InvestigationRunOutcome.SUCCESS,
        stability_status="STABLE",
        finding_direction="warming",
        effect_estimate=baseline_effect,
        delta_trend=0.0,
        uncertainty_se=baseline_se,
        sample_size=365,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    inv = ControlledInvestigationResult(
        investigation_id="inv_sdr009",
        name="SDR-009 Regression Test",
        research_question=base_spec.research_question,
        tenant_id="default",
        status=LifecycleState.COMPLETED.value,
        execution_mode="sequential",
        baseline_config_id="cfg_base",
        alternative_config_ids=[alt_run.config_id],
        analysis_lock=AnalysisProcedureLock(
            lock_hash="lock_sdr009",
            analysis_version="v1",
            model_specification="harmonic_regression",
            uncertainty_method="mbb",
            statistical_parameters={"prot_threshold": prot_threshold},
        ),
        schedule_policy=SchedulePolicy(),
        baseline_finding=baseline_finding,
        runs=[baseline_run, alt_run],
        progress=ScheduleProgressSnapshot(total_runs=2, completed_runs=2, succeeded_runs=2),
        is_synthetic=True,
        global_seed=42,
        created_at_utc=ts,
    )
    return inv, {"cfg_base": base_spec, alt_run.config_id: alt_spec}


def _make_base_spec(start_date: str = "2021-01-01", end_date: str = "2022-12-31", cfg_id: str = "cfg_sdr_base") -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        config_id=cfg_id,
        name="BoB Controlled Baseline 0.25° Daily",
        research_question="Does Bay of Bengal SST warming persist across controlled representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start_date,
                end_date=end_date,
                aggregation="daily",
                sampling_frequency="daily",
            ),
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SATELLITE_SURFACE,
                surface_only=True,
                min_depth_m=0.2,
                max_depth_m=0.2,
                vertical_layers=["SURFACE_0_2M"],
            ),
            sampling=SamplingRepresentationSpec(mode="full", sampling_density=1.0, sampling_strategy="full"),
        ),
        composition=SourceCompositionSpec(),
    )


def test_a_paired_same_cadence_retains_paired_se() -> None:
    """Test A: Same-cadence paired comparisons continue using paired_se identically across recomputations."""
    paired_res = _make_paired_result(
        rep_id="REP_3",
        trend_baseline=0.025,
        trend_alternative=0.024,
        paired_se=0.0020,
        independent_se_diff=0.0350,
        method="Paired Moving Block Bootstrap (PMBB)",
    )
    stab = classify_finding_stability(paired_res, prot_threshold=0.010, alpha=0.05)
    assert stab.uncertainty_method_selected == "paired"
    assert stab.status == StabilityStatus.STABLE
    assert stab.tost_result is not None
    assert stab.tost_result.se == pytest.approx(0.0020, abs=1e-12)

    ts = _now_iso()
    run_rec = AlternativeRunRecord(
        run_id="run_rep3",
        investigation_id="inv_sdr009",
        rep_id="REP_3",
        role="alternative",
        config_id="cfg_alt_spatial",
        config_version=1,
        config_hash="h_alt1",
        parent_config_id="cfg_base",
        changed_dimensions=["spatial"],
        outcome_status=InvestigationRunOutcome.SUCCESS,
        stability_status=stab.status.value,
        finding_direction="warming",
        effect_estimate=0.024,
        delta_trend=float(stab.delta_trend),
        uncertainty_se=0.020,
        paired_se=float(paired_res.paired_se),
        effective_se=float(stab.tost_result.se),
        independent_se_diff=float(paired_res.independent_se_diff),
        se_method=stab.uncertainty_method_selected,
        paired_ci_90=[float(stab.paired_ci_90[0]), float(stab.paired_ci_90[1])],
        paired_ci_95=[float(stab.paired_ci_95[0]), float(stab.paired_ci_95[1])],
        tost_p_value=float(stab.tost_p_value),
        sample_size=365,
        started_at_utc=ts,
        completed_at_utc=ts,
    )

    eng = FindingComparisonEngine(prot_threshold=0.010, alpha=0.05)
    base_nf = _nf("REP_0", "baseline", 0.025, 0.020, temporal_agg="daily")
    alt_nf = _nf("REP_3", "alternative", 0.024, 0.020, temporal_agg="daily", changed_dims=["spatial"])

    comp_direct = eng.compare(base_nf, alt_nf, run_record=run_rec, paired_result=paired_res, stability_result=stab)
    comp_recomputed = eng.compare(base_nf, alt_nf, run_record=run_rec)

    assert comp_recomputed.effective_se == pytest.approx(0.0020, abs=1e-12)
    assert comp_recomputed.se_method == "paired"
    assert comp_recomputed.tost_p_value == pytest.approx(comp_direct.tost_p_value or 0.0, abs=1e-12)
    assert comp_recomputed.paired_ci_90 == pytest.approx(comp_direct.paired_ci_90, abs=1e-12)
    assert comp_recomputed.paired_ci_95 == pytest.approx(comp_direct.paired_ci_95, abs=1e-12)
    assert comp_recomputed.approved_stability_status == StabilityStatus.STABLE.value

    inv, cfg_lookup = _make_investigation(baseline_effect=0.025, baseline_se=0.020, alt_run=run_rec, alt_temporal_agg="daily")
    profile = analyze_controlled_investigation_stability(inv, config_lookup=cfg_lookup)
    expected_stable_rsi = 1.0 - 0.40 * (abs(stab.delta_trend) / 0.010)
    assert profile.overall_finding_status == StabilityStatus.STABLE.value
    assert profile.rsi_result is not None
    assert profile.rsi_result.rsi_raw == pytest.approx(expected_stable_rsi, abs=1e-12)
    assert profile.rsi_result.rsi_final == pytest.approx(expected_stable_rsi, abs=1e-12)
    assert profile.supporting_comparisons[0].effective_se == pytest.approx(0.0020, abs=1e-12)
    assert profile.supporting_comparisons[0].se_method == "paired"


def test_b_cross_cadence_independent_se_not_overwritten_by_paired_se() -> None:
    """Test B: Cross-cadence comparison retains independent effective_se; tiny paired_se never overwrites TOST/W90/RSI."""
    # Exact reproduction conditions of cross-cadence Method A (SDR-009):
    # paired_se is tiny (0.0010), while independent_se_diff is realistic (0.0750).
    paired_res = _make_paired_result(
        trend_baseline=0.020,
        trend_alternative=0.016,
        paired_se=0.0010,
        independent_se_diff=0.0750,
        method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)",
    )
    stab = classify_finding_stability(paired_res, prot_threshold=0.010, alpha=0.05)
    assert stab.uncertainty_method_selected == "independent"
    assert stab.status == StabilityStatus.INCONCLUSIVE
    assert stab.tost_result is not None
    assert stab.tost_result.se == pytest.approx(0.0750, abs=1e-12)

    expected_w90 = max(abs(stab.paired_ci_90[0]), abs(stab.paired_ci_90[1]))
    # Using PROT=0.010 and w_90 ~= 0.12736, score = 0.50 * max(0.40, 0.010 / w_90) = 0.20
    initial_rsi = compute_rsi(
        {"REP_1": stab},
        prot_threshold=0.010,
        total_expected_reps=1,
        dimension_by_rep={"REP_1": "temporal"},
    )
    assert expected_w90 > 0.10
    assert initial_rsi.rsi_raw == pytest.approx(0.20, abs=1e-12)
    assert initial_rsi.rsi_final == pytest.approx(0.20, abs=1e-12)

    # Contrast mathematically what pre-fix substitution of paired_se=0.0010 would have produced:
    # W90 ~= 0.005645 < 0.010 -> score would inflate to 0.50 (or STABLE, tost_p < 1e-8)!
    assert stab.tost_p_value > 0.40

    ts = _now_iso()
    run_rec = AlternativeRunRecord(
        run_id="run_rep1_x",
        investigation_id="inv_sdr009",
        rep_id="REP_1",
        role="alternative",
        config_id="cfg_alt_annual",
        config_version=1,
        config_hash="h_alt_ann",
        parent_config_id="cfg_base",
        changed_dimensions=["temporal"],
        outcome_status=InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
        stability_status=stab.status.value,
        finding_direction="warming",
        effect_estimate=0.016,
        delta_trend=float(stab.delta_trend),
        uncertainty_se=0.055,
        paired_se=float(paired_res.paired_se),  # tiny cross-cadence artifact
        effective_se=float(stab.tost_result.se),  # authoritative independent_se_diff
        independent_se_diff=float(paired_res.independent_se_diff),
        se_method=stab.uncertainty_method_selected,
        paired_ci_90=[float(stab.paired_ci_90[0]), float(stab.paired_ci_90[1])],
        paired_ci_95=[float(stab.paired_ci_95[0]), float(stab.paired_ci_95[1])],
        tost_p_value=float(stab.tost_p_value),
        sample_size=2,
        started_at_utc=ts,
        completed_at_utc=ts,
    )

    eng = FindingComparisonEngine(prot_threshold=0.010, alpha=0.05)
    base_nf = _nf("REP_0", "baseline", 0.020, 0.050, temporal_agg="daily", n_timesteps=365)
    alt_nf = _nf("REP_1", "alternative", 0.016, 0.055, temporal_agg="monthly", changed_dims=["temporal"], n_timesteps=12)

    # Recompute WITHOUT paired_result / stability_result
    comp = eng.compare(base_nf, alt_nf, run_record=run_rec)
    assert comp.is_valid_comparison is True
    assert comp.effective_se == pytest.approx(0.0750, abs=1e-12)
    assert comp.paired_se == pytest.approx(0.0010, abs=1e-12)
    assert comp.independent_se_diff == pytest.approx(0.0750, abs=1e-12)
    assert comp.se_method == "independent"
    assert comp.tost_p_value == pytest.approx(stab.tost_p_value, abs=1e-12)
    assert comp.paired_ci_90 == pytest.approx(stab.paired_ci_90, abs=1e-12)
    assert comp.paired_ci_95 == pytest.approx(stab.paired_ci_95, abs=1e-12)
    assert comp.approved_stability_status == StabilityStatus.INCONCLUSIVE.value

    inv, cfg_lookup = _make_investigation(baseline_effect=0.020, baseline_se=0.050, alt_run=run_rec, alt_temporal_agg="monthly")
    profile = analyze_controlled_investigation_stability(inv, config_lookup=cfg_lookup)
    prof_comp = profile.supporting_comparisons[0]
    prof_w90 = max(abs(prof_comp.paired_ci_90[0]), abs(prof_comp.paired_ci_90[1]))
    assert prof_comp.effective_se == pytest.approx(0.0750, abs=1e-12)
    assert prof_comp.se_method == "independent"
    assert prof_comp.tost_p_value == pytest.approx(stab.tost_p_value, abs=1e-12)
    assert prof_w90 == pytest.approx(expected_w90, abs=1e-12)
    assert profile.rsi_result is not None
    assert profile.rsi_result.rsi_raw == pytest.approx(initial_rsi.rsi_raw, abs=1e-12)
    assert profile.rsi_result.rsi_final == pytest.approx(initial_rsi.rsi_final, abs=1e-12)
    assert profile.overall_finding_status == StabilityStatus.INCONCLUSIVE.value

    # Even when persisted run_record.stability_status is missing, TOST must classify via independent SE, never STABLE
    run_no_status = run_rec.model_copy(update={"stability_status": None})
    comp_no_status = eng.compare(base_nf, alt_nf, run_record=run_no_status)
    assert comp_no_status.approved_stability_status == StabilityStatus.INCONCLUSIVE.value
    assert comp_no_status.tost_equivalent is False


def test_c_repeated_recomputation_idempotence() -> None:
    """Test C: Running analyze_controlled_investigation_stability repeatedly yields identical outputs."""
    paired_res = _make_paired_result(
        trend_baseline=0.020,
        trend_alternative=0.016,
        paired_se=0.0012,
        independent_se_diff=0.0680,
        method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)",
    )
    stab = classify_finding_stability(paired_res, prot_threshold=0.010, alpha=0.05)
    assert stab.tost_result is not None
    ts = _now_iso()
    run_rec = AlternativeRunRecord(
        run_id="run_rep1_idem",
        investigation_id="inv_sdr009",
        rep_id="REP_1",
        role="alternative",
        config_id="cfg_alt_ann",
        config_version=1,
        config_hash="h_idem",
        parent_config_id="cfg_base",
        changed_dimensions=["temporal"],
        outcome_status=InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
        stability_status=stab.status.value,
        finding_direction="warming",
        effect_estimate=0.016,
        delta_trend=float(stab.delta_trend),
        uncertainty_se=0.050,
        paired_se=float(paired_res.paired_se),
        effective_se=float(stab.tost_result.se),
        independent_se_diff=float(paired_res.independent_se_diff),
        se_method=stab.uncertainty_method_selected,
        paired_ci_90=[float(stab.paired_ci_90[0]), float(stab.paired_ci_90[1])],
        paired_ci_95=[float(stab.paired_ci_95[0]), float(stab.paired_ci_95[1])],
        tost_p_value=float(stab.tost_p_value),
        sample_size=2,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    inv, cfg_lookup = _make_investigation(baseline_effect=0.020, baseline_se=0.045, alt_run=run_rec, alt_temporal_agg="monthly")

    profiles = [analyze_controlled_investigation_stability(inv, config_lookup=cfg_lookup) for _ in range(3)]
    for p in profiles[1:]:
        assert p.overall_finding_status == profiles[0].overall_finding_status
        assert p.rsi_result is not None and profiles[0].rsi_result is not None
        assert p.rsi_result.rsi_raw == pytest.approx(profiles[0].rsi_result.rsi_raw, abs=1e-12)
        assert p.rsi_result.rsi_final == pytest.approx(profiles[0].rsi_result.rsi_final, abs=1e-12)
        c0 = profiles[0].supporting_comparisons[0]
        cp = p.supporting_comparisons[0]
        assert cp.effective_se == pytest.approx(c0.effective_se or 0.0, abs=1e-12)
        assert cp.se_method == c0.se_method
        assert cp.tost_p_value == pytest.approx(c0.tost_p_value or 0.0, abs=1e-12)
        assert cp.paired_ci_90 == pytest.approx(c0.paired_ci_90, abs=1e-12)
        assert cp.paired_ci_95 == pytest.approx(c0.paired_ci_95, abs=1e-12)
        assert cp.approved_stability_status == c0.approved_stability_status


def test_d_sqlite_persistence_reload_parity_across_cadences(tmp_path: Path) -> None:
    """Test D: Full engine execution -> SQLite save -> fresh-instance reload preserves SE/TOST/CI/RSI parity."""
    db_path = tmp_path / "sdr009_persist.db"
    art_dir = tmp_path / "art"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    reg = EvidenceConfigurationRegistry(db)
    engine = ControlledInvestigationEngine(db, evidence_registry=reg)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_spec = _make_base_spec("2021-01-01", "2022-12-31")
    b_reg = reg.register_configuration(base_spec, tenant_id="t_sdr009", role="baseline", context=ctx)
    sp = SpatialRepresentationGenerator()
    tm = TemporalRepresentationGenerator()
    alt_spatial = reg.register_configuration(
        sp.build_config(base_spec, grid_resolution_deg=0.50),
        tenant_id="t_sdr009",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_monthly = reg.register_configuration(
        tm.build_config(base_spec, aggregation="weekly"),
        tenant_id="t_sdr009",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )

    syn_ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=730)
    spec = AnalysisSpecification(
        bootstrap_replications=30,
        evaluate_seasonal_diagnostic=False,
        enforce_scientific_validity=False,
    )

    inv = engine.execute_investigation(
        name="SDR-009 End-to-End Persistence Test",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=[alt_spatial.config_id, alt_monthly.config_id],
        baseline_ds=syn_ds,
        analysis_spec=spec,
        schedule_policy=SchedulePolicy(execution_mode="sequential", max_workers=1),
        global_seed=19,
        tenant_id="t_sdr009",
        is_synthetic=True,
        context=ctx,
    )
    assert inv.status == LifecycleState.COMPLETED.value

    alt_runs_init = {r.config_id: r for r in inv.runs if r.role == "alternative"}
    r_sp = alt_runs_init[alt_spatial.config_id]
    r_tm = alt_runs_init[alt_monthly.config_id]

    # Verify SDR-009 fields persisted accurately on initial AlternativeRunRecords
    assert r_sp.se_method == "paired"
    assert r_sp.effective_se == pytest.approx(r_sp.paired_se or 0.0, abs=1e-12)
    assert r_tm.se_method == "independent"
    assert r_tm.independent_se_diff is not None and r_tm.independent_se_diff > 0.0
    assert r_tm.effective_se == pytest.approx(r_tm.independent_se_diff, abs=1e-12)
    assert r_tm.paired_ci_95 is not None and len(r_tm.paired_ci_95) == 2

    profile_before = analyze_controlled_investigation_stability(inv)

    # Simulate fresh process/service startup from SQLite
    db_fresh = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    reg_fresh = EvidenceConfigurationRegistry(db_fresh)
    engine_fresh = ControlledInvestigationEngine(db_fresh, evidence_registry=reg_fresh)
    inv_reloaded = engine_fresh.get_investigation(inv.investigation_id, tenant_id="t_sdr009")
    assert inv_reloaded is not None

    profile_after = analyze_controlled_investigation_stability(inv_reloaded)
    assert profile_after.overall_finding_status == inv.overall_stability
    assert profile_after.rsi_result is not None and profile_before.rsi_result is not None
    assert profile_after.rsi_result.rsi_final == pytest.approx(inv.rsi_score or 0.0, abs=1e-12)
    assert profile_after.rsi_result.rsi_final == pytest.approx(profile_before.rsi_result.rsi_final, abs=1e-12)
    assert profile_after.rsi_result.rsi_raw == pytest.approx(profile_before.rsi_result.rsi_raw, abs=1e-12)

    comp_before_by_rep = {c.rep_id: c for c in profile_before.supporting_comparisons}
    comp_after_by_rep = {c.rep_id: c for c in profile_after.supporting_comparisons}
    for rep_id, c_before in comp_before_by_rep.items():
        c_after = comp_after_by_rep[rep_id]
        run_init = next(r for r in inv.runs if r.rep_id == rep_id)
        assert c_after.effective_se == pytest.approx(run_init.effective_se or 0.0, abs=1e-12)
        assert c_after.se_method == run_init.se_method
        assert c_after.tost_p_value == pytest.approx(run_init.tost_p_value or 0.0, abs=1e-12)
        assert c_after.tost_p_value == pytest.approx(c_before.tost_p_value or 0.0, abs=1e-12)
        assert c_after.paired_ci_90 == pytest.approx(c_before.paired_ci_90, abs=1e-12)
        assert c_after.paired_ci_95 == pytest.approx(c_before.paired_ci_95, abs=1e-12)
        assert c_after.approved_stability_status == run_init.stability_status

    replay = engine_fresh.replay_investigation(
        inv.investigation_id,
        baseline_ds=syn_ds,
        tenant_id="t_sdr009",
        context=ctx,
    )
    assert replay.replay_verified is True
    assert replay.lineage_hash_verified is True


@pytest.mark.parametrize(
    ("case_name", "alt_cadence", "changed_dims", "run_overrides"),
    [
        (
            "legacy_cross_cadence_missing_se_metadata",
            "monthly",
            ["temporal"],
            {
                "stability_status": "STABLE",
                "paired_se": 0.0010,
                "effective_se": None,
                "independent_se_diff": None,
                "se_method": None,
            },
        ),
        (
            "legacy_same_cadence_missing_se_method",
            "daily",
            ["spatial"],
            {
                "stability_status": "STABLE",
                "paired_se": 0.0020,
                "effective_se": None,
                "independent_se_diff": None,
                "se_method": None,
            },
        ),
        (
            "contradictory_cross_cadence_marked_paired",
            "monthly",
            ["temporal"],
            {
                "stability_status": "STABLE",
                "paired_se": 0.0010,
                "effective_se": 0.0010,
                "independent_se_diff": 0.0750,
                "se_method": "paired",
            },
        ),
        (
            "independent_method_missing_independent_se",
            "monthly",
            ["temporal"],
            {
                "stability_status": "INCONCLUSIVE",
                "paired_se": 0.0010,
                "effective_se": None,
                "independent_se_diff": None,
                "se_method": "independent",
            },
        ),
    ],
)
def test_e_legacy_incomplete_or_contradictory_se_metadata_fails_safely(
    case_name: str,
    alt_cadence: str,
    changed_dims: list[str],
    run_overrides: Dict[str, Any],
) -> None:
    """Test E: Legacy/incomplete/contradictory run_records fail safely without substituting paired_se or fabricating fallback SEs."""
    ts = _now_iso()
    base_kwargs: Dict[str, Any] = dict(
        run_id=f"run_{case_name}",
        investigation_id="inv_sdr009",
        rep_id="REP_1",
        role="alternative",
        config_id="cfg_alt_legacy",
        config_version=1,
        config_hash="h_leg",
        parent_config_id="cfg_base",
        changed_dimensions=changed_dims,
        outcome_status=InvestigationRunOutcome.SUCCESS,
        finding_direction="warming",
        effect_estimate=0.016,
        delta_trend=-0.0040,
        uncertainty_se=0.055,
        paired_ci_90=[-0.006, -0.002],
        tost_p_value=1e-5,
        sample_size=12,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    base_kwargs.update(run_overrides)
    legacy_run = AlternativeRunRecord(**base_kwargs)

    eng = FindingComparisonEngine(prot_threshold=0.010, alpha=0.05)
    base_nf = _nf("REP_0", "baseline", 0.020, 0.050, temporal_agg="daily", n_timesteps=365)
    alt_nf = _nf("REP_1", "alternative", 0.016, 0.055, temporal_agg=alt_cadence, changed_dims=changed_dims, n_timesteps=12)

    comp = eng.compare(base_nf, alt_nf, run_record=legacy_run)
    assert comp.is_valid_comparison is False
    assert comp.eligibility == "MISSING_DATA"
    assert comp.approved_stability_status == StabilityStatus.INVALID.value
    assert comp.tost_p_value is None
    assert comp.paired_ci_90 is None
    assert comp.effective_se is None
    assert comp.ineligibility_reason

    inv, cfg_lookup = _make_investigation(baseline_effect=0.020, baseline_se=0.050, alt_run=legacy_run, alt_temporal_agg=alt_cadence)
    profile = analyze_controlled_investigation_stability(inv, config_lookup=cfg_lookup)
    assert profile.overall_finding_status != StabilityStatus.STABLE.value
    assert profile.overall_finding_status == "UNAVAILABLE"
    assert profile.supporting_comparisons[0].approved_stability_status == StabilityStatus.INVALID.value


def test_f_recomputation_preserves_source_record_immutability() -> None:
    """Test F: Profile recomputation and comparison never mutate source investigation or run records."""
    ts = _now_iso()
    run_rec = AlternativeRunRecord(
        run_id="run_rep1_imm",
        investigation_id="inv_sdr009",
        rep_id="REP_1",
        role="alternative",
        config_id="cfg_alt_annual",
        config_version=1,
        config_hash="h_imm",
        parent_config_id="cfg_base",
        changed_dimensions=["temporal"],
        outcome_status=InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
        stability_status=StabilityStatus.INCONCLUSIVE.value,
        finding_direction="warming",
        effect_estimate=0.016,
        delta_trend=-0.0040,
        uncertainty_se=0.055,
        paired_se=0.0010,
        effective_se=0.0750,
        independent_se_diff=0.0750,
        se_method="independent",
        paired_ci_90=[-0.12736, 0.11936],
        paired_ci_95=[-0.150997, 0.142997],
        tost_p_value=0.4681,
        sample_size=2,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    inv, cfg_lookup = _make_investigation(baseline_effect=0.020, baseline_se=0.050, alt_run=run_rec, alt_temporal_agg="monthly")

    inv_snapshot_before = inv.model_dump_json()
    run_snapshot_before = run_rec.model_dump_json()

    _ = analyze_controlled_investigation_stability(inv, config_lookup=cfg_lookup)
    eng = FindingComparisonEngine(prot_threshold=0.010, alpha=0.05)
    _ = eng.compare(
        _nf("REP_0", "baseline", 0.020, 0.050, temporal_agg="daily"),
        _nf("REP_1", "alternative", 0.016, 0.055, temporal_agg="monthly", changed_dims=["temporal"], n_timesteps=12),
        run_record=run_rec,
    )

    assert inv.model_dump_json() == inv_snapshot_before
    assert run_rec.model_dump_json() == run_snapshot_before
