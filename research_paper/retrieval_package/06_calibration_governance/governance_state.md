# Scientific Governance State
**Source:** docs/evidence/calibration_holdout_results.json + docs/evidence/sensitivity_results.json
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

## Governance Flags

| Flag | Value | Source |
|---|---|---|
| Overall classification | **INCONCLUSIVE** | sensitivity_results.json summary_counts |
| SCIENTIFICALLY_VALIDATED | **0** | CLAUDE.md + calibration status |
| CALIBRATION_NOT_ACCEPTED | **TRUE** | calibration_holdout_results.json method_status |
| STABLE experiments | **3 of 22** | sensitivity_results.json summary_counts |
| UNSTABLE experiments | **0 of 22** | sensitivity_results.json summary_counts |
| INCONCLUSIVE experiments | **18 of 22** | sensitivity_results.json summary_counts |
| RSI | **0.5996 (provisional)** | sensitivity_results.json dimension_scores |

## Mandatory interpretive rules

1. **INCONCLUSIVE ≠ STABLE.** Eighteen inconclusive results do not establish stability or instability.
2. **CALIBRATION_NOT_ACCEPTED** means the seasonal diagnostic sieve bootstrap has not been validated for MA(1) θ=+0.40 processes.
3. **RSI = 0.5996 is NOT a probability** and NOT a validated confidence score. It is a provisional composite index near its design ceiling.
4. **Five years of data is insufficient for climate attribution.** The warming trend (+0.0807 °C/yr) is bandwidth-sensitive and not robustly established.
5. **ARGO comparison is NOT independent validation.** ARGO float data contribute to OISST's upstream optimal interpolation.
6. **Synthetic benchmark accuracy does not validate real-world performance.**

## What OceanX CAN claim

- A reproducible framework exists for testing representation-aware SST trend sensitivity.
- Spatial coarsening to 0.5°, 1.0°, and 2.0° produces STABLE classifications within PROT=±0.010 °C/yr.
- Temporal and other representations are INCONCLUSIVE due to insufficient statistical power (5-year record too short).
- The calibration gate failed for MA(1) θ=+0.40 dependence.
- The system is evidence-transparent and reproducible.

## What OceanX CANNOT claim

- The warming trend is robustly established (bandwidth-sensitive, p=0.064 at 30 lags).
- The SST trend is scientifically validated.
- The RSI reflects moderate stability.
- Five years establishes a long-term climate trend.
- ARGO data provides independent validation.
