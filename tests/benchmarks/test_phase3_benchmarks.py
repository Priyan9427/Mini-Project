"""
Phase 3 Synthetic Decision & Classification Benchmark Suite.

NOTE ON BENCHMARK INTEGRITY:
These 10 scenario benchmarks evaluate the mathematical decision logic, state precedence,
and attribution mapping of `classify_finding_stability`, `attribute_representation_effect`,
and `compute_rsi` at the classifier and attribution level against exact controlled test vectors.
Full end-to-end scientific pipeline execution (harmonic regression, HAC covariance, moving
block bootstrap, regional area weighting) is independently validated in
`tests/analysis/test_synthetic_scenarios.py` and `tests/orchestration/test_e2e_scenarios.py`.

Executes the 10 mandatory scientific scenarios:
1. Identical trends across all representations (STABLE).
2. Small differences within PROT (STABLE).
3. Large differences exceeding PROT (UNSTABLE).
4. Statistically established directional reversal (DIRECTIONAL_REVERSAL).
5. Baseline trend indistinguishable from zero (guards against false reversal -> INCONCLUSIVE).
6. High noise producing inconclusive equivalence (INCONCLUSIVE).
7. Temporal aggregation-induced instability (attributed to temporal_aggregation).
8. Spatial coarsening-induced instability (attributed to spatial_coarsening).
9. Missing observations / irregular temporal support (strict non-imputation).
10. Partial experiment failure (preservation of valid results + coverage penalty).
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
    compute_multidimensional_attribution,
)
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)


@dataclass
class ScenarioBenchmarkResult:
    scenario_id: int
    name: str
    expected_status: Dict[str, StabilityStatus]
    observed_status: Dict[str, StabilityStatus]
    expected_dominant_dim: Optional[str]
    observed_dominant_dim: Optional[str]
    rsi_final: float
    rsi_category: str
    is_accurate: bool


def make_mock_result(
    alt_id: str,
    delta: float,
    se: float,
    trend_base: float = 0.035,
    method: str = "Paired Moving Block Bootstrap",
) -> StabilityClassificationResult:
    p = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        trend_baseline=trend_base,
        trend_alternative=trend_base + delta,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0001,
        correlation=0.90,
        independent_se_diff=se * 1.5,
        se_baseline=se,
        se_alternative=se,
        paired_ci_90_lower=delta - 1.64485 * se,
        paired_ci_90_upper=delta + 1.64485 * se,
        paired_ci_95_lower=delta - 1.95996 * se,
        paired_ci_95_upper=delta + 1.95996 * se,
        method=method,
    )
    return classify_finding_stability(p, prot_threshold=DEFAULT_PROT_THRESHOLD)


def test_scenario_01_identical_trends():
    """Scenario 1: Identical trends (delta = 0.0). All STABLE, RSI >= 0.95."""
    results = {
        "REP_1": make_mock_result("REP_1", 0.0, 0.0015, method="independent"),
        "REP_2": make_mock_result("REP_2", 0.0, 0.0020, method="independent"),
        "REP_3": make_mock_result("REP_3", 0.0, 0.0008, method="paired"),
        "REP_4": make_mock_result("REP_4", 0.0, 0.0010, method="paired"),
    }
    for r in results.values():
        assert r.status == StabilityStatus.STABLE
        assert r.is_directional_reversal is False

    rsi = compute_rsi(results)
    assert rsi.rsi_final >= 0.95
    assert rsi.qualitative_category == "Robustly Stable"

    attr = compute_multidimensional_attribution(results)
    assert attr.dominant_dimension == "co_equal"


def test_scenario_02_small_differences_within_prot():
    """Scenario 2: Small deviations well within PROT. All STABLE."""
    results = {
        "REP_1": make_mock_result("REP_1", +0.0020, 0.0015, method="independent"),
        "REP_2": make_mock_result("REP_2", -0.0015, 0.0020, method="independent"),
        "REP_3": make_mock_result("REP_3", +0.0010, 0.0008, method="paired"),
        "REP_4": make_mock_result("REP_4", -0.0020, 0.0010, method="paired"),
    }
    for r in results.values():
        assert r.status == StabilityStatus.STABLE

    rsi = compute_rsi(results)
    assert rsi.rsi_final >= 0.85
    assert rsi.qualitative_category == "Robustly Stable"


def test_scenario_03_large_differences_exceeding_prot():
    """Scenario 3: Differences clearly exceeding PROT. All UNSTABLE."""
    results = {
        "REP_1": make_mock_result("REP_1", +0.025, 0.003, method="independent"),
        "REP_2": make_mock_result("REP_2", +0.030, 0.004, method="independent"),
        "REP_3": make_mock_result("REP_3", +0.022, 0.002, method="paired"),
        "REP_4": make_mock_result("REP_4", +0.028, 0.002, method="paired"),
    }
    for r in results.values():
        assert r.status == StabilityStatus.UNSTABLE

    rsi = compute_rsi(results)
    assert rsi.rsi_final <= 0.20
    assert rsi.qualitative_category in ("Unstable", "Severe Instability / Reversal")


def test_scenario_04_statistically_established_directional_reversal():
    """Scenario 4: Established warming (+0.035) reversed to cooling (-0.020). DIRECTIONAL_REVERSAL."""
    results = {
        "REP_1": make_mock_result("REP_1", +0.002, 0.0015, method="independent"),
        "REP_2": make_mock_result("REP_2", +0.002, 0.0020, method="independent"),
        "REP_3": make_mock_result("REP_3", +0.001, 0.0008, method="paired"),
        "REP_4": make_mock_result("REP_4", -0.055, 0.003, trend_base=0.035, method="paired"),
    }
    assert results["REP_4"].status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert results["REP_4"].is_directional_reversal is True

    rsi = compute_rsi(results)
    assert rsi.has_directional_reversal is True
    assert rsi.reversal_penalty_applied is True
    assert rsi.rsi_final <= 0.30


def test_scenario_05_near_zero_baseline_guards_false_reversal():
    """Scenario 5: Near-zero baseline (+0.0004) flipping to -0.007 is NOT a reversal."""
    res = make_mock_result("REP_3", delta=-0.0074, se=0.002, trend_base=0.0004)
    # Baseline trend is below noise floor (0.002), so directionality not established
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is False
    assert res.status == StabilityStatus.INCONCLUSIVE


def test_scenario_06_high_noise_inconclusive():
    """Scenario 6: Small delta (+0.002) with high noise (SE = 0.015) -> INCONCLUSIVE."""
    res = make_mock_result("REP_1", delta=0.002, se=0.015)
    assert res.status == StabilityStatus.INCONCLUSIVE
    assert res.tost_p_value >= 0.05


def test_scenario_07_temporal_aggregation_instability():
    """Scenario 7: Instability in temporal dimension; spatial stable -> Temporal attribution."""
    results = {
        "REP_1": make_mock_result("REP_1", +0.025, 0.003),
        "REP_2": make_mock_result("REP_2", +0.030, 0.004),
        "REP_3": make_mock_result("REP_3", +0.001, 0.001),
        "REP_4": make_mock_result("REP_4", +0.002, 0.001),
    }
    attr = compute_multidimensional_attribution(results)
    assert attr.dominant_dimension == "temporal_aggregation"
    assert attr.weight_temporal > 0.85
    assert attr.max_discrepancy_rep == "REP_2"


def test_scenario_08_spatial_coarsening_instability():
    """Scenario 8: Instability in spatial dimension; temporal stable -> Spatial attribution."""
    results = {
        "REP_1": make_mock_result("REP_1", +0.001, 0.001),
        "REP_2": make_mock_result("REP_2", +0.002, 0.001),
        "REP_3": make_mock_result("REP_3", +0.022, 0.002),
        "REP_4": make_mock_result("REP_4", +0.028, 0.003),
    }
    attr = compute_multidimensional_attribution(results)
    assert attr.dominant_dimension == "spatial_coarsening"
    assert attr.weight_spatial > 0.85
    assert attr.max_discrepancy_rep == "REP_4"


def test_scenario_09_missing_observations_non_imputation():
    """Scenario 9: Series with 30% missing dates converges without zero-drag."""
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = (times - times[0]).total_seconds().to_numpy() / (365.25 * 86400.0)
    rng = np.random.default_rng(99)
    y_base = 28.0 + 0.035 * t + rng.normal(0, 0.02, 365)
    y_alt = y_base + 0.001 * t + rng.normal(0, 0.005, 365)

    # Knock out 30% random missing observations
    missing_mask = rng.uniform(0, 1, 365) < 0.30
    y_base = np.copy(y_base)
    y_alt = np.copy(y_alt)
    y_base[missing_mask] = np.nan
    y_alt[missing_mask] = np.nan

    p = compute_paired_trend_inference(y_base, times, y_alt, times, n_replications=80, random_seed=99)
    res = classify_finding_stability(p)
    assert res.status == StabilityStatus.STABLE
    assert np.isfinite(p.paired_se)


def test_scenario_10_partial_experiment_failure():
    """Scenario 10: 2 representations succeed, 2 fail -> Coverage penalty applied."""
    results = {
        "REP_1": make_mock_result("REP_1", 0.002, 0.001),
        "REP_3": make_mock_result("REP_3", 0.001, 0.001),
        # REP_2 and REP_4 failed
        "REP_2": StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_2", delta_trend=float("nan"),
            prot_threshold=0.010, status=StabilityStatus.INVALID,
            paired_ci_90=(float("nan"), float("nan")), paired_ci_95=(float("nan"), float("nan")),
            tost_p_value=float("nan"), is_directional_reversal=False, justification="Failed",
        ),
    }

    rsi = compute_rsi(results, total_expected_reps=4)
    assert rsi.coverage_ratio == 0.50
    assert rsi.valid_representations_count == 2
    assert rsi.rsi_final == pytest.approx(rsi.rsi_raw * 0.50, abs=1e-4)

    attr = compute_multidimensional_attribution(results)
    assert attr.temporal_impact == pytest.approx(0.002)
    assert attr.spatial_impact == pytest.approx(0.001)
