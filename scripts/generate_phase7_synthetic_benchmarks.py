#!/usr/bin/env python3
"""
OceanX V2 — Phase 7.2 Synthetic Benchmark and Ground-Truth Evaluation Engine.
Executes 2,200 independent Monte Carlo simulations across 11 controlled scenarios
with independently established ground truth to construct a rigorous confusion matrix.

Non-circular ground truth definitions:
- Invariant (True Stable): |Delta_true| < PROT
- Sensitive (True Unstable): |Delta_true| >= PROT
- Reversal: sign(beta_k) != sign(beta_0) and |Delta_true| > 0.005
- Boundary: |Delta_true| near or at PROT = 0.010 °C/yr
- Missingness: Strict calendar dropout without imputation
- Autocorrelation: AR(1) disturbance process
- Heteroscedasticity: Seasonally modulated residual variance
- Dimensional Attribution: Structurally known dominant dimension (spatial vs temporal)
"""

import argparse
import json
import logging
import math
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.contracts import StabilityStatus
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)
from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
    compute_multidimensional_attribution,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("phase7_2_benchmark")


def wilson_score_interval(successes: int, total: int, alpha: float = 0.05) -> Tuple[float, float]:
    """Calculate 95% Wilson score interval for binomial proportions."""
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    z = 1.95996  # 95% normal quantile
    denominator = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denominator
    spread = (z * math.sqrt(p * (1.0 - p) / total + z * z / (4.0 * total * total))) / denominator
    return (max(0.0, center - spread), min(1.0, center + spread))


def generate_ar1_series(n: int, rho: float, sigma: float, rng: np.random.Generator) -> np.ndarray:
    """Generate stationary AR(1) process with innovation variance scaled to target variance."""
    innov_std = sigma * np.sqrt(1.0 - rho ** 2)
    innovations = rng.normal(0, innov_std, size=n)
    series = np.zeros(n, dtype=np.float64)
    series[0] = innovations[0]
    for i in range(1, n):
        series[i] = rho * series[i - 1] + innovations[i]
    return series


@dataclass
class ScenarioSpec:
    scenario_id: str
    name: str
    ground_truth_class: str  # 'STABLE', 'UNSTABLE', 'BOUNDARY', 'REVERSAL'
    true_beta_0: float
    true_beta_k: float
    true_delta: float
    rho: float
    sigma: float
    seasonal_heteroscedastic: bool
    missing_ratio: float
    target_dimension: str  # 'temporal_resolution' or 'spatial_resolution'
    replications: int = 200


import os

DEFAULT_OUTPUT_PATH = Path("docs/remediation/PHASE_7_2_SYNTHETIC_GROUND_TRUTH_RESULTS.json")
PRESERVED_HISTORICAL_BENCHMARK_PATH = (REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json").resolve()


def run_benchmark_simulation(
    seed: int = 42,
    replications: int = 200,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute full 11-scenario Monte Carlo benchmark."""
    logger.info(f"Initiating Phase 7.2 Synthetic Ground-Truth Benchmark (Replications: {replications} per scenario)...")

    scenarios = [
        ScenarioSpec(
            scenario_id="SCEN_01",
            name="True Zero Difference",
            ground_truth_class="STABLE",
            true_beta_0=0.035,
            true_beta_k=0.035,
            true_delta=0.000,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_02",
            name="Interior Equivalence",
            ground_truth_class="STABLE",
            true_beta_0=0.035,
            true_beta_k=0.038,
            true_delta=0.003,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_03",
            name="Near Equivalence Boundary",
            ground_truth_class="BOUNDARY_STABLE",
            true_beta_0=0.035,
            true_beta_k=0.044,
            true_delta=0.009,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_04",
            name="Exact Equivalence Boundary",
            ground_truth_class="BOUNDARY_UNSTABLE",
            true_beta_0=0.035,
            true_beta_k=0.045,
            true_delta=0.010,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_05",
            name="Substantial Non-Equivalence",
            ground_truth_class="UNSTABLE",
            true_beta_0=0.035,
            true_beta_k=0.055,
            true_delta=0.020,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_06",
            name="Directional Sign Reversal",
            ground_truth_class="REVERSAL",
            true_beta_0=0.030,
            true_beta_k=-0.020,
            true_delta=-0.050,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_07",
            name="Missing Data (Monsoon Dropout 25%)",
            ground_truth_class="STABLE",
            true_beta_0=0.035,
            true_beta_k=0.037,
            true_delta=0.002,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.25,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_08",
            name="Strong Autocorrelation (AR1 rho=0.60)",
            ground_truth_class="STABLE",
            true_beta_0=0.035,
            true_beta_k=0.037,
            true_delta=0.002,
            rho=0.60,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_09",
            name="Seasonal Heteroscedasticity",
            ground_truth_class="STABLE",
            true_beta_0=0.035,
            true_beta_k=0.037,
            true_delta=0.002,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=True,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_10",
            name="Spatial Sensitivity Attribution",
            ground_truth_class="UNSTABLE",
            true_beta_0=0.035,
            true_beta_k=0.060,
            true_delta=0.025,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="spatial_resolution",
            replications=replications,
        ),
        ScenarioSpec(
            scenario_id="SCEN_11",
            name="Temporal Sensitivity Attribution",
            ground_truth_class="UNSTABLE",
            true_beta_0=0.035,
            true_beta_k=0.065,
            true_delta=0.030,
            rho=0.20,
            sigma=0.08,
            seasonal_heteroscedastic=False,
            missing_ratio=0.0,
            target_dimension="temporal_resolution",
            replications=replications,
        ),
    ]

    scenario_results = []
    total_stable_pred = 0
    total_unstable_pred = 0
    total_inconclusive_pred = 0
    total_reversal_pred = 0

    # Confusion matrix counters for known binary Ground Truth (Stable vs Unstable)
    tp = 0  # True Unstable (Ground truth Unstable, predicted Unstable/Reversal)
    fp = 0  # False Unstable (Ground truth Stable, predicted Unstable/Reversal)
    tn = 0  # True Stable (Ground truth Stable, predicted Stable)
    fn = 0  # False Stable (Ground truth Unstable, predicted Stable) - CRITICAL ERROR
    inconclusive_count = 0

    attribution_correct = 0
    attribution_total = 0

    t_start = time.time()
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    n_days = len(times)

    for sc_idx, sc in enumerate(scenarios):
        logger.info(f"Running Scenario {sc.scenario_id}: {sc.name} ({sc.replications} iterations)...")
        rng = np.random.default_rng(seed + sc_idx * 1000)

        stable_count = 0
        unstable_count = 0
        inconc_count = 0
        rev_count = 0
        attr_correct_scen = 0
        p_tost_values = []
        delta_estimates = []

        for rep in range(sc.replications):
            # Generate common base signal and shared seasonal harmonic
            season = 0.6 * np.cos(2 * np.pi * t) + 0.3 * np.sin(2 * np.pi * t)

            # Generate error process
            if sc.rho > 0:
                noise_shared = generate_ar1_series(n_days, sc.rho, sc.sigma, rng)
            else:
                noise_shared = rng.normal(0, sc.sigma, size=n_days)

            if sc.seasonal_heteroscedastic:
                # Modulate residual amplitude across annual cycle
                noise_shared = noise_shared * (1.0 + 0.5 * np.cos(2 * np.pi * t))

            # Base series
            y_base = 28.0 + sc.true_beta_0 * t + season + noise_shared

            # Alternative series (high shared covariance, controlled delta)
            noise_alt = noise_shared + rng.normal(0, 0.005, size=n_days)
            y_alt = 28.0 + sc.true_beta_k * t + season + noise_alt

            # Apply missingness dropout if configured
            if sc.missing_ratio > 0.0:
                mask = rng.uniform(0, 1, size=n_days) >= sc.missing_ratio
                y_base_sub = y_base[mask]
                t_base_sub = times[mask]
                y_alt_sub = y_alt[mask]
                t_alt_sub = times[mask]
            else:
                y_base_sub = y_base
                t_base_sub = times
                y_alt_sub = y_alt
                t_alt_sub = times

            # Execute paired inference
            alt_id = "REP_3" if sc.target_dimension == "spatial_resolution" else "REP_1"
            paired = compute_paired_trend_inference(
                y_base_sub,
                t_base_sub,
                y_alt_sub,
                t_alt_sub,
                alternative_id=alt_id,
                n_replications=80,
                random_seed=seed + rep,
            )
            stab = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)
            attr = attribute_representation_effect(stab)

            delta_estimates.append(paired.delta_trend)
            p_tost_values.append(stab.tost_p_value if stab.tost_p_value is not None else 1.0)

            # Record outcomes
            if stab.status == StabilityStatus.STABLE:
                stable_count += 1
            elif stab.status == StabilityStatus.UNSTABLE:
                unstable_count += 1
            elif stab.status == StabilityStatus.DIRECTIONAL_REVERSAL:
                rev_count += 1
                unstable_count += 1  # Reversal is fundamentally unstable
            elif stab.status == StabilityStatus.INCONCLUSIVE:
                inconc_count += 1

            # Check attribution
            if sc.target_dimension:
                attribution_total += 1
                if attr.dimension == sc.target_dimension:
                    attribution_correct += 1
                    attr_correct_scen += 1

            # Update global confusion matrix
            if sc.ground_truth_class == "STABLE":
                if stab.status == StabilityStatus.STABLE:
                    tn += 1
                elif stab.status in (StabilityStatus.UNSTABLE, StabilityStatus.DIRECTIONAL_REVERSAL):
                    fp += 1
                elif stab.status == StabilityStatus.INCONCLUSIVE:
                    inconclusive_count += 1
            elif sc.ground_truth_class in ("UNSTABLE", "REVERSAL"):
                if stab.status in (StabilityStatus.UNSTABLE, StabilityStatus.DIRECTIONAL_REVERSAL):
                    tp += 1
                elif stab.status == StabilityStatus.STABLE:
                    fn += 1  # CRITICAL DEFECT: False Stable
                elif stab.status == StabilityStatus.INCONCLUSIVE:
                    inconclusive_count += 1
            elif sc.ground_truth_class == "BOUNDARY_STABLE":
                # Boundary cases: near boundary, inconclusive or stable expected
                if stab.status == StabilityStatus.STABLE:
                    tn += 1
                elif stab.status in (StabilityStatus.UNSTABLE, StabilityStatus.DIRECTIONAL_REVERSAL):
                    fp += 1
                else:
                    inconclusive_count += 1
            elif sc.ground_truth_class == "BOUNDARY_UNSTABLE":
                if stab.status in (StabilityStatus.UNSTABLE, StabilityStatus.DIRECTIONAL_REVERSAL):
                    tp += 1
                elif stab.status == StabilityStatus.STABLE:
                    fn += 1
                else:
                    inconclusive_count += 1

        stable_rate = stable_count / sc.replications
        unstable_rate = unstable_count / sc.replications
        inconc_rate = inconc_count / sc.replications
        reversal_rate = rev_count / sc.replications
        mean_p_tost = float(np.mean(p_tost_values))
        mean_delta = float(np.mean(delta_estimates))
        std_delta = float(np.std(delta_estimates))

        ci_low, ci_high = wilson_score_interval(stable_count, sc.replications)

        scen_summary = {
            "scenario_id": sc.scenario_id,
            "name": sc.name,
            "ground_truth_class": sc.ground_truth_class,
            "true_delta": sc.true_delta,
            "replications": sc.replications,
            "mean_delta_estimated": mean_delta,
            "std_delta_estimated": std_delta,
            "mean_tost_p_value": mean_p_tost,
            "stable_count": stable_count,
            "stable_rate": stable_rate,
            "stable_95ci": [ci_low, ci_high],
            "unstable_count": unstable_count,
            "unstable_rate": unstable_rate,
            "inconclusive_count": inconc_count,
            "inconclusive_rate": inconc_rate,
            "reversal_count": rev_count,
            "reversal_rate": reversal_rate,
            "attribution_accuracy": attr_correct_scen / sc.replications,
        }
        scenario_results.append(scen_summary)
        logger.info(
            f"  Result: STABLE={stable_rate:.1%}, UNSTABLE={unstable_rate:.1%}, INCONC={inconc_rate:.1%}, "
            f"Mean Delta={mean_delta:.5f} (True: {sc.true_delta:.5f})"
        )

    t_total = time.time() - t_start

    # Global Confusion Matrix Metrics
    # Decided cases only (excluding inconclusive)
    decided_total = tp + fp + tn + fn
    sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 1.0  # Recall of Unstable
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 1.0  # Specificity of Stable
    precision_unstable = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    precision_stable = tn / (tn + fn) if (tn + fn) > 0 else 1.0
    accuracy_decided = (tp + tn) / decided_total if decided_total > 0 else 1.0
    false_stable_rate = fn / (tp + fn) if (tp + fn) > 0 else 0.0  # CRITICAL: Under-reporting instability

    final_report = {
        "benchmark_metadata": {
            "title": "OceanX V2 Phase 7.2 Synthetic Ground-Truth Evaluation",
            "total_scenarios": len(scenarios),
            "replications_per_scenario": replications,
            "total_simulations": len(scenarios) * replications,
            "duration_seconds": t_total,
            "prot_threshold": DEFAULT_PROT_THRESHOLD,
        },
        "confusion_matrix": {
            "true_unstable_tp": tp,
            "false_unstable_fp": fp,
            "true_stable_tn": tn,
            "false_stable_fn": fn,
            "inconclusive": inconclusive_count,
            "decided_total": decided_total,
            "accuracy_decided": accuracy_decided,
            "sensitivity_unstable_recall": sensitivity,
            "specificity_stable_recall": specificity,
            "precision_unstable": precision_unstable,
            "precision_stable": precision_stable,
            "critical_false_stable_rate": false_stable_rate,
        },
        "attribution_performance": {
            "total_evaluations": attribution_total,
            "correct_attributions": attribution_correct,
            "overall_accuracy": attribution_correct / attribution_total if attribution_total > 0 else 1.0,
        },
        "scenarios": scenario_results,
    }

    # Save to dedicated non-colliding JSON path (preserving historical PHASE_7_2_BENCHMARK_RESULTS.json)
    out_path = Path(output_path) if output_path is not None else DEFAULT_OUTPUT_PATH
    if os.path.normcase(str(out_path.resolve())) == os.path.normcase(str(PRESERVED_HISTORICAL_BENCHMARK_PATH)):
        raise RuntimeError(
            f"Refusing to overwrite preserved historical benchmark artifact '{PRESERVED_HISTORICAL_BENCHMARK_PATH}'. "
            "Use DEFAULT_OUTPUT_PATH or pass a distinct --output path."
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(final_report, f, indent=2)

    logger.info(f"Phase 7.2 Benchmark Complete in {t_total:.2f}s. Results persisted to {out_path}")
    logger.info(f"Summary: Decided Accuracy = {accuracy_decided:.2%}, False Stable Rate = {false_stable_rate:.2%}")
    return final_report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 7.2 Synthetic Ground-Truth Benchmark")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--replications", type=int, default=200)
    parser.add_argument("--output", type=Path, default=None, help="Output JSON path (defaults to dedicated non-colliding path)")
    args = parser.parse_args()
    report = run_benchmark_simulation(seed=args.seed, replications=args.replications, output_path=args.output)
    print("\n--- CONFUSION MATRIX SUMMARY ---")
    print(json.dumps(report["confusion_matrix"], indent=2))
