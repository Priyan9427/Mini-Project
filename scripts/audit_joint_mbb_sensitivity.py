"""
Deep Audit of Joint Moving Block Bootstrap (MBB) for Overlapping Temporal Windows.
Executes B = 5,000 bootstrap replications across multiple block lengths:
[15, 30, 45, 60, 79, 90, 120, 180, 365] days.
Evaluates both:
1. Residual Moving Block Bootstrap (RMBB): preserves fixed calendar harmonic cycle, resamples stationary residuals.
2. Raw Series Moving Block Bootstrap: resamples raw observational series directly.

Computes:
- Var(beta_1), Var(beta_2), Cov(beta_1, beta_2), Corr(beta_1, beta_2)
- Joint SE(Delta_beta) via empirical std and via covariance formula
- 90% and 95% Bootstrap Percentile Confidence Intervals
- Duality with Normal CIs
- Two-sided bootstrap p-value under H0: Delta_beta = 0
- Skewness and kurtosis of the bootstrap distribution
- Sensitivity to block length selection
"""

import json
import math
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
from scipy import stats

from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac


def run_joint_mbb_deep_audit(n_boot: int = 5000, seed: int = 42):
    print("=" * 80)
    print("JOINT MOVING BLOCK BOOTSTRAP (MBB) STATISTICAL AUDIT & SENSITIVITY")
    print(f"Replications: B = {n_boot} | Master Seed = {seed}")
    print("=" * 80)

    # 1. Load 5-Year NOAA OISST Data
    t0 = time.time()
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    times_all = pd.DatetimeIndex(ds.time.values)
    reg_da, _, _ = compute_regional_sst_series(ds)
    y_all = reg_da.values.astype(np.float64)
    n_total = len(y_all)
    t_years = (times_all - times_all[0]).total_seconds().values / (365.25 * 86400.0)
    omega = 2.0 * np.pi

    mask_w1 = times_all <= pd.Timestamp("2023-12-31")
    mask_w2 = times_all >= pd.Timestamp("2023-01-01")
    n_w1 = mask_w1.sum()
    n_w2 = mask_w2.sum()
    n_overlap = (mask_w1 & mask_w2).sum()

    print(f"Loaded 5-year series: N = {n_total} days ({times_all[0].date()} to {times_all[-1].date()})")
    print(f"Window 1 (Early 2021-2023): N1 = {n_w1}")
    print(f"Window 2 (Late  2023-2025): N2 = {n_w2}")
    print(f"Shared Overlap (Year 2023): N_overlap = {n_overlap} ({n_overlap/n_w1*100:.1f}%)")

    # Fit Full Model to obtain fitted values and residuals
    X_full = np.column_stack([np.ones(n_total), t_years, np.sin(omega * t_years), np.cos(omega * t_years)])
    inv_XtX_full = np.linalg.inv(X_full.T @ X_full) @ X_full.T
    beta_full = inv_XtX_full @ y_all
    y_hat_full = X_full @ beta_full
    resids_full = y_all - y_hat_full

    # Design matrices and projection matrices for W1 and W2
    t_w1 = t_years[mask_w1]
    X_w1 = np.column_stack([np.ones(n_w1), t_w1, np.sin(omega * t_w1), np.cos(omega * t_w1)])
    inv_XtX_w1 = np.linalg.inv(X_w1.T @ X_w1) @ X_w1.T
    beta_w1_obs = inv_XtX_w1 @ y_all[mask_w1]
    obs_b1 = beta_w1_obs[1]

    t_w2 = t_years[mask_w2]
    X_w2 = np.column_stack([np.ones(n_w2), t_w2, np.sin(omega * t_w2), np.cos(omega * t_w2)])
    inv_XtX_w2 = np.linalg.inv(X_w2.T @ X_w2) @ X_w2.T
    beta_w2_obs = inv_XtX_w2 @ y_all[mask_w2]
    obs_b2 = beta_w2_obs[1]

    obs_delta = obs_b2 - obs_b1

    print(f"\nObserved Window Slopes:")
    print(f"  Window 1 Trend (beta_1): {obs_b1:+.6f} °C/yr")
    print(f"  Window 2 Trend (beta_2): {obs_b2:+.6f} °C/yr")
    print(f"  Observed Difference:     {obs_delta:+.6f} °C/yr")

    block_lengths = [15, 30, 45, 60, 79, 90, 120, 180, 365]
    results_rmbb = {}
    results_raw = {}

    for mode in ["residual", "raw"]:
        print(f"\n" + "-" * 80)
        print(f"MODE: {mode.upper()} MOVING BLOCK BOOTSTRAP (B = {n_boot} replications)")
        print("-" * 80)
        target_results = results_rmbb if mode == "residual" else results_raw

        for b_len in block_lengths:
            rng = np.random.default_rng(seed + b_len)
            max_start = n_total - b_len + 1
            n_blocks = int(np.ceil(n_total / b_len))

            if mode == "residual":
                # Resample centered residuals
                resids_centered = resids_full - np.mean(resids_full)
                blocks = [resids_centered[i : i + b_len] for i in range(max_start)]
            else:
                # Resample raw observations directly
                blocks = [y_all[i : i + b_len] for i in range(max_start)]

            b1_boot = np.empty(n_boot, dtype=np.float64)
            b2_boot = np.empty(n_boot, dtype=np.float64)
            delta_boot = np.empty(n_boot, dtype=np.float64)

            for b in range(n_boot):
                draws = rng.integers(0, max_start, size=n_blocks)
                sampled_series = np.concatenate([blocks[idx] for idx in draws])[:n_total]

                if mode == "residual":
                    # Add resampled residuals to fixed calendar harmonic model
                    y_boot = y_hat_full + sampled_series
                else:
                    y_boot = sampled_series

                # Slices for W1 and W2 share the overlap indices exactly
                y_w1_b = y_boot[mask_w1]
                y_w2_b = y_boot[mask_w2]

                c1 = inv_XtX_w1 @ y_w1_b
                c2 = inv_XtX_w2 @ y_w2_b

                b1_boot[b] = c1[1]
                b2_boot[b] = c2[1]
                delta_boot[b] = c2[1] - c1[1]

            # Compute empirical statistics
            v1 = float(np.var(b1_boot, ddof=1))
            v2 = float(np.var(b2_boot, ddof=1))
            cov12 = float(np.cov(b1_boot, b2_boot)[0, 1])
            r12 = cov12 / (math.sqrt(v1) * math.sqrt(v2)) if v1 > 0 and v2 > 0 else 0.0

            se_emp = float(np.std(delta_boot, ddof=1))
            se_formula = math.sqrt(max(0.0, v1 + v2 - 2.0 * cov12))

            ci_90_pct = np.percentile(delta_boot, [5.0, 95.0]).tolist()
            ci_95_pct = np.percentile(delta_boot, [2.5, 97.5]).tolist()

            # Normal approximation CI
            mean_delta = float(np.mean(delta_boot))
            ci_95_norm = [mean_delta - 1.95996 * se_emp, mean_delta + 1.95996 * se_emp]

            # Two-sided p-value against H0: Delta = 0
            delta_null = delta_boot - mean_delta
            p_val = float(np.mean(np.abs(delta_null) >= np.abs(obs_delta)))

            # Distribution diagnostics
            skew = float(stats.skew(delta_boot))
            kurt = float(stats.kurtosis(delta_boot))

            rec = {
                "block_length": b_len,
                "replications": n_boot,
                "var_beta1": v1,
                "var_beta2": v2,
                "cov_beta1_beta2": cov12,
                "corr_r": r12,
                "se_empirical": se_emp,
                "se_formula": se_formula,
                "formula_discrepancy": abs(se_emp - se_formula),
                "ci_90_percentile": ci_90_pct,
                "ci_95_percentile": ci_95_pct,
                "ci_95_normal": ci_95_norm,
                "p_value_two_sided": p_val,
                "distribution_skewness": skew,
                "distribution_excess_kurtosis": kurt,
                "inconclusive": (p_val > 0.05) or (ci_95_pct[0] <= 0 <= ci_95_pct[1]),
            }
            target_results[str(b_len)] = rec

            print(
                f"  b={b_len:3d}d | Cov={cov12:+.5f} (r={r12:+.3f}) | "
                f"SE={se_emp:.5f} | 95% CI=[{ci_95_pct[0]:+.4f}, {ci_95_pct[1]:+.4f}] | "
                f"p={p_val:.4f} | Skew={skew:+.2f}, Kurt={kurt:+.2f}"
            )

    evidence = {
        "audit_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "n_replications": n_boot,
        "observed_values": {
            "beta_1": float(obs_b1),
            "beta_2": float(obs_b2),
            "delta_beta": float(obs_delta),
            "overlap_days": int(n_overlap),
            "overlap_ratio": float(n_overlap / n_w1),
        },
        "residual_mbb": results_rmbb,
        "raw_mbb": results_raw,
    }

    out_file = REPO_ROOT / "docs" / "remediation" / "JOINT_MBB_AUDIT_EVIDENCE.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2)
    print(f"\nAudit complete in {time.time()-t0:.2f}s. Saved to {out_file}")
    return evidence


if __name__ == "__main__":
    run_joint_mbb_deep_audit(n_boot=5000, seed=42)
