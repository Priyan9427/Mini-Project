"""
Unit and regression tests for Phase 7.2 Synthetic Benchmark and Ground-Truth Evaluation.
Verifies the operational operating characteristics, confusion matrix bounds,
and failure gating of the OceanX finding stability framework.
"""

import json
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BENCHMARK_RESULTS_PATH = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json"


@pytest.fixture(scope="module")
def benchmark_data():
    """Load precomputed Phase 7.2 benchmark results."""
    assert BENCHMARK_RESULTS_PATH.exists(), f"Benchmark results missing at {BENCHMARK_RESULTS_PATH}"
    with open(BENCHMARK_RESULTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_benchmark_metadata_completeness(benchmark_data):
    """Verify metadata covers 14 scenarios and required simulation volume."""
    meta = benchmark_data["benchmark_metadata"]
    assert meta["total_scenarios"] == 14
    assert meta["replications_per_scenario"] >= 100
    assert meta["total_simulations"] >= 1400
    assert meta["primary_prot_threshold"] == 0.010


def test_decided_classification_accuracy(benchmark_data):
    """Verify overall decided accuracy exceeds the 95.0% quality gate."""
    cm = benchmark_data["confusion_matrix"]
    accuracy = cm["accuracy_decided"]
    assert accuracy >= 0.950, f"Decided accuracy {accuracy:.4f} failed quality gate (>= 0.95)"


def test_critical_false_stable_rate(benchmark_data):
    """Verify critical Type II equivalence error is strictly below 5.0%."""
    cm = benchmark_data["confusion_matrix"]
    false_stable_rate = cm["critical_false_stable_rate"]
    assert false_stable_rate <= 0.050, f"False stable rate {false_stable_rate:.4f} exceeds 5.0% risk limit"
    assert cm["false_stable_fn"] <= 10


def test_sensitivity_and_specificity(benchmark_data):
    """Verify sensitivity (unstable recall) >= 95% and specificity >= 90%."""
    cm = benchmark_data["confusion_matrix"]
    sensitivity = cm["sensitivity_unstable_recall"]
    specificity = cm["specificity_stable_recall"]

    assert sensitivity >= 0.950, f"Sensitivity {sensitivity:.4f} below 0.95"
    assert specificity >= 0.900, f"Specificity {specificity:.4f} below 0.90"


def test_multidimensional_attribution_accuracy(benchmark_data):
    """Verify dimensional attribution accuracy exceeds 95%."""
    attr = benchmark_data["attribution_performance"]
    assert attr["overall_accuracy"] >= 0.950, f"Attribution accuracy {attr['overall_accuracy']:.4f} below 0.95"


def test_inconclusive_power_gating(benchmark_data):
    """Verify that underpowered and boundary cases properly yield inconclusive classifications."""
    scenarios = {s["scenario_id"]: s for s in benchmark_data["scenarios"]}

    # Scenario 8: High noise should trigger inconclusive status
    scen_08 = scenarios["SCEN_08"]
    assert scen_08["inconclusive_rate"] >= 0.80, f"SCEN_08 inconclusive rate {scen_08['inconclusive_rate']} below 80%"

    # Edge Case 1: Near boundary (0.009 °C/yr) should fence-sit
    edge_01 = scenarios["EDGE_01"]
    assert edge_01["inconclusive_rate"] >= 0.40, f"EDGE_01 inconclusive rate {edge_01['inconclusive_rate']} below 40%"

    # Edge Case 2: Exact boundary (0.010 °C/yr) should fence-sit or flag unstable
    edge_02 = scenarios["EDGE_02"]
    assert edge_02["inconclusive_rate"] >= 0.30, f"EDGE_02 inconclusive rate {edge_02['inconclusive_rate']} below 30%"
    assert edge_02["stable_rate"] <= 0.10, f"EDGE_02 false stable rate {edge_02['stable_rate']} exceeds 10%"


def test_directional_reversal_detection(benchmark_data):
    """Verify directional reversal scenario triggers 100% unstable and > 50% reversal flags."""
    scenarios = {s["scenario_id"]: s for s in benchmark_data["scenarios"]}
    scen_04 = scenarios["SCEN_04"]
    assert scen_04["unstable_rate"] == 1.0
    assert scen_04["reversal_rate"] >= 0.50
    assert scen_04["mean_rsi"] <= 0.10


def test_scale_invariance_preservation(benchmark_data):
    """Verify truly invariant findings maintain 100% stability and high RSI."""
    scenarios = {s["scenario_id"]: s for s in benchmark_data["scenarios"]}

    # SCEN_01 (identical scale)
    scen_01 = scenarios["SCEN_01"]
    assert scen_01["stable_rate"] == 1.0
    assert scen_01["mean_rsi"] >= 0.90

    # SCEN_10 (1.00° coarsening area-weighted)
    scen_10 = scenarios["SCEN_10"]
    assert scen_10["stable_rate"] == 1.0
    assert scen_10["mean_rsi"] >= 0.90
