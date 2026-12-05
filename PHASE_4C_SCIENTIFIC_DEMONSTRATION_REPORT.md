# OCEANX V2 — PHASE 4C: SCIENTIFIC INTEGRATION & RESEARCH DEMONSTRATION REPORT (REMEDIATED EVIDENCE RECORD)

**Author:** OceanX Scientific Integration & Remediation Engineering  
**Date:** November 28, 2026  
**Overall Phase Status:** **`NOT APPROVED — BLOCKED PENDING P0-D (temporal.py) SCIENTIFIC APPROVAL & REPLAY RE-VERIFICATION`**  
**Phase:** Phase 4C — Scientific Integration & Research Demonstration  
**Primary Persisted Study Artifact:** `exp_noaa_oisst_20210101_20251231` (Bay of Bengal 5-Year Observational Study)  
**Protected Production DB Status:** `data/oceanx_experiments.db` (`21,262,336` bytes, SHA-256 `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` — UNTOUCHED)

---

> [!WARNING]
> **Governance & Reproducibility Block (`F4C-011` / P0-D):**  
> This report has been reconciled against the Phase 4C Forensic Audit (`PHASE_4C_FORENSIC_AUDIT_REPORT.md`, `PHASE_4C_DISCREPANCY_REGISTER.md`), persisted database records (`data/oceanx_experiments.db`), physical NetCDF archives (`data/cache/`), and ratified methodology records (`docs/decisions/SCIENTIFIC_DECISIONS.md`).  
> While P0/P1 UI, reporting, colocation, and security defects (`F4C-001`–`F4C-010`, `F4C-012`–`F4C-014`) have been remediated, `data/oceanx_experiments.db` records `0` persisted rows in `replay_verifications` (`status = NOT_RUN`), and executing `scripts/verify_real_provenance_replay.py` against the active untouched preprocessing module `oceanx/oceanx_engine/preprocessing/temporal.py` fails on `REP_1` (`-3.717272e-05 °C/yr`) and `REP_2` (`+6.601417e-05 °C/yr`) due to noon-UTC `end_dt` slicing dropping `2025-12-31T12:00:00`. Modifying `temporal.py` remains intentionally blocked pending explicit scientific approval and full post-fix replay re-verification. Accordingly, **Phase 4C is NOT ratified for release**.

---

## 1. Executive Summary & Core Research Contribution

OceanX Phase 4C integrates the Phase 1–4B analytical and data pipelines into a researcher-facing web platform demonstrating **Representation-Aware Stability Analysis of Multisource Ocean Evidence**:

1. **Baseline Scientific Finding (`REP_0`):** In `exp_noaa_oisst_20210101_20251231`, Bay of Bengal (`5.0°N–15.0°N, 80.0°E–90.0°E`) NOAA OISST v2.1 surface SST shows an empirical linear trend of **`+0.080738 °C/year`** (Newey-West HAC $\text{SE} = 0.025396^\circ\text{C/yr}$, $t = 3.1791$, $p = 0.001502$) over 2021-01-01 to 2025-12-31 ($N = 1,826$ days).
2. **Controlled Alternative Representations (`SDR-003`):** The identical underlying evidence is re-analyzed under four controlled one-factor-at-a-time (OAT) perturbations around `REP_0`: Weekly (`W-MON`, $N = 262$), Monthly (`MS`, $N = 60$), $0.50^\circ$ Daily ($N = 1,826$), and $1.00^\circ$ Daily ($N = 1,826$).
3. **Point-Estimate Envelope:** Estimated warming trends span **`+0.079442` to `+0.081818 °C/year`** (maximum $|\Delta_{\text{trend}}| = 0.001296^\circ\text{C/yr}$, within $\approx 1.61\%$ of baseline).
4. **Formal TOST Equivalence Testing (`SDR-006`, `SDR-009`):** Against $\text{PROT} = \pm 0.010^\circ\text{C/yr}$ ($\alpha = 0.05$, 90% CI), same-cadence spatial coarsenings (`REP_3`, `REP_4`) using Paired Moving Block Bootstrap are **`STABLE`**, while cross-cadence temporal aggregations (`REP_1`, `REP_2`) using approved Method A independent standard errors are **`INCONCLUSIVE`**. Directional reversals are **`0/4`**.
5. **Multidimensional OAT Attribution & Option A RSI (`SDR-008`):** Temporal aggregation accounts for **`98.17%`** (`98.2%`, $I_{\text{temporal}} = 0.001188^\circ\text{C/yr}$) of univariate point-estimate shift vs **`1.83%`** (`1.8%`, $I_{\text{spatial}} = 0.000022^\circ\text{C/yr}$) for spatial coarsening. Numerical `SDR-008` Option A RSI evaluates to **`0.599558`** (`0.5996`); the qualitative category `Representation-Sensitive` is displayed explicitly as **provisional descriptive guidance per `DOC-SPEC-RSI Section 3`**, not a ratified SDR standard.
6. **Empirical Multisource Integration:** Genuine Bay of Bengal ARGO profiles (`argo_b12b502e0dbd`: `18` floats, `57` profiles, `8,159` raw / `8,152` accepted levels), PMEL BOBOA (`rama_d8316ed2aa34`: `1` valid / `734` missing-or-NaN), and out-of-domain PMEL RAMA `8s65e` (`rama_492a38ce44cd`: `1,141` records across `16` depths at `8.0°S, 65.0°E`) provide physical context, with formal cross-sensor TOST equivalence strictly marked **`UNSUPPORTED`**. Descriptive colocation bias (`ARGO − NOAA`) is **`+0.0729 °C`** across `294` pairs (`23` dates in Jan 2024).
7. **Provenance Replay Status (`NOT_RUN` / Blocked):** Independent replay on current untouched code (`oceanx/oceanx_engine/preprocessing/temporal.py`) does not pass $< 10^{-12}$ parity (`REP_1`, `REP_2`), and `replay_verifications` has `0` persisted rows.

---

## 2. Study Definition & Spatial Domain Mask (`SDR-002`)

| Parameter | Verified Specification | Authoritative Source |
|---|---|---|
| **Study Domain** | Bay of Bengal ($5.0^\circ\text{N}\text{--}15.0^\circ\text{N},\ 80.0^\circ\text{E}\text{--}90.0^\circ\text{E}$) | `oceanx/oceanx_engine/config/settings.py`, `exp_noaa_oisst_20210101_20251231` |
| **Study Horizon** | `2021-01-01` to `2025-12-31` ($1,826$ calendar days, including 2024-02-29) | Persisted experiment manifest & NetCDF archive |
| **Observational Dataset** | NOAA Daily Optimum Interpolation SST (OISST) v2.1 (`AVHRR-only Daily`) | `data/cache/cache_manifest.json` |
| **Grid Mask Geometry** | $40 \times 40 = 1,600$ cells: **`1,517` ocean cells (`94.8125%`)**, **`83` excluded land cells (`5.1875%`)** | `data/ancillary/lsmask.oisst.nc` ($M_i \ge 0.50$), `oceanx/oceanx_engine/preprocessing/masks.py` |
| **Effective Ocean Area** | **`1,152,651.66 km²`** (`1152651.6589879193 km²`) | Spherical quadrangle integration ($R_E = 6371.007181\text{ km}$) |
| **Temporal Completeness** | $1,826 / 1,826$ verified NetCDF files ($0$ missing dates, $100.0\%$) | `data/cache/` & `data/cache/cache_manifest.json` |

---

## 3. Physical NetCDF Production Archive Status

Direct filesystem and SHA-256 verification of `data/cache/` confirms:
- **Archive Location:** `data/cache/` containing `1,826` daily files matching `oisst_bob_YYYYMMDD.nc`.
- **Canonical Manifest:** `data/cache/cache_manifest.json` (`1,257,234` bytes, managed by `oceanx/oceanx_engine/ingestion/cache.py:NetCDFCache`), $0$ SHA-256 checksum mismatches.
- **Mask File:** `data/ancillary/lsmask.oisst.nc` (`4,157,776` bytes).
- **Per-File Grid Integrity:** Every NetCDF file in `data/cache/` matches shape `(40, 40)` with `1,517` finite ocean SST pixels and `83` masked land cells (`NaN`), zero synthetic interpolation.

---

## 4. Baseline Observational Finding (`REP_0`)

Under baseline representation `REP_0` (`0.25°` daily spatial-mean OISST time series) using harmonic OLS with Newey-West HAC covariance (`oceanx/oceanx_engine/regression/harmonic.py:HarmonicRegression`, `oceanx/oceanx_engine/analysis/hac.py:fit_harmonic_regression_with_hac`):

- **Sample Size ($N$):** `1,826` daily observations (`1,517` ocean cells).
- **Linear Trend ($\hat{\beta}_1$):** **`+0.080738 °C/year`** (`+0.08073837867954167`).
- **Cumulative 5-Year Linear Change:** $\approx +0.404^\circ\text{C}$ over five calendar years (`+0.4037 °C`).
- **Newey-West HAC Standard Error:** **`0.025396 °C/year`** (`0.025396492828889436`).
- **95% HAC Confidence Interval:** **`[+0.030929, +0.130548] °C/year`**.
- **Two-Sided Hypothesis Test ($H_0: \beta_1 = 0$):** **`t = 3.1791`**, **`p = 0.001502`** ($0.0015020642962593701$).
- **Annual Harmonic Cycle & Fit:** Amplitude $A = \mathbf{0.720764^\circ\text{C}}$, phase $\theta = 2.8356\text{ rad}$ (peak day `166`), $\mathbf{R^2 = 0.4406}$, $\mathbf{\text{RMSE} = 0.5832^\circ\text{C}}$.

---

## 5. Controlled Alternative Representations Matrix (`SDR-003`)

Persisted estimates from `exp_noaa_oisst_20210101_20251231` (`oceanx/oceanx_engine/representation/builder.py`):

| Representation | Cadence | Spatial Grid | Ocean Cells | $N$ | Trend ($\hat{\beta}_1$) [°C/yr] | HAC SE [°C/yr] | $p$-value | $\Delta_{\text{trend}}$ vs `REP_0` |
|---|---|---|---:|---:|---:|---:|---:|---:|
| **`REP_0`** | Daily | $0.25^\circ \times 0.25^\circ$ | `1,517` | `1,826` | **`+0.080738`** | `0.025396` | `0.001502` | `0.000000` (Ref) |
| **`REP_1`** | Weekly (`W-MON`) | $0.25^\circ \times 0.25^\circ$ | `1,517` | `262` | **`+0.079442`** | `0.045229` | `0.080200` | `-0.001296` (`-1.61%`) |
| **`REP_2`** | Monthly (`MS`) | $0.25^\circ \times 0.25^\circ$ | `1,517` | `60` | **`+0.081818`** | `0.052714` | `0.126271` | `+0.001080` (`+1.34%`) |
| **`REP_3`** | Daily | $0.50^\circ \times 0.50^\circ$ | `383` | `1,826` | **`+0.080704`** | `0.025391` | `0.001505` | `-0.000034` (`-0.04%`) |
| **`REP_4`** | Daily | $1.00^\circ \times 1.00^\circ$ | `96` | `1,826` | **`+0.080748`** | `0.025404` | `0.001505` | `+0.000010` (`+0.01%`) |

All five estimated trends lie within **`+0.079442` to `+0.081818 °C/year`**, with maximum absolute discrepancy $|\Delta_{\text{trend}}| = 0.001296^\circ\text{C/yr}$.

---

## 6. Two One-Sided Tests (TOST) Equivalence Results (`SDR-006`, `SDR-009`)

Evaluated via `oceanx/oceanx_engine/analysis/stability.py` (`compute_tost_equivalence`, `resolve_comparison_uncertainty`, `classify_finding_stability`) and `oceanx/oceanx_engine/analysis/paired.py:compute_paired_trend_inference` against $\text{PROT} = \pm 0.010^\circ\text{C/yr}$ ($\alpha = 0.05$, 90% CI):

| Comparison | Dimension | Uncertainty Estimator | `se_method` | Effective SE [°C/yr] | Paired SE (PMBB) | 90% TOST CI [°C/yr] | Max TOST $p$ | Status |
|---|---|---|---|---:|---:|---|---:|---|
| **`REP_0 vs REP_1`** | Temporal (`W-MON`) | Method A Independent SE | `independent` | `0.079257` | `0.018365` *(diag)* | `[-0.131662, +0.129069]` | `0.456276` | **`INCONCLUSIVE`** |
| **`REP_0 vs REP_2`** | Temporal (`MS`) | Method A Independent SE | `independent` | `0.083395` | `0.039535` *(diag)* | `[-0.136093, +0.138252]` | `0.457408` | **`INCONCLUSIVE`** |
| **`REP_0 vs REP_3`** | Spatial ($0.50^\circ$) | Paired Moving Block Bootstrap | `paired` | `0.000051` | `0.000051` | `[-0.000119, +0.000050]` | `0.0` | **`STABLE`** |
| **`REP_0 vs REP_4`** | Spatial ($1.00^\circ$) | Paired Moving Block Bootstrap | `paired` | `0.000093` | `0.000093` | `[-0.000143, +0.000163]` | `0.0` | **`STABLE`** |

- Same-cadence spatial comparisons (`REP_3`, `REP_4`) share exact daily timestamps on 1D regional-mean series, enabling synchronous Paired Moving Block Bootstrap (`>99.8%` covariance variance reduction).
- Cross-cadence comparisons (`REP_1`, `REP_2`) use production-default Method A (`se_choice="auto"`), preserving conservative independent standard errors (`0.079257`, `0.083395`). Any quantile-synchronized `paired_se` logged alongside cross-cadence comparisons is diagnostic only and never used for formal TOST gating.
- Directional reversals observed: **`0 / 4`**.

---

## 7. Representation Stability Index — SDR-008 Option A (`rsi.py`)

Implemented verbatim in `oceanx/oceanx_engine/analysis/rsi.py` (`compute_representation_score`, `compute_rsi`, `categorize_rsi`):

$$S_k = \begin{cases}
1.0 - 0.40 \cdot \min(r_k, 1.0), & \text{if STABLE } \implies S_k \in (0.60, 1.00] \\
0.50 \cdot \max\!\left(0.40,\, \min\!\left(1.0,\, \frac{\text{PROT}}{W_{90,k}}\right)\right), & \text{if INCONCLUSIVE } \implies S_k \in [0.20, 0.50] \\
\dfrac{0.20}{\max(r_k, 1.0)}, & \text{if UNSTABLE } \implies S_k \in (0.00, 0.20] \\
0.0, & \text{if DIRECTIONAL\_REVERSAL}
\end{cases}$$

where $r_k = \dfrac{|\Delta_k|}{\text{PROT}}$ ($\text{PROT} = 0.010^\circ\text{C/yr}$) and $W_{90,k} = \max(|\text{ci}_{90,\text{lower}}|, |\text{ci}_{90,\text{upper}}|)$.

### Exact Persisted Derivation (`exp_noaa_oisst_20210101_20251231`):
- **`REP_1` (`INCONCLUSIVE`):** $\text{CI}_{90} = [-0.131662, +0.129069] \implies W_{90} = 0.131662 \implies \text{PROT}/W_{90} = 0.07595 < 0.40 \implies S_1 = 0.50 \times 0.40 = \mathbf{0.2000}$
- **`REP_2` (`INCONCLUSIVE`):** $\text{CI}_{90} = [-0.136093, +0.138252] \implies W_{90} = 0.138252 \implies \text{PROT}/W_{90} = 0.07233 < 0.40 \implies S_2 = 0.50 \times 0.40 = \mathbf{0.2000}$
- **`REP_3` (`STABLE`):** $|\Delta_3| = 0.00003424 \implies r_3 = 0.003424 \implies S_3 = 1.0 - 0.40(0.003424) = \mathbf{0.998630}$
- **`REP_4` (`STABLE`):** $|\Delta_4| = 0.00000994 \implies r_4 = 0.000994 \implies S_4 = 1.0 - 0.40(0.000994) = \mathbf{0.999602}$
- **Dimensional Sub-Indices:** $\text{RSI}_{\text{temporal}} = \mathbf{0.2000}$, $\text{RSI}_{\text{spatial}} = \mathbf{0.999116}$
- **Coverage & Reversal Penalty:** Coverage $= 4/4 = 1.00$; reversals $= 0$ (no reversal cap applied).
- **Authoritative Numerical RSI (`SDR-008`):** **`0.599558`** (`0.5996`).
- **Qualitative Category Governance Disclosure (`F4C-002`):** Mapping `0.599558` to **`Representation-Sensitive`** uses `DOC-SPEC-RSI Section 3` (`0.40–0.59`) as **provisional descriptive guidance only**; qualitative category brackets are **not** formally ratified SDR acceptance thresholds.

---

## 8. Multidimensional OAT Attribution (`attribution.py`)

Implemented in `oceanx/oceanx_engine/analysis/attribution.py:compute_multidimensional_attribution()`:

$$I_d = \frac{1}{|K_d|} \sum_{k \in K_d} |\Delta_k|, \qquad W_d = \frac{I_d}{\sum_m I_m} \times 100\%$$

| Dimension | Comparisons | Mean Absolute Shift ($I_d$) [°C/yr] | Attribution Share ($W_d$) | Status |
|---|---:|---:|---:|---|
| **Temporal Aggregation** | `2` (`REP_1`, `REP_2`) | **`0.001188`** (`0.00118780`) | **`98.17%`** (`98.2%`) | **DOMINANT** |
| **Spatial Aggregation** | `2` (`REP_3`, `REP_4`) | **`0.000022`** (`0.00002209`) | **`1.83%`** (`1.8%`) | Minor Contributor |
| **Sampling Density** | `0` (Unconstrained) | `Not evaluated` | `Not evaluated` | Inactive in canonical 5Y run |

**Design Scope Disclosure:** Attribution evaluates univariate OAT perturbations anchored at `REP_0`; simultaneous cross-factor interactions (`spatial × temporal × sampling`) are unmodeled, and weights reflect point-estimate shifts separately from inference uncertainty.

---

## 9. Empirical Multisource Integration (`multisource_catalog.db`, `depth.py`)

### 9.1 In-Situ ARGO Profiling Floats (`argo_b12b502e0dbd` — Jan 2024)
- **Platforms / Profiles:** `18` floats, `57` vertical profiles in Bay of Bengal.
- **QC Accounting:** `8,159` raw levels $\rightarrow$ **`8,152` QC-accepted levels**, `7` QC-rejected (`rejected_qc_measurements`), `0` missing/NaN (`rejected_missing_or_nan`), `depth_max = 2014.6957 m` (via Saunders & Fofonoff 1976 in `oceanx/oceanx_engine/representation/depth.py`).
- **Discrete Non-Interpolated Depth Bins (`DEFAULT_DEPTH_BINS`):**

| Bin ID | Exact Bounds (`depth.py`) | Count ($n$) | Mean Temp (°C) |
|---|---|---:|---:|
| `BIN_0_5` | `[0, 5) m` | `294` | `28.2238` |
| `BIN_5_20` | `[5, 20) m` | `372` | `28.2202` |
| `BIN_20_50` | `[20, 50) m` | `254` | `28.1472` |
| `BIN_50_100` | `[50, 100) m` | `425` | `24.3239` |
| `BIN_100_200` | `[100, 200) m` | `854` | `16.7128` |
| `BIN_200_500` | `[200, 500) m` | `1,329` | `11.3985` |
| `BIN_500_2000` | `[500, 2000] m` | `4,613` | `6.1207` |

*(Sum of the 7 bins in `[0, 2000] m` = **`8,141` levels**; **`11` additional QC-accepted levels lie deeper than `2000 m`** up to `2014.6957 m`, reconciling strictly to **`8,141 + 11 = 8,152` total accepted levels**.)*

### 9.2 PMEL BOBOA Mooring (`rama_d8316ed2aa34` — `15.0°N, 90.0°E`)
- **Accounting:** `735` total records ingested (`2021-01-01 to 2021-04-04` ERDDAP pull); **`1` valid observation** (`28.01 °C` at `1.0 m` on `2021-01-01T00:17:00Z`), **`734` missing/NaN telemetry dropouts rejected (`rejected_missing_or_nan`)**. Marked **`NOT_COMPATIBLE`** / **`UNSUPPORTED`**.

### 9.3 PMEL RAMA Mooring (`rama_492a38ce44cd` — Station `8s65e`, WMO `14048`)
- **Accounting:** **`1,141` QC-accepted records** across **`16` depths** (`[1, 3, 5, 7, 10, 14, 20, 29, 40, 60, 80, 100, 120, 140, 180, 500] m`).
- **Geographic Exclusion:** Sits at **`8.0°S, 65.0°E`** (Tropical Indian Ocean), strictly outside Bay of Bengal (`5°N–15°N, 80°E–90°E`). Marked **`NOT_COMPATIBLE`**.

---

## 10. NOAA–ARGO Descriptive Colocation Diagnostic (`multisource_service.py`)

Computed via `oceanx/api/services/multisource_service.py:_compute_colocated_diagnostic()` (`diff = ARGO - NOAA`):
- **Overlap:** `294` colocated near-surface ($\le 5.0\text{ m}$) pairs across `23` NOAA dates (Jan 2024).
- **Mean Bias (`ARGO − NOAA`):** **`+0.0729 °C`** (`+0.072885 °C`: ARGO near-surface `0–5 m` temperatures average `~0.073 °C` warmer than NOAA OISST v2.1; conversely `NOAA − ARGO = -0.0729 °C`).
- **RMSE:** **`0.2595 °C`** (`0.259515 °C`).
- **Difference Range (`ARGO − NOAA`):** Minimum **`-1.028 °C`**, Maximum **`+1.110 °C`**.
- **Inference Boundary:** Strictly `DESCRIPTIVE_ONLY`; formal cross-sensor TOST equivalence is **`UNSUPPORTED`**.

---

## 11. Security, Architecture & Provenance Replay Remediation Status

- **Credential Removal (`F4C-010`, FIXED):** Removed hardcoded `key-tenant-alpha` auto-login from `frontend/src/main.tsx` and ephemeralized `frontend/playwright.config.ts` / `frontend/e2e/oceanx.spec.ts` runtime API key injection. Production bundle `frontend/dist/` contains zero hardcoded credentials; runtime users authenticate explicitly via `AuthSessionModal` (`sessionStorage`).
- **Honest Replay Ledger (`F4C-011`, PARTIALLY REMEDIATED / BLOCKED BY P0-D):** `oceanx/reporting/stability_report.py:_build_replay_status_section()` and `InterpretationView` / `ReportsView` now strictly inspect `replay_verifications` (`NOT_RUN`, `PASSED`, `FAILED`, `RUNNING`, `ERROR`, `UNKNOWN`). Because `data/oceanx_experiments.db` contains `0` replay rows and `oceanx/oceanx_engine/preprocessing/temporal.py` remains locked under P0-D scientific governance hold, `exp_noaa_oisst_20210101_20251231` reports **`NOT_RUN` (`UNVERIFIED`)**.

---

## 12. Researcher Interface & Consolidated 18-Section Report Alignment

- **`frontend/src/views/ReportsView.tsx`:** Fixed `bounding_box` object rendering, dynamically computes `PROT`, joins `section_6` & `section_7` trends/TOST classifications, renders `section_8` Option A RSI (with provisional note) & attribution weights, renders full ARGO bin table (`+ >2000m` tail), RAMA `16` depths, BOBOA rejection accounting, and honest Section 16 replay states.
- **`frontend/src/views/InterpretationView.tsx`:** Purged all hardcoded synthetic and legacy SE, cadence, attribution, and cumulative-trend fallback constants; binds Banner & Cards A–H strictly to persisted API report sections and renders SDR-008 Option A formulas alongside provisional qualitative band disclosures.
- **`frontend/src/views/DashboardView.tsx`:** Hydrates showcase and workspace metrics dynamically from `workspaceSummary` / `dsSum` and withholds ungrounded empirical numbers when unauthenticated.
- **`frontend/src/components/demonstrationStages.ts` & `DemonstrationStepper.tsx`:** Reconciled all 13 stages to SDR-003/008/009 values (`HAC SE 0.02540`, `W-MON`/`MS`, `98.2%/1.8%`, `1,517/83`, `ARGO − NOAA`, truthful ledger check) and added an active-experiment context badge flagging when the active run differs from the 5-year reference walkthrough.
- **`frontend/src/views/StabilityAnalysisView.tsx` & `MultisourceView.tsx`:** Added SDR-008 Option A equations + provisional disclosure and explicit `ARGO/In-situ − NOAA` + `>2000m` depth-tail annotations.

---

## 13. Verification Evidence & Final Verdict

*(See companion [PHASE_4C_ACCEPTANCE_CHECKLIST.md](PHASE_4C_ACCEPTANCE_CHECKLIST.md) for verified post-remediation check status and exact test counts.)*

**FINAL GOVERNANCE STATUS:** **`NOT APPROVED — REMEDIATED FOR P0/P1 INTEGRITY; BLOCKED PENDING SCIENTIFIC APPROVAL OF P0-D (temporal.py) AND FULL REPLAY RE-VERIFICATION (< 1e-12 PARITY)`**.
