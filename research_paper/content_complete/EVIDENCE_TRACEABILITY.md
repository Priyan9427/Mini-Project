# Evidence Traceability — OceanX Research Paper

All major numerical claims and their source locations.

| Claim | Value | Source file | Key / field |
|---|---|---|---|
| Baseline trend (Model A) | +0.08074 °C/yr | `docs/evidence/sensitivity_results.json` | `baseline_finding.trend_c_per_year` |
| Baseline HAC SE | 0.02540 °C/yr | `docs/evidence/sensitivity_results.json` | `baseline_finding.hac_se_c_per_year` |
| Baseline p-value (m=8) | 0.0015 | `docs/evidence/sensitivity_results.json` | `baseline_finding.p_value` |
| Baseline R² | 0.441 | `docs/evidence/sensitivity_results.json` | `baseline_finding.r_squared` |
| p-value at m=30 lags | 0.0637 | `docs/evidence/trend_robustness/results.json` | `models.model_a.inference[1].p_value` |
| p-value at m=60 lags | 0.1212 | `docs/evidence/trend_robustness/results.json` | `models.model_a.inference[2].p_value` |
| p-value at m=90 lags | 0.1134 | `docs/evidence/trend_robustness/results.json` | `models.model_a.inference[3].p_value` |
| Residual autocorrelation lag-1 | 0.993 | `docs/evidence/trend_robustness/results.json` | `models.model_a.residual_autocorrelation["1"]` |
| Total experiments | 22 | `docs/evidence/sensitivity_results.json` | `summary_counts.total_experiments` |
| STABLE count | 3 | `docs/evidence/sensitivity_results.json` | `summary_counts.stable_count` |
| INCONCLUSIVE count | 18 | `docs/evidence/sensitivity_results.json` | `summary_counts.inconclusive_count` |
| UNSTABLE count | 0 | `docs/evidence/sensitivity_results.json` | `summary_counts.unstable_count` |
| PHYSICALLY_UNSUPPORTED | 1 | `docs/evidence/sensitivity_results.json` | `summary_counts.physically_unsupported_count` |
| Score EXP_S01 (0.5°) | 0.9986 | `docs/evidence/sensitivity_results.json` | `experiments[3].score_sk` |
| Score EXP_S02 (1.0°) | 0.9996 | `docs/evidence/sensitivity_results.json` | `experiments[4].score_sk` |
| RSI Option A (computed) | 0.5996 | Computed: mean(0.2, 0.2, 0.9986302550693418, 0.9996024506467712) | Verified: 0.5995581764290283 |
| Dimension scores: Spatial Resolution | 0.9993 | `docs/evidence/sensitivity_results.json` | `dimension_scores["Spatial Resolution"]` |
| Dimension scores: Temporal Cadence | 0.2000 | `docs/evidence/sensitivity_results.json` | `dimension_scores["Temporal Cadence"]` |
| Benchmark total | 1400 | `docs/evidence/benchmark_results.json` | 14 scenarios × 100 seeds |
| Benchmark TP | 652 | `docs/evidence/benchmark_results.json` | `confusion_matrix.true_unstable_tp` |
| Benchmark TN | 520 | `docs/evidence/benchmark_results.json` | `confusion_matrix.true_stable_tn` |
| Benchmark FP | 29 | `docs/evidence/benchmark_results.json` | `confusion_matrix.false_unstable_fp` |
| Benchmark FN | 3 | `docs/evidence/benchmark_results.json` | `confusion_matrix.false_stable_fn` |
| Benchmark inconclusive | 196 | `docs/evidence/benchmark_results.json` | `confusion_matrix.inconclusive` |
| Benchmark accuracy (decided) | 97.3% | `docs/evidence/benchmark_results.json` | `confusion_matrix.accuracy_decided` |
| Benchmark sensitivity | 99.5% | `docs/evidence/benchmark_results.json` | `confusion_matrix.sensitivity_unstable_recall` |
| Benchmark specificity | 94.7% | `docs/evidence/benchmark_results.json` | `confusion_matrix.specificity_stable_recall` |
| False-stable rate | 0.46% | `docs/evidence/benchmark_results.json` | `confusion_matrix.critical_false_stable_rate` |
| Attribution accuracy | 100% | `docs/evidence/benchmark_results.json` | `attribution_performance.overall_accuracy` — SINGLE-FACTOR ONLY |
| Calibration MA(1) n_evaluated | 3982 | `docs/evidence/calibration_holdout_results.json` | `null_scenarios["MA(1) theta=+0.40"].n_evaluated` |
| Calibration MA(1) n_rejected | 60 | `docs/evidence/calibration_holdout_results.json` | `null_scenarios["MA(1) theta=+0.40"].n_p_rejected` |
| Calibration MA(1) rate | 0.0151 | `docs/evidence/calibration_holdout_results.json` | `null_scenarios["MA(1) theta=+0.40"].conditional_type_i_error` |
| Calibration Wilson CI lower | 0.0117 | `docs/evidence/calibration_holdout_results.json` | `null_scenarios["MA(1) theta=+0.40"].wilson_ci_95[0]` |
| Calibration Wilson CI upper | 0.0193 | `docs/evidence/calibration_holdout_results.json` | `null_scenarios["MA(1) theta=+0.40"].wilson_ci_95[1]` |
| Calibration acceptance ceiling | 0.015 | `docs/evidence/calibration_holdout_results.json` | `predeclared_acceptance_criteria.acceptable_conditional_type_i_range[1]` |
| Calibration B (sieve bootstrap) | 4999 | `docs/evidence/calibration_holdout_results.json` | `bootstrap_replications_B` |
| ARGO matched pairs | 294 | `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` | `comparability_contract.accepted_measurements` |
| ARGO unique dates | 23 | `docs/evidence/multisource_evidence/...` | `harmonization_manifest.oisst_days_available` |
| ARGO temporal coverage | 30.4 days | `docs/evidence/multisource_evidence/...` | `comparability_contract.observed_span_days` |
| ARGO annual cycle fraction | 8.3% | `docs/evidence/multisource_evidence/...` | `comparability_contract.annual_cycle_coverage_fraction` |
| ARGO depth filter | 0–5 m | `docs/evidence/multisource_evidence/...` | `harmonization_manifest.depth_window_m` |
| ARGO spatial tolerance | ≤25 km | `docs/evidence/multisource_evidence/...` | `harmonization_manifest.max_distance_km` |
| PROT margin | ±0.010 °C/yr | `oceanx/oceanx_engine/analysis/stability.py:38` | `DEFAULT_PROT_THRESHOLD` |
| HAC bandwidth (daily, N=1826) | m=8 lags | `oceanx/oceanx_engine/analysis/hac.py:65` | formula: round(4*(N/100)^(2/9)) with floor=7 |
| Bootstrap B (API default) | 200 | `oceanx/api/schemas.py:156` | `bootstrap_replications: int = Field(default=200)` |
| Bootstrap B (function default) | 500 | `oceanx/oceanx_engine/analysis/bootstrap.py:422` | `n_replications: int = 500` |
| Ocean cells | 1517 | `docs/SCIENTIFIC_VALIDATION.md` | NOAA lsmask.oisst.nc |
| Grid total cells | 1600 | study design | 40×40 at 0.25° |
| Observation period | 2021-01-01 to 2025-12-31 | `docs/evidence/sensitivity_results.json` | `metadata.study_period` |
| N daily files | 1826 | study design | 5 years × 365.25 |
| Margin sensitivity: same labels 0.001–0.020 | confirmed | `docs/evidence/margin_sensitivity/results.json` | sweep entries at PROT 0.001, 0.005, 0.010, 0.020 |
| Model B trend (semiannual) | +0.0575 °C/yr | `docs/evidence/trend_robustness/results.json` | `models.model_b.inference[0]` area (8 lags, low p) |
