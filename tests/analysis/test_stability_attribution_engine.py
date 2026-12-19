"""
Comprehensive tests for OceanX Implementation 04:
Stability Comparison, Conclusion Flip Detection, Instability Attribution,
Multidimensional Stability Profile, Synthetic Benchmarks, and Real NOAA API Integration.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import time
from typing import Any, Dict

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.evidence import EvidenceConfigSpec
from oceanx.oceanx_engine.representation.generators import (
    SamplingRepresentationGenerator,
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
)
from oceanx.oceanx_engine.stability import (
    ComparisonCategory,
    ConclusionFlipType,
    FindingComparisonEngine,
    InstabilityAttributionEngine,
    NormalizedFinding,
    build_multidimensional_stability_profile,
    evaluate_stability_detection_benchmarks,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "evidence" / "benchmark_results.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _nf(
    rep_id: str,
    role: str,
    eff: float | None,
    se: float | None,
    *,
    p_val: float | None = 1e-6,
    sig: bool | None = True,
    rq: str = "Does BoB warming persist across representations?",
    variables: list[str] | None = None,
    method: str = "harmonic_regression_hac_mbb",
    cfg: Dict[str, Any] | None = None,
    is_valid: bool = True,
    n: int | None = 730,
    dims: list[str] | None = None,
) -> NormalizedFinding:
    ci = (eff - 1.96 * se, eff + 1.96 * se) if (eff is not None and se is not None) else None
    direction = (
        "unavailable"
        if eff is None
        else ("warming" if eff > 1e-6 else ("cooling" if eff < -1e-6 else "neutral"))
    )
    return NormalizedFinding(
        finding_id=f"f_{rep_id}",
        config_id=f"cfg_{rep_id}",
        rep_id=rep_id,
        role=role,  # type: ignore[arg-type]
        research_question=rq,
        variables=variables or ["sst"],
        effect_estimate=eff,
        direction=direction,  # type: ignore[arg-type]
        confidence_interval_95=ci,
        p_value=p_val,
        statistical_significance=sig,
        uncertainty_se=se,
        sample_size=n,
        analysis_method=method,
        evidence_configuration=cfg or {
            "spatial_resolution_deg": 0.25,
            "temporal_aggregation": "daily",
            "sampling_density": 1.0,
            "depth_scope": "satellite_surface",
            "included_sources": ["noaa_oisst"],
            "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        },
        changed_dimensions=dims or [],
        is_valid=is_valid,
    )


def test_comparison_detects_all_flip_types_inconclusive_missing_and_incompatibilities():
    """Phases 2, 3, 5: Test stable, weakening, sig loss, disappearance, reversal, emergent, conditional, inconclusive, missing, incompatible."""
    eng = FindingComparisonEngine(prot_threshold=0.010)
    base_cfg = {
        "spatial_resolution_deg": 0.25,
        "temporal_aggregation": "daily",
        "sampling_density": 1.0,
        "depth_scope": "satellite_surface",
        "included_sources": ["noaa_oisst"],
        "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
    }
    base = _nf("REP_0", "baseline", 0.060, 0.004, cfg=base_cfg)

    # 1. Stable
    c_stable = eng.compare(
        base,
        _nf("REP_S", "alternative", 0.061, 0.004, cfg={**base_cfg, "spatial_resolution_deg": 0.50}),
        paired_se_override=0.002,
    )
    assert c_stable.conclusion_category == ComparisonCategory.STABLE
    assert c_stable.conclusion_flips == []

    # 2. Weakening (EFFECT_ATTENUATION + SIGNIFICANCE_LOSS)
    c_weak = eng.compare(
        base,
        _nf("REP_W", "alternative", 0.025, 0.018, p_val=0.16, sig=False, cfg={**base_cfg, "temporal_aggregation": "monthly"}),
        paired_se_override=0.006,
    )
    assert c_weak.conclusion_category == ComparisonCategory.WEAKENED
    assert ConclusionFlipType.EFFECT_ATTENUATION in c_weak.conclusion_flips
    assert ConclusionFlipType.SIGNIFICANCE_LOSS in c_weak.conclusion_flips

    # 3. Disappearance (FINDING_DISAPPEARANCE + SIGNIFICANCE_LOSS)
    c_dis = eng.compare(
        base,
        _nf("REP_D", "alternative", 0.001, 0.010, p_val=0.92, sig=False, cfg={**base_cfg, "sampling_density": 0.25}),
        paired_se_override=0.007,
    )
    assert c_dis.conclusion_category == ComparisonCategory.DISAPPEARED
    assert ConclusionFlipType.FINDING_DISAPPEARANCE in c_dis.conclusion_flips
    assert ConclusionFlipType.SIGNIFICANCE_LOSS in c_dis.conclusion_flips

    # 4. Direction reversal
    c_rev = eng.compare(
        base,
        _nf("REP_R", "alternative", -0.050, 0.005, cfg={**base_cfg, "spatial_resolution_deg": 1.00}),
        paired_se_override=0.006,
    )
    assert c_rev.conclusion_category == ComparisonCategory.DIRECTIONAL_REVERSAL
    assert ConclusionFlipType.DIRECTION_REVERSAL in c_rev.conclusion_flips

    # 5. Emergent & condition-specific finding from near-null baseline
    null_base = _nf("REP_0", "baseline", 0.003, 0.005, p_val=0.55, sig=False, cfg=base_cfg)
    cond_cfg = {**base_cfg, "seasonal_selections": ["JJAS"], "temporal_windows": [{"start_date": "2022-06-01", "end_date": "2022-09-30"}]}
    c_em = eng.compare(
        null_base,
        _nf("REP_EM", "alternative", 0.045, 0.006, p_val=1e-6, sig=True, cfg=cond_cfg),
        paired_se_override=0.006,
    )
    assert c_em.conclusion_category == ComparisonCategory.DIFFERENTLY_EXPLAINED
    assert ConclusionFlipType.EMERGENT_FINDING in c_em.conclusion_flips
    assert ConclusionFlipType.CONDITION_SPECIFIC in c_em.conclusion_flips

    # 6. Inconclusive — NEVER coerced into STABLE or UNSTABLE
    c_inc = eng.compare(
        base,
        _nf("REP_I", "alternative", 0.055, 0.025, cfg={**base_cfg, "temporal_aggregation": "weekly"}),
        paired_se_override=0.025,
    )
    assert c_inc.conclusion_category == ComparisonCategory.INCONCLUSIVE
    assert c_inc.approved_stability_status == "INCONCLUSIVE"

    # 7. Missing result — NEVER treated as stable
    c_miss = eng.compare(
        base,
        _nf("REP_M", "alternative", None, None, is_valid=False, cfg={**base_cfg, "sampling_density": 0.50}),
    )
    assert c_miss.is_valid_comparison is False
    assert c_miss.eligibility == "MISSING_DATA"
    assert c_miss.conclusion_category == ComparisonCategory.MISSING_OR_INELIGIBLE

    # 8. Incompatible configurations (research question, variable, method, bounding box)
    assert eng.compare(base, _nf("REP_Q", "alternative", 0.060, 0.004, rq="Unrelated chlorophyll question", cfg=base_cfg)).eligibility == "INELIGIBLE_RESEARCH_QUESTION"
    assert eng.compare(base, _nf("REP_V", "alternative", 0.060, 0.004, variables=["sss"], cfg=base_cfg)).eligibility == "INELIGIBLE_VARIABLE"
    assert eng.compare(base, _nf("REP_MT", "alternative", 0.060, 0.004, method="theil_sen", cfg=base_cfg)).eligibility == "INELIGIBLE_METHOD"
    diff_bbox_cfg = {**base_cfg, "bounding_box": {"lat_min": 7.0, "lat_max": 13.0, "lon_min": 82.0, "lon_max": 88.0}}
    assert eng.compare(base, _nf("REP_BB", "alternative", 0.060, 0.004, cfg=diff_bbox_cfg)).eligibility == "INELIGIBLE_DOMAIN"


def test_multidimensional_source_interaction_unattributed_and_profile_consistency():
    """Phases 4 & 6: Verify source-removal non-causal attribution, 2D interaction detection, unattributed instability, and profile consistency."""
    eng = FindingComparisonEngine(prot_threshold=0.010)
    base_cfg = {
        "spatial_resolution_deg": 0.25,
        "temporal_aggregation": "daily",
        "sampling_density": 1.0,
        "depth_scope": "satellite_surface",
        "included_sources": ["noaa_oisst", "argo_bob"],
        "excluded_sources": [],
        "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
    }
    base = _nf("REP_0", "baseline", 0.050, 0.002, cfg=base_cfg)

    # 1. Source-removal dependency uses strictly associative, non-causal language
    a_loo = _nf(
        "REP_LOO",
        "alternative",
        0.015,
        0.004,
        cfg={**base_cfg, "included_sources": ["noaa_oisst"], "excluded_sources": ["argo_bob"]},
    )
    a_sp = _nf("REP_SP", "alternative", 0.051, 0.002, cfg={**base_cfg, "spatial_resolution_deg": 0.50})
    a_tm = _nf("REP_TM", "alternative", 0.049, 0.002, cfg={**base_cfg, "temporal_aggregation": "monthly"}, n=60)
    # 2D interaction: 1D spatial (+0.001) and 1D monthly (-0.001) are STABLE, joint 2D drops by -0.032!
    a_2d = _nf(
        "REP_2D",
        "alternative",
        0.018,
        0.003,
        cfg={**base_cfg, "spatial_resolution_deg": 0.50, "temporal_aggregation": "monthly"},
        n=60,
    )

    c_loo = eng.compare(base, a_loo, paired_se_override=0.005)
    c_sp = eng.compare(base, a_sp, paired_se_override=0.002)
    c_tm = eng.compare(base, a_tm, paired_se_override=0.002)
    c_2d = eng.compare(base, a_2d, paired_se_override=0.004)

    profile = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_LOO": a_loo, "REP_SP": a_sp, "REP_TM": a_tm, "REP_2D": a_2d},
        comparisons=[c_loo, c_sp, c_tm, c_2d],
    )

    assert profile.interaction_detected is True
    assert len(profile.attribution.interaction_attributions) == 1
    assert profile.attribution.interaction_attributions[0].emergent_instability is True
    assert "source_dependency" in profile.attribution.dimension_evidence
    src_stmt = profile.attribution.dimension_evidence["source_dependency"].association_statement.lower()
    assert "associated with" in src_stmt
    assert "non-causal" in src_stmt
    assert "caused by" not in src_stmt

    # Untested depth and observation subsets stay NOT_ASSESSED
    assert profile.dimension_profiles["depth"].rating == "NOT_ASSESSED"
    assert profile.dimension_profiles["observation_subset"].rating == "NOT_ASSESSED"
    assert profile.dimension_profiles["source_dependency"].rating == "LOW"
    assert profile.overall_finding_status == "UNAVAILABLE" or profile.overall_finding_status == "UNSTABLE"
    assert profile.overall_finding_status == "UNSTABLE"
    assert "Depth Stability: NOT_ASSESSED" in profile.rendered_summary

    # Missing comparison must NEVER let overall_finding_status claim STABLE
    a_miss = _nf("REP_MISS", "alternative", None, None, is_valid=False, cfg={**base_cfg, "sampling_density": 0.50})
    c_miss = eng.compare(base, a_miss)
    prof_with_miss = build_multidimensional_stability_profile(
        baseline=base,
        alternatives_by_rep={"REP_SP": a_sp, "REP_MISS": a_miss},
        comparisons=[c_sp, c_miss],
    )
    assert prof_with_miss.failed_or_ineligible_count == 1
    assert prof_with_miss.overall_finding_status == "UNAVAILABLE"
    assert prof_with_miss.dimension_profiles["sampling_density"].rating == "UNAVAILABLE"
    assert "not evidence of stability" in prof_with_miss.dimension_profiles["sampling_density"].notes
    assert "failed or were ineligible" in prof_with_miss.overall_status_explanation
    assert "not a scientific conclusion" in prof_with_miss.overall_status_explanation

    # Unattributed instability when alternative configuration difference is unrecorded
    a_unattr = _nf("REP_UNK", "alternative", 0.010, 0.004, cfg=base_cfg)
    c_unattr = eng.compare(base, a_unattr, paired_se_override=0.005)
    att_unattr = InstabilityAttributionEngine().attribute(
        baseline=base,
        alternatives_by_rep={"REP_UNK": a_unattr},
        comparisons=[c_unattr],
    )
    assert att_unattr.attribution_mode == "unattributed"
    assert att_unattr.unattributed_rep_ids == ["REP_UNK"]


def test_synthetic_ground_truth_benchmark_evaluation():
    """Phase 7: Evaluate synthetic stability accuracy, sensitivity, false-stable rate, attribution F1, interaction rate."""
    ev = evaluate_stability_detection_benchmarks()
    assert ev.n_scenarios == 6
    assert all(s.passed for s in ev.scenarios), [s for s in ev.scenarios if not s.passed]
    assert ev.stability_classification_accuracy == 1.0
    assert ev.instability_detection_sensitivity == 1.0
    assert ev.false_stable_rate == 0.0
    assert ev.false_instability_rate == 0.0
    assert ev.attribution_precision == 1.0
    assert ev.attribution_recall == 1.0
    assert ev.interaction_detection_rate == 1.0


@pytest.mark.real_noaa
def test_real_cached_noaa_oisst_stability_profile_api(tmp_path: Path, monkeypatch):
    """Phases 6, 7, 8: End-to-end controlled NOAA 2023-2024 run -> GET stability-profile & benchmark endpoints."""
    cache_dir = REPO_ROOT / "data" / "cache"
    required_dates = ("20230101", "20241231")
    if not (cache_dir / "cache_manifest.json").exists() or not all(
        (cache_dir / f"oisst_bob_{day}.nc").exists() for day in required_dates
    ):
        pytest.skip("Real cached NOAA 2023-2024 archive not present.")

    before_hashes = _snapshot_hashes()

    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "stab_api.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "stab_art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "stab_data"))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", "stab-key:tenant_stab:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "stab-key"}

    with TestClient(create_app()) as client:
        # 1. Check synthetic benchmark evaluation endpoint
        b_eval = client.get("/api/v1/investigations/benchmarks/stability-evaluation", headers=headers)
        assert b_eval.status_code == 200, b_eval.text
        assert b_eval.json()["stability_classification_accuracy"] == 1.0
        assert b_eval.json()["false_stable_rate"] == 0.0

        # 2. Register 2023-2024 NOAA baseline + 1D spatial + 1D weekly + 1D sampling + 2D interaction candidate
        b_resp = client.post(
            "/api/v1/evidence/investigations/baseline",
            headers=headers,
            json={
                "name": "2023-2024 BoB Stability Baseline",
                "research_question": "Does 2023-2024 BoB warming remain stable across scales and sampling?",
                "start_date": "2023-01-01",
                "end_date": "2024-12-31",
                "config_id": "cfg_stab_base",
                "is_synthetic": False,
            },
        )
        assert b_resp.status_code == 201, b_resp.text
        base_spec = EvidenceConfigSpec(**b_resp.json()["config"])

        sp, tm, sm = SpatialRepresentationGenerator(), TemporalRepresentationGenerator(), SamplingRepresentationGenerator()
        alt_defs = [
            sp.build_config(base_spec, grid_resolution_deg=0.50).model_copy(update={"config_id": "cfg_stab_050", "name": "0.50d Daily"}),
            tm.build_config(base_spec, aggregation="weekly").model_copy(update={"config_id": "cfg_stab_wk", "name": "0.25d Weekly"}),
            sm.build_config(base_spec, sampling_density=0.50, sampling_strategy="stratified_observation", sampling_seed=42).model_copy(
                update={"config_id": "cfg_stab_s50", "name": "0.25d Sampled 50%"}
            ),
            tm.build_config(sp.build_config(base_spec, grid_resolution_deg=0.50), aggregation="weekly").model_copy(
                update={"config_id": "cfg_stab_2d", "name": "0.50d Weekly"}
            ),
        ]
        for acfg in alt_defs:
            r = client.post(
                "/api/v1/evidence/configurations",
                headers=headers,
                json={"config": acfg.model_dump(), "parent_baseline_id": "cfg_stab_base", "role": "alternative", "is_synthetic": False},
            )
            assert r.status_code == 201, r.text

        inv_resp = client.post(
            "/api/v1/investigations",
            headers=headers,
            json={
                "name": "Real 2023-2024 Stability Profile Run",
                "baseline_config_id": "cfg_stab_base",
                "alternative_config_ids": ["cfg_stab_050", "cfg_stab_wk", "cfg_stab_s50", "cfg_stab_2d"],
                "execution_mode": "parallel",
                "max_workers": 2,
                "analysis_spec": {"bootstrap_replications": 40, "evaluate_seasonal_diagnostic": False},
                "global_seed": 42,
                "use_fast_synthetic": False,
                "run_sync": False,
            },
        )
        assert inv_resp.status_code == 202, inv_resp.text
        inv_id = inv_resp.json()["investigation_id"]

        detail = None
        # Cold real-archive runs can exceed 30 s on shared machines; keep a bounded
        # but realistic budget while still requiring terminal COMPLETED status.
        for _ in range(600):
            p = client.get(f"/api/v1/investigations/{inv_id}", headers=headers)
            assert p.status_code == 200
            detail = p.json()
            if detail["status"] in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
                break
            time.sleep(0.25)
        assert detail is not None and detail["status"] == "COMPLETED", detail

        # 3. Fetch multidimensional stability profile
        prof_resp = client.get(f"/api/v1/investigations/{inv_id}/stability-profile", headers=headers)
        assert prof_resp.status_code == 200, prof_resp.text
        prof = prof_resp.json()
        assert prof["tested_configurations_count"] == 4
        assert prof["valid_comparisons_count"] == 4
        assert prof["failed_or_ineligible_count"] == 0
        assert prof["dimension_profiles"]["depth"]["rating"] == "NOT_ASSESSED"
        assert prof["dimension_profiles"]["source_dependency"]["rating"] == "NOT_ASSESSED"
        assert prof["dimension_profiles"]["spatial_scale"]["rating"] in ("HIGH", "MEDIUM", "LOW", "INCONCLUSIVE")
        assert prof["rsi_result"] is not None
        assert len(prof["scope_limitations"]) >= 2
        assert any("CALIBRATION_NOT_ACCEPTED" in lim for lim in prof["scope_limitations"])
        assert "Depth Stability: NOT_ASSESSED" in prof["rendered_summary"]

    exp_routes.reset_orchestration_service()
    assert _snapshot_hashes() == before_hashes


def test_one_at_a_time_changes_disclose_that_joint_changes_were_not_tested():
    """Synthetic Case C: stable single changes do not rule out a joint effect."""
    eng = FindingComparisonEngine(prot_threshold=0.010)
    base = _nf("REP_0", "baseline", 0.050, 0.002)
    cfg = base.evidence_configuration
    alternatives = {
        "REP_SP": _nf("REP_SP", "alternative", 0.051, 0.002, cfg={**cfg, "spatial_resolution_deg": 0.50}),
        "REP_SA": _nf("REP_SA", "alternative", 0.049, 0.002, cfg={**cfg, "sampling_density": 0.5}),
        "REP_BOTH": _nf(
            "REP_BOTH", "alternative", 0.050, 0.002,
            cfg={**cfg, "spatial_resolution_deg": 0.50, "sampling_density": 0.5},
        ),
    }

    def statement(rep_ids):
        chosen = {r: alternatives[r] for r in rep_ids}
        return InstabilityAttributionEngine().attribute(
            baseline=base,
            alternatives_by_rep=chosen,
            comparisons=[eng.compare(base, a, paired_se_override=0.002) for a in chosen.values()],
        ).overall_statement

    disclosure = "changing them together cannot be ruled out"
    assert disclosure in statement(["REP_SP", "REP_SA"])
    assert disclosure not in statement(["REP_SP"])
    assert disclosure not in statement(["REP_SP", "REP_SA", "REP_BOTH"])


def test_sig_loss_not_triggered_for_identical_series():
    """
    SIG-LOSS regression: SIGNIFICANCE_LOSS must NOT be triggered when two
    series are identical (delta ≈ 0).  Random bootstrap noise can cause the
    significance p-values to straddle the threshold even when the effect is
    unchanged, producing a spurious SIGNIFICANCE_LOSS event.
    """
    from oceanx.oceanx_engine.stability.comparator import ConclusionChangeDetector, ConclusionFlipType
    from oceanx.oceanx_engine.analysis.contracts import StabilityStatus

    eng = ConclusionChangeDetector()
    # Use the module-level _nf helper to construct valid NormalizedFindings.
    base = _nf("REP_0", "baseline", 0.08, 0.025, p_val=0.001, sig=True)
    alt  = _nf("REP_ALT", "alternative", 0.08, 0.027, p_val=0.06, sig=False)

    _cat, flips, _ = eng.detect(
        baseline=base,
        alternative=alt,
        approved_status=StabilityStatus.STABLE,
        delta=0.0,  # Identical series → delta = 0
        paired_ci_95=(-0.005, 0.005),
        tost_equivalent=True,
    )

    # SIG-LOSS must NOT be triggered for delta = 0
    assert ConclusionFlipType.SIGNIFICANCE_LOSS not in flips, (
        "SIG-LOSS triggered for identical series (delta=0); this is a spurious numerical artefact."
    )


def test_sig_loss_still_triggered_for_genuine_weakening():
    """
    SIG-LOSS regression: SIGNIFICANCE_LOSS MUST still be triggered when the
    finding genuinely weakens (|delta| is non-trivial).
    """
    from oceanx.oceanx_engine.stability.comparator import ConclusionChangeDetector, ConclusionFlipType
    from oceanx.oceanx_engine.analysis.contracts import StabilityStatus

    eng = ConclusionChangeDetector()
    base = _nf("REP_0", "baseline", 0.06, 0.015, p_val=0.002, sig=True)
    alt  = _nf("REP_ALT", "alternative", 0.025, 0.018, p_val=0.16, sig=False)

    _cat, flips, _ = eng.detect(
        baseline=base,
        alternative=alt,
        approved_status=StabilityStatus.UNSTABLE,
        delta=-0.035,  # Non-trivial delta
        paired_ci_95=(-0.07, -0.001),
        tost_equivalent=False,
    )

    # SIG-LOSS MUST still be triggered for genuine weakening
    assert ConclusionFlipType.SIGNIFICANCE_LOSS in flips, (
        "SIG-LOSS should be triggered for genuine weakening (|delta| > noise_floor)."
    )
