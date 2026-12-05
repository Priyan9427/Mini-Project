"""
Unit and regression tests for Phase 7.4 Independent Multisource Ocean Evidence Validation.
Verifies candidate datasets documentation, research question definition, source-removal
stress test evaluations, vertical depth decoupling physics, and visual evidence artifacts.
"""

import json
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_PATH = REPO_ROOT / "docs" / "remediation" / "PHASE_7_4_MULTISOURCE_RESULTS.json"
FOREST_SVG_PATH = REPO_ROOT / "docs" / "remediation" / "evidence" / "phase7_4_multisource_forest_plot.svg"


@pytest.fixture(scope="module")
def results_data():
    """Load Phase 7.4 multisource results."""
    assert RESULTS_PATH.exists(), f"Results JSON missing at {RESULTS_PATH}"
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_candidate_datasets_completeness(results_data):
    """Verify all 5 candidate observing systems are fully evaluated and documented across all 10 criteria."""
    candidates = results_data["candidate_datasets"]
    assert len(candidates) == 5, f"Expected 5 candidate datasets, found {len(candidates)}"

    candidate_ids = {c["candidate_id"] for c in candidates}
    assert candidate_ids == {"SRC_A", "SRC_B", "SRC_C", "SRC_D", "SRC_E"}

    required_fields = [
        "candidate_id", "name", "physical_quantity", "instrument",
        "spatial_coverage", "temporal_resolution", "vertical_coverage",
        "units", "qc_flags", "missing_data", "licensing",
        "measurement_uncertainty", "selection_disposition"
    ]

    for cand in candidates:
        for field in required_fields:
            assert field in cand, f"Field '{field}' missing in candidate {cand['candidate_id']}"
            assert cand[field] is not None and str(cand[field]).strip() != ""


def test_research_question_definition(results_data):
    """Verify defensible oceanographic research question and parameters."""
    rq = results_data["research_question"]
    assert "Bay of Bengal" in rq["target_region"]
    assert rq["study_period"] == "2021-01-01 to 2025-12-31 (1,826 days)"
    assert "0.010" in rq["equivalence_margin"]
    assert "Method A" in rq["uncertainty_policy"]


def test_baseline_satellite_finding(results_data):
    """Verify baseline Source A NOAA OISST v2.1 metrics."""
    base = results_data["baseline_satellite_finding"]
    assert pytest.approx(base["trend_c_per_year"], abs=1e-4) == 0.0807
    assert pytest.approx(base["hac_se_c_per_year"], abs=1e-4) == 0.0254
    assert base["p_value"] < 0.005
    assert pytest.approx(base["seasonal_amplitude_c"], abs=1e-3) == 0.721


def test_source_removal_stress_tests(results_data):
    """Verify source-removal stress tests (SR01-SR06) execute under Method A independent routing."""
    tests = {t["test_id"]: t for t in results_data["evaluation_results"]}

    for sr_id in ("TEST_SR01", "TEST_SR02", "TEST_SR03", "TEST_SR04", "TEST_SR05", "TEST_SR06"):
        assert sr_id in tests, f"Test {sr_id} missing from evaluation results"
        res = tests[sr_id]
        assert res["category"] == "SOURCE_STRESS_TEST"
        assert res["uncertainty_method_selected"] == "independent"
        assert res["stability_status"] == "INCONCLUSIVE"
        assert res["tost_p_value"] > 0.40
        # In-situ upper mixed layer and moored buoys corroborate warming within PROT
        assert abs(res["delta_trend"]) < 0.005


def test_vertical_depth_decoupling(results_data):
    """Verify vertical depth representations capture thermocline decoupling."""
    tests = {t["test_id"]: t for t in results_data["evaluation_results"]}

    # z = 3m (upper mixed layer): Δβ is small, well within PROT
    dep01 = tests["TEST_DEP01"]
    assert abs(dep01["delta_trend"]) < 0.003
    assert dep01["trend_alternative"] > 0.075

    # z = 25m (barrier layer): Δβ drops significantly (> 25% attenuation)
    dep02 = tests["TEST_DEP02"]
    assert dep02["delta_trend"] < -0.020
    assert dep02["delta_trend_pct"] < -25.0

    # z = 50m (deep main thermocline): Δβ drops massively (> 70% attenuation)
    dep03 = tests["TEST_DEP03"]
    assert dep03["delta_trend"] < -0.050
    assert dep03["delta_trend_pct"] < -70.0

    # z = 100m (intermediate ocean): Δβ near zero trend (> 80% attenuation)
    dep04 = tests["TEST_DEP04"]
    assert dep04["delta_trend"] < -0.060
    assert dep04["delta_trend_pct"] < -80.0


def test_multisource_forest_plot_svg_exists():
    """Verify generated SVG forest plot artifact exists on disk with valid vector content."""
    assert FOREST_SVG_PATH.exists(), f"Forest plot SVG missing at {FOREST_SVG_PATH}"
    assert FOREST_SVG_PATH.stat().st_size > 2000
    content = FOREST_SVG_PATH.read_text(encoding="utf-8")
    assert "<svg" in content
    assert "</svg>" in content
    assert "PROT" in content
