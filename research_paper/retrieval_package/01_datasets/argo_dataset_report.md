# ARGO Dataset Report

## Source identification

| Field | Value |
|---|---|
| Provider | Ifremer / Global Argo Data Assembly Centre (GDAC) |
| Dataset name | ArgoFloats Core Temperature & Salinity Profiles |
| Dataset ID | argo_b404b0150aa7 |
| Parser version | 4B.1.0 |
| QC standard | Argo Reference Table 2 |
| Accepted QC flags | 1 (good data), 2 (probably good data) |
| Data mode | D (delayed-mode): 550 measurements; R (real-time): 28 measurements |

## Temporal and spatial coverage

| Field | Value |
|---|---|
| Study period | 2024-01-01 to 2024-01-31 (January 2024 only) |
| Geographic domain | Bay of Bengal: 5°N–15°N, 80°E–90°E |
| Unique calendar dates | 23 |
| Number of platforms (floats) | 18 |
| Number of profiles | 57 |

## Depth selection

| Field | Value |
|---|---|
| Depth window | 0–5 m (near-surface) |
| Minimum depth observed | 0.0 m |
| Maximum depth observed | 4.972 m |
| Total raw measurements | 578 |
| Excluded outside depth window | 280 |
| QC rejected | 4 |
| **Accepted measurements (n_pairs)** | **294** |

---

## All statistics — computed over n=294 pairs

| Statistic | Value | n | Status |
|---|---|---|---|
| mean_delta_c (ARGO − OISST) | +0.070436 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| cluster_mean_delta_c | +0.073837 °C | 57 clusters | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| median_delta_c | +0.0525 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| sd_delta_c | 0.247652 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| rmse_c | 0.257068 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| mae_c / mean_abs_error_c | 0.166129 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| min_delta_c | −1.028 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| max_delta_c | +1.110001 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p05_delta_c | −0.115999 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p95_delta_c | +0.431 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| naive_ci95_halfwidth_c | 0.028309 °C | 294 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |

Source: `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` → `statistical_outputs.descriptive_agreement`

---

## Investigation of "25 pairs" discrepancy

**The figure "25 pairs" does NOT appear in any evidence file or source code inspected.**

The evidence file contains only:
- n_pairs = 294 (all accepted measurements)
- n_clusters = 57 (unique platform-day combinations)
- n_days = 23 (unique calendar dates)
- n_platforms = 18 (unique float identifiers)

All summary statistics (mean, SD, RMSE, MAE) are explicitly computed over n=294. There is no subset of 25 pairs anywhere in the evidence JSON. The "25 pairs" claim in the reviewer's report cannot be traced to any evidence file. It may be an error in the review or a reference to an earlier draft version that no longer exists.

**Conclusion:** All ARGO statistics in the evidence are computed over n=294 pairs. No 25-pair subset exists in the current evidence.

---

## Platform-level breakdown (per_platform from evidence)

| Platform | n | mean_delta_c | sd_delta_c |
|---|---|---|---|
| 1902594 | 8 | +0.0185 | 0.113024 |
| 1902669 | 17 | −0.008823 | 0.048627 |
| 2902394 | 14 | +0.088643 | 0.085104 |
| 2902765 | 16 | +0.228876 | 0.209598 |
| 2902766 | 16 | +0.066876 | 0.094004 |
| 2902768 | 14 | +0.182644 | 0.186929 |
| 2902775 | 14 | +0.086144 | 0.077092 |
| 2903891 | 16 | +0.214688 | 0.135898 |
| 2903892 | 23 | +0.154436 | 0.267522 |
| 4903775 | 17 | −0.370529 | 0.497332 |
| 4903776 | 17 | +0.132471 | 0.055054 |
| 5907082 | 16 | +0.059625 | 0.053489 |
| 5907083 | 17 | +0.04506 | 0.193006 |
| 6990608 | 19 | +0.183159 | 0.203921 |
| 6990609 | 18 | +0.066167 | 0.128254 |
| 7901125 | 18 | −0.09311 | 0.384577 |
| 7901126 | 17 | +0.158059 | 0.197307 |
| 7901127 | 17 | +0.037178 | 0.136405 |

Sum of n: 8+17+14+16+16+14+14+16+23+17+17+16+17+19+18+18+17+17 = 294 ✓

---

## Independence assessment

**ARGO comparison is NOT independent validation of OISST.**

Reasons documented in the evidence:
1. ARGO profiling floats are one of the in-situ data sources incorporated into NOAA OISST v2.1 optimal interpolation. The comparison is therefore between a source and a product that partially uses it.
2. ARGO measures in-situ temperature at actual depths 0–5 m; OISST represents foundation SST at nominal 0.2 m. These are different physical quantities.
3. The ARGO support window (January 2024, 31 days) covers only 8.3% of one annual cycle — far less than the 365.25 days required for Model A trend identification.
4. The evidence file explicitly labels this: `"equivalence_claimed": false`, `"inference_performed": false`, `"statistical_inference_supported": false`.

**Approved characterization:** "Descriptive co-location comparison. Not independent validation."

---

## RAMA data status

Two RAMA datasets were ingested:
- **RAMA station rama_492a38ce44cd** (hourly, 2024-01-01 to 2024-01-03, 1,141 accepted measurements, 8°S/80.5°E): **OUTSIDE Bay of Bengal domain** — not used in analysis.
- **BOBOA station rama_d8316ed2aa34** (2021-01-01 to 2021-04-04): QC variable unavailable; 0 accepted measurements, all QC_UNAVAILABLE.

RAMA contributed **zero accepted observations** to the analysis.

---

## Cached source file

| File | Size (bytes) | SHA-256 |
|---|---|---|
| argo_2024-01-01_2024-01-31_5.00_15.00_80.00_90.00_0.0_5.0.nc | 28,968 | 7ced7c68b587e1ba0ce30ce8bfdd6f7ac6ce86a0a1409a840d2237775e6e51eb |
