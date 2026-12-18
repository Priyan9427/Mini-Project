"""
Phase 3 Integration Tests: Multi-Dimension Manifest, Pipeline, Attribution, RSI, Replay, Cancellation & API.

All tests execute strictly against isolated tmp_path databases/artifact directories using synthetic data
or FastAPI TestClient mocks. Production DB and cached NOAA archives are never modified.
"""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import app
from oceanx.api.routes.experiments import reset_orchestration_service
from oceanx.oceanx_engine.analysis.method_b_contract import evaluate_method_b_applicability
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import verify_manifest_canonical_hash
from oceanx.reporting.stability_report import StabilityReportGenerator
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_multidim_manifest_and_legacy_hash_compatibility():
    """Legacy 5-rep manifest hashes identically while multi-dim selection includes all 3 dimensions."""
    m_legacy_1 = build_experiment_manifest(experiment_id="exp_legacy_1", name="Legacy Check")
    m_legacy_2 = ExperimentManifestModel.model_validate_json(m_legacy_1.model_dump_json())
    ok, _, computed = verify_manifest_canonical_hash(m_legacy_2, expected_hash=m_legacy_1.manifest_hash)
    assert ok is True
    assert computed == m_legacy_1.manifest_hash
    assert set(m_legacy_1.representations.keys()) == {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4"}

    # Configurable multi-dimension manifest with Spatial + Temporal + Sampling
    m_p3 = build_experiment_manifest(
        experiment_id="exp_p3_multi",
        name="Phase 3 Multidim Check",
        temporal_resolutions=["weekly", "monthly"],
        spatial_resolutions=[0.50, 1.00],
        sampling_densities=[0.75, 0.50, 0.25],
        sampling_strategy="stratified_observation",
        sampling_seed=77,
    )
    assert len(m_p3.representations) == 8
    assert len(m_p3.comparisons) == 7
    assert "REP_SAMP_75" in m_p3.representations
    assert "REP_SAMP_50" in m_p3.representations
    assert "REP_SAMP_25" in m_p3.representations
    assert m_p3.representations["REP_SAMP_50"].representation.sampling_seed == 77

    # Tampering sampling seed breaks manifest hash verification cleanly
    m_p3_reloaded = ExperimentManifestModel.model_validate_json(m_p3.model_dump_json())
    ok_p3, _, _ = verify_manifest_canonical_hash(m_p3_reloaded, expected_hash=m_p3.manifest_hash)
    assert ok_p3 is True
    m_p3_reloaded.representations["REP_SAMP_50"].representation.sampling_seed = 999
    bad_ok, _, _ = verify_manifest_canonical_hash(m_p3_reloaded, expected_hash=m_p3.manifest_hash)
    assert bad_ok is False


def test_method_b_rejects_sampling_density_and_routes_to_method_a():
    """Verify Method B remains strictly prohibited for sampling density comparisons."""
    m_p3 = build_experiment_manifest(
        experiment_id="exp_p3_method_b_check",
        temporal_resolutions=["weekly"],
        spatial_resolutions=[],
        sampling_densities=[0.50],
        sampling_seed=42,
    )
    eval_samp = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_SAMP_50",
        changed_dimension="sampling_density",
        base_evidence_cfg=m_p3.representations["REP_0"],
        alt_evidence_cfg=m_p3.representations["REP_SAMP_50"],
        se_choice_requested="method_b",
    )
    assert eval_samp.is_permitted is False
    assert eval_samp.selected_uncertainty_method == "independent"
    assert "identical_daily_observations" in eval_samp.clauses_failed


def test_multidim_pipeline_execution_attribution_rsi_replay_and_report(tmp_path: Path):
    """Run full 8-rep pipeline (Baseline + Spatial + Temporal + Sampling), verify replay, attribution, RSI, and report."""
    db_orig = ExperimentDatabase(db_path=tmp_path / "orig.db", artifact_dir=tmp_path / "art_orig")
    db_rep = ExperimentDatabase(db_path=tmp_path / "replay.db", artifact_dir=tmp_path / "art_replay")

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=20,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_p3_full_pipeline",
        name="Phase 3 Synthetic Multidim Pipeline",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
        temporal_resolutions=["weekly", "monthly"],
        spatial_resolutions=[0.50, 1.00],
        sampling_densities=[0.75, 0.50, 0.25],
        sampling_strategy="stratified_observation",
        sampling_seed=42,
    )
    ds = create_synthetic_oisst_dataset(num_days=181, start_date="2021-01-01")

    runner = ExperimentRunner(db=db_orig, artifact_dir=tmp_path / "art_orig", global_seed=42)
    res_orig = runner.run_experiment(manifest=manifest, baseline_ds=ds)

    assert res_orig.summary.lifecycle_state == LifecycleState.COMPLETED
    assert res_orig.summary.is_full_success is True
    assert len(res_orig.representations) == 8
    assert len(res_orig.comparisons) == 7

    # Sampling representations complete cleanly, prohibit Method B, and persist retention diagnostics
    for samp_id in ("REP_SAMP_75", "REP_SAMP_50", "REP_SAMP_25"):
        comp = res_orig.comparisons[f"REP_0_vs_{samp_id}"]
        assert comp.status == "SUCCESS"
        assert comp.uncertainty_method_selected == "paired"
        assert comp.method_b_evaluation is not None
        assert comp.method_b_evaluation.get("is_permitted") is False
        assert comp.attribution is not None
        assert comp.attribution.dimension == "sampling_density"
        rep_diag = res_orig.representations[samp_id].coverage_diagnostics
        assert rep_diag["sampling_seed"] == 42
        assert rep_diag["retained_observation_count"] < rep_diag["original_observation_count"]

    # Multidimensional attribution and RSI include all 3 dimensions
    assert res_orig.rsi is not None
    assert res_orig.rsi.valid_representations_count == 7
    assert res_orig.rsi.coverage_ratio == pytest.approx(1.0)
    assert res_orig.rsi.rsi_temporal is not None
    assert res_orig.rsi.rsi_spatial is not None
    assert res_orig.rsi.rsi_sampling is not None

    assert res_orig.multidimensional_attribution is not None
    assert res_orig.multidimensional_attribution.sampling_impact is not None
    w_sum = (
        (res_orig.multidimensional_attribution.weight_temporal or 0.0)
        + (res_orig.multidimensional_attribution.weight_spatial or 0.0)
        + (res_orig.multidimensional_attribution.weight_sampling or 0.0)
    )
    assert w_sum == pytest.approx(1.0, abs=1e-9)

    # Deterministic replay in clean isolated DB
    runner_replay = ExperimentRunner(db=db_rep, artifact_dir=tmp_path / "art_replay", global_seed=42)
    res_replay = runner_replay.run_experiment(manifest=manifest, baseline_ds=ds)
    assert res_replay.summary.is_full_success is True
    for rid in manifest.representations:
        assert res_orig.representations[rid].hac_inference.trend == pytest.approx(
            res_replay.representations[rid].hac_inference.trend, abs=1e-12
        )
    assert res_orig.rsi.rsi_sampling == pytest.approx(res_replay.rsi.rsi_sampling, abs=1e-12)

    # Report renders all 3 dimensions cleanly
    report_gen = StabilityReportGenerator(
        {
            "experiment_id": manifest.experiment_id,
            "summary": res_orig.summary.model_dump(mode="json"),
            "representations": {k: v.model_dump(mode="json") for k, v in res_orig.representations.items()},
            "comparisons": {k: v.model_dump(mode="json") for k, v in res_orig.comparisons.items()},
            "rsi": res_orig.rsi.model_dump(mode="json"),
            "multidimensional_attribution": res_orig.multidimensional_attribution.model_dump(mode="json"),
            "manifest": manifest.model_dump(mode="json"),
        }
    )
    md_out = report_gen.generate_markdown_report()
    assert "Sampling Density" in md_out
    assert "REP_SAMP_50" in md_out


def test_multidim_failed_alternative_isolation_and_cancellation(tmp_path: Path, monkeypatch):
    """Failure in a single sampling alternative must not corrupt completed spatial/temporal siblings."""
    import oceanx.oceanx_engine.orchestration.runner as runner_mod

    db = ExperimentDatabase(db_path=tmp_path / "isolated_fail.db", artifact_dir=tmp_path / "art")
    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=10, evaluate_seasonal_diagnostic=False)
    manifest = build_experiment_manifest(
        experiment_id="exp_p3_fail_iso",
        start_date="2021-01-01",
        end_date="2021-04-30",
        analysis_spec=spec,
        temporal_resolutions=["weekly"],
        spatial_resolutions=[0.50],
        sampling_densities=[0.75, 0.25],
    )
    ds = create_synthetic_oisst_dataset(num_days=120, start_date="2021-01-01")

    orig_build = runner_mod.build_representation

    def fail_samp25(baseline_ds, rep_id, study_period=None, **kwargs):
        if rep_id == "REP_SAMP_25":
            raise RuntimeError("Simulated sampling extraction failure")
        return orig_build(baseline_ds, rep_id=rep_id, study_period=study_period, **kwargs)

    monkeypatch.setattr(runner_mod, "build_representation", fail_samp25)
    res = ExperimentRunner(db=db, artifact_dir=tmp_path / "art").run_experiment(manifest=manifest, baseline_ds=ds)

    assert res.summary.lifecycle_state == LifecycleState.FAILED
    assert res.summary.is_partial_scientific_failure is True
    assert res.representations["REP_SAMP_25"].status == "FAILED"
    assert res.comparisons["REP_0_vs_REP_SAMP_25"].status == "FAILED"
    assert res.representations["REP_1"].status == "SUCCESS"
    assert res.representations["REP_3"].status == "SUCCESS"
    assert res.representations["REP_SAMP_75"].status == "SUCCESS"
    assert res.comparisons["REP_0_vs_REP_SAMP_75"].status == "SUCCESS"

    # Cooperative cancellation
    db_cancel = ExperimentDatabase(db_path=tmp_path / "cancel.db", artifact_dir=tmp_path / "art_cancel")
    calls = {"n": 0}

    def cancel_after_one():
        calls["n"] += 1
        return calls["n"] > 1

    res_cancel = ExperimentRunner(db=db_cancel, artifact_dir=tmp_path / "art_cancel").run_experiment(
        manifest=manifest,
        baseline_ds=ds,
        cancel_check=cancel_after_one,
    )
    assert res_cancel.summary.lifecycle_state == LifecycleState.CANCELLED


def test_spatial_pixel_below_coverage_threshold_completes_without_crash(tmp_path: Path):
    """Verify spatial_pixel 25% sampling handles <50% regional pixel coverage cleanly without AttributeError."""
    db = ExperimentDatabase(db_path=tmp_path / "low_cov.db", artifact_dir=tmp_path / "art_low")
    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=10,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_p3_low_cov",
        start_date="2021-01-01",
        end_date="2021-03-31",
        analysis_spec=spec,
        temporal_resolutions=[],
        spatial_resolutions=[],
        sampling_densities=[0.25],
        sampling_strategy="spatial_pixel",
        sampling_seed=42,
    )
    ds = create_synthetic_oisst_dataset(num_days=90, start_date="2021-01-01")
    res = ExperimentRunner(db=db, artifact_dir=tmp_path / "art_low", global_seed=42).run_experiment(
        manifest=manifest,
        baseline_ds=ds,
    )
    rep_25 = res.representations["REP_SAMP_25"]
    assert rep_25.status == "SUCCESS"
    assert rep_25.coverage_diagnostics["is_coverage_threshold_met"] is False
    assert rep_25.coverage_diagnostics["spatial_coverage"] < 0.50
    assert rep_25.coverage_diagnostics["pixel_union_spatial_coverage"] < 0.50
    assert "daily_spatial_coverage" in rep_25.coverage_diagnostics
    assert any("50.0%" in w for w in rep_25.warnings)
    assert rep_25.hac_inference is not None


def test_phase3_audit_discrepancy_diagnostics(tmp_path: Path):
    """Verify disambiguated daily vs union coverage, 1D PMBB support summary, RSI dimension-equal & attribution copy."""
    db = ExperimentDatabase(db_path=tmp_path / "diag.db", artifact_dir=tmp_path / "art_diag")
    spec = AnalysisSpecification(
        min_observations=10,
        bootstrap_replications=15,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_p3_diag_audit",
        start_date="2021-01-01",
        end_date="2021-04-30",
        analysis_spec=spec,
        temporal_resolutions=["weekly"],
        spatial_resolutions=[0.50],
        sampling_densities=[0.50, 0.25],
        sampling_strategy="stratified_observation",
        sampling_seed=42,
    )
    ds = create_synthetic_oisst_dataset(num_days=120, start_date="2021-01-01")
    res = ExperimentRunner(db=db, artifact_dir=tmp_path / "art_diag", global_seed=42).run_experiment(
        manifest=manifest,
        baseline_ds=ds,
    )

    rep_50 = res.representations["REP_SAMP_50"]
    assert rep_50.coverage_diagnostics["daily_spatial_coverage"] == pytest.approx(0.50, abs=0.02)
    assert rep_50.coverage_diagnostics["pixel_union_spatial_coverage"] >= 0.95
    assert rep_50.coverage_diagnostics["pixel_union_spatial_coverage"] > rep_50.coverage_diagnostics["daily_spatial_coverage"] + 0.40

    comp_50 = res.comparisons["REP_0_vs_REP_SAMP_50"]
    assert comp_50.paired_support_summary["paired_unit"] == "daily_regional_mean_series"
    assert comp_50.paired_support_summary["paired_timesteps"] == 120
    assert comp_50.paired_support_summary["shared_cell_day_observations"] > 0

    assert res.rsi is not None
    assert res.rsi.rsi_dimension_equal is not None
    assert res.rsi.dimension_weights_in_rsi["temporal_resolution"] == pytest.approx(0.25, abs=1e-6)
    assert res.rsi.dimension_weights_in_rsi["spatial_resolution"] == pytest.approx(0.25, abs=1e-6)
    assert res.rsi.dimension_weights_in_rsi["sampling_density"] == pytest.approx(0.50, abs=1e-6)

    assert res.multidimensional_attribution is not None
    assert "Point-estimate" in res.multidimensional_attribution.attribution_statement
    assert "Method A" in res.multidimensional_attribution.limitations


def test_api_phase3_capabilities_and_validation(tmp_path: Path, monkeypatch):
    """Verify Phase 3 REST endpoints expose supported capabilities and reject invalid selections with 422."""
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "api_p3.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "api_p3_art"))
    reset_orchestration_service()
    headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}

    with TestClient(app) as client:
        cap_resp = client.get("/api/v1/representations/capabilities", headers=headers)
        assert cap_resp.status_code == 200
        payload = cap_resp.json()
        dims = payload["dimensions"]
        assert dims["spatial_resolution"]["status"] == "SUPPORTED"
        assert dims["temporal_resolution"]["status"] == "SUPPORTED"
        assert dims["sampling_density"]["status"] == "SUPPORTED"
        assert dims["in_situ_argo"]["status"] == "UNSUPPORTED"
        # Canonical engine map is serialized verbatim and cannot drift.
        assert payload["canonical_dimensions"]["spatial_subdomain"] == "IMPLEMENTED_AND_EXECUTABLE"
        assert payload["canonical_dimensions"]["temporal_window"] == "IMPLEMENTED_AND_EXECUTABLE"
        assert payload["canonical_dimensions"]["depth_regime"] == "PARTIALLY_IMPLEMENTED"
        # source_composition promoted from SCHEMA_ONLY to PARTIALLY_IMPLEMENTED
        # (composition_pipeline module with independence checks and API routes operational)
        assert payload["canonical_dimensions"]["source_composition"] == "PARTIALLY_IMPLEMENTED"
        assert dims["source_composition"]["execution_capability"] == "PARTIALLY_IMPLEMENTED"
        assert dims["source_composition"]["status"] in ("SCHEMA_ONLY", "PARTIAL")
        assert dims["depth_regime"]["status"] == "PARTIAL"
        # O3: nested subdomains are executable in controlled investigations too.
        assert dims["spatial_subdomain"]["path_scope"] == "experiment_and_controlled_investigation"

        pres_resp = client.get("/api/v1/representations?include_sampling_presets=true", headers=headers)
        assert pres_resp.status_code == 200
        ids = {r["id"] for r in pres_resp.json()["representations"]}
        assert {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4", "REP_SAMP_75", "REP_SAMP_50", "REP_SAMP_25"} <= ids

        # Reject invalid empty alternative configuration
        bad_empty = client.post(
            "/api/v1/experiments",
            headers=headers,
            json={
                "name": "Invalid Empty Alts",
                "temporal_resolutions": [],
                "spatial_resolutions": [],
                "sampling_densities": [],
            },
        )
        assert bad_empty.status_code == 422

        # Reject incompatible 1.00° resolution on 1.5° domain
        bad_domain = client.post(
            "/api/v1/experiments",
            headers=headers,
            json={
                "name": "Invalid Spatial Grid",
                "lat_min": 5.0,
                "lat_max": 6.5,
                "lon_min": 80.0,
                "lon_max": 90.0,
                "spatial_resolutions": [1.00],
            },
        )
        assert bad_domain.status_code == 422

    reset_orchestration_service()
