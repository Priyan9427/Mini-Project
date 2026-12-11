"""
Tests for OceanX Scientific Stability Report Generator and Markdown Export.
"""

from pathlib import Path
import json
import pytest
from fastapi.testclient import TestClient

from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification, LifecycleState
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset
from oceanx.reporting.stability_report import StabilityReportGenerator
from oceanx.api.main import app
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.services.orchestration_service import OrchestrationService


def test_stability_report_generator_content(tmp_path: Path):
    """
    Verify that StabilityReportGenerator produces all required sections A through H
    and renders proper Markdown and structured JSON.
    """
    db_file = tmp_path / "test_report.db"
    art_dir = tmp_path / "art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20, prot_threshold=0.010)
    manifest = build_experiment_manifest(
        name="Bay of Bengal Pilot Experiment",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )
    ds = create_synthetic_oisst_dataset(num_days=180)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    res = runner.run_experiment(manifest, ds)

    # Instantiate generator with the raw execution result dict
    res_dict = res.model_dump()
    with db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM provenance_records WHERE experiment_id = ?;", (res.summary.experiment_id,))
        row = cursor.fetchone()
        prov_dict = json.loads(row["provenance_json"]) if row else {}

    generator = StabilityReportGenerator(res_dict, provenance_data=prov_dict)

    # 1. Test JSON Report
    json_report = generator.generate_json_report()
    assert "section_a_executive_summary" in json_report
    assert "section_b_study_definition" in json_report
    assert "section_c_baseline_representation" in json_report
    assert "section_d_cross_representation_matrix" in json_report
    assert "section_e_tost_assessment" in json_report
    assert "section_f_attribution_analysis" in json_report
    assert "section_g_caveats_and_boundaries" in json_report
    assert "section_h_provenance_ledger" in json_report
    assert any(
        "CALIBRATION_NOT_ACCEPTED" in caveat
        for caveat in json_report["section_g_caveats_and_boundaries"]
    )

    assert len(json_report["section_d_cross_representation_matrix"]) == 5
    assert json_report["section_b_study_definition"]["dataset"] == "NOAA OISST v2.1 AVHRR-only Daily"

    # 2. Test Markdown Report
    md_report = generator.generate_markdown_report()
    assert "# OceanX Scientific Stability Report" in md_report
    assert "## Section A: Executive Summary & Scientific Statement" in md_report
    assert "## Section B: Study Definition & Spatiotemporal Domain" in md_report
    assert "## Section C: Baseline Representation & Findings" in md_report
    assert "## Section D: Cross-Representation Comparison Matrix" in md_report
    assert "## Section E: Two One-Sided Test (TOST) Equivalence Assessment" in md_report
    assert "## Section F: Dimension Attribution Analysis" in md_report
    assert "## Section G: Methodological Caveats & Research Scope Boundaries" in md_report
    assert "## Section H: Provenance, Canonical Hashes & Reproducibility Ledger" in md_report
    assert "CALIBRATION_NOT_ACCEPTED" in md_report

    # Check for presence of all representations in the table
    for rep in ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]:
        assert rep in md_report


def test_export_markdown_api_endpoint(tmp_path: Path):
    """
    Verify that GET /api/v1/experiments/{id}/export?format=markdown returns 200 with text/markdown.
    """
    db_file = tmp_path / "test_api_export.db"
    art_dir = tmp_path / "art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(name="API Export Test", start_date="2021-01-01", end_date="2021-06-30", analysis_spec=spec)
    ds = create_synthetic_oisst_dataset(num_days=180)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha")
    res = runner.run_experiment(manifest, ds)
    exp_id = res.summary.experiment_id

    service = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    app.dependency_overrides[get_orchestration_service] = lambda: service

    auth_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    try:
        client = TestClient(app)
        # Test markdown format
        resp_md = client.get(f"/api/v1/experiments/{exp_id}/export?format=markdown", headers=auth_headers)
        assert resp_md.status_code == 200
        assert "text/markdown" in resp_md.headers["content-type"]
        assert "## Section A: Executive Summary" in resp_md.text

        # Test md format alias
        resp_alias = client.get(f"/api/v1/experiments/{exp_id}/export?format=md", headers=auth_headers)
        assert resp_alias.status_code == 200
        assert "text/markdown" in resp_alias.headers["content-type"]

        # Test invalid format is still rejected with 422
        resp_invalid = client.get(f"/api/v1/experiments/{exp_id}/export?format=xml", headers=auth_headers)
        assert resp_invalid.status_code == 422
    finally:
        app.dependency_overrides.clear()


def _make_realistic_synthetic_dataset(start_date: str = "2021-01-01", num_days: int = 380):
    """Build a non-constant OISST-compatible dataset with realistic warming, seasonal cycle, and AR(1) noise."""
    import numpy as np

    ds = create_synthetic_oisst_dataset(start_date=start_date, num_days=num_days)
    rng = np.random.default_rng(seed=101)
    t_years = np.arange(num_days, dtype=np.float64) / 365.25
    noise = np.zeros(num_days, dtype=np.float64)
    eps = rng.normal(0.0, 0.12, size=num_days)
    for idx in range(1, num_days):
        noise[idx] = 0.65 * noise[idx - 1] + eps[idx]
    signal = 0.08 * t_years + 0.72 * np.cos(2.0 * np.pi * t_years - 2.8) + noise
    sst = ds["sst"].values.astype(np.float64)
    sst = sst + signal[:, None, None, None]
    ds["sst"] = (ds["sst"].dims, sst.astype(np.float32), ds["sst"].attrs)
    return ds


def test_stability_report_generator_api_export_schema_populated(tmp_path: Path):
    """
    Regression test for CRIT-01 & HIGH-01:
    Verifies StabilityReportGenerator consumes OrchestrationService.export_experiment()
    (flat RepresentationDetailResponse & ComparisonDetailResponse payloads) and populates
    non-zero baseline/alternative trends, SEs, amplitudes, sample counts, and effective TOST SEs
    without silently defaulting valid values to zero or fabricating 1.5 * paired_se.
    """
    db_file = tmp_path / "test_api_schema_report.db"
    art_dir = tmp_path / "art_schema"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=25,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        name="API Export Realistic Test",
        start_date="2021-01-01",
        end_date="2022-01-15",
        analysis_spec=spec,
    )
    ds = _make_realistic_synthetic_dataset(start_date="2021-01-01", num_days=380)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha")
    res = runner.run_experiment(manifest, ds)
    exp_id = res.summary.experiment_id

    service = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    pkg = service.export_experiment(exp_id, tenant_id="tenant_alpha", export_format="json")

    gen = StabilityReportGenerator(pkg)
    json_rep = gen.generate_json_report()
    md_rep = gen.generate_markdown_report()

    api_rep0 = pkg["experiment"]["representations"]["REP_0"]
    sec_c = json_rep["section_c_baseline_representation"]
    assert api_rep0["regional_trend"] is not None
    assert sec_c["trend"] == pytest.approx(api_rep0["regional_trend"], rel=1e-12)
    assert sec_c["hac_se"] == pytest.approx(api_rep0["hac_se"], rel=1e-12)
    assert sec_c["amplitude"] == pytest.approx(api_rep0["seasonal_amplitude"], rel=1e-12)
    assert sec_c["n_observations"] == api_rep0["n_observations"] == 380
    assert sec_c["rmse"] == pytest.approx(api_rep0["rmse"], rel=1e-12)
    assert sec_c["r_squared"] == pytest.approx(api_rep0["r_squared"], rel=1e-12)
    assert f"{api_rep0['regional_trend']:+.6f}" in md_rep
    assert f"{api_rep0['hac_se']:.6f}" in md_rep
    assert f"`{api_rep0['n_observations']}` timestamps" in md_rep

    # Matrix rows must reflect actual API representation metrics and TOST effective SE
    matrix_by_id = {row["rep_id"]: row for row in json_rep["section_d_cross_representation_matrix"]}
    assert matrix_by_id["REP_0"]["name"] == "Baseline Daily 0.25°"
    assert matrix_by_id["REP_1"]["name"] == "Aggregated Weekly 0.25°"
    for rep_id in ("REP_1", "REP_2", "REP_3", "REP_4"):
        api_r = pkg["experiment"]["representations"][rep_id]
        api_c = pkg["experiment"]["comparisons"][f"REP_0_vs_{rep_id}"]
        m_row = matrix_by_id[rep_id]
        assert m_row["trend"] == pytest.approx(api_r["regional_trend"], rel=1e-12)
        assert m_row["hac_se"] == pytest.approx(api_r["hac_se"], rel=1e-12)
        assert m_row["effective_se"] == pytest.approx(api_c["tost_result"]["se"], rel=1e-12)
        assert m_row["se_method"] == api_c["tost_result"]["se_method"]
        assert m_row["paired_se"] == pytest.approx(api_c["paired_se"], rel=1e-12)

    # Cross-cadence comparison in Section E must preserve independent SE distinctly from paired_se
    tost_by_id = {c["comparison_id"]: c for c in json_rep["section_e_tost_assessment"]["comparisons"]}
    rep1_api = pkg["experiment"]["comparisons"]["REP_0_vs_REP_1"]
    rep1_sec_e = tost_by_id["REP_0_vs_REP_1"]
    assert rep1_sec_e["se_method"] == "independent"
    assert rep1_sec_e["effective_se"] == pytest.approx(rep1_api["tost_result"]["se"], rel=1e-12)
    assert rep1_sec_e["independent_se"] == pytest.approx(rep1_api["independent_se_diff"], rel=1e-12)
    assert rep1_sec_e["covariance_reduction_pct"] is None
    assert "N/A (independent SE)" in md_rep

    # Provenance & metadata must match exported package (not hardcoded defaults like 50 bootstraps)
    sec_h = json_rep["section_h_provenance_ledger"]
    assert sec_h["specification_hash"] == pkg["provenance"]["canonical_sha256"]
    assert sec_h["random_seed"] == 42
    assert "Bootstrap Replications ($B$)** | `25`" in md_rep


def test_stability_report_never_zeros_missing_or_fabricates_independent_se():
    """
    Regression test for CRIT-01:
    Missing metrics stay None in JSON and render as 'Not available' in Markdown (never 0.0).
    Missing independent_se_diff must stay None rather than fabricating paired_se * 1.5.
    """
    payload = {
        "experiment": {
            "experiment_id": "exp-missing-check",
            "manifest_hash": "a" * 64,
            "summary": {
                "experiment_id": "exp-missing-check",
                "name": "Missing Value Safety Test",
                "status": "PARTIAL_FAILURE",
                "overall_stability": "INCONCLUSIVE",
                "global_seed": 42,
            },
            "representations": {
                "REP_0": {
                    "rep_id": "REP_0",
                    "name": "Baseline Daily 0.25°",
                    "status": "FAILED",
                    "temporal_resolution": "daily",
                    "spatial_resolution": 0.25,
                    "regional_trend": None,
                    "hac_se": None,
                    "seasonal_amplitude": None,
                    "seasonal_phase_rad": None,
                    "n_observations": None,
                    "rmse": None,
                    "r_squared": None,
                },
                "REP_1": {
                    "rep_id": "REP_1",
                    "name": "Weekly Aggregated 0.25°",
                    "status": "SUCCESS",
                    "temporal_resolution": "weekly",
                    "spatial_resolution": 0.25,
                    "regional_trend": 0.055,
                    "hac_se": 0.021,
                    "seasonal_amplitude": 0.72,
                    "n_observations": 52,
                },
            },
            "comparisons": {
                "REP_0_vs_REP_3": {
                    "comparison_id": "REP_0_vs_REP_3",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_3",
                    "changed_dimension": "spatial_resolution",
                    "status": "SUCCESS",
                    "delta_trend": 0.001,
                    "paired_se": 0.002,
                    "effective_se": 0.002,
                    "se_method": "paired",
                    "independent_se_diff": None,
                    "tost_p_value": 0.0001,
                    "stability_status": "STABLE",
                    "is_directional_reversal": False,
                    "tost_result": {
                        "delta_trend": 0.001,
                        "prot_threshold": 0.010,
                        "se": 0.002,
                        "se_method": "paired",
                        "tost_p_value": 0.0001,
                        "is_equivalent": True,
                        "ci_90_lower": -0.00229,
                        "ci_90_upper": 0.00429,
                        "ci_95_lower": -0.00292,
                        "ci_95_upper": 0.00492,
                    },
                },
                "REP_0_vs_REP_1": {
                    "comparison_id": "REP_0_vs_REP_1",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_1",
                    "changed_dimension": "temporal_resolution",
                    "status": "FAILED",
                    "delta_trend": None,
                    "paired_se": None,
                    "tost_p_value": None,
                    "stability_status": None,
                    "is_directional_reversal": False,
                },
            },
        },
        "provenance": {},
    }

    gen = StabilityReportGenerator(payload)
    json_rep = gen.generate_json_report()
    md_rep = gen.generate_markdown_report()

    base = json_rep["section_c_baseline_representation"]
    assert base["trend"] is None
    assert base["hac_se"] is None
    assert base["amplitude"] is None
    assert base["n_observations"] is None
    assert base["ci_95_lower"] is None
    assert "`+0.000000 °C/year`" not in md_rep
    assert "`0` timestamps" not in md_rep
    assert "Not available" in md_rep

    tost_map = {c["comparison_id"]: c for c in json_rep["section_e_tost_assessment"]["comparisons"]}
    # Must NEVER fabricate paired_se * 1.5 (0.003) when independent_se_diff is None
    assert tost_map["REP_0_vs_REP_3"]["independent_se"] is None
    assert tost_map["REP_0_vs_REP_3"]["covariance_reduction_pct"] is None
    assert tost_map["REP_0_vs_REP_1"]["delta_trend"] is None

    # Failed attribution dimension (temporal failed, spatial valid) must remain None, not 0.0
    attr = json_rep["section_f_attribution_analysis"]
    assert attr["temporal_impact"] is None
    assert attr["spatial_impact"] == pytest.approx(0.001, rel=1e-12)
    assert attr["dominant_dimension"] == "spatial_coarsening"


def test_stability_report_attribution_matches_authoritative_engine_exact():
    """
    Regression test for CRIT-01 Attribution Alignment:
    When temporal impact is 1.10x spatial impact (between engine threshold 1.05 and legacy report
    bug threshold 1.50), StabilityReportGenerator must agree with compute_multidimensional_attribution()
    ('temporal_aggregation', never 'BALANCED / CO-EQUAL').
    """
    from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
    from oceanx.oceanx_engine.analysis.contracts import StabilityClassificationResult, StabilityStatus

    # Temporal mean = 0.0110, Spatial mean = 0.0100 -> ratio = 1.10 (> 1.05, < 1.50)
    stab_inputs = {
        "REP_1": StabilityClassificationResult(
            baseline_id="REP_0",
            alternative_id="REP_1",
            delta_trend=0.0110,
            prot_threshold=0.010,
            status=StabilityStatus.INCONCLUSIVE,
            paired_ci_90=(-0.05, 0.072),
            paired_ci_95=(-0.06, 0.082),
            tost_p_value=0.45,
            is_directional_reversal=False,
            justification="Temporal inconclusive",
        ),
        "REP_3": StabilityClassificationResult(
            baseline_id="REP_0",
            alternative_id="REP_3",
            delta_trend=0.0100,
            prot_threshold=0.010,
            status=StabilityStatus.INCONCLUSIVE,
            paired_ci_90=(0.005, 0.015),
            paired_ci_95=(0.004, 0.016),
            tost_p_value=0.50,
            is_directional_reversal=False,
            justification="Spatial inconclusive",
        ),
    }

    expected_attr = compute_multidimensional_attribution(stab_inputs)
    assert expected_attr.dominant_dimension == "temporal_aggregation"

    # Build API-shape payload WITHOUT multidimensional_attribution pre-supplied so report computes it
    pkg = {
        "experiment": {
            "experiment_id": "exp-attr-sync",
            "manifest_hash": "b" * 64,
            "summary": {
                "experiment_id": "exp-attr-sync",
                "name": "Attribution Threshold Sync Test",
                "status": "COMPLETED",
                "overall_stability": "INCONCLUSIVE",
                "global_seed": 42,
            },
            "representations": {},
            "comparisons": {
                "REP_0_vs_REP_1": {
                    "comparison_id": "REP_0_vs_REP_1",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_1",
                    "changed_dimension": "temporal_resolution",
                    "status": "SUCCESS",
                    "delta_trend": 0.0110,
                    "paired_se": 0.015,
                    "effective_se": 0.037,
                    "se_method": "independent",
                    "tost_p_value": 0.45,
                    "stability_status": "INCONCLUSIVE",
                    "is_directional_reversal": False,
                    "paired_ci_90": [-0.05, 0.072],
                    "paired_ci_95": [-0.06, 0.082],
                },
                "REP_0_vs_REP_3": {
                    "comparison_id": "REP_0_vs_REP_3",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_3",
                    "changed_dimension": "spatial_resolution",
                    "status": "SUCCESS",
                    "delta_trend": 0.0100,
                    "paired_se": 0.003,
                    "effective_se": 0.003,
                    "se_method": "paired",
                    "tost_p_value": 0.50,
                    "stability_status": "INCONCLUSIVE",
                    "is_directional_reversal": False,
                    "paired_ci_90": [0.005, 0.015],
                    "paired_ci_95": [0.004, 0.016],
                },
            },
        },
        "provenance": {},
    }

    gen = StabilityReportGenerator(pkg)
    report_attr = gen.generate_json_report()["section_f_attribution_analysis"]
    md_report = gen.generate_markdown_report()

    assert report_attr["dominant_dimension"] == expected_attr.dominant_dimension == "temporal_aggregation"
    assert report_attr["temporal_impact"] == pytest.approx(expected_attr.temporal_impact, rel=1e-12)
    assert report_attr["spatial_impact"] == pytest.approx(expected_attr.spatial_impact, rel=1e-12)
    assert report_attr["weight_temporal"] == pytest.approx(expected_attr.weight_temporal, rel=1e-12)
    assert report_attr["weight_spatial"] == pytest.approx(expected_attr.weight_spatial, rel=1e-12)
    assert "temporal_aggregation" in md_report
    assert "BALANCED" not in md_report


def test_export_endpoints_consistency_effective_se_and_markdown_values(tmp_path: Path):
    """
    End-to-end API consistency check across /results, /export?format=json, /export?format=csv,
    and /export?format=markdown using an isolated tmp_path database (never touches production DB).
    """
    db_file = tmp_path / "test_export_consistency.db"
    art_dir = tmp_path / "art_export_consistency"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=20,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        name="Consistent API Export Check",
        start_date="2021-01-01",
        end_date="2022-01-15",
        analysis_spec=spec,
    )
    ds = _make_realistic_synthetic_dataset(start_date="2021-01-01", num_days=380)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha")
    res = runner.run_experiment(manifest, ds)
    exp_id = res.summary.experiment_id

    service = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    app.dependency_overrides[get_orchestration_service] = lambda: service
    auth_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}

    try:
        client = TestClient(app)
        res_json = client.get(f"/api/v1/experiments/{exp_id}/results", headers=auth_headers).json()
        comps_json = client.get(f"/api/v1/experiments/{exp_id}/comparisons", headers=auth_headers).json()
        exp_json = client.get(f"/api/v1/experiments/{exp_id}/export?format=json", headers=auth_headers).json()
        exp_csv = client.get(f"/api/v1/experiments/{exp_id}/export?format=csv", headers=auth_headers).text
        exp_md = client.get(f"/api/v1/experiments/{exp_id}/export?format=markdown", headers=auth_headers).text

        rep1_comp = res_json["comparisons"]["REP_0_vs_REP_1"]
        assert comps_json["REP_0_vs_REP_1"] == rep1_comp
        assert res_json["representations"]["REP_0"]["name"] == "Baseline Daily 0.25°"
        assert res_json["representations"]["REP_1"]["name"] == "Aggregated Weekly 0.25°"
        assert exp_json["experiment"]["representations"]["REP_0"]["name"] == "Baseline Daily 0.25°"
        assert "Baseline Daily 0.25°" in exp_md
        assert rep1_comp["se_method"] == "independent"
        assert rep1_comp["effective_se"] == pytest.approx(rep1_comp["tost_result"]["se"], rel=1e-12)
        assert rep1_comp["independent_se_diff"] == pytest.approx(rep1_comp["effective_se"], rel=1e-12)
        assert rep1_comp["paired_se"] != pytest.approx(rep1_comp["effective_se"], rel=1e-3)

        assert exp_json["experiment"]["comparisons"]["REP_0_vs_REP_1"]["effective_se"] == pytest.approx(
            rep1_comp["effective_se"], rel=1e-12
        )
        assert "effective_se,se_method,paired_se" in exp_csv
        assert f"{rep1_comp['effective_se']:.6f}" in exp_md
        assert "`independent`" in exp_md
        assert res_json["multidimensional_attribution"]["dominant_dimension"] in exp_md
    finally:
        app.dependency_overrides.clear()
