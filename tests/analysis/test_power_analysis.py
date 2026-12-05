"""Focused tests for the prospective TOST power / detectability audit.

These tests pin the diagnostic contract:

* the closed form is algebraically consistent with the production TOST;
* Monte-Carlo power is reproducible and carries its uncertainty;
* equivalence power and conventional detection power are distinct;
* REAL / SYNTHETIC / THEORETICAL evidence is always labelled;
* invalid and non-finite inputs fail closed;
* the module never mutates a scientific parameter or an existing result file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

from oceanx.oceanx_engine.analysis import power as P
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_NOISE_FLOOR,
    DEFAULT_PROT_THRESHOLD,
    compute_tost_equivalence,
    classify_finding_stability,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE73 = REPO_ROOT / "docs" / "remediation" / "PHASE_7_3_EXPERIMENT_RESULTS.json"


# ---------------------------------------------------------------------------
# Closed-form algebra and production consistency
# ---------------------------------------------------------------------------


def test_prot_and_alpha_are_the_frozen_production_values():
    assert DEFAULT_PROT_THRESHOLD == 0.010
    assert P.DEFAULT_ALPHA == 0.05
    assert DEFAULT_NOISE_FLOOR == 0.002


def test_closed_form_half_power_boundary_matches_production_tost():
    # Power at delta = 0 is 2*Phi(a - z) - 1 with a = PROT/SE.
    # It is 0 when a = z (SE = PROT/z) and 0.5 when a = z + z_{0.75}.
    z = float(np.float64(1.6448536269514722))
    z75 = float(np.float64(0.6744897501960817))

    se_zero_power = DEFAULT_PROT_THRESHOLD / z
    assert P.tost_equivalence_power(0.0, se_zero_power) == pytest.approx(0.0, abs=1e-9)

    se_half = DEFAULT_PROT_THRESHOLD / (z + z75)
    assert P.tost_equivalence_power(0.0, se_half) == pytest.approx(0.5, abs=1e-9)

    # The production TOST at SE = PROT/z sits exactly on the 5% one-sided boundary.
    tost = compute_tost_equivalence(0.0, se_zero_power)
    assert tost.ci_90_upper == pytest.approx(DEFAULT_PROT_THRESHOLD, rel=1e-12)
    assert tost.tost_p_value == pytest.approx(0.05, abs=1e-12)


def test_equivalence_power_thresholds_for_seventy_and_eighty_percent():
    # Guard against the classic off-by-one-tail error: power = 2*Phi(a - z) - 1,
    # so power = p requires a = z + Phi^-1((1+p)/2), NOT z + Phi^-1(p).
    z = float(np.float64(1.6448536269514722))
    for target in (0.60, 0.70, 0.80, 0.90):
        se = DEFAULT_PROT_THRESHOLD / (z + float(stats.norm.ppf((1.0 + target) / 2.0)))
        assert P.tost_equivalence_power(0.0, se) == pytest.approx(target, abs=1e-9)

    # Spelled out: the 80% threshold is ~0.003417, distinctly below the 50%
    # threshold of ~0.004312. Conflating them would overstate the design.
    se_50 = DEFAULT_PROT_THRESHOLD / (z + float(stats.norm.ppf(0.75)))
    se_80 = DEFAULT_PROT_THRESHOLD / (z + float(stats.norm.ppf(0.90)))
    assert se_50 == pytest.approx(0.004311565, rel=1e-6)
    assert se_80 == pytest.approx(0.003417162, rel=1e-6)
    assert se_80 < se_50
    assert P.tost_equivalence_power(0.0, se_80) == pytest.approx(0.80, abs=1e-9)


def test_closed_form_is_consistent_with_production_decision_boundary():
    z = float(np.float64(1.6448536269514722))
    for se in (0.001, 0.002, 0.0034, 0.006, 0.0060796, 0.02):
        power_zero = P.tost_equivalence_power(0.0, se)
        ci_upper = compute_tost_equivalence(0.0, se).ci_90_upper
        half_width = z * se
        if half_width < DEFAULT_PROT_THRESHOLD - 1e-12:
            # The equivalence region is non-empty, so power is strictly positive.
            assert power_zero > 0.0
            assert ci_upper < DEFAULT_PROT_THRESHOLD
        elif half_width > DEFAULT_PROT_THRESHOLD + 1e-12:
            # The 90% interval cannot fit: equivalence is impossible.
            assert power_zero == 0.0
            assert ci_upper > DEFAULT_PROT_THRESHOLD
        else:
            assert power_zero == pytest.approx(0.0, abs=1e-9)
            assert ci_upper == pytest.approx(DEFAULT_PROT_THRESHOLD, rel=1e-12)


def test_equivalence_power_is_symmetric_monotone_and_precision_limited():
    assert P.tost_equivalence_power(0.004, 0.002) == pytest.approx(
        P.tost_equivalence_power(-0.004, 0.002)
    )
    series = [P.tost_equivalence_power(d, 0.002) for d in (0.0, 0.002, 0.004, 0.006, 0.009)]
    assert series == sorted(series, reverse=True)
    assert P.tost_equivalence_power(0.0, 0.001) > P.tost_equivalence_power(0.0, 0.006)


def test_detection_power_is_not_equivalence_power():
    # A large difference is highly detectable yet cannot be equivalent.
    se = 0.01
    delta = 0.03
    assert P.tost_detection_power(delta, se) > 0.5
    assert P.tost_equivalence_power(delta, se) == 0.0
    # A zero difference is highly equivalent yet not conventionally detectable.
    assert P.tost_equivalence_power(0.0, 0.001) > 0.99
    assert P.tost_detection_power(0.0, 0.001) == pytest.approx(0.05, abs=1e-9)


def test_minimum_detectable_difference_matches_closed_form_and_target():
    se = 0.01
    mde = P.minimum_detectable_difference(se, power_target=0.80)
    formula = (float(np.float64(1.959963984540054)) + float(np.float64(0.8416212335729143))) * se
    assert mde == pytest.approx(formula, rel=1e-5)
    assert P.tost_detection_power(mde, se) == pytest.approx(0.80, abs=1e-6)


def test_minimum_detectable_equivalence_is_none_when_unreachable():
    assert P.minimum_detectable_equivalence_delta(0.08) is None
    assert P.minimum_detectable_equivalence_delta(0.010) is None


def test_minimum_detectable_equivalence_achieves_target():
    se = 0.0015
    mde = P.minimum_detectable_equivalence_delta(se, power_target=0.80)
    assert mde is not None and 0.0 < mde < DEFAULT_PROT_THRESHOLD
    assert P.tost_equivalence_power(mde, se) == pytest.approx(0.80, abs=1e-6)
    assert P.tost_equivalence_power(mde + 0.0005, se) < 0.80


def test_wilson_interval_properties():
    lo, hi = P.wilson_score_interval(50, 100)
    assert 0.39 < lo < 0.41 and 0.59 < hi < 0.61
    lo0, hi0 = P.wilson_score_interval(0, 100)
    assert lo0 == pytest.approx(0.0, abs=1e-12) and 0.0 < hi0 < 0.05
    lo1, hi1 = P.wilson_score_interval(100, 100)
    assert 0.95 < lo1 < 1.0 and hi1 == 1.0
    assert all(np.isnan(P.wilson_score_interval(1, 0)))


# ---------------------------------------------------------------------------
# Monte-Carlo reproducibility and uncertainty
# ---------------------------------------------------------------------------


def test_monte_carlo_matches_closed_form_within_mc_uncertainty():
    for delta in (0.0, 0.002, 0.006, 0.009):
        se = 0.0025
        theoretical = P.tost_equivalence_power(delta, se)
        mc = P.monte_carlo_tost_power(delta, se, n_reps=4000, seed=2026)
        assert abs(mc["power"] - theoretical) <= 4.0 * mc["mcse"] + 1e-9
        assert mc["ci"][0] <= theoretical <= mc["ci"][1] or abs(mc["power"] - theoretical) < 0.01
        assert mc["evidence_class"] == P.EVIDENCE_SYNTHETIC_POWER_ESTIMATE


def test_monte_carlo_is_seed_reproducible_and_seed_sensitive():
    kwargs = dict(delta=0.0067, se=0.002, n_reps=1500)
    a = P.monte_carlo_tost_power(**kwargs, seed=7)
    b = P.monte_carlo_tost_power(**kwargs, seed=7)
    c = P.monte_carlo_tost_power(**kwargs, seed=8)
    assert a == b
    assert a["power"] != c["power"] or a["mcse"] == 0.0


def test_monte_carlo_rejects_invalid_replications_and_standard_error():
    with pytest.raises(ValueError):
        P.monte_carlo_tost_power(0.0, 0.01, n_reps=0)
    with pytest.raises(ValueError):
        P.monte_carlo_tost_power(0.0, 0.0, n_reps=10)


# ---------------------------------------------------------------------------
# Status probabilities and grid semantics
# ---------------------------------------------------------------------------


def test_status_probabilities_are_a_partition_and_match_equivalence_power():
    for delta in (0.0, 0.004, 0.009, 0.02):
        se = 0.003
        probs = P.theoretical_status_probabilities(delta, se)
        assert sum(probs.values()) == pytest.approx(1.0, abs=1e-12)
        assert probs["p_stable"] == pytest.approx(
            P.tost_equivalence_power(delta, se), abs=1e-12
        )
        assert min(probs.values()) >= 0.0


def test_grid_classes_and_false_decision_fields():
    grid = P.build_power_grid(0.004, mc_reps=0)
    by_delta = {round(pt.true_delta_c_per_year, 6): pt for pt in grid}
    assert by_delta[0.0100].true_delta_class == "at_boundary"
    assert by_delta[0.0020].true_delta_class == "inside_corridor"
    assert by_delta[0.0150].true_delta_class == "outside_corridor"
    # False-stability is only defined outside the corridor.
    assert by_delta[0.0050].p_false_stable is None
    assert by_delta[0.0150].p_false_stable is not None
    assert by_delta[0.0150].p_false_unstable is None
    assert by_delta[0.0050].p_false_unstable is not None


def test_grid_rejects_invalid_standard_error():
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            P.build_power_grid(bad, mc_reps=0)


# ---------------------------------------------------------------------------
# Evidence labelling
# ---------------------------------------------------------------------------


def test_profile_labels_the_uncertainty_source_and_never_merges_classes():
    profile = P.build_cadence_profile(
        cadence_id="REP_1",
        representation_id="REP_1",
        standard_error=0.08,
        comparison_kind="cross_cadence",
        standard_error_method="independent",
        uncertainty_source_class=P.EVIDENCE_REAL_DATA_ESTIMATE,
        mc_reps=200,
        seed=1,
    )
    assert profile.uncertainty_source_class == P.EVIDENCE_REAL_DATA_ESTIMATE
    assert profile.minimum_detectable_equivalence_delta is None
    assert profile.equivalence_power_at_zero == 0.0
    assert all(pt.equivalence_power_mc is not None for pt in profile.grid)
    assert all(pt.equivalence_power_mc_mcse is not None for pt in profile.grid)
    assert all(
        pt.equivalence_power_theoretical_evidence_class == P.EVIDENCE_THEORETICAL_APPROXIMATION
        for pt in profile.grid
    )
    assert all(
        pt.equivalence_power_mc_evidence_class == P.EVIDENCE_SYNTHETIC_POWER_ESTIMATE
        for pt in profile.grid
    )
    payload = profile.to_dict()
    assert payload["uncertainty_source_class"] == "REAL_DATA_ESTIMATE"


def test_unknown_evidence_class_is_rejected():
    with pytest.raises(ValueError):
        P.build_cadence_profile(
            cadence_id="X",
            representation_id="X",
            standard_error=0.01,
            comparison_kind="cross_cadence",
            standard_error_method="independent",
            uncertainty_source_class="MADE_UP",
            mc_reps=0,
        )


def test_power_analysis_result_exposes_the_three_evidence_classes():
    result = P.PowerAnalysisResult(
        dataset_identity="NOAA OISST v2.1",
        analysis_period="2021-01-01 to 2025-12-31",
        prot_threshold=DEFAULT_PROT_THRESHOLD,
        alpha=P.DEFAULT_ALPHA,
        power_target=P.DEFAULT_POWER_TARGET,
    )
    assert set(result.evidence_classes) == set(P.EVIDENCE_CLASSES)
    assert json.loads(json.dumps(result.to_dict()))["prot_threshold"] == 0.010


# ---------------------------------------------------------------------------
# Real stored production evidence
# ---------------------------------------------------------------------------


def test_real_stored_se_is_used_verbatim_and_file_is_not_mutated():
    before = hashlib.sha256(PHASE73.read_bytes()).hexdigest()
    data = json.loads(PHASE73.read_text(encoding="utf-8"))
    exp = next(e for e in data["experiments"] if e["experiment_id"] == "EXP_T01")
    se = float(exp["se_delta"])
    assert se == pytest.approx(0.0817585801989505, rel=1e-12)

    profile = P.build_cadence_profile(
        cadence_id="REP_1_weekly",
        representation_id="REP_1",
        standard_error=se,
        comparison_kind="cross_cadence",
        standard_error_method=exp["uncertainty_method"],
        uncertainty_source_class=P.EVIDENCE_REAL_DATA_ESTIMATE,
        observed_delta=exp["delta_trend"],
        mc_reps=300,
        seed=42,
    )
    assert profile.observed_standard_error == se
    assert profile.observed_delta_c_per_year == pytest.approx(-0.0015275173367798461)
    assert profile.equivalence_power_at_zero == 0.0

    after = hashlib.sha256(PHASE73.read_bytes()).hexdigest()
    assert before == after


# ---------------------------------------------------------------------------
# Synthetic DGP and cadence aggregation
# ---------------------------------------------------------------------------


def test_synthetic_series_is_reproducible_and_recovers_seasonal_amplitude():
    spec = P.HarmonicSeriesSpec(
        n_days=1200,
        trend_c_per_year=0.0,
        seasonal_amplitude_c=0.72,
        ar1_phi=0.0,
        innovation_sigma_c=0.05,
    )
    a, idx_a = P.simulate_harmonic_series(spec, seed=11)
    b, idx_b = P.simulate_harmonic_series(spec, seed=11)
    c, _ = P.simulate_harmonic_series(spec, seed=12)
    assert np.array_equal(a, b) and idx_a.equals(idx_b)
    assert not np.array_equal(a, c)

    from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac

    fit = fit_harmonic_regression_with_hac(a, timestamps=idx_a, cadence="daily")
    assert fit.amplitude == pytest.approx(0.72, rel=0.05)


def test_synthetic_series_rejects_invalid_specs():
    with pytest.raises(ValueError):
        P.simulate_harmonic_series(P.HarmonicSeriesSpec(n_days=1), seed=1)
    with pytest.raises(ValueError):
        P.simulate_harmonic_series(P.HarmonicSeriesSpec(ar1_phi=1.0), seed=1)
    with pytest.raises(ValueError):
        P.simulate_harmonic_series(P.HarmonicSeriesSpec(innovation_sigma_c=-1.0), seed=1)


def test_aggregation_produces_expected_cadence_lengths_and_respects_missingness():
    spec = P.HarmonicSeriesSpec(n_days=365, seasonal_amplitude_c=0.5, ar1_phi=0.0,
                               innovation_sigma_c=0.2, missing_mode="none")
    values, index = P.simulate_harmonic_series(spec, seed=3)
    weekly, weekly_index = P.aggregate_series_to_cadence(values, index, "weekly")
    monthly, monthly_index = P.aggregate_series_to_cadence(values, index, "monthly")
    assert 51 <= len(weekly) <= 54
    assert 12 <= len(monthly) <= 13
    assert np.isfinite(weekly).all() and np.isfinite(monthly).all()

    sparse_spec = P.HarmonicSeriesSpec(
        n_days=365, seasonal_amplitude_c=0.5, ar1_phi=0.0,
        innovation_sigma_c=0.2, missing_mode="random", missing_fraction=0.9,
    )
    sparse_values, sparse_index = P.simulate_harmonic_series(sparse_spec, seed=3)
    sparse_weekly, _ = P.aggregate_series_to_cadence(sparse_values, sparse_index, "weekly")
    assert np.isnan(sparse_weekly).mean() > 0.5


# ---------------------------------------------------------------------------
# Full production-pipeline simulation
# ---------------------------------------------------------------------------


def _tiny_spec(comparison_kind="cross_cadence", cadence="weekly", rep_id="REP_1") -> P.ProductionPowerSpec:
    return P.ProductionPowerSpec(
        cadence=cadence,
        comparison_kind=comparison_kind,
        representation_id=rep_id,
        base_spec=P.HarmonicSeriesSpec(
            n_days=400,
            trend_c_per_year=0.08,
            seasonal_amplitude_c=0.72,
            ar1_phi=0.2,
            innovation_sigma_c=0.35,
        ),
        representation_noise_sigma_c=0.004 if comparison_kind == "same_cadence" else 0.0,
        n_reps=4,
        bootstrap_replications=12,
        seed=99,
    )


def test_full_pipeline_delegates_to_production_and_partitions_outcomes():
    result = P.run_production_power_simulation(_tiny_spec(), deltas=(0.0,))
    assert result["evidence_class"] == P.EVIDENCE_SYNTHETIC_POWER_ESTIMATE
    row = result["results"][0]
    total = (row["p_stable"] + row["p_unstable"] + row["p_inconclusive"]
             + row["p_directional_reversal"] + row["p_invalid"])
    assert total == pytest.approx(1.0, abs=1e-12)
    assert row["n_valid"] + row["n_failed"] == row["n_reps"]
    assert row["standard_error_method"] == "independent"
    assert np.isfinite(row["mean_standard_error"])


def test_full_pipeline_same_cadence_uses_paired_routing_and_is_reproducible():
    spec = _tiny_spec(comparison_kind="same_cadence", cadence="daily", rep_id="REP_3")
    a = P.run_production_power_simulation(spec, deltas=(0.0,))
    b = P.run_production_power_simulation(spec, deltas=(0.0,))
    assert a["results"] == b["results"]
    assert a["results"][0]["standard_error_method"] == "auto"


# ---------------------------------------------------------------------------
# Invalid / non-finite input handling
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "abc"])
def test_equivalence_power_fails_closed_on_invalid_inputs(bad):
    assert P.tost_equivalence_power(bad, 0.01) == 0.0
    assert P.tost_equivalence_power(0.0, bad) == 0.0
    assert P.tost_detection_power(bad, 0.01) == 0.0


def test_equivalence_power_fails_closed_on_nonpositive_precision():
    for se in (0.0, -0.01):
        assert P.tost_equivalence_power(0.0, se) == 0.0
    for alpha in (0.0, 1.0, -0.1, 2.0):
        assert P.tost_equivalence_power(0.0, 0.01, alpha=alpha) == 0.0


def test_mde_helpers_reject_invalid_inputs():
    with pytest.raises(ValueError):
        P.minimum_detectable_difference(0.0)
    with pytest.raises(ValueError):
        P.minimum_detectable_difference(0.01, power_target=1.0)
    with pytest.raises(ValueError):
        P.minimum_detectable_equivalence_delta(0.0)
    with pytest.raises(ValueError):
        P.minimum_detectable_equivalence_delta(0.01, power_target=0.0)


# ---------------------------------------------------------------------------
# Non-mutation of scientific parameters and classification semantics
# ---------------------------------------------------------------------------


def _paired_result(alt_id: str, delta: float, method: str, se: float) -> PairedInferenceResult:
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        trend_baseline=0.08,
        trend_alternative=0.08 + delta,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=se,
        paired_ci_90_lower=delta - 1.645 * se,
        paired_ci_90_upper=delta + 1.645 * se,
        paired_ci_95_lower=delta - 1.96 * se,
        paired_ci_95_upper=delta + 1.96 * se,
        method=method,
    )


def test_power_analysis_does_not_mutate_scientific_parameters():
    import oceanx.oceanx_engine.analysis.stability as stability

    snapshot = (
        stability.DEFAULT_PROT_THRESHOLD,
        stability.DEFAULT_NOISE_FLOOR,
        stability.DEFAULT_REVERSAL_MIN_DELTA,
        P.DEFAULT_ALPHA,
    )
    P.build_cadence_profile(
        cadence_id="REP_1",
        representation_id="REP_1",
        standard_error=0.08,
        comparison_kind="cross_cadence",
        standard_error_method="independent",
        mc_reps=100,
    )
    P.monte_carlo_tost_power(0.0, 0.08, n_reps=100)
    P.run_production_power_simulation(_tiny_spec(), deltas=(0.0,))
    assert (
        stability.DEFAULT_PROT_THRESHOLD,
        stability.DEFAULT_NOISE_FLOOR,
        stability.DEFAULT_REVERSAL_MIN_DELTA,
        P.DEFAULT_ALPHA,
    ) == snapshot
    assert stability.DEFAULT_PROT_THRESHOLD == 0.010


def test_classification_semantics_are_unchanged_inconclusive_stays_inconclusive():
    # Cross-cadence, imprecise: must remain INCONCLUSIVE, never STABLE/UNSTABLE.
    cross = _paired_result(
        "REP_1", delta=0.002, method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)", se=0.08
    )
    assert classify_finding_stability(cross, se_choice="independent").status == StabilityStatus.INCONCLUSIVE

    # Same-cadence, precise, tiny difference: STABLE.
    same = _paired_result("REP_3", delta=0.0001, method="Paired Moving Block Bootstrap (PMBB)", se=0.00005)
    assert classify_finding_stability(same, se_choice="auto").status == StabilityStatus.STABLE

    # Large significant divergence: UNSTABLE, not STABLE.
    unstable = _paired_result("REP_3", delta=0.05, method="Paired Moving Block Bootstrap (PMBB)", se=0.001)
    assert classify_finding_stability(unstable, se_choice="auto").status == StabilityStatus.UNSTABLE
