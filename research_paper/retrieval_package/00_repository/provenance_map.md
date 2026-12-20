# Evidence Provenance Map

Each evidence JSON file, its top-level keys, and what scientific result it stores.
All files are under `docs/evidence/` relative to repository root.

---

## Core experiment results

### sensitivity_results.json (32 KB)
**Keys:** metadata, baseline_finding, summary_counts, dimension_scores, experiments  
**Stores:**
- Baseline finding: trend +0.08073837867954167 °C/yr, HAC SE 0.025396492828889436, p=0.0015020642962593701 (8-lag), R²=0.44060, N=1826
- 22 sensitivity experiments with full results (delta, CI, TOST p-value, stability_status, score_sk)
- Summary: 3 STABLE (EXP_S01, EXP_S02, EXP_S03), 18 INCONCLUSIVE, 0 UNSTABLE, 1 PHYSICALLY_UNSUPPORTED
- Dimension scores: Spatial Resolution 0.9993, Temporal Cadence 0.2000, Temporal Window 0.2000, Sampling & Missingness 0.2000, Observation Subsets 0.2006
- Archive audit: 1826 daily files present, 100% complete, fingerprint 2c5a22ea...

### trend_robustness/results.json (3.2 KB)
**Keys:** dataset, default_bandwidth_lags, models, observations, purpose, seasonal_diagnostic_calibration, seasonal_diagnostic_status, series_sha256  
**Stores:**
- Model A HAC results at 8/30/60/90 lags with SE, p-value, 95% CI
- Model B (semiannual) results: trend +0.057467 °C/yr, HAC SE 0.013142 (8-lag), p=0.00001296
- Residual autocorrelation at lags 1,8,30,60,90
- Lag-1 autocorrelation Model A: 0.9933967671845287
- seasonal_diagnostic_calibration: "CALIBRATION_NOT_ACCEPTED"

### seven_dimension_representation_evidence/results.json (560 KB)
**Stores:** Extended experiment results including all 22 experiments plus additional detail.

### seven_dimension_representation_evidence/experiment_manifest.json (108 KB)
**Stores:** Full experiment manifest with parameter configurations.

### seven_dimension_representation_evidence/implementation_matrix.json (8.3 KB)
**Stores:** Implementation status for all 7 representation dimensions.

### seven_dimension_representation_evidence/integrity_checksums.json (3.7 KB)
**Stores:** SHA-256 checksums for evidence integrity.

### seven_dimension_representation_evidence/reproducibility_report.json (13 KB)
**Stores:** Reproducibility verification report.

### seven_dimension_representation_evidence/failure_exclusion_report.json (14.7 KB)
**Stores:** Report on experiments excluded due to failure.

---

## Calibration evidence

### calibration_holdout_results.json (32 KB)
**Keys:** task_id, timestamp_utc, is_holdout, frozen_method_config, predeclared_acceptance_criteria, bootstrap_replications_B, total_elapsed_seconds, total_trials_executed, null_scenarios  
**Stores:**
- Holdout calibration: 88,000 total trials, B=4999 bootstrap
- MA(1) θ=+0.40: 60/3982 = 1.507%, Wilson 95% CI [1.172%, 1.934%], ceiling=1.5% → NOT ACCEPTED
- Governance: CALIBRATION_NOT_ACCEPTED
- Multiple null scenarios tested

### calibration_holdout_raw_records.json (35.6 MB)
**Stores:** Raw trial records for holdout calibration (very large file).

### calibration_dev_results.json (32 KB)
**Stores:** Development-phase calibration results (pre-holdout).

### label_calibration_model_b/results.json (7.1 KB)
**Stores:** Model B label calibration results.

---

## Benchmark evidence

### benchmark_results.json (18.8 KB)
**Keys:** benchmark_metadata, confusion_matrix, attribution_performance, scenarios  
**Stores:**
- 14 scenarios, 100 seeds each, 1,400 total simulations
- TP=652, TN=520, FP=29, FN=3, Inconclusive=196, Decided=1204
- Accuracy (decided)=0.9734, Sensitivity=0.9954, Specificity=0.9472
- false_stable_rate=0.004580152671755725 (= 3/655, stored as decimal)
- Attribution: 1400/1400 = 100% (single-factor scope)

### synthetic_validation/case_a.json (56 KB)
### synthetic_validation/case_b.json (196 KB)
### synthetic_validation/case_c.json (177 KB)
### synthetic_validation/case_engine.json (3.2 KB)
### synthetic_validation/case_missing.json (60.5 KB)
### synthetic_validation/case_reversed.json (34.1 KB)
### synthetic_validation/case_weakened.json (33 KB)
**Stores:** Per-case synthetic validation outputs.

### synthetic_validation/rerun_2026-12-18/case_engine.json (2.9 KB)
**Stores:** Re-run verification of case_engine on 2026-12-18.

---

## Multisource evidence

### multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json (43 KB)
**Stores:**
- ARGO–OISST descriptive co-location, January 2024
- 294 matched pairs, 23 unique dates, 18 platforms, 57 platform-day clusters
- mean_delta_c=0.070436, cluster_mean_delta_c=0.073837, sd=0.247652, rmse=0.257068, mae=0.166129
- All statistics computed over n=294 pairs
- Status: COMPATIBLE_WITH_LIMITATIONS, inference UNSUPPORTED

### multisource_results.json (18.1 KB)
**Stores:** Multisource analytical stress-testing results (Phase 7.4); includes candidate dataset descriptions for OISST, ARGO, RAMA, MODIS, ERA5.

---

## Margin and sensitivity

### margin_sensitivity/results.json (8.2 KB)
**Stores:** Classification results at alternative PROT margins.

### source_experiment_2021_2025/results.json (38.7 KB)
**Stores:** Source experiment results for 2021–2025 period.

### source_experiment_2021_2025/interval_coverage_check.json (1.0 KB)
**Stores:** Interval coverage verification.

### seasonal_model_evaluation/results.json (18.9 KB)
**Stores:** Model A vs Model B seasonal evaluation.

### seasonal_model_evaluation/comparisons_model_b.json (32.6 KB)
**Stores:** Detailed Model B comparisons.

### depth_sensitivity_rama_8s67e/results.json (52.7 KB)
**Stores:** Depth sensitivity using RAMA data at 8S/67E.

---

## Reproducibility evidence (docs/evidence/reproducibility/)

| File | Purpose |
|---|---|
| T1-RSI-OPTION-A.result.json (13 KB) | RSI Option A formula verification (synthetic cases) |
| T1-ATTRIBUTION-DIMENSIONS.result.json (10.8 KB) | Attribution dimension assignment verification |
| T1-CADENCE-ROUTING.result.json (5.5 KB) | Cadence routing verification |
| T1-DEPTH-UNSUPPORTED.result.json (4.8 KB) | Depth unsupported status verification |
| T1-PMBB-SEED-DETERMINISM.result.json (7.0 KB) | Bootstrap seed determinism test |
| T1-REPLAY-CANONICAL.result.json (5.2 KB) | Canonical replay verification |
| T1-STABILITY-PRECEDENCE.result.json (9.4 KB) | Stability classification precedence rules |
| T1-TOST-BOUNDARY-MATRIX.result.json (14.7 KB) | TOST boundary condition matrix |
| T2-CALIBRATION-GATE-REPRODUCTION.result.json (10.1 KB) | Calibration gate reproduction |
| T2-CROSS-CADENCE-INCONCLUSIVE.result.json (7.5 KB) | Cross-cadence INCONCLUSIVE reproduction |
| T2-PHASE7.3-DECISION-REGEN.result.json (8.2 KB) | Phase 7.3 decision regeneration |
| T2-PHASE7.4-DECISION-REGEN.result.json (7.2 KB) | Phase 7.4 decision regeneration |
| T2-REPRESENTATION-MATRIX.result.json (12.5 KB) | Representation matrix verification |
| RUN_MANIFEST_tier_1_fast_regression.json (3.8 KB) | Tier-1 test run manifest |
| RUN_MANIFEST_tier_2_scientific_regression.json (2.7 KB) | Tier-2 test run manifest |

---

## Figures (docs/evidence/figures/)
| File | Purpose |
|---|---|
| sensitivity_stability_forest_plot.svg (12.4 KB) | Forest plot of 22 sensitivity experiments |
| sensitivity_representation_radar.svg (3.1 KB) | Radar chart of representation scores |
| multisource_forest_plot.svg (7.1 KB) | Multisource comparison forest plot |
