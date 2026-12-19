"""Check how far the baseline OISST trend depends on two analysis choices.

1. The HAC bandwidth (production default for 1,826 daily values: 8 lags).
2. The seasonal model: Model A (annual, production) or Model B (annual + semiannual).

This is a sensitivity check after the fact. It changes no production setting, threshold or
governance value, and assigns no stability label. It reads the local OISST cache only.

Usage:
    python scripts/run_trend_robustness_check.py --output docs/evidence/trend_robustness/results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.hac import compute_frequency_aware_bandwidth, compute_hac_covariance
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS, HarmonicRegression

START, END = "2021-01-01", "2025-12-31"
EXTRA_BANDWIDTHS = (30, 60, 90)
RESIDUAL_LAGS = (1, 8, 30, 60, 90)


def evaluate_model(y: np.ndarray, years: np.ndarray, model: str, bandwidths: list[int]) -> dict:
    """Fit one seasonal model by least squares and report the trend error at each bandwidth."""
    X = HarmonicRegression(model_specification=model).construct_design_matrix(years)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    residuals = y - X @ beta
    dof = len(y) - X.shape[1]
    t_crit = float(stats.t.ppf(0.975, dof))
    trend = float(beta[1])

    inference = []
    for lags in bandwidths:
        se = float(np.sqrt(compute_hac_covariance(X, residuals, lags)[1, 1]))
        inference.append(
            {
                "bandwidth_lags": lags,
                "hac_se": se,
                "p_value": float(2 * stats.t.sf(abs(trend / se), dof)),
                "ci_95": [trend - t_crit * se, trend + t_crit * se],
            }
        )

    result = {
        "trend_c_per_year": trend,
        "annual_amplitude_c": float(np.hypot(beta[2], beta[3])),
        "r_squared": float(1 - residuals @ residuals / np.sum((y - y.mean()) ** 2)),
        "residual_autocorrelation": {
            str(k): float(np.corrcoef(residuals[:-k], residuals[k:])[0, 1]) for k in RESIDUAL_LAGS
        },
        "inference": inference,
    }
    if model == "model_b":
        result["semiannual_amplitude_c"] = float(np.hypot(beta[4], beta[5]))
    return result


def build_report(y: np.ndarray, times: pd.DatetimeIndex) -> dict:
    """Evaluate both seasonal models on one regional daily series."""
    years = (times - times[0]).days.to_numpy(dtype=float) / SOLAR_YEAR_DAYS
    default_lags, _ = compute_frequency_aware_bandwidth(len(y), cadence="daily")
    bandwidths = [default_lags, *EXTRA_BANDWIDTHS]
    diagnostic = HarmonicRegression().fit_single_series(years, y)["seasonal_diagnostic"]
    return {
        "purpose": "Sensitivity check after the fact. No stability label, threshold or governance value is affected.",
        "dataset": f"NOAA OISST v2.1, 5-15N 80-90E, {START} to {END}, regional daily mean",
        "observations": len(y),
        "series_sha256": hashlib.sha256(np.asarray(y, dtype="<f8").tobytes()).hexdigest(),
        "default_bandwidth_lags": default_lags,
        "models": {m: evaluate_model(y, years, m, bandwidths) for m in ("model_a", "model_b")},
        "seasonal_diagnostic_status": diagnostic["status"],
        "seasonal_diagnostic_calibration": "CALIBRATION_NOT_ACCEPTED",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    dataset = assemble_multi_year_dataset(START, END, allow_download=False)
    regional, _, _ = compute_regional_sst_series(dataset)
    report = build_report(np.asarray(regional.values, dtype=float), pd.DatetimeIndex(regional.time.values))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    for name, model in report["models"].items():
        print(name, f"trend={model['trend_c_per_year']:.5f}", f"R2={model['r_squared']:.3f}")
        for row in model["inference"]:
            print(f"  lags={row['bandwidth_lags']:3d} se={row['hac_se']:.4f} p={row['p_value']:.4f} "
                  f"95% CI [{row['ci_95'][0]:+.4f}, {row['ci_95'][1]:+.4f}]")
    print("seasonal diagnostic:", report["seasonal_diagnostic_status"])


if __name__ == "__main__":
    main()
