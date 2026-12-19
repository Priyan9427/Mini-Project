# OceanX Claims Register
*Every major paper claim with supporting evidence, verification status, and caveats.*

| # | Claim | Evidence File | Verified? | Caveat |
|---|-------|--------------|-----------|--------|
| 1 | 1,826 daily files, 100% complete, Bay of Bengal 2021-2025 | `sensitivity_results.json:metadata.archive_audit` | YES | None |
| 2 | 1,517 admitted ocean cells of 1,600 total (0.25°) | `sensitivity_results.json:metadata` | YES | Mask: `data/ancillary/lsmask.oisst.nc` |
| 3 | Baseline trend = +0.08074 °C/yr (Model A, 8-lag HAC) | `sensitivity_results.json:baseline_finding.trend_c_per_year` | YES | At 8-lag default only |
| 4 | Baseline HAC SE = 0.02540 °C/yr | `sensitivity_results.json:baseline_finding.hac_se_c_per_year` | YES | At 8-lag default |
| 5 | Baseline p-value = 0.0015 at m=8 lags | `trend_robustness/results.json:models.model_a.inference[0].p_value` | YES | At 8 lags ONLY. p=0.064 at 30 lags |
| 6 | At 30 lags p=0.064; at 60 lags p=0.121 | `trend_robustness/results.json` | YES | Mandatory disclosure |
| 7 | 22 experiments: 3 STABLE, 18 INCONCLUSIVE, 1 UNSUPPORTED | `sensitivity_results.json:summary_counts` | YES | None |
| 8 | STABLE: EXP_S01 (0.50°), EXP_S02 (1.00°), EXP_S03 (2.00°) | `sensitivity_results.json:experiments[3,4,5].stability_status` | YES | None |
| 9 | RSI Option A = 0.5995581764290283 | Computed from scores: (0.2+0.2+0.9986302550693418+0.9996024506467712)/4 | YES | Provisional, near design ceiling ~0.60 |
| 10 | Design ceiling ~0.60 due to weekly/monthly always INCONCLUSIVE | Structural: SE~0.08 >> PROT 0.010 | YES | Must be disclosed |
| 11 | 1,400 synthetic evaluations (14×100 seeds, B=200) | `benchmark_results.json:benchmark_metadata` | YES | Synthetic data only |
| 12 | Confusion matrix: TP=652, FP=29, TN=520, FN=3, INC=196 | `benchmark_results.json:confusion_matrix` | YES | Decided-case denominators |
| 13 | 97.3% accuracy on decided 1,204 cases | `benchmark_results.json:confusion_matrix.accuracy_decided` | YES | Decided subset only (86% coverage) |
| 14 | 99.5% sensitivity (TPR) | Computed: 652/(652+3) | YES | None |
| 15 | 94.7% specificity (TNR) | Computed: 520/(520+29) | YES | None |
| 16 | 0.46% false-stable rate | `benchmark_results.json:confusion_matrix.critical_false_stable_rate` | YES | Denominator = 655 true unstable |
| 17 | 100% attribution accuracy | `benchmark_results.json:attribution_performance.overall_accuracy` | YES | SINGLE-FACTOR ONLY. Joint-effect Case C excluded from benchmark |
| 18 | 0% naive t-test detection rate | Per-scenario `baseline_comparisons.naive_diff_significant_rate` values | YES | Naive = two-sample t-test at p<0.05 |
| 19 | Calibration: 60/3982 = 1.507%, Wilson CI [1.17%, 1.93%] | `calibration_holdout_results.json:"MA(1) theta=+0.40"` | YES | Pre-declared ceiling exceeded |
| 20 | CALIBRATION_NOT_ACCEPTED | `calibration_holdout_results.json:frozen_method_config.method_status` | YES | None |
| 21 | B=4,999 for sieve bootstrap | `calibration_holdout_results.json:bootstrap_replications_B` | YES | Different from MBB B=200 |
| 22 | ARGO: 294 pairs, 23 dates, mean Δ=+0.0704 °C | `multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` | YES | Descriptive only; no TOST |
| 23 | ARGO coverage: 30.4 days | `multisource_evidence:observed_span_days` | YES | 8.3% of annual cycle |
| 24 | PROT = ±0.010 °C/yr is exploratory | SDR-011, `margin_sensitivity/results.json` (labels unchanged 0.001-0.020) | YES | No derivation; must be disclosed |
| 25 | HAC bandwidth for daily: m=round(4·(N/100)^(2/9)), floor=7 | `analysis/hac.py:compute_frequency_aware_bandwidth` | YES | Floor of 7 is implementation-specific |
| 26 | B=200 for sensitivity experiments | `api/schemas.py:bootstrap_replications:Field(default=200)` | YES | Function default is 500; API path uses 200 |
| 27 | No OceanX gap-filling | `preprocessing/missing.py:5` explicit exclusion | YES | OISST is upstream OI product |
| 28 | 5 of 7 dimensions executable | `representation/dimensions.py:DIMENSION_CAPABILITIES` | YES | Depth: UNSUPPORTED; composition: feasibility only |
| 29 | SCIENTIFICALLY_VALIDATED = 0 | Governance constant | YES | Cannot be changed |
| 30 | INCONCLUSIVE overall | Governance classification | YES | Cannot be changed |
