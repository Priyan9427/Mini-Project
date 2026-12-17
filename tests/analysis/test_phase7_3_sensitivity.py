"""
Unit and regression tests for Phase 7.3 Multidimensional Representation Sensitivity Evaluation.
Verifies the observational experimental matrix, baseline metrics, stability classifications,
and physical dimension boundaries on the 5-year NOAA OISST v2.1 archive.
"""

import json
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_PATH = REPO_ROOT / "docs" / "evidence" / "sensitivity_results.json"
FOREST_SVG_PATH = REPO_ROOT / "docs" / "evidence" / "figures" / "sensitivity_stability_forest_plot.svg"
RADAR_SVG_PATH = REPO_ROOT / "docs" / "evidence" / "figures" / "sensitivity_representation_radar.svg"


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


@pytest.mark.parametrize(
    "alt_rep_id, cadence, freq",
    [("REP_1", "weekly", "W-MON"), ("REP_2", "monthly", "MS")],
)
def test_alternative_standard_error_uses_the_stated_cadence(alt_rep_id, cadence, freq):
    """Identifiers such as REP_2 do not say "monthly", so the cadence must be passed explicitly."""
    import numpy as np
    import pandas as pd

    from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
    from scripts.run_phase7_3_multidimensional_evaluation import evaluate_comparison

    times = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    rng = np.random.default_rng(7)
    noise = np.zeros(len(times))
    for i in range(1, len(times)):
        noise[i] = 0.9 * noise[i - 1] + rng.normal(0, 0.2)
    years = np.arange(len(times)) / 365.25
    daily = pd.Series(28 + 0.05 * years + 0.7 * np.cos(2 * np.pi * years) + noise, index=times)
    alt = daily.resample(freq).mean()

    result = evaluate_comparison(
        exp_id="T", name="t", dimension="temporal_resolution",
        y_base=daily.values, t_base=times, y_alt=alt.values, t_alt=alt.index,
        alt_rep_id=alt_rep_id, alternative_cadence=cadence, justification="t", is_cross_cadence=True,
    )

    expected = fit_harmonic_regression_with_hac(alt.values, timestamps=alt.index, cadence=cadence)
    wrong = fit_harmonic_regression_with_hac(alt.values, timestamps=alt.index, cadence="daily")
    assert result["hac_se_alternative"] == pytest.approx(expected.hac_se)
    assert expected.hac_se != pytest.approx(wrong.hac_se)
