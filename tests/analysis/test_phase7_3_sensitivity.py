"""
Unit and regression tests for Phase 7.3 Multidimensional Representation Sensitivity Evaluation.
Verifies the observational experimental matrix, baseline metrics, stability classifications,
and physical dimension boundaries on the 5-year NOAA OISST v2.1 archive.
"""

import json
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_PATH = REPO_ROOT / "docs" / "remediation" / "PHASE_7_3_EXPERIMENT_RESULTS.json"
FOREST_SVG_PATH = REPO_ROOT / "docs" / "remediation" / "evidence" / "phase7_3_stability_forest_plot.svg"
RADAR_SVG_PATH = REPO_ROOT / "docs" / "remediation" / "evidence" / "phase7_3_representation_radar.svg"


@pytest.fixture(scope="module")
def results_data():
    """Load Phase 7.3 experiment results."""
    assert RESULTS_PATH.exists(), f"Results JSON missing at {RESULTS_PATH}"
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_archive_completeness(results_data):
    """Verify 5-year observational archive is 100% complete with 1826 days."""
    audit = results_data["metadata"]["archive_audit"]
    assert audit["expected_days"] == 1826
    assert audit["present_count"] == 1826
    assert audit["missing_count"] == 0
    assert audit["completeness_pct"] == 100.0


def test_baseline_finding_metrics(results_data):
    """Verify baseline REP_0 warming trend and harmonic parameters."""
    base = results_data["baseline_finding"]
    assert base["rep_id"] == "REP_0"
    assert base["observations_count"] == 1826
    assert pytest.approx(base["trend_c_per_year"], abs=1e-4) == 0.0807
    assert pytest.approx(base["hac_se_c_per_year"], abs=1e-4) == 0.0254
    assert base["p_value"] < 0.005
    assert pytest.approx(base["seasonal_amplitude_c"], abs=1e-3) == 0.721


def test_spatial_coarsening_stability(results_data):
    """Verify spatial coarsening across 0.50°, 1.00°, and 2.00° is robustly STABLE."""
    exps = {e["experiment_id"]: e for e in results_data["experiments"]}

    for exp_id in ("EXP_S01", "EXP_S02", "EXP_S03"):
        res = exps[exp_id]
        assert res["stability_status"] == "STABLE", f"{exp_id} not STABLE: {res['stability_status']}"
        assert abs(res["delta_trend"]) < 0.0005, f"{exp_id} delta {res['delta_trend']} exceeds 0.0005"
        assert res["score_sk"] > 0.990, f"{exp_id} score {res['score_sk']} below 0.99"


def test_temporal_cadence_inconclusive_under_method_a(results_data):
    """Verify weekly, monthly, and fortnightly cadences are INCONCLUSIVE under production Method A."""
    exps = {e["experiment_id"]: e for e in results_data["experiments"]}

    for exp_id in ("EXP_T01", "EXP_T02", "EXP_T03"):
        res = exps[exp_id]
        assert res["stability_status"] == "INCONCLUSIVE", f"{exp_id} not INCONCLUSIVE: {res['stability_status']}"
        assert res["uncertainty_method"] == "independent"
        assert res["tost_p_value"] > 0.40


def test_depth_physically_unsupported(results_data):
    """Verify depth variation is explicitly recorded as PHYSICALLY_UNSUPPORTED."""
    exps = {e["experiment_id"]: e for e in results_data["experiments"]}
    dep = exps["EXP_DEP01"]
    assert dep["stability_status"] == "PHYSICALLY_UNSUPPORTED"
    assert "surface" in dep["justification"].lower()


def test_interaction_experiments(results_data):
    """Verify interaction experiments are evaluated and recorded."""
    exps = {e["experiment_id"]: e for e in results_data["experiments"]}
    assert "EXP_INT01" in exps
    assert "EXP_INT02" in exps
    assert "EXP_INT03" in exps


def test_visualization_files_exist():
    """Verify generated SVG forest plot and radar chart exist on disk."""
    assert FOREST_SVG_PATH.exists(), f"Forest plot SVG missing at {FOREST_SVG_PATH}"
    assert RADAR_SVG_PATH.exists(), f"Radar chart SVG missing at {RADAR_SVG_PATH}"
    assert FOREST_SVG_PATH.stat().st_size > 1000
    assert RADAR_SVG_PATH.stat().st_size > 1000
