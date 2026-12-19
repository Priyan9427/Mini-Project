"""A chosen seasonal model must be used by every fit, and the evaluation must follow its plan."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.hac import compute_hac_covariance, fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from scripts import evaluate_seasonal_model as evaluation
from scripts.sweep_equivalence_margin import MARGINS, SOURCES, label, sweep

REPO_ROOT = Path(__file__).resolve().parents[2]
TIMES = pd.date_range("2021-01-01", "2025-12-31", freq="D")
YEARS = np.arange(len(TIMES)) / 365.25


def series(trend=0.05, semiannual=0.6, seed=0):
    rng = np.random.default_rng(seed)
    y = 28 + trend * YEARS + 0.7 * np.cos(2 * np.pi * YEARS) + semiannual * np.cos(4 * np.pi * YEARS - 1.0)
    return y + rng.normal(0, 0.05, len(TIMES))


def test_hac_uses_the_requested_model():
    y = series()
    a = fit_harmonic_regression_with_hac(y, timestamps=TIMES, cadence="daily")
    b = fit_harmonic_regression_with_hac(y, timestamps=TIMES, cadence="daily", model_specification="model_b")
    X = HarmonicRegression(model_specification="model_b").construct_design_matrix(YEARS)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    assert b.trend == pytest.approx(beta[1], abs=1e-10)
    assert b.trend == pytest.approx(0.05, abs=0.003)
    assert abs(a.trend - 0.05) > 0.01
    assert b.degrees_of_freedom == len(y) - 6
    se = np.sqrt(compute_hac_covariance(X, y - X @ beta, b.bandwidth_lags)[1, 1])
    assert b.hac_se == pytest.approx(se, rel=1e-9)


def test_default_hac_is_unchanged():
    y = series()
    default = fit_harmonic_regression_with_hac(y, timestamps=TIMES, cadence="daily")
    explicit = fit_harmonic_regression_with_hac(y, timestamps=TIMES, cadence="daily", model_specification="model_a")
    assert default.model_dump() == explicit.model_dump()
    assert default.degrees_of_freedom == len(y) - 4


@pytest.mark.parametrize("alternative_times", [TIMES, TIMES[::7]])
def test_paired_inference_fits_both_series_with_the_requested_model(alternative_times):
    base = series(seed=1)
    alternative = series(trend=0.07, seed=2)[np.isin(TIMES, alternative_times)]
    kwargs = dict(n_replications=20, random_seed=5)
    a = compute_paired_trend_inference(base, TIMES, alternative, alternative_times, **kwargs)
    b = compute_paired_trend_inference(base, TIMES, alternative, alternative_times, model_specification="model_b", **kwargs)
    assert b.delta_trend == pytest.approx(0.02, abs=0.004)
    assert a.delta_trend != pytest.approx(b.delta_trend, abs=1e-6)


def test_leakage_identity_and_decision_rule_on_a_known_series():
    y = series(trend=0.03, semiannual=0.7, seed=4)
    years = (TIMES - TIMES[0]).days.to_numpy(dtype=float) / 365.25
    beta1 = evaluation.fit(evaluation.design(years, 1), y)
    beta2 = evaluation.fit(evaluation.design(years, 2), y)
    assert beta1[1] - beta2[1] == pytest.approx(evaluation.leakage_factor(years) @ beta2[4:6], abs=1e-12)
    recurrence = evaluation.recurrence(years, y, TIMES.year.to_numpy())
    assert all(abs(v["amplitude_c"] - 0.7) < 0.05 for v in recurrence["by_year"].values())
    held_out = evaluation.held_out(years, y, TIMES.year.to_numpy())
    assert all(v["M2"] < v["M1"] for v in held_out.values())


def test_committed_evaluation_matches_its_plan():
    report = json.loads((REPO_ROOT / "docs/evidence/seasonal_model_evaluation/results.json").read_text(encoding="utf-8"))
    assert report["plan"].startswith("docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md")
    assert report["decision"]["primary_model"] == "M2"
    assert report["decision"]["bandwidths_with_reliable_intervals"]["M2"] == []
    assert report["leakage"]["trend_m1_minus_m2"] == pytest.approx(report["leakage"]["explained_by_semiannual_terms"], abs=1e-12)
    cells = {(c["semiannual_truth"], c["noise_memory_days"]) for c in report["simulation"]}
    assert len(cells) == 12


def test_margin_sweep_reproduces_the_committed_labels_and_shows_no_change_below_0_02():
    for path in SOURCES.values():
        experiments = json.loads(path.read_text(encoding="utf-8"))["experiments"]
        for e in experiments:
            assert label(e, 0.010) == e["stability_status"]
        rows = {r["margin_c_per_year"]: r for r in sweep(experiments)}
        assert set(rows) == set(MARGINS)
        for margin in (0.001, 0.002, 0.005, 0.010, 0.020):
            assert rows[margin]["stable"] == ["EXP_S01", "EXP_S02", "EXP_S03"]
            assert rows[margin]["unstable"] == []


def test_both_seasonal_models_give_the_same_labels_and_reported_rsi():
    load = lambda p: {e["experiment_id"]: e for e in json.loads(p.read_text(encoding="utf-8"))["experiments"]}
    a, b = load(SOURCES["model_a"]), load(SOURCES["model_b"])
    assert {k: v["stability_status"] for k, v in a.items()} == {k: v["stability_status"] for k, v in b.items()}
    four = ("EXP_T01", "EXP_T02", "EXP_S01", "EXP_S02")
    assert np.mean([a[k]["score_sk"] for k in four]) == 0.5995581764290283
