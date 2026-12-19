# OceanX — A Domain-Aware Scientific Robustness Assessment and Decision-Support Platform for Oceanographic Data Analysis

**Representation-aware stability analysis for oceanographic trend findings.**

OceanX is a research platform that asks a question a conventional trend analysis does not answer: *would this oceanographic conclusion survive an equally defensible re-expression of the same observations?* It builds alternative spatial, temporal, sampling, and subdomain representations of one baseline dataset, compares each alternative against the baseline under a fixed equivalence margin, and reports whether the finding is `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or `DIRECTIONAL_REVERSAL`.

> **Research status and boundary.** OceanX is a research system, **not** a validated operational oceanographic service and **not** an approved operational decision instrument. Its current scientific governance status is **`INCONCLUSIVE`**, its seasonal calibration gate is **`CALIBRATION_NOT_ACCEPTED`**, and **`SCIENTIFICALLY_VALIDATED = 0`**. The Representation Stability Index (RSI) is provisional descriptive guidance only. Read [docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md) before using or citing any result.

> **Release state (2026-12-19).** This is the production release on `main`. The engineering branch `reconcile/local-improvements` was merged via [PR #1](https://github.com/Priyan9427/Mini-Project/pull/1) after a full audit, reconciliation, and verification pass. The production database has been migrated to schema v7. All test suites pass. Scientific governance is unchanged from the initial public release.

| Governance item | Current value |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Seasonal calibration gate | **`CALIBRATION_NOT_ACCEPTED`** |
| Fully validated scientific claims | **`SCIENTIFICALLY_VALIDATED = 0`** |
| Trend, annual and semiannual cycles (primary estimate) | **`+0.0575 °C/year`**, not established as different from zero (SDR-012) |
| Trend, annual cycle only (application default) | `0.08073837867954062 °C/year`, biased upward by the omitted semiannual cycle |
| RSI Option A (provisional) | **`0.5995581764290283`** (SDR-010; the earlier value `0.5959143907173985` is withdrawn) |
| Equivalence margin | `±0.010 °C/year`, **exploratory** (SDR-011) |
| Representation dimensions fully executable | **5 of 7** (executable is not the same as scientifically validated) |

**Contents:** [1. Introduction](#1-introduction) · [2. Research objectives](#2-research-objectives) · [3. Representation dimensions](#3-the-seven-canonical-representation-dimensions) · [4. Scientific methodology](#4-scientific-methodology) · [5. Architecture](#5-architecture) · [6. Technology stack](#6-technology-stack) · [7. Data sources and scientific scope](#7-data-sources-and-scientific-scope) · [8. Verified experimental results](#8-verified-experimental-results) · [9. Capability status](#9-capability-status) · [10. Limitations and future work](#10-limitations-and-future-work) · [11. Installation and execution](#11-installation-and-execution) · [12. Repository structure](#12-repository-structure) · [13. Reproducibility, evidence, and contribution](#13-reproducibility-evidence-and-contribution) · [14. License and citation](#14-license-and-citation)

## 1. Introduction

A single oceanographic trend estimate depends on analytical choices that are often treated as neutral: spatial grid resolution, temporal cadence, observation window, sampling density, and spatial domain. Re-running the same regression at a different resolution or cadence can change the estimate, the confidence interval, and even the sign of the conclusion. Reporting only the baseline representation hides that sensitivity.

OceanX makes those choices explicit. It:

1. ingests and validates the NOAA OISST v2.1 daily-mean SST analysis (blended satellite and in-situ observations; see §7), and exposes ingestion/QC adapters for ARGO and RAMA for descriptive work;
2. builds a baseline representation and alternative representations of the same underlying observations;
3. fits a harmonic regression with an annual cycle to each representation;
4. estimates uncertainty with Newey–West HAC and moving-block bootstrap;
5. compares each alternative against the baseline with a fixed-margin TOST equivalence test;
6. classifies each comparison as `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or `DIRECTIONAL_REVERSAL`;
7. computes the RSI and dimension-level attribution;
8. persists results, provenance, artifacts, and replay metadata in a tenant-isolated SQLite/NetCDF store, exposed through a FastAPI service and a React workbench.

**What OceanX does not establish.** The committed evidence demonstrates implementation correctness of the core statistical machinery; it does not declare the platform scientifically validated end to end. CI success is not scientific validation, Docker runtime was not verified on the authoring host, and the RSI is not an approved decision instrument. See [Limitations and future work](#10-limitations-and-future-work) and [docs/validation/KNOWN_LIMITATIONS.md](docs/validation/KNOWN_LIMITATIONS.md).

## 2. Research objectives

1. **Quantify representation sensitivity of oceanographic trend findings.** Measure whether a warming or cooling conclusion is invariant to defensible changes in representation, rather than reporting a single baseline trend.
2. **Make the comparison design explicit and auditable.** Hold the target quantity (sea water temperature) and baseline evidence fixed while varying one declared representation dimension at a time.
3. **Apply formal equivalence testing with honest uncertainty.** Use paired resampling where contemporaneous pairing exists and retain an explicit, documented fallback where cross-cadence pairing is not rigorous.
4. **Preserve ambiguity rather than forcing a decision.** Report `INCONCLUSIVE` when data lack power or precision, and keep physically unsupported runs (`PHYSICALLY_UNSUPPORTED` evidence status) distinct from inconclusiveness.
5. **Maintain provenance and reproducibility.** Tie every result to declared inputs, manifests, seeds, software versions, and artifact hashes so a completed run can be replayed and compared.
6. **Disclose governance limits.** Keep the seasonal calibration gate, RSI status, and validation count explicit and unchanged.

The authoritative scientific definitions are [docs/SCIENTIFIC_METHODOLOGY.md](docs/SCIENTIFIC_METHODOLOGY.md) and [docs/RSI_SPECIFICATION.md](docs/RSI_SPECIFICATION.md).

## 3. The seven canonical representation dimensions

The canonical capability map is defined once in `oceanx/oceanx_engine/representation/dimensions.py` (`DIMENSION_CAPABILITIES`) and serialized verbatim by the API (`/api/v1/representations/capabilities`). **Exactly 5 of 7 dimensions are fully executable.** This describes what the software can run; none of the seven is scientifically validated.

| Canonical dimension | Meaning | Capability | Execution path and verified meaning |
|---|---|---|---|
| `spatial_resolution` | Spatial grid resolution / aggregation | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation. Area-weighted re-binning to 0.50° and 1.00° executes end to end and is compared with TOST. |
| `temporal_resolution` | Temporal sampling cadence / aggregation | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation. Weekly (ISO W-MON) and monthly (MS) aggregation execute end to end. |
| `sampling_density` | Observation / sample density | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation. Deterministic subsampling variants execute without fabrication, interpolation, or zero-filling and carry a sampling sub-index in RSI Option A. |
| `temporal_window` | Selected time interval or analysis window | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation. Seasonal and window subsets of genuine OISST give the same comparison on both paths. Daily data only: a selection combined with weekly or monthly averaging is rejected before execution, as is one that covers a single calendar month or spans less than 365.25 days. A season answers a different question from the full record. |
| `spatial_subdomain` | Geographic area or spatial subset | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation. Explicit one-factor nested subdomains execute; comparisons are eligible only with `dimension_role="spatial_subdomain"` and are qualified as a different geographic estimand (decision O3). |
| `depth_regime` | Depth or vertical representation | `PARTIALLY_IMPLEMENTED` | Source inspection and descriptive depth slices only, via `/api/v1/sources`. Cross-depth TOST inference against the single-layer OISST analysis is unsupported. A separate RAMA depth experiment ran outside the application; see `docs/FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md`. |
| `source_composition` | Included / excluded / combined data sources | `PARTIALLY_IMPLEMENTED` | Independence checks, feasibility assessments, and API routes operational (`/sources/composition/status`, `/sources/composition/assess`). No end-to-end comparison runs — archive sources are insufficient or non-independent. Changes are `NOT_COMPARABLE` and must not be advertised as executable. |

Cross-cutting rules:

- **Ambiguous legacy buckets are never silently mapped.** The legacy labels `spatial` and `temporal` raise unless resolved explicitly; unknown dimensions raise instead of falling back to a default.
- **Nested subdomains answer a different question.** A nested result is an area-weighted regional mean over restricted support — geographic sensitivity, never same-estimand stability.
- **`UNSUPPORTED` is not `INCONCLUSIVE`.** Unsupported dimensions and runs are excluded from valid-comparison, stability, instability, and RSI counts; they are also not evidence of stability or instability (decision O6).
- **No capability upgrade without an end-to-end test.** See [docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md](docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md).

## 4. Scientific methodology

This section summarizes the implemented methodology. Authoritative definitions, derivations, and edge cases are in [docs/SCIENTIFIC_METHODOLOGY.md](docs/SCIENTIFIC_METHODOLOGY.md) and [docs/RSI_SPECIFICATION.md](docs/RSI_SPECIFICATION.md).

### 4.1 Study domain, baseline data, and grid

- **Data product:** NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) v2.1 AVHRR-only. OISST v2.1 is a blended, optimally interpolated daily-mean SST analysis using satellite (AVHRR) and in-situ observations (ships, buoys, and ARGO floats). The `AVHRR-only` label identifies the satellite input stream, not a satellite-only product; in-situ observations, including ARGO floats, contribute to bias correction. Physical parameter: daily-mean SST analysis at nominal in-situ measurement depth approximately 0.2 m.
- **Target domain (Bay of Bengal):** latitude `5.0°N–15.0°N`, longitude `80.0°E–90.0°E`.
- **Coordinate registration:** `40 × 40 = 1,600` total grid cells at `0.25°` spacing; cell centres from `5.125°N` / `80.125°E` to `14.875°N` / `89.875°E` in `0.25°` increments.
- **Official land-sea mask:** NOAA `lsmask.oisst.nc` (tracked as `data/ancillary/lsmask.oisst.nc`). A cell is admitted as ocean iff mask value `>= 0.50`, yielding exactly **1,517 admitted ocean cells** and 83 excluded land cells.
- **Spherical area accounting:** exact spherical quadrangle integration on the WGS84 authalic sphere (`R_E = 6,371.0072 km`), giving effective ocean area `1,152,651.66 km²`.
- **Regional aggregation:** time-dependent valid-area denominator `A_valid(t) = Σ A_i · 1{T_i(t) finite}`; no gap filling, no interpolation, no forward fill.
- **Study period:** `2021-01-01` through `2025-12-31` (`1,826` days continuous).

### 4.2 Five frozen representations

| Representation | Time resolution | Spatial resolution | Aggregation / coarsening operator | Minimum validity criterion |
|---|---|---|---|---|
| `REP_0` (baseline) | Daily | 0.25° (~27.8 km) | Native NOAA OISST observation | Mask `M_i >= 0.50`, valid SST observed |
| `REP_1` | Weekly | 0.25° | ISO calendar 7-day mean | `>= 4` valid days in 7-day window |
| `REP_2` | Monthly | 0.25° | Calendar month mean | `>= 15` valid days in calendar month |
| `REP_3` | Daily | 0.50° (~55.5 km) | `2 × 2` fine-cell area-weighted block average | `>= 50%` valid ocean area in block (inclusive) |
| `REP_4` | Daily | 1.00° (~111.0 km) | `4 × 4` fine-cell area-weighted block average | `>= 50%` valid ocean area in block (inclusive) |

Coarse cells use exact area-weighted ocean fractions; cells failing the 50% validity threshold are marked `NaN` with no artificial zero-filling. Additional representations (for example 2.00° coarsening, fortnightly aggregation, subsampling, temporal windows, and nested subdomains) are constructed by the controlled investigation and sensitivity paths.

### 4.3 Harmonic regression

Each representation's regional time series is fitted by OLS to:

```text
y(t) = β0 + β1 t + β2 cos(ω t) + β3 sin(ω t) + ε(t),    ω = 2π rad/year
```

Here `t` is continuous solar time in fractional calendar years; `β1` is the linear trend in `°C/year`, annual amplitude `A = sqrt(β2² + β3²)`, and phase `θ = atan2(β3, β2)` in `[−π, π]`. OLS uses thin QR factorization and rejects matrices with `κ(X) > 10¹²` or `rank(X) < 4`. Delta-method HAC standard errors cover amplitude and phase; when `A < 0.05 °C`, phase SE is suppressed (`None`).

### 4.4 Uncertainty quantification

- **Newey–West HAC covariance:** Bartlett triangular kernel with cadence-specific truncated bandwidth rules (the daily rule at `N = 1,826` yields **8 lags**).
- **Resampling:** stationary/circular moving-block bootstrap (MBB) with Politis–White block length on residual autocorrelations; fixed-regressor residual resampling preserves the design matrix and missingness pattern. Same-cadence comparisons (`REP_3`, `REP_4` vs `REP_0`) use synchronized paired MBB (PMBB) to account for positive contemporaneous covariance.
- **Cross-cadence (`REP_1`, `REP_2` vs `REP_0`):** Method A uses **Independent bootstrap variance propagation under a zero-covariance assumption**, `SE_indep = sqrt(SE_0² + SE_k²)`. Each variance comes from that series' own moving-block bootstrap. Because the variance of the difference is `Var_0 + Var_k − 2·Cov(0,k)`, this construction is not guaranteed conservative: an unknown or negative covariance can cause underestimation, just as positive covariance causes overestimation. Method B (common-calendar resampling) exists and is tested within its documented applicability contract, but scientific ratification remains pending and it is **not** the production default.

Exact kernel, bandwidth, and bootstrap formulas are in [docs/SCIENTIFIC_METHODOLOGY.md](docs/SCIENTIFIC_METHODOLOGY.md).

### 4.5 TOST equivalence and classification thresholds

OceanX applies Schuirmann's two one-sided tests (TOST) against the exploratory tolerance **`PROT = ±0.010 °C/year`** at **`α = 0.05`**, with `SE_comp = SE_paired` for same-cadence comparisons and `SE_indep` for cross-cadence comparisons. Student's `t` is used when degrees of freedom are available, otherwise the standard normal.

The margin was declared without a derivation. It equals the GCOS threshold for the stability of a sea surface temperature record (0.1 K per decade), but that requirement concerns the drift of a data record, not agreement between two analyses, so it does not justify the margin. The 22 committed comparisons get the same labels at every margin from 0.001 to 0.020 °C/year (`docs/evidence/margin_sensitivity/results.json`). See SDR-011 in [docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md](docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md).

States are evaluated mutually exclusively in strict precedence order **`INVALID` → `DIRECTIONAL_REVERSAL` → `STABLE` → `UNSTABLE` → `INCONCLUSIVE`**:

| State | Actual implementation rule |
|---|---|
| `INVALID` | Non-finite or non-positive SE, or non-finite `Δβ`; inputs are rejected. |
| `DIRECTIONAL_REVERSAL` | All five conditions hold: (1) opposite non-zero trend signs; (2) `abs(β_base) >= max(0.002 °C/yr, 1.96 × SE_base)`; (3) `abs(β_alt) >= max(0.002 °C/yr, 1.96 × SE_alt)`; (4) `abs(Δβ) >= 0.005 °C/yr`; (5) 95% CI for `Δβ` strictly excludes zero. Missing, non-finite, or non-positive per-estimate SEs never confirm a reversal. |
| `STABLE` | `p_TOST < 0.05` — equivalently, the 90% CI for `Δβ` lies strictly inside `[−PROT, +PROT]`. |
| `UNSTABLE` | `abs(Δβ) >= PROT` and the 95% CI for `Δβ` excludes zero. |
| `INCONCLUSIVE` | Otherwise: the 90% CI extends beyond `[−PROT, +PROT]` and `abs(Δβ)` does not establish both practical breach and 95% significance (`p_TOST >= 0.05`). |

A confirmed `DIRECTIONAL_REVERSAL` receives individual representation score `S_k = 0.00` and caps the overall experiment RSI at `0.30`. Physically unsupported runs carry the experiment-level evidence status `PHYSICALLY_UNSUPPORTED`, which is outside this five-state classification enum and is excluded from stability, instability, and RSI counts.

### 4.6 RSI Option A and attribution

The **Representation Stability Index (RSI)** is a normalized score in `[0, 1]` under the ratified Option A specification. With normalized discrepancy ratio `r_k = |Δβ_k| / PROT`, per-representation scores are:

- `STABLE`: `S_k = clip(1.0 − 0.40·min(r_k, 1.0), 0.60, 1.00)` (inclusive bracket `[0.60, 1.00]`)
- `INCONCLUSIVE`: `S_k = 0.50 · max(0.40, min(1.0, PROT / W_90,k))` in `[0.20, 0.50]`, where `W_90,k = max(|ci_90_lower|, |ci_90_upper|)`; fallback `S_k = 0.35` when bounds are non-finite or unavailable
- `UNSTABLE`: `S_k = clip(0.20 / max(r_k, 1.0), 0.001, 0.20)`
- `DIRECTIONAL_REVERSAL`: `S_k = 0.00`
- `INVALID`: `NaN`

Coverage adjustment: `RSI_raw` is the mean of valid scores, coverage `C = min(1.0, K_valid / 4)`, and `RSI_adjusted = RSI_raw × C`. If any representation exhibits a confirmed reversal, `RSI_final = min(0.30, RSI_adjusted)`; if no valid representation exists, the implementation returns `RSI_final = 0.0`, `coverage_ratio = 0.0`, and `qualitative_category = "Unavailable"`.

Sub-indices are defined only for `temporal_resolution` (`REP_1`, `REP_2`), `spatial_resolution` (`REP_3`, `REP_4`), and `sampling_density`. The remaining dimensions contribute to the overall mean and are not folded into a resolution sub-index.

**Dimension-level attribution** uses orthogonal dimensions: `I_temporal = ½(|Δβ_REP_1| + |Δβ_REP_2|)`, `I_spatial = ½(|Δβ_REP_3| + |Δβ_REP_4|)`, and `W_temporal = I_temporal / (I_temporal + I_spatial)`, `W_spatial = I_spatial / (I_temporal + I_spatial)`. Attribution is associational; it does not establish causation.

**RSI is provisional descriptive guidance, not a decision instrument.** It does not measure probability of scientific truth, sensor accuracy, or causality. See [docs/RSI_SPECIFICATION.md](docs/RSI_SPECIFICATION.md) for the full specification.

### 4.7 Seasonal misspecification diagnostic (non-gating)

To guard against undetected semiannual periodicity (`4πt`), the production pipeline runs a **Null-Imposed Autoregressive Sieve Bootstrap** (`method_version="2.1.0-issue1.3-final"`, `n_bootstraps=4999`, `random_seed=42`, `burn_in=200`, `α = 0.01`). It selects an `AR(p)` dependence model with `0 <= p <= 6` via common-mask normalized AICc and evaluates a spectral-gain studentized nested partial-F statistic with an exact Monte Carlo p-value. `POTENTIAL_MISSPECIFICATION_DETECTED` is triggered strictly when `p̂ < 0.01`; the exploratory amplitude threshold (`0.05 °C`, `EXPLORATORY_UNAPPROVED_NON_GATING`) is informational only. Series outside the fail-closed operating domain return granular `INCONCLUSIVE_*` statuses. This diagnostic is **non-gating**, and the calibration verdict remains `CALIBRATION_NOT_ACCEPTED`. Details: [docs/SCIENTIFIC_METHODOLOGY.md](docs/SCIENTIFIC_METHODOLOGY.md).

## 5. Architecture

OceanX follows five design invariants: **single mathematical authority** (all estimates, intervals, p-values, classifications, attribution shares, and RSI values are computed in Python under `oceanx/oceanx_engine/`; the React frontend renders values and never recomputes them), **evidence before presentation**, **fail closed**, **no silent imputation**, and **deterministic replay**.

```mermaid
flowchart TB
    subgraph Client
        Browser["Browser: React 19 SPA<br/>frontend/ (14 lazy-loaded views)"]
    end
    subgraph APILayer
        Routes["REST /api/v1/*<br/>health, dataset, representations, experiments,<br/>results, export, evidence, investigations, sources"]
        Security["API-key auth, RBAC, tenant isolation,<br/>rate limiting, security headers"]
        Services["Services: dataset, orchestration, multisource"]
        Routes --> Security --> Services
    end
    subgraph Engine
        Ingestion["ingestion/<br/>NOAA OISST, ARGO, RAMA adapters, cache, QC, validation"]
        Preprocessing["preprocessing/<br/>masks, aggregation, missingness"]
        Representation["representation/<br/>REP_0..REP_4, coarsening, sampling, subdomains"]
        Regression["regression/<br/>harmonic OLS with annual cycle"]
        Analysis["analysis/<br/>HAC, MBB/PMBB, TOST, stability, RSI, attribution, seasonal diagnostic"]
        Multisource["multisource/<br/>cross-source harmonisation, descriptive agreement"]
        Evidence["evidence/<br/>registry, schemas, validation"]
        Orchestration["orchestration/<br/>runner, persistence, provenance, replay, migrations"]
    end
    subgraph Storage
        SQLite[("SQLite WAL database, schema v7")]
        Artifacts[("Tenant-scoped NetCDF / JSON artifacts")]
    end
    Browser -->|"HTTP /api/v1/*<br/>X-API-Key, X-Tenant-ID"| Routes
    Services --> Orchestration
    Orchestration --> Ingestion
    Orchestration --> Representation
    Orchestration --> Regression
    Orchestration --> Analysis
    Orchestration --> SQLite
    Orchestration --> Artifacts
    Ingestion --> Preprocessing
    Representation --> Preprocessing
    Analysis --> Multisource
    Analysis --> Evidence
    Evidence --> Artifacts
```

### 5.1 Runtime layers

- **Frontend (`frontend/`):** Vite/React 19 single-page application with route-level code splitting across 14 lazy-loaded view modules and a lazy-loaded Plotly charting boundary. FastAPI serves the compiled SPA from `frontend/dist` when present (or `OCEANX_FRONTEND_DIST` / installed `share/oceanx/frontend/dist`), with SPA fallback to `index.html` for non-API paths.
- **API (`oceanx/api/`):** FastAPI application factory in `oceanx/api/main.py`. Nine router modules are mounted under `/api/v1`: `health`, `dataset`, `representations`, `experiments`, `results`, `export`, `evidence`, `investigations`, and `sources`. Services cover dataset, orchestration, and multisource workflows. Authentication uses API keys (`X-API-Key` or `Authorization: Bearer`) mapped to tenant and role, with server-side tenant enforcement (`X-Tenant-ID`); roles are `admin`, `researcher`, and `auditor`, and raw keys are stored as SHA-256 hashes. Security headers, CORS allowlisting, and normal/expensive per-client rate limits are applied. Production startup fails closed when `OCEANX_ENV=production` has `OCEANX_DEV_MODE=1` or lacks `OCEANX_API_KEYS`; privileged admin operations fail closed without `OCEANX_ADMIN_TOKEN`.
- **Engine (`oceanx/oceanx_engine/`):** ingestion, preprocessing, representation, regression, analysis, stability, orchestration, evidence, and multisource packages. `oceanx/benchmarks/` holds seeded scientific regression scenarios; `oceanx/reporting/` builds researcher-readable reports from persisted results.
- **Persistence and migrations:** SQLite WAL (application schema version **7**) stores experiments, representation rows, comparisons, provenance, replay records, and multisource metadata; NetCDF/JSON artifacts are written under tenant-scoped `<artifact_root>/<tenant>/<experiment_id>/`. Migrations are explicit via `oceanx-migrate`; production defaults to the `manual` policy and refuses startup when an upgrade is pending. All native NetCDF calls hold the process-wide reentrant lock `oceanx.oceanx_engine.ingestion.netcdf_lock.NETCDF_IO_LOCK` (libnetcdf/libhdf5 are not thread-safe), enforced by a static coverage test.
- **Deployment:** multi-stage `Dockerfile` (Node builds the SPA, Python 3.13 runtime serves it) and `docker-compose.yml` run as non-root user `oceanx` (uid/gid 10001) with a read-only root filesystem, dropped capabilities, `no-new-privileges`, and `/api/v1/health` healthcheck. The NOAA land-sea mask ships as package data; the daily OISST cache is downloaded at runtime and never committed. `scripts/build_release_bundle.py` assembles a wheel, compiled SPA, mask, and deployment files into a checksum-manifested directory.

Full route, security, persistence, and deployment details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 6. Technology stack

Runtime and development versions are pinned in `pyproject.toml`, `requirements.in` / `requirements.txt`, and `requirements-dev.in` / `requirements-dev.txt` (hash-pinned). Frontend versions are the declared ranges in `frontend/package.json`.

| Layer | Technology | Version / declaration |
|---|---|---|
| Runtime / API / validation | Python / FastAPI / Uvicorn (`[standard]`) / Pydantic | `>=3.12` / `0.163.1` / `0.54.0` / `2.14.3` (CI validates 3.12 and 3.13; Docker `python:3.13-slim-bookworm`) |
| Scientific computing / I/O | NumPy / SciPy / pandas / xarray / netCDF4 / requests / rfc8785 | `2.5.5` / `1.18.1` / `3.1.1` / `2026.9.0` / `1.7.5.1.post1` / `2.34.2` / `0.1.4` |
| Backend tests | pytest / pytest-cov / httpx / PyYAML | `9.2.0` / `7.1.0` / `0.28.1` / `6.0.3` |
| Persistence | SQLite (WAL), NetCDF, JSON artifacts | Schema version 7 |
| Frontend core | React / React DOM / TypeScript / Vite / `@vitejs/plugin-react` / Tailwind CSS / `@tailwindcss/vite` | `^19.3.1` / `^19.3.1` / `~7.0.2` / `^8.3.6` / `^6.1.2` / `^4.3.5` / `^4.3.5` |
| Charting / data / validation | Plotly (`plotly.js-dist-min`) / `react-plotly.js` / React Query / axios / Zod / lucide-react | `^4.3.0` / `^4.1.0` / `^5.107.1` / `^1.21.1` / `^4.6.7` / `^1.73.0` |
| Frontend tests / E2E / lint | Vitest / Testing Library / jsdom / Playwright / oxlint | `^5.1.2` / `^16.3.3` / `^29.1.1` / `^1.65.1` / `^1.90.0` |
| CI, containers, packaging | Node.js / Docker multi-stage + Compose / setuptools wheel | Node `24.12.0` in CI; Docker build `node:22-alpine3.21` (Vite 8 requires `>=22.12`); `setuptools>=77.0`, version `0.5.0` |

## 7. Data sources and scientific scope

The supported ingestion source contracts are **NOAA OISST**, **ARGO**, and **RAMA** (`SourceSystem` enum in `oceanx/oceanx_engine/ingestion/sources_contracts.py`). Synthetic and analytical evidence are used for benchmarking/stress testing and are always labelled separately from observations.

| Source category | Role and scope | Committed evidence status |
|---|---|---|
| **NOAA OISST v2.1 AVHRR-only** | Primary analysis baseline (Source A): blended, optimally interpolated daily-mean SST analysis at nominal in-situ measurement depth ~0.2 m, using satellite (AVHRR) and in-situ observations. `AVHRR-only` identifies the satellite input stream, not a satellite-only product; in-situ observations, including ARGO floats, contribute to bias correction. `0.25°` daily grid, Bay of Bengal `5–15°N, 80–90°E`, `2021-01-01..2025-12-31`; official NCEI endpoint in `oceanx/oceanx_engine/config/settings.py`. | Real observation: 1,826 daily files verified present (100% completeness, 0 missing, ~104 MB archive in evidence audit). Daily cache is not committed; only the land-sea mask and `data/cache/cache_manifest.json` are tracked. |
| **ARGO profiling floats** | In-situ Lagrangian profiles (`argo.py`). Supports Ifremer ERDDAP `ArgoFloats` `.ncCF` and local official ARGO NetCDF; prefers `_ADJUSTED` variables and tracks `DATA_MODE` (`D`/`A`/`R`); enforces ARGO QC Reference Table 2 (flags `1`/`2`), separates pressure (dbar) from Saunders-derived depth (m), deduplicates `(platform, cycle, pressure)`, applies physical bounds (`−2.5..40.0 °C`, `−5..12000 dbar`). | Descriptive real comparison only: ARGO 0–5 m January 2024 (`argo_b404b0150aa7`), **578 raw rows → 294 accepted**, 4 documented QC rejections, 280 outside depth window; 57 profiles, 18 platforms, 23 unique dates. No TOST, RSI, stability classification, or attribution. |
| **RAMA moored buoys** | In-situ fixed Eulerian moorings (`rama.py`). Supports PMEL OceanSITES hourly temperature, PMEL BOBOA mooring, and local/ERDDAP GTMBA NetCDF; preserves fixed station coordinates and depths, and explicitly flags stations outside the Bay of Bengal without relocating them. | Snapshots committed in the descriptive evidence: `rama_492a38ce44cd` (2024) has 1,141 accepted measurements over 3 days (2024-01-01..03) at `8°S, 80.5°E`, outside the Bay of Bengal domain; `rama_d8316ed2aa34` (2021, BOBOA) has 735 raw rows with no QC variable (`QC_UNAVAILABLE`), 734 genuine gaps, 0 admitted. |
| **Synthetic evidence** | Seeded scientific benchmarks and seasonal calibration scenarios generated by `oceanx/benchmarks/` and scripts such as `scripts/generate_phase7_synthetic_benchmarks.py`. | Phase 7.2 synthetic benchmark: 14 scenarios × 100 replications = 1,400 simulations. Seasonal calibration holdout and dev scenarios are synthetic. Synthetic results are not empirical oceanographic validation. |
| **Analytical evidence** | `scripts/run_phase7_4_multisource_validation.py` / `docs/evidence/multisource_results.json`: analytical parameterizations simulating in-situ float and buoy observations for stress-testing Method A fail-closed routing and power gating. | 10 stress tests: 0 `STABLE`, 0 `UNSTABLE`, 10 `INCONCLUSIVE`. Metadata records `validation_mode = ANALYTICAL_STRESS_TESTING_AND_GOVERNANCE_AUDIT` and `empirical_in_situ_ingestion_status = BLOCKED_PENDING_PHYSICAL_ARGO_AND_RAMA_CACHE`. Must **not** be presented as observed in-situ evidence. |

### 7.1 Evaluated but excluded datasets

`docs/evidence/multisource_results.json` evaluates five candidate sources. Two are explicitly excluded from the thermodynamic temperature trend analysis:

| Candidate | Why excluded |
|---|---|
| `SRC_D` — Satellite Ocean Colour (MODIS-Aqua & Sentinel-3 OLCI) | Different physical quantity (ocean colour, not sea water temperature); disposition: *evaluated environmental covariate, excluded from thermodynamic temperature trend analysis*. |
| `SRC_E` — ECMWF ERA5 Reanalysis (Ocean Surface Temperature) | Reanalysis, not an independent observation; disposition: *reanalysis product, excluded from pure observational corroboration due to model–satellite covariance overlap*. |

### 7.2 Scientific scope boundaries

- **One dataset family; domain and period.** Trend findings are conditional on NOAA OISST v2.1 and its processing, not a multi-product robustness claim; the pilot is the Bay of Bengal box `5.0°N–15.0°N, 80.0°E–90.0°E` over `2021-01-01` to `2025-12-31`, and results do not generalize to other regions or periods without a separate study.
- **Single-layer analysis product.** OISST v2.1 is a daily-mean SST analysis at nominal in-situ measurement depth ~0.2 m with no depth-resolved dimension. No depth-resolved stability claim is made; cross-depth TOST against this single layer is `UNSUPPORTED`.
- **Cross-sensor equivalence is unsupported.** ARGO 0–5 m temperature is not the same physical quantity as the OISST ~0.2 m daily-mean analysis (diurnal warming and cool-skin effects remain). OISST is also not independent of ARGO because in-situ observations, including ARGO floats, contribute to bias correction. The January 2024 ARGO–OISST matchup is therefore descriptive and not a fully independent observational validation; ARGO/RAMA versus OISST colocation summaries are descriptive only.
- **The empirical ARGO comparison spans 30.418 days** (8.3% of the 365.25-day annual cycle required by Model A). Its trend estimand verdict is `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE`; experiments A (source-removal stability), B (source-specific trend evidence), and C (controlled source composition) are `UNSUPPORTED`.

## 8. Verified experimental results

All values below are copied from committed evidence and the governance record (`docs/SCIENTIFIC_VALIDATION.md` and `docs/evidence/`). Governance status is unchanged: **`INCONCLUSIVE`**, **`CALIBRATION_NOT_ACCEPTED`**, **`SCIENTIFICALLY_VALIDATED = 0`**.

### 8.1 Baseline result (NOAA OISST v2.1, Bay of Bengal, 2021–2025)

The baseline representation is the daily `0.25°` NOAA OISST v2.1 AVHRR-only analysis over `5°N–15°N, 80°E–90°E`, `2021-01-01` through `2025-12-31`:

| Quantity | Value |
|---|---|
| Observations | `1,826` days |
| Ocean cells | `1,517` (of 1,600; 83 land cells) |
| Linear trend (canonical governance value) | **`0.08073837867954062 °C/year`** |
| Linear trend recorded in committed sensitivity evidence | `0.08073837867954167 °C/year` (difference `1.05e-15`, floating-point summation order; both round to `+0.080738 °C/year`) |
| HAC standard error | `0.025396 °C/year` |
| 95% HAC confidence interval | `[+0.030929, +0.130548] °C/year` |
| t statistic / p value | `3.1791` / `0.001502` |
| Annual amplitude / phase | `0.720764 °C` / `2.8356 rad` |
| R² / RMSE | `0.4406` / `0.5832 °C` |

These figures are from the annual-cycle model that the application runs by default. The p value holds only at the default 8-day bandwidth. It is not a claim that the finding is stable across representations.

**This result depends on two analysis choices.** A check run after the fact varied them one at a time:

| Seasonal model | Trend (°C/year) | R² | p at 8 lags (default) | p at 30 lags | p at 60 lags | p at 90 lags |
|---|---:|---:|---:|---:|---:|---:|
| Annual cycle only (Model A, application default) | `+0.0807` | `0.441` | `0.0015` | `0.064` | `0.121` | `0.113` |
| Annual and semiannual (Model B, primary estimate) | `+0.0575` | `0.818` | `<0.0001` | `0.005` | `0.015` | `0.025` |

- **The default 8-day bandwidth is short for this series.** Model A residuals still have an autocorrelation of 0.87 at 8 days. With longer bandwidths, the production trend is no longer distinguishable from zero at the 5% level.
- **The size of the trend depends on the seasonal model.** Adding a semiannual cycle (amplitude 0.68 °C) lowers it by about 29%, from `0.0807` to `0.0575`. With that term the p values are smaller, but its intervals are too narrow: in simulation, nominal 95% intervals covered the true trend only 37% to 85% of the time.
- The seasonal diagnostic returns `INCONCLUSIVE_HIGH_AUTOCORRELATION` here and its calibration is not accepted, so it does not formally confirm that Model A is misspecified.

**Decision (SDR-012).** A test planned before it was computed (`docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md`) found that the semiannual cycle recurs in every year, improves the prediction of every held-out year, and, when omitted, biases a five-year trend upward by about 0.023 °C/year. The primary estimate is therefore **`+0.0575 °C/year`** from Model B. Its simulated standard error is 0.030 to 0.055 °C/year, so **the trend is not established as different from zero**, and the p values above must not be quoted as evidence of warming. The application default stays Model A so that stored experiments replay unchanged; the 22 comparisons in §8.2 get the same labels under both models. Evidence: `docs/evidence/trend_robustness/results.json` and `docs/evidence/seasonal_model_evaluation/`.

### 8.2 Representation sensitivity (22 experiments)

`docs/evidence/sensitivity_results.json` records a committed evaluation on the five-year NOAA OISST archive (1,826/1,826 days present, 100% completeness) covering 22 experiments:

| Experiment group | Count | Summary outcome |
|---|---:|---|
| Temporal cadence | 3 | 3 `INCONCLUSIVE` (weekly, monthly, fortnightly; cross-cadence uncertainty method in §4.4) |
| Spatial resolution | 3 | 3 `STABLE` (0.50°, 1.00°, 2.00°) |
| Temporal window | 3 | 3 `INCONCLUSIVE` |
| Sampling density | 3 | 3 `INCONCLUSIVE` |
| Missing-data stress | 2 | 2 `INCONCLUSIVE` |
| Observation subsets | 4 | 4 `INCONCLUSIVE` |
| Depth (unsupported) | 1 | 1 `PHYSICALLY_UNSUPPORTED` (experiment-level evidence status; excluded from stability counts) |
| Cross-dimension interactions | 3 | 3 `INCONCLUSIVE` |
| **Total** | **22** | **3 `STABLE`, 18 `INCONCLUSIVE`, 0 `UNSTABLE`, 0 `DIRECTIONAL_REVERSAL`, 1 physically unsupported** |

The three `STABLE` rows (all spatial coarsening, paired SE):

| Experiment | Alternative | Status | Score `S_k` | Δtrend (°C/year) |
|---|---|---|---:|---:|
| `EXP_S01` | 0.50° spatial coarsening (`REP_3`) | `STABLE` | `0.9986302550693418` | `−3.424e-05` |
| `EXP_S02` | 1.00° spatial coarsening (`REP_4`) | `STABLE` | `0.9996024506467712` | `+9.939e-06` |
| `EXP_S03` | 2.00° spatial coarsening | `STABLE` | `0.9997250108884506` | `−6.875e-06` |

Dimension-level summary scores recorded in the same JSON: `Spatial Resolution` `0.9993192388681879`; `Temporal Cadence` `0.20000000000000004`; `Temporal Window` `0.20000000000000004`; `Sampling & Missingness` `0.2`; `Observation Subsets` `0.2006409674831339`.

**RSI Option A in the pilot.** The four representation scores defined by the RSI specification are `0.2` (`REP_1` weekly), `0.2` (`REP_2` monthly), `0.9986302550693418` (`REP_3` 0.50°), and `0.9996024506467712` (`REP_4` 1.00°). Their mean, **`0.5995581764290283`**, is the provisional RSI (SDR-010). A fresh run with the current code reproduces it exactly. The value `0.5959143907173985`, used in earlier documents, has no traceable origin and is withdrawn. For these four alternatives the RSI cannot exceed about 0.60 with five years of data, because weekly and monthly averaging cannot be labelled stable, so 0.5996 is near the ceiling and is not evidence of moderate stability. It is not an approved decision instrument. Applying the declared attribution formula (§4.6) to the committed `REP_1`–`REP_4` deltas (`EXP_T01`, `EXP_T02`, `EXP_S01`, `EXP_S02`) gives `I_temporal = 0.0013035188366129769` and `I_spatial = 2.2091178548587498e-05`, i.e. 98.33% and 1.67% of the observed difference. **These shares are not a finding.** Both differences are far below the 0.010 °C/year margin, so they divide amounts too small to matter, and they do not show a cause. The governance record gives 98.17% and 1.83%; that discrepancy is disclosed, not reconciled.

### 8.3 Seeded synthetic benchmark (ground-truth simulation)

`docs/evidence/benchmark_results.json` records a **synthetic** ground-truth benchmark (Phase 7.2): **14 scenarios × 100 replications = 1,400 simulations** (10 principal scenarios plus 4 boundary/edge scenarios). Ground truth is assigned by simulation construction; this evaluates classification behaviour on simulated data and is **not** empirical oceanographic validation.

| Metric / confusion entry | Value |
|---|---:|
| Confusion counts (TP / FP / TN / FN) | `652` / `29` / `520` / `3` |
| `INCONCLUSIVE` cases (reported separately) | `196` |
| Decided total (evaluation denominator) | `1,204` (`86.0%` of 1,400) |
| Accuracy on decided cases | `0.973421926910299` (≈97.34%) |
| Sensitivity / specificity | `0.9954198473282443` / `0.9471766848816029` |
| Precision (unstable / stable) | `0.9574155653450808` / `0.994263862332696` |
| Critical false-stable rate | `0.004580152671755725` |
| Attribution label resolution | `1,400 / 1,400 = 1.0` (qualified below) |

**Protocol and qualification.** The benchmark varies one alternative at a time (`REP_1`–`REP_4`) and includes no interacting-dimension attribution test. In `SCEN_07` (narrative "data source" calibration drift) the implemented alternative is `REP_3` with `target_dimension="spatial_resolution"`, so its attribution is scored as `spatial_resolution`. `attribute_representation_effect` resolves the dimension from `alternative_id` via `DIMENSION_MAPPING` (`REP_1`/`REP_2` → `temporal_resolution`; `REP_3`/`REP_4` → `spatial_resolution`) and returns that label regardless of stability status. The `1,400 / 1,400` figure is therefore a deterministic single-factor label-resolution check over all 1,400 simulations — including the 196 `INCONCLUSIVE` cases — not a discriminating test of causal or multidimensional attribution. Classification metrics use only the `1,204` decided cases (`86.0%` coverage); the 196 inconclusive cases are not in that denominator.

### 8.4 Seasonal calibration holdout (gate not accepted)

The predeclared acceptance corridor for the conditional type-I error rate is `0.005 <= rate <= 0.015` (`α = 0.01`, Wilson 95% confidence interval). In the holdout `MA(1) theta = +0.40` scenario (`B = 4999`, 4,000 replications, 3,982 evaluable):

- observed rate: **`60 / 3982 = 1.5068%`** (`conditional_type_i_error = 0.0151` in `calibration_holdout_results.json`);
- Wilson 95% confidence interval: **`1.17%` to `1.93%`** (`[0.0117, 0.0193]`);
- the upper bound exceeds the `1.5%` ceiling.

The gate is therefore **`CALIBRATION_NOT_ACCEPTED`** and **NOT APPROVED**. The numbers were not changed and no threshold was relaxed. This is a scientific acceptance failure of the seasonal diagnostic, not a software defect. Evidence: `docs/evidence/calibration_holdout_results.json`, `docs/evidence/calibration_dev_results.json`, and `docs/evidence/calibration_holdout_raw_records.json` (raw development records are intentionally not published; holdout raw records are published because the Tier-2 reproduction reads them).

### 8.5 Multisource empirical evidence (descriptive only)

Two cross-source comparisons are committed. The second, outside the application, asks how the 2021–2025 trend changes from OISST to ARGO. Sampling the box where the floats were changes it by −0.010 °C/year and changing the source by +0.016, and neither is distinguishable from zero in the main analysis. With night profiles only, both are. See `docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md`.

The first, inside the application, is a descriptive ARGO 0–5 m temperature versus NOAA OISST difference summary for January 2024 (`exp_multisource_argo_oisst_descriptive_202401`), matched by same UTC day and nearest `0.25°` OISST cell centre within `<= 25 km`, no interpolation, QC `ACCEPTED_DOCUMENTED` only:

| Quantity | Value |
|---|---:|
| Matched pairs / clusters / platforms / days | `294` / `57` / `18` / `23` |
| Mean temperature difference | **`+0.070436 °C`** |
| Cluster mean / median difference | `+0.073837 °C` / `+0.0525 °C` |
| Mean absolute error / RMSE | `0.166129 °C` / `0.257068 °C` |
| Delta range | `−1.028 °C` to `+1.110001 °C` |
| Maximum distance / observed support | `18.3126 km` (`<= 25 km` tolerance) / `30.418` days (`8.3%` of the 365.25-day annual cycle) |
| Trend estimand verdict | `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE` |

Source snapshots in the same evidence file:

- **ARGO `argo_b404b0150aa7`:** 578 raw rows → **294 accepted**, 4 documented QC rejections, 280 outside the 0–5 m depth window; 57 profiles, 18 platforms, 23 unique dates; depths `0.0–4.972 m`; data modes `D: 550`, `R: 28`.
- **RAMA `rama_492a38ce44cd` (2024):** 1,141 accepted measurements over 3 days (`2024-01-01..2024-01-03`), one fixed station at `8°S, 80.5°E` — outside the Bay of Bengal domain; depths `1–500 m`.
- **RAMA `rama_d8316ed2aa34` (2021, BOBOA):** 735 raw rows, no QC variable exposed (`QC_UNAVAILABLE`), 0 admitted, 734 gaps.

**Deliberately not done:** no TOST, no RSI, no `STABLE`/`UNSTABLE`/`INCONCLUSIVE` classification, and no attribution. This matchup is descriptive and **not a fully independent observational validation**: OISST v2.1 is a blended, optimally interpolated analysis that uses in-situ observations, including ARGO floats, in bias correction; ARGO 0–5 m is not the same physical quantity as the OISST daily-mean analysis at nominal ~0.2 m in-situ depth; and matched pairs are autocorrelated and spatially clustered. The broader `docs/evidence/multisource_results.json` evaluation is an analytical parameterization, not observed in-situ evidence (see §7).

### 8.6 Committed reproducibility manifests

| Manifest | Tier | Result |
|---|---|---|
| `docs/evidence/reproducibility/RUN_MANIFEST_tier_1_fast_regression.json` | `tier_1_fast_regression` | `8 / 8 PASSED`, `0 FAILED`, `0 BLOCKED` |
| `docs/evidence/reproducibility/RUN_MANIFEST_tier_2_scientific_regression.json` | `tier_2_scientific_regression` | `5 / 5 PASSED`, `0 FAILED`, `0 BLOCKED` |

Both committed manifests were generated at git commit `cb12426`, `oceanx` version `0.5.0`, Python `3.13.12`. Tier 3 requires `OCEANX_ENABLE_TIER3=1` and is never run implicitly.

## 9. Capability status

This table summarizes implementation capability from the current code, committed evidence, and repository tests. It is a capability statement, not a scientific validation claim.

| Capability | Status | Evidence / boundary |
|---|---|---|
| Canonical seven-dimension taxonomy and capability map | Implemented; **5 of 7 executable** | `representation/dimensions.py` is the single source of truth; see §3. |
| NOAA OISST ingestion, five-year archive audit, frozen representations `REP_0`–`REP_4` | Implemented | Resumable ingestion and builder/coarsening with RFC 8785 manifests and area accounting; audit records 1,826/1,826 daily files present. Archive is not tracked; CI uses an 11-day subset only. |
| Inference stack: harmonic regression, HAC, MBB/PMBB, TOST, classification, O5 reversal guard | Implemented | Strict precedence and thresholds in `analysis/stability.py`; Tier-1 benchmarks `T1-TOST-BOUNDARY-MATRIX` and `T1-STABILITY-PRECEDENCE` pass in committed manifest. |
| RSI Option A + dimension-level attribution | Implemented; **provisional** | Coverage discount and reversal cap implemented; canonical vs reproducible RSI discrepancy unresolved; not a decision instrument. |
| Seasonal semiannual sieve diagnostic | Implemented; **non-gating** | `method_version 2.1.0-issue1.3-final`; calibration gate remains `CALIBRATION_NOT_ACCEPTED`. |
| Controlled investigations, experiment runner, provenance, replay | Implemented | Tenant-scoped persistence and canonical hashing. A replay-status race fix is documented as targeted mitigation, not a general concurrency audit. |
| ARGO and RAMA ingestion/QC adapters | Implemented | Source contracts and QC/pressure-depth logic verified in code; committed empirical multisource evidence remains descriptive only (ARGO Jan 2024; RAMA snapshots not usable for in-domain trend inference). |
| Cross-source TOST / depth-resolved stability / source composition | **Unsupported / partial** | Depth cross-TOST `UNSUPPORTED` against single-layer OISST; cross-sensor equivalence unsupported without annual-cycle support; `source_composition` is `PARTIALLY_IMPLEMENTED` (pipeline and feasibility API operational) but `NOT_COMPARABLE` for end-to-end comparisons. |
| FastAPI service (`/api/v1/*`: nine route modules) and security | Implemented | Dataset, representations, experiments, results, export, evidence, investigations, sources, health; SPA mounting from compiled `frontend/dist`; API-key hashing, roles `admin`/`researcher`/`auditor`, tenant isolation, CORS allowlist, rate limits, fail-closed production startup. Local acceptance is not a full multi-tenant security audit. |
| Explicit SQLite migrations | Implemented | `oceanx-migrate` with durable checksum-recorded backup and post-validation; application schema version 7; production policy `manual`. |
| Frontend React workbench | Implemented | 14 view modules with route-level code splitting; Vitest/Testing Library and Playwright E2E suites exist. No independent usability study was performed. |
| Reproducibility harness (Tier 1/2; gated Tier 3) and packaging | Implemented | Committed manifests: Tier 1 `8/8 PASSED`, Tier 2 `5/5 PASSED`; Tier 3 opt-in only and not run. Wheel/package-data tests, CI packaging job, and `scripts/build_release_bundle.py` exist; packaging not independently re-run during README authoring. |
| Docker / Compose deployment | Configured; runtime **not verified on authoring host** | Base Compose hardcodes `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`, `OCEANX_DB_MIGRATION_POLICY=manual`; dev override exists. Docker is not installed on the authoring host, so config was statically reviewed and covered by repository config tests, not launched. |

## 10. Limitations and future work

### 10.1 Limitations

1. **No full scientific validation or production readiness.** Overall classification is `INCONCLUSIVE` and `SCIENTIFICALLY_VALIDATED = 0`. The MVP demonstrates implementation correctness, not a validated oceanographic finding, and is not a validated operational oceanographic or forecasting service.
2. **Calibration gate not accepted.** The seasonal holdout rate exceeds the predeclared ceiling; do not describe the seasonal diagnostic as calibrated or approved.
3. **Only five of seven representation dimensions are fully executable.** `depth_regime` is partial (no cross-depth inference), and `source_composition` is partially implemented (pipeline and feasibility API operational; no end-to-end comparison runs). `temporal_window` runs on daily data only.
4. **Cross-cadence comparisons are not guaranteed conservative.** Temporal aggregation alternatives are `INCONCLUSIVE` rather than `STABLE` under Method A, which uses **Independent bootstrap variance propagation under a zero-covariance assumption** (`SE_indep = sqrt(SE_0² + SE_k²)`). Unknown or negative covariance can cause underestimation, and positive covariance can cause overestimation; Method B remains unratified.
5. **Nested subdomains are a different estimand; `UNKNOWN_SUPPORT` is not verified same-support.** Nested results answer whether a finding persists over a smaller region and must never be reported as same-estimand stability; with exactly one bounding box and no declared spatial change, comparisons carry an explicit "identical support unconfirmed" qualification and a profile warning.
6. **Reversal is model-conditional; attribution is associational.** A reversal is established under the declared HAC/PMBB uncertainty model, not as a causal claim, and OAT decomposition attributes sensitivity to varied dimensions without establishing causation.
7. **`UNSUPPORTED` is not inconclusiveness.** Unsupported runs are kept out of stability, instability, and RSI evidence, and are not evidence of stability or instability.
8. **Single-seed sensitivity.** Bootstrap results are seed-controlled; different seeds may move borderline classifications, which is why the calibration gate remains `CALIBRATION_NOT_ACCEPTED`.
9. **Data-product limits.** OISST is a single-layer daily-mean analysis at nominal ~0.2 m depth; there is no new multisource ingestion in the acceptance work, cross-sensor comparisons are descriptive, only one dataset family is used, and results are specific to the Bay of Bengal and 2021–2025.
10. **Multisource empirical scope.** The ARGO comparison inside the application covers January 2024 only (30.418 days, 8.3% of one annual cycle) and is descriptive, not a fully independent observational validation; the separate 2021–2025 OISST/ARGO trend experiment found no source or sampling effect distinguishable from zero in its main analysis; RAMA snapshots are outside the domain or lack QC; the broader multisource evaluation is analytical parameterization.
11. **The RSI is provisional and capped by design.** The reported value is `0.5995581764290283` (SDR-010). With five years of data it cannot exceed about 0.60 for the four specified alternatives. The earlier value `0.5959143907173985` is withdrawn.
12. **CI is not validation.** CI runs the default non-`real_noaa` backend suite, a minimal 11-day genuine NOAA subset, migrations, security, packaging, frontend checks, and Python 3.12 compatibility, but not a five-year scientific validation.
13. **Operational limits.** Docker runtime was not verified on the authoring host; `.env.example` is local-development-only; the production database was migrated to schema v7 on 2026-12-19 (backup retained at `data/backups/oceanx_experiments/`); acceptance used artifacts read-only and never ran artifact repair; replay status race mitigation is targeted, not a general concurrency audit.
14. **The trend is not established.** The primary estimate is `+0.0575 °C/year` with annual and semiannual cycles; the annual-only `+0.0807 °C/year` is biased upward. Nominal intervals are too narrow, and the simulated standard error is large enough that the trend is not distinguishable from zero (§8.1). The equivalence margin is exploratory (SDR-011).
15. **Model B is available through the API only.** `analysis_spec.model_specification = "model_b"` now applies to every fit in a run: maps, bootstrap, HAC errors and paired comparisons. The interface does not offer it. A planned label check kept the default at Model A (SDR-015): for smaller-region comparisons, a true difference inside the margin was labelled `UNSTABLE` in 13% to 18% of synthetic seeds under either model.

### 10.2 Future work

A future change to the governance classification requires all of the following (see `docs/validation/KNOWN_LIMITATIONS.md` §6): an accepted seasonal calibration gate; a justified equivalence margin to replace the exploratory one (SDR-011); a labelling method whose `UNSTABLE` errors pass the planned check (SDR-015); a pre-registered holdout evaluation; and peer/mentor scientific review.

Open methodological and engineering work recorded in the authoritative documents:

- **In-situ annual-cycle coverage:** obtain QC-accepted ARGO/RAMA observations covering at least one full annual cycle inside the Bay of Bengal, and resolve cross-sensor depth/quantity matching before any cross-source TOST or RSI application (currently `UNSUPPORTED`).
- **Cross-cadence uncertainty:** decide whether to ratify Method B or another documented cross-cadence covariance treatment; the current default remains **Independent bootstrap variance propagation under a zero-covariance assumption**.
- **Methodology open questions:** handling gaps in Politis–White autocovariance (do not treat non-contiguous days as adjacent); re-verify proportional temporal index mapping under irregular missingness for cross-rate resampling; reconfirm the exact 90% vs 95% equivalence CI boundary under all degrees-of-freedom corrections.
- **Dimension completion:** support weekly and monthly averaging within a `temporal_window` selection; keep cross-depth inference unsupported against single-layer OISST until a depth-resolved data product is in scope; implement or explicitly retire `source_composition` materialization.
- **Engineering hardening:** Docker runtime verification on an equipped host, general concurrency audit beyond the replay-status fix, production deployment/load/security review, and an independent usability study.

## 11. Installation and execution

> **Running the prepared demonstration?** Follow [docs/DEMONSTRATION_GUIDE.md](docs/DEMONSTRATION_GUIDE.md). It is the authoritative live-demo guide (disposable demo database, synthetic/empirical datasets, 15-step narrative, teardown). The instructions below are for a fresh development environment.

### 11.1 Prerequisites

- Python `>=3.12` (CI validates 3.12 and 3.13; Docker runtime Python 3.13); Node.js `24.12.0` in CI and npm (Docker build `node:22-alpine3.21`; Vite 8 requires Node `>=22.12`); Windows, Linux, or macOS (examples use PowerShell).

### 11.2 Backend and frontend setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip install --no-deps -e .
cd frontend
npm ci
npm run build
cd ..
```

For runtime-only use, install `requirements.txt` instead of `requirements-dev.txt` (which adds pytest, pytest-cov, httpx, and PyYAML).

### 11.3 Environment configuration and migrations

`.env.example` is a **local-development-only** template for the runtime profile (`OCEANX_ENV`, `OCEANX_DEV_MODE`), storage paths (`OCEANX_DATA_DIR`, `OCEANX_DB_PATH`, `OCEANX_ARTIFACT_DIR`, `OCEANX_CACHE_DIR`, `OCEANX_SOURCES_DIR`, optional `OCEANX_MASK_PATH`, `OCEANX_FRONTEND_DIST`), migration policy, HTTP settings, credentials (`OCEANX_API_KEYS`, `OCEANX_ADMIN_TOKEN`, `OCEANX_CORS_ORIGINS`), interactive docs, and rate limits. Copy it to `.env` only for local development and load it explicitly with Uvicorn `--env-file` (or export variables); never commit `.env` or enable `OCEANX_DEV_MODE=1` in production. In production, startup fails closed when `OCEANX_ENV=production` has `OCEANX_DEV_MODE=1` or lacks `OCEANX_API_KEYS`; unset `OCEANX_ADMIN_TOKEN` or `OCEANX_CORS_ORIGINS` logs a warning, admin operations fail closed without a token, and the development CORS allowlist remains when no production allowlist is configured. Script-only variables not listed in `.env.example`: `OCEANX_STAGING_DIR`, `OCEANX_ENABLE_TIER3=1` (gated Tier 3), `OCEANX_ENFORCE_TEST_ISOLATION=1`, and `OCEANX_LEGACY_ARTIFACT_ROOTS`.

The first startup creates the SQLite schema. Development with `OCEANX_DEV_MODE=1` and `OCEANX_DB_MIGRATION_POLICY=auto` applies pending upgrades; production defaults to `manual` and fails closed with `SchemaMigrationRequiredError` until migrated. The command validates the database, creates and verifies a durable checksum-recorded backup, applies pending migrations in one transaction, and re-validates integrity and foreign keys. Equivalent module invocation: `python -m oceanx.oceanx_engine.orchestration.migrate --db-path data/oceanx_experiments.db --dry-run --json`; additional flags are `--artifact-dir`, `--backup-dir`, `--json`, `--dry-run`. Exit codes: `0` success, `1` unexpected error, `2` migration/database/validation failure, `3` post-migration artifact reconciliation errors, `64` usage error.

```powershell
oceanx-migrate --dry-run --json
oceanx-migrate --db-path data/oceanx_experiments.db
```

### 11.4 Start the application and Docker

Single server with compiled SPA:

```powershell
Copy-Item .env.example .env
python -m uvicorn oceanx.api.main:app --env-file .env --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`; health is `/api/v1/health`; OpenAPI docs are at `/docs` when enabled (development default). For split development (no prebuilt SPA), run the backend with `$env:OCEANX_DEV_MODE = "1"` and `python -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000`, then `cd frontend; npm run dev`; Vite proxies `/api` to `http://localhost:8000` by default (`VITE_API_PROXY_TARGET` overrides).

Production-safe base Compose (fails closed without real credentials):

```bash
export OCEANX_API_KEYS="replace-with-key:tenant_alpha:researcher"
export OCEANX_ADMIN_TOKEN="replace-with-admin-token"
docker compose up -d --build
curl http://localhost:8000/api/v1/health
```

The base `docker-compose.yml` hardcodes `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`, and `OCEANX_DB_MIGRATION_POLICY=manual`; a copied `.env` cannot enable development mode or automatic migrations, and missing required credentials fail startup. Explicit local-development container: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build`. The container runs as non-root `oceanx` (uid/gid 10001), read-only root filesystem, dropped capabilities, `no-new-privileges`, and state under `./data`. **Runtime verification note:** Docker is not installed on the authoring host; Compose files were statically reviewed and covered by repository config/YAML tests, not launched.

### 11.5 Dataset setup

The tracked NOAA land-sea mask is `data/ancillary/lsmask.oisst.nc` (plus `data/cache/cache_manifest.json`); the daily OISST cache is **not** in Git. Download the five-year archive with the resumable ingestion script:

```powershell
python scripts/ingest_oisst_multiyear.py --start-date 2021-01-01 --end-date 2025-12-31 --cache-dir data/cache --staging-dir data/staging
```

The full archive is `1,826` daily files (about `104 MB`). Optional flags: `--workers` (default 4), `--limit`, `--audit-only`, `--import-to-cache`. CI downloads only an 11-day genuine NOAA subset; that subset is not a multi-year scientific validation.

### 11.6 Tests

Backend (first excludes opt-in tests needing the complete NOAA archive; second requires the local 1,826-file archive; third checks packaging/wheel assets):

```powershell
python -m pytest tests/ -m "not real_noaa" -q
python -m pytest tests/ -m real_noaa -q
python -m pytest tests/packaging -q
```

Frontend and opt-in browser E2E (synthetic fixtures; isolated temporary run directories; live backend on `http://127.0.0.1:8019`; requires built SPA):

```powershell
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
npx playwright install chromium
npm run test:e2e
```

The real-fixture E2E workflow (`npm run test:e2e:real`) requires untracked production databases and a multi-year NOAA cache; see [frontend/e2e/README.md](frontend/e2e/README.md). The full-stack E2E CI job is opt-in via `workflow_dispatch`.

### 11.7 Packaging

With `frontend/dist` already built:

```powershell
python -m pip wheel . --no-deps -w scratch/wheelhouse
$wheel = (Get-ChildItem scratch\wheelhouse\oceanx-*.whl | Select-Object -First 1).FullName
python -m pip install --no-deps $wheel
$env:OCEANX_TEST_WHEEL = $wheel
python -m pytest tests/packaging -q
oceanx-migrate --help
```

The wheel installs the NOAA land-sea mask and compiled SPA under `share/oceanx/` so an installed package serves the application outside the source tree. To assemble a checksum-manifested deployment directory (wheel, SPA, mask, deployment files) without publishing or modifying the source tree, run `python scripts/build_release_bundle.py --output build/release-0.5.0`; flags are `--wheel`, `--python`, `--dry-run`, `--allow-isolated-build`, and `--force` (replace a non-empty output directory).

## 12. Repository structure

```text
.
├── .github/workflows/ci.yml        # Backend, 11-day NOAA subset, migrations, security, packaging, Python 3.12, frontend, opt-in E2E, advisory audit
├── data/ancillary/lsmask.oisst.nc  # Official NOAA land-sea mask (tracked package data)
├── data/cache/cache_manifest.json  # NOAA cache manifest (daily files not tracked)
├── docs/                           # ARCHITECTURE, SCIENTIFIC_METHODOLOGY, SCIENTIFIC_VALIDATION, RSI_SPECIFICATION, DEMONSTRATION_GUIDE, BENCHMARK_RESULTS, PROJECT_TAKEOVER_STATUS, education/, evidence/, validation/
├── frontend/                       # React 19 SPA: src/ (api, components, education, test, utils, views), e2e/, package.json, vite.config.ts
├── oceanx/                         # api/ (routes, services, security), benchmarks/, oceanx_engine/ (ingestion..config), reporting/, _version.py (0.5.0)
├── scripts/                        # Ingestion, evidence regeneration, reproducibility harness, packaging, demo fixtures
├── tests/                          # analysis, api, benchmarks, fixtures, ingestion, integration, multisource, orchestration, packaging, preprocessing, regression, representation, security
├── Dockerfile                      # Multi-stage Node + Python 3.13 non-root image
├── docker-compose.yml / docker-compose.dev.yml  # Production-safe base and local-development override
├── pyproject.toml                  # Package metadata, pinned deps (dev extra), pytest config, data-files
├── requirements.in / requirements.txt / requirements-dev.in / requirements-dev.txt / requirements.lock
├── .env.example                    # Local-development environment template
├── README.md
└── LICENSE                         # MIT
```

The educational and mentor material is indexed at [docs/education/README.md](docs/education/README.md); the formal scientific documents and implemented code remain authoritative wherever they differ. Supporting documentation: [docs/validation/FINAL_EVIDENCE_INDEX.md](docs/validation/FINAL_EVIDENCE_INDEX.md) (map of artifacts, documents, tests, commands; note that its acceptance transcript details live in git-ignored `scratch/`), and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 13. Reproducibility, evidence, and contribution

### 13.1 Committed evidence index

| Path | Contents |
|---|---|
| `docs/evidence/benchmark_results.json`, `docs/evidence/sensitivity_results.json` | Seeded synthetic benchmark and 22-experiment sensitivity evaluation |
| `docs/evidence/multisource_results.json` | Analytical multisource stress evaluation (not observations) |
| `docs/evidence/seasonal_model_evaluation/` | Planned evaluation of the semiannual cycle, and the 22 comparisons rerun with it (SDR-012) |
| `docs/evidence/label_calibration_model_b/results.json` | Planned check of label errors under both seasonal models (SDR-015) |
| `docs/evidence/margin_sensitivity/results.json` | Labels of the 22 comparisons at margins from 0.001 to 0.200 °C/year (SDR-011) |
| `docs/evidence/calibration_dev_results.json`, `docs/evidence/calibration_holdout_results.json`, `docs/evidence/calibration_holdout_raw_records.json` | Seasonal calibration development, holdout gate status, and per-trial holdout records |
| `docs/evidence/reproducibility/` | Tier-1 and Tier-2 benchmark results and run manifests (plus committed reference results) |
| `docs/evidence/figures/` | `sensitivity_stability_forest_plot.svg`, `sensitivity_representation_radar.svg`, `multisource_forest_plot.svg` |
| `docs/evidence/multisource_evidence/` | Descriptive ARGO–OISST evidence and its limitations README |

Authoritative governance and validation documents: [docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md), [docs/validation/KNOWN_LIMITATIONS.md](docs/validation/KNOWN_LIMITATIONS.md), [docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md](docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md), [docs/validation/OCEANX_CLAIM_EVIDENCE_REGISTER.md](docs/validation/OCEANX_CLAIM_EVIDENCE_REGISTER.md), [docs/validation/SCIENTIFIC_METHOD_AUDIT.md](docs/validation/SCIENTIFIC_METHOD_AUDIT.md), [docs/validation/SCIENTIFIC_DECISION_BRIEFS.md](docs/validation/SCIENTIFIC_DECISION_BRIEFS.md), [docs/validation/FINAL_EVIDENCE_INDEX.md](docs/validation/FINAL_EVIDENCE_INDEX.md), and [docs/validation/REPRODUCIBILITY_PROTOCOL.md](docs/validation/REPRODUCIBILITY_PROTOCOL.md).

### 13.2 Running the reproducibility harness

The harness executes declared benchmarks through production code and writes results plus a run manifest to a dedicated output directory. It **refuses to write directly into `docs/evidence/`** so committed evidence is never overwritten. Tier 1 runs 8 fast deterministic component/decision-logic benchmarks; Tier 2 runs 5 seeded scientific-regression benchmarks through production inference; `--list` prints declared benchmarks.

```powershell
python scripts/run_reproducibility_harness.py --tier tier_1 --out scratch/reproducibility
python scripts/run_reproducibility_harness.py --tier tier_2 --out scratch/reproducibility
python scripts/run_reproducibility_harness.py --list
python scripts/run_reproducibility_harness.py --benchmark T1-TOST-BOUNDARY-MATRIX --out scratch/reproducibility
```

Output contract: `<out>/<BENCHMARK_ID>.result.json`, `<out>/<BENCHMARK_ID>.summary.md`, and `<out>/RUN_MANIFEST_<tier>.json` (for example `RUN_MANIFEST_tier_1_fast_regression.json`; tier, counts, seeds, durations, fingerprints). Exit codes: `0` all passed, `1` at least one failed, `2` blocked or invalid invocation. Tier 3 requires `OCEANX_ENABLE_TIER3=1` and is never run implicitly. Expected results match the committed manifests in §8.6. A fingerprint difference with unchanged inputs is treated as a regression unless explicitly reviewed; do not edit committed fingerprints or relax criteria.

Reproducibility classes defined in [docs/validation/REPRODUCIBILITY_PROTOCOL.md](docs/validation/REPRODUCIBILITY_PROTOCOL.md): `DETERMINISTIC` (same inputs and seed produce identical outputs), `REGENERATED_COMPONENT` (component recomputed from declared synthetic inputs, e.g. Tier 1), `REGENERATED_END_TO_END` (pipeline segment recomputed from synthetic inputs and seed, e.g. Tier 2 representation matrix), `EVIDENCE_REPLAY` (persisted result re-derived from recorded inputs), and `NOT_REPRODUCIBLE` (disclosed mismatch, never silently "fixed"; the earlier RSI value `0.5959143907173985` was one, and is withdrawn by SDR-010).

### 13.3 Evidence regeneration scripts

These scripts regenerate or verify evidence using the NOAA cache (and other inputs as documented); treat committed evidence as the historical record and use isolated output locations when testing changes.

| Script | Purpose |
|---|---|
| `scripts/ingest_oisst_multiyear.py` | Resumable NOAA OISST five-year ingestion and staging |
| `scripts/generate_phase7_synthetic_benchmarks.py` | Seeded synthetic benchmark suite |
| `scripts/run_phase7_2_comprehensive_benchmark.py` | Comprehensive performance and scientific benchmark |
| `scripts/run_phase7_3_multidimensional_evaluation.py` | 22-experiment sensitivity evaluation (`--model-specification model_b` for the semiannual model) |
| `scripts/evaluate_seasonal_model.py` | Planned semiannual-cycle evaluation (SDR-012) |
| `scripts/sweep_equivalence_margin.py` | Labels of the 22 comparisons across margins (SDR-011) |
| `scripts/run_phase7_4_multisource_validation.py` | Analytical multisource stress evaluation |
| `scripts/final_acceptance_seasonal_validation.py` | Seasonal calibration gate reproduction |
| `scripts/verify_real_provenance_replay.py` | Provenance and replay verification |

The descriptive ARGO–OISST evidence can be regenerated with `.\.venv\Scripts\python.exe -m oceanx.oceanx_engine.multisource.experiment`. Per [docs/evidence/multisource_evidence/README.md](docs/evidence/multisource_evidence/README.md), this command is read-only with respect to `data/`, reads archived NetCDF files and the OISST cache, and writes only that evidence directory; the scientific payload is byte-stable across runs (`deterministic_payload_sha256` covers every field except wall-clock timestamps).

### 13.4 Contribution guidance

There is no separate `CONTRIBUTING.md`; use these repository rules:

1. **Respect the authority hierarchy.** Implemented code is the authority for what the system computes; `docs/SCIENTIFIC_METHODOLOGY.md`, `docs/RSI_SPECIFICATION.md`, and `docs/SCIENTIFIC_VALIDATION.md` are the authoritative scientific and governance documents. Educational material explains them and does not replace them.
2. **Do not change science to obtain a preferred result.** No scientific algorithm, threshold, parameter, dataset, canonical value, or committed numerical result may be edited to force agreement or a preferred classification. A future change requires an explicit scientific decision record and a new evidence run. Editing evidence files to match a desired value is prohibited. Report contradictions between documents and evidence instead of silently rewriting artifacts.
3. **Preserve governance values.** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, the provisional RSI `0.5995581764290283`, the exploratory margin `±0.010 °C/year`, and the trend values in §8.1 are fixed until changed by the governance process above. Decisions SDR-010 to SDR-014 are in [docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md](docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md).
4. **Test before claiming.** Run the backend and frontend gates in §11.6 and the reproducibility harness in §13.2. Never weaken assertions, delete tests, or mock away failing checks to manufacture a pass. CI success demonstrates implementation behaviour, not scientific validation.
5. **Keep evidence and provenance intact.** Committed evidence, manifests, artifacts, and the real database are protected records. Do not run destructive repair or migration against them without approval and a verified backup. Migrations are explicit via `oceanx-migrate`.
6. **Protect secrets and data hygiene.** Never commit `.env`, credentials, API keys, tokens, or private data; never hardcode secrets. Do not commit the daily NOAA OISST cache.
7. **Disclose limits.** Any new capability claim must distinguish implemented code, test coverage, committed evidence, and proposal-level intent, and must respect `UNSUPPORTED` vs `INCONCLUSIVE` and the nested-subdomain different-estimand boundary.
8. **Documentation changes.** Keep links valid, use actual versions and verified commands, and avoid duplicating authoritative documents.

## 14. License and citation

MIT. See [LICENSE](LICENSE).

If you use this repository, cite it as the OceanX research platform and cite the underlying NOAA OISST v2.1 dataset separately (NOAA National Centers for Environmental Information, NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) v2.1 AVHRR-only, DOI `10.25921/RE9P-PT57`). Do not cite the current `INCONCLUSIVE` status, the provisional RSI, or the synthetic benchmark as a validated scientific result or operational decision instrument.
