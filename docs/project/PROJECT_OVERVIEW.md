# OceanX V2 — Project Overview & Research Charter

**Document ID:** `DOC-PROJ-OVERVIEW`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE**  
**Audience:** Human Researchers, Software Engineers, Independent Auditors, and AI Agents  

---

## 1. Executive Summary & Research Identity

### 1.1 Project Identity
- **Project Name:** OceanX (Version 2.0)
- **Official Research Title:**  
  **Representation-Aware Stability Analysis of Multisource Ocean Evidence**
- **Repository Root:** the OceanX repository root (path-independent)
- **Core Technology Stack:** Python 3.13 / Xarray / NumPy / SciPy / FastAPI / SQLite (WAL) / React 19 / TypeScript / Vite / Tailwind CSS / Plotly.js

### 1.2 Pilot Study Domain
- **Target Parameter:** Sea Surface Temperature (SST, in °C).
- **Primary Observational Dataset:** NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) v2.1 AVHRR-only.
- **Geographic Domain:** Bay of Bengal (Northern Indian Ocean).
  - Latitude: $5.0^\circ\text{N} \le \phi \le 15.0^\circ\text{N}$ ($40$ cells at $0.25^\circ$ spacing).
  - Longitude: $80.0^\circ\text{E} \le \lambda \le 90.0^\circ\text{E}$ ($40$ cells at $0.25^\circ$ spacing).
  - Total Grid Cells: $1,600$ ($40 \times 40$).
  - Official Land-Sea Mask: NOAA `lsmask.oisst.nc` ($M_i \ge 0.50$).
  - Admitted Ocean Cells: **1,517**.
  - Excluded Land Cells: **83**.
  - Effective Ocean Surface Area ($A_{\text{eff}}$): **1,152,651.66 km²** (computed via exact spherical quadrangle integration on WGS84 authalic sphere, $R_E = 6,371.0072\text{ km}$).
- **Temporal Baseline Window:** 5-year climatological window:
  - Start Date: `2021-01-01` (inclusive).
  - End Date: `2025-12-31` (inclusive).
  - Total Expected Daily Timesteps: **1,826 days** (accounting for leap year 2024).
- **Baseline Resolution:** Daily temporal resolution at $0.25^\circ$ spatial resolution.

---

## 2. Core Research Contribution

### 2.1 The Problem of Representation Fragility
A pervasive hazard in empirical oceanography, climate modeling, and marine data science is **representation fragility**: a scientific conclusion (such as a warming rate $\beta$, annual cycle phase shift $\theta$, or statistical significance flag $p < 0.05$) reported at a single arbitrary spatial or temporal resolution may fail, attenuate, or reverse when the underlying physical observations are aggregated at alternative, scientifically plausible scales.

Conventional data-science pipelines often optimize predictive metrics while treating the observational grid as an immutable given. **OceanX** is a research-grade stability auditing platform that subjects ocean evidence to controlled, paired representation transformations. It fundamentally distinguishes **statistical significance** (rejecting a null hypothesis of zero effect) from **scientific stability** (preserving conclusion equivalence within an operational corridor across evidence representations).

### 2.2 The Central Research Question
> **"How sensitive are empirical ocean-science findings to changes in evidence representation, and which representation dimensions contribute most to instability?"**

### 2.3 What OceanX Is and Is Not

```mermaid
flowchart TD
    subgraph YES["What OceanX IS"]
        A1["A representation-aware stability auditing platform"]
        A2["A rigorous framework distinguishing significance from stability"]
        A3["A paired econometric & bootstrap inference system"]
        A4["A single-source multi-representation sensitivity evaluator"]
        A5["A reproducible, provenance-tracked scientific workflow"]
    end
    subgraph NO["What OceanX IS NOT"]
        B1["NOT an ocean data fusion engine combining disparate instruments"]
        B2["NOT a multi-resolution visualization dashboard"]
        B3["NOT a generic AutoML or hyperparameter sensitivity tool"]
        B4["NOT a black-box AI/deep-learning forecasting model"]
        B5["NOT an imputation system that manufactures missing data"]
    end
```

---

## 3. The Eight-Stage Scientific Workflow

Every reproducible experiment in OceanX follows a strict 8-stage pipeline:

```mermaid
flowchart LR
    S1["1. Source Ingestion\n& Physical Masking"] --> S2["2. Baseline (REP_0)\nConstruction"]
    S2 --> S3["3. Controlled\nCoarsening/Aggregation"]
    S3 --> S4["4. Harmonic OLS\nRegression"]
    S4 --> S5["5. Uncertainty (HAC\n& Moving Block Boot)"]
    S5 --> S6["6. Paired Equivalence\n(TOST vs ±PROT)"]
    S6 --> S7["7. Single-Dimension\nAttribution"]
    S7 --> S8["8. Provenance Ledger\n& Scientific Report"]
```

1. **Source Data Acquisition & Validation:** Acquire NOAA OISST v2.1 daily observations, validate coordinates, physical SST ranges ($-3.0^\circ\text{C}$ to $45.0^\circ\text{C}$), and apply the official NOAA land-sea mask.
2. **Baseline Representation (REP_0):** Establish the native $0.25^\circ$ daily gridded field as the authoritative baseline for all subsequent comparisons.
3. **Controlled Alternative Representations (REP_1–REP_4):** Construct alternative representations exclusively from REP_0:
   - `REP_1`: Weekly aggregation ($0.25^\circ$, ISO 7-day calendar mean, $\ge 4$ valid days).
   - `REP_2`: Monthly aggregation ($0.25^\circ$, calendar month mean, $\ge 15$ valid days).
   - `REP_3`: Spatial coarsening ($0.50^\circ$, $2 \times 2$ fine-cell block average, $\ge 50\%$ valid ocean area).
   - `REP_4`: Spatial coarsening ($1.00^\circ$, $4 \times 4$ fine-cell block average, $\ge 50\%$ valid ocean area).
4. **Harmonic Regression:** Fit an identical OLS regression model with continuous solar time and annual harmonic cycles ($T = 1.0\text{ year}$) across all 5 representations.
5. **Autocorrelation & Uncertainty Quantification:** Calculate standard errors using Newey-West Heteroskedasticity and Autocorrelation Consistent (HAC) covariance matrices (Bartlett kernel) and Stationary Moving Block Bootstrap (MBB) with Politis–White automated block-length selection.
6. **Paired Comparison & Equivalence Testing:** Compute paired trend differences $\Delta\beta_k = \beta_k - \beta_0$ and paired covariance $\text{Var}(\Delta\beta_k) = \text{Var}(\beta_0) + \text{Var}(\beta_k) - 2\text{Cov}(\beta_0, \beta_k)$. Evaluate Two One-Sided Tests (TOST) against an operational equivalence margin $\pm\text{PROT} = \pm 0.010^\circ\text{C/year}$.
7. **Stability Classification & Attribution:** Classify each comparison as `STABLE`, `UNSTABLE`, or `INCONCLUSIVE`. Flag directional trend reversals ($|\Delta\beta| > 0.005^\circ\text{C/yr}$ with opposite signs). Attribute instability to the spatial dimension, temporal dimension, or interaction.
8. **Provenance & Reporting:** Record cryptographic SHA-256 hashes for data, configuration, algorithms, and runtime environment. Persist results in SQLite WAL and NetCDF artifacts. Generate exportable scientific reports (Markdown, JSON, CSV).

---

## 4. Architectural Overview & Single Mathematical Authority

The OceanX platform strictly enforces the **Single Mathematical Authority (SMA)** architectural pattern:

```
┌────────────────────────────────────────────────────────┐
│               React 19 / Vite Frontend                │
│       • Plotly.js Visualizations (Presentational)      │
│       • Zero statistical calculations in TypeScript    │
│       • Zod Schema Validation on all API payloads      │
└───────────────────────────▲────────────────────────────┘
                            │ HTTP JSON / REST (Port 8000)
┌───────────────────────────▼────────────────────────────┐
│                    FastAPI Backend                     │
│       • Pydantic v2 Request/Response Validation        │
│       • Route Controllers & Query Parameters           │
│       • Error Handling (RFC 7807 problem details)      │
└───────────────────────────▲────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│              Application & Orchestration               │
│       • OrchestrationService & ExperimentRunner        │
│       • ProcessPoolExecutor (CPU-bound isolation)      │
│       • SQLite WAL Persistence (oceanx_experiments.db) │
└───────────────────────────▲────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────┐
│          Scientific Engine (Single Authority)          │
│       • Pure Python / Xarray / NumPy / SciPy           │
│       • Ingestion, Geometry, Representations           │
│       • QR Decomposition OLS Solver                    │
│       • Newey-West HAC & Politis-White MBB             │
│       • TOST Equivalence & Stability Engine            │
└────────────────────────────────────────────────────────┘
```

### Architectural Tenets:
1. **Decoupled Scientific Core:** `oceanx/oceanx_engine/` has zero dependencies on FastAPI, SQLite, web servers, or React. It can be executed as a headless CLI or scientific library on high-performance computing clusters.
2. **Presentational Frontend:** The React interface never calculates warming trends, standard errors, p-values, or equivalence bands. It faithfully displays the authoritative outputs computed by Python.
3. **Immutability & Non-Imputation:** OceanX never interpolates, fills, or synthesizes missing observational pixels with zeros or averages. Missing satellite retrievals remain `NaN` and are accounted for by dynamic valid ocean support weighting.
4. **Reproducibility Guarantee:** Executing an identical experiment manifest with an identical seed produces bit-for-bit identical cryptographic hashes and floating-point parameters to $< 10^{-12}$.

---

## 5. Intended Audience & Key Stakeholders

- **Physical Oceanographers & Marine Scientists:** Evaluating whether reported warming trends in marginal seas are artifacts of spatial/temporal binning.
- **Climate Data Science Researchers:** Studying multiscale stability, econometric time-series methods, and empirical uncertainty quantification.
- **Academic Reviewers & Mini-Project Evaluators:** Auditing the mathematical rigor, software architecture, test depth, and scientific integrity of OceanX.
- **AI Agents & Automated Engineers:** Navigating the codebase, understanding constraints, implementing authorized remediation phases, and preserving research invariants.

---

## 6. Document Navigation

To explore the OceanX governance system, consult the following authoritative documents:

| Document | Purpose |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Deep architectural specifications, data flows, and concurrency models |
| [SCIENTIFIC_METHODOLOGY.md](SCIENTIFIC_METHODOLOGY.md) | Complete mathematical formulations, oceanographic contracts, and derivations |
| [ENGINEERING_STANDARDS.md](ENGINEERING_STANDARDS.md) | Mandatory coding, typing, testing, security, and Git discipline rules |
| [TESTING_AND_VERIFICATION.md](TESTING_AND_VERIFICATION.md) | Test layers, verification gates, and evidence conventions |
| [CONTRIBUTION_GUIDE.md](CONTRIBUTION_GUIDE.md) | Development setup, workflow, and review checklist |
| [SCIENTIFIC_DECISIONS.md](../decisions/SCIENTIFIC_DECISIONS.md) | Scientific decision records (SDR series) |
| [VERSION_RECONCILIATION.md](../operations/VERSION_RECONCILIATION.md) | Distribution version vs historical milestone labels |
| [PROJECT_STATUS_SUMMARY.md](../../submission/09_PROJECT_STATUS_SUMMARY.md) | Current verification ledger, open defects, and calibration gate status |
