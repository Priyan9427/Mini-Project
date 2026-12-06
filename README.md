# OceanX: Representation-Aware Stability Analysis Platform

[![Python 3.12+](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.0-61dafb.svg)](https://react.dev)
[![xarray](https://img.shields.io/badge/xarray-2024+-orange.svg)](https://docs.xarray.dev)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **Determining whether oceanographic findings remain stable when the same underlying ocean evidence is represented at scientifically defensible spatial and temporal resolutions.**

---

## 1. Executive Summary & Research Motivation

A pervasive hazard in empirical oceanography and climate data science is **representation fragility**: a scientific conclusion (e.g., warming rate, seasonal phase shift, or trend significance) reported at a single arbitrary spatial or temporal resolution may fail, attenuate, or reverse when the underlying physical observations are aggregated at alternative, scientifically plausible scales.

Conventional data-science pipelines often evaluate predictive metrics while treating the observational grid as an immutable given. **OceanX** is a research-grade stability auditing platform that subjects ocean evidence to controlled, paired representation transformations. It distinguishes **statistical significance** from **scientific stability**, quantifying whether detected warming trends hold across spatial coarsening and temporal aggregation using rigorous econometrics, time-series bootstrap methods, and Two One-Sided Tests (TOST) of equivalence.

---

## 2. Scientific Pilot Scope: Northern Indian Ocean

- **Target Geographic Domain:** Bay of Bengal (`5.0°N – 15.0°N, 80.0°E – 90.0°E`)
- **Temporal Baseline Period:** 5-year climatological window (`2021-01-01` to `2025-12-31`, 1,826 daily timestamps)
- **Primary Observational Dataset:** NOAA High-Resolution Daily OISST v2.1 AVHRR-only (0.25° grid, bulk sea surface temperature ~0.2m depth)
- **Official Land-Sea Mask:** NOAA `lsmask.oisst.nc` with area-weighted threshold $M_i \ge 0.50$
- **Target Parameter:** Sea Surface Temperature (SST, °C)

---

## 3. End-to-End System Architecture

```mermaid
flowchart TD
    subgraph INGESTION["1. Data Ingestion & Geometry"]
        NOAA["NOAA OISST v2.1 Daily NetCDF"] --> VAL["Data Validation & Sanity Checks"]
        MASK["NOAA Land-Sea Mask (lsmask.oisst.nc)"] --> GEOM["Exact Spherical Quadrangle Area Integration"]
        VAL & GEOM --> BASE["Baseline Dataset (REP_0: Daily 0.25°)"]
    end

    subgraph ENGINE["2. Representation Engine"]
        BASE --> REP1["REP_1: Weekly Aggregation (0.25°)"]
        BASE --> REP2["REP_2: Monthly Aggregation (0.25°)"]
        BASE --> REP3["REP_3: Spatial Coarsening (0.50°)"]
        BASE --> REP4["REP_4: Spatial Coarsening (1.00°)"]
    end

    subgraph INFERENCE["3. Statistical Inference & UQ"]
        REP0["REP_0"] & REP1 & REP2 & REP3 & REP4 --> REG["Regional Area-Weighted Time Series"]
        REG --> HARMONIC["Harmonic Regression (OLS + Annual Cycle)"]
        HARMONIC --> HAC["Newey-West HAC Bartlett Covariance"]
        HARMONIC --> BOOT["Moving Block Bootstrap (MBB, B=10..1000)"]
    end

    subgraph COMPARISON["4. Stability & Attribution"]
        HAC & BOOT --> PAIRED["Paired Differences: Δβ = β_k - β_0"]
        PAIRED --> COV["Paired Covariance Accounting: Var(Δβ) = Var_0 + Var_k - 2Cov"]
        COV --> TOST["Two One-Sided Tests (TOST Equivalence vs ±PROT)"]
        TOST --> ATTR["Dimension Attribution (Spatial vs Temporal)"]
    end

    subgraph PERSIST_UI["5. Persistence & Interface"]
        ATTR --> DB[("SQLite WAL Persistence (oceanx_experiments.db)")]
        ATTR --> ART["NetCDF & JSON Artifact Storage"]
        DB & ART --> API["FastAPI REST Backend (Port 8000)"]
        API --> UI["React 19 / Vite Research Interface"]
        API --> REPORT["Exportable Scientific Reports (MD / JSON / CSV)"]
    end
```

---

## 4. Five Canonical Oceanographic Representations

OceanX tests five reproducible representations generated strictly from the same baseline evidence:

| Representation ID | Time Resolution | Spatial Resolution | Aggregation Contract | Valid Support Condition |
|---|---|---|---|---|
| **REP_0** (Baseline) | Daily | 0.25° (~27.75 km) | Native sensor grid | $M_i \ge 0.50$, valid SST observed |
| **REP_1** | Weekly | 0.25° | ISO calendar 7-day mean | $\ge 4$ valid days per week |
| **REP_2** | Monthly | 0.25° | Calendar month mean | $\ge 15$ valid days per month |
| **REP_3** | Daily | 0.50° (~55.5 km) | $2 \times 2$ fine-cell block average | $\ge 50\%$ ocean area valid |
| **REP_4** | Daily | 1.00° (~111.0 km) | $4 \times 4$ fine-cell block average | $\ge 50\%$ ocean area valid |

### Scientific Area-Weighting Contracts

1. **Exact Spherical Quadrangle Integration:**
   $$A(\phi_1, \phi_2, \Delta\lambda) = R_E^2 \Delta\lambda (\sin\phi_2 - \sin\phi_1)$$
   where $R_E = 6,371.0072\text{ km}$ (WGS84 authalic sphere). Avoids high-latitude distortion of flat cosine midpoints.

2. **Time-Dependent Valid Ocean Support:**
   $$A_{\text{valid}}(C, t) = A_{\text{eff}}(C) \cdot f_{\text{valid}}(C, t)$$
   Regional area-weighted mean SST ensures that cells with missing satellite observations (e.g., monsoon cloud cover) do not bias spatial integrals:
   $$\bar{T}_{\text{regional}}(t) = \frac{\sum_{C} T(C, t) \cdot A_{\text{valid}}(C, t)}{\sum_{C} A_{\text{valid}}(C, t)}$$

---

## 5. Statistical Inference & Stability Methodology

### Harmonic Regression with Annual Cycle
$$T(t) = \beta_0 + \beta_1 t + \beta_2 \cos(\omega t) + \beta_3 \sin(\omega t) + \epsilon(t)$$
- $\beta_1$: Linear trend rate (°C/year)
- Annual frequency: $\omega = \frac{2\pi}{365.25}\text{ rad/day}$
- Amplitude: $A = \sqrt{\beta_2^2 + \beta_3^2}$
- Phase: $\theta = \text{atan2}(-\beta_3, \beta_2)$ (day of peak annual SST)

### Autocorrelation-Consistent Inference (Newey-West HAC)
Standard errors for parameter estimates account for temporal serial correlation via Bartlett kernel weighting:
$$\hat{\Omega}_{\text{HAC}} = \hat{\Gamma}_0 + \sum_{j=1}^{m} \left(1 - \frac{j}{m+1}\right) (\hat{\Gamma}_j + \hat{\Gamma}_j^T)$$
Lag truncation $m$ is selected automatically via the Newey-West (1994) rule: $m = \lfloor 4 (N/100)^{2/9} \rfloor$.

### Moving Block Bootstrap (MBB)
To evaluate empirical distribution properties without distributional assumptions, OceanX implements the Moving Block Bootstrap with optimal block length selected via the Politis & White (2004) spectral method.

### Paired Equivalence Testing (TOST) vs PROT
To establish whether representation $k$ yields results equivalent to baseline $0$:
$$\Delta_{\text{trend}} = \hat{\beta}_{1,k} - \hat{\beta}_{1,0}$$
Because both representations share identical underlying data, their estimators strongly co-vary ($\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) > 0$). Paired variance:
$$\text{Var}(\Delta\hat{\beta}) = \text{Var}(\hat{\beta}_0) + \text{Var}(\hat{\beta}_k) - 2\text{Cov}(\hat{\beta}_0, \hat{\beta}_k)$$
The Two One-Sided Tests evaluate null hypotheses against the Practically Relevant Objective Threshold ($\pm\text{PROT}$, default $\pm 0.010^\circ\text{C/year}$):
$$H_{01}: \Delta \le -\text{PROT} \quad \text{vs} \quad H_{02}: \Delta \ge +\text{PROT}$$
Equivalence is declared if $\max(p_1, p_2) < \alpha = 0.05$.

---

## 6. Directory Structure

The tree below shows the full local runtime layout. Git publishes the NOAA land-sea mask, the cache manifest, and the calibration holdout records; the 1,826-file NOAA cache, run artifacts, staging, source records, and SQLite databases are created locally or downloaded (see §8).

```
Mini-Project/
├── data/
│   ├── ancillary/             # Official NOAA lsmask.oisst.nc
│   ├── artifacts/             # Persisted NetCDF and JSON run artifacts
│   ├── cache/                 # NOAA OISST cache (1,826 daily files, downloaded on setup) + cache_manifest.json
│   ├── empirical_archives/    # Archived Phase 4B empirical ARGO/RAMA/BOBOA sources
│   ├── raw_sample/            # Sample AVHRR daily NetCDF files
│   ├── sources/               # Multisource catalog SQLite DB + ARGO/RAMA records
│   ├── staging/               # Verified NOAA ingestion staging & state ledger
│   └── oceanx_experiments.db  # Runtime SQLite WAL ledger (created on first run; code schema v6)
├── docs/
│   ├── BENCHMARK_RESULTS.json # Protected baseline & performance benchmark JSON
│   ├── decisions/             # Canonical ADRs, EDRs, and SDR-001..SDR-011
│   ├── operations/            # Deployment, migration, backup, and release runbooks
│   ├── project/               # Architecture, methodology, RSI spec, & testing guide
│   ├── remediation/           # Pinned Phase 7 evidence, reproducibility records, & calibration data
│   └── research/              # Academic research evaluation & final scientific validation
├── submission/                # Self-contained final academic submission package
├── archive/
│   └── remediation_reports/   # Three cited scientific reports (Phase 7.2, 7.3, 7.5)
├── frontend/                  # React 19 + TypeScript + Vite UI (14 views incl. Research Workbench & Evaluation)
│   ├── src/                   # Components, API client, hooks, charts
│   └── dist/                  # Compiled production static assets
├── oceanx/                    # Single mathematical authority (Python)
│   ├── api/                   # 9 FastAPI routers (57 OpenAPI paths), auth, & orchestration services
│   ├── benchmarks/            # Synthetic benchmark suite (Cases A through G)
│   ├── reporting/             # Researcher-readable stability report generator
│   └── oceanx_engine/         # Core scientific engine (evidence, representation, orchestration, stability, analysis)
├── scripts/                   # Operational, benchmark, validation, & promoted `experiments/` scripts
├── tests/                     # 120-module pytest suite (1,263 collected; 1,246 selected by default) + integration/security gates
├── PHASE_4C_ACCEPTANCE_CHECKLIST.md            # P1-reconciled Phase 4C acceptance checklist
├── PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md # Phase 4C scientific demonstration report
├── Dockerfile                 # Multi-stage container definition
├── docker-compose.yml         # Container orchestration configuration
└── pyproject.toml             # Project build and dependency specifications
```

---

## 7. Installation, Environment Configuration & Startup (Windows)

### Prerequisites
- **Python:** 3.12+ (validated on 3.13; dependency locks verified on 3.12 and 3.13)
- **Node.js / npm:** Node 20+ (verified on Node v24.12.0, npm 11.6.2)

### 1. Backend Installation
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
Both [pyproject.toml](pyproject.toml) and [requirements.txt](requirements.txt) specify matching runtime dependencies (`fastapi`, `uvicorn[standard]`, `numpy`, `scipy`, `pandas`, `xarray`, `netCDF4`, `pydantic`, `rfc8785`, `requests`), with `pytest` and `httpx` for testing.

### 2. Frontend Build
```powershell
cd frontend
npm ci
npm run build
cd ..
```

### 3. Environment Variable Reference

| Variable | Default | Purpose |
|---|---|---|
| `OCEANX_DATA_DIR` | `data` | Root directory for ancillary masks, NetCDF cache, DB, and artifacts |
| `OCEANX_CACHE_DIR` | `<OCEANX_DATA_DIR>/cache` | Cached daily NOAA NetCDF files & `cache_manifest.json` |
| `OCEANX_DB_PATH` | `<OCEANX_DATA_DIR>/oceanx_experiments.db` | SQLite WAL persistence database path |
| `OCEANX_ARTIFACT_DIR` | `<OCEANX_DATA_DIR>/artifacts` | Tenant-isolated NetCDF/JSON artifact root (`<root>/<tenant>/<exp_id>/`) |
| `OCEANX_API_KEYS` | *(Required in production)* | JSON or semicolon/comma-separated `<api_key>:<tenant_id>:<role>` registry (`OCEANX_DEV_MODE=1` enables local dev keys only when explicitly set) |
| `OCEANX_ADMIN_TOKEN` | *(Required in production for `admin_*` DB calls)* | Privileged `ExperimentDatabase.admin_*` token (`OCEANX_DEV_MODE=1` enables `DEFAULT_ADMIN_TOKENS` only for local dev) |
| `OCEANX_DEV_MODE` | `0` (disabled) | Explicit opt-in (`1`) to register documented local development keys when `OCEANX_API_KEYS` is unset |
| `OCEANX_HOST` / `OCEANX_PORT` | `127.0.0.1` / `8000` | Server bind host/port defaults |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Vite dev server proxy target for `/api` |

### 4. Starting the Application

#### Production-Like Single Server (FastAPI serving compiled `frontend/dist`)
```powershell
$env:OCEANX_API_KEYS = "replace-with-key:tenant_alpha:researcher"
.\.venv\Scripts\uvicorn.exe oceanx.api.main:app --host 127.0.0.1 --port 8000
```
Open:
- **OceanX Web UI:** `http://127.0.0.1:8000/`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`

#### Development Split Mode (Hot-Reload UI + Backend API)
Terminal 1 (Backend — explicit dev mode):
```powershell
$env:OCEANX_DEV_MODE = "1"
.\.venv\Scripts\uvicorn.exe oceanx.api.main:app --host 127.0.0.1 --port 8000
```
Terminal 2 (Frontend):
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173/`. CORS allows `localhost:5173`, `127.0.0.1:5173`, `localhost:8000`, `127.0.0.1:8000`, `localhost:3000`, and `127.0.0.1:3000`. All backend responses enforce strict `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Content-Security-Policy` headers.

#### Docker Container Deployment
```bash
export OCEANX_API_KEYS="replace-with-key:tenant_alpha:researcher"
docker-compose up -d --build
curl http://localhost:8000/api/v1/health
```

---

## 8. Dataset Setup & Operational Workflow Guide

### Dataset Setup
1. Official NOAA land-sea mask: `data/ancillary/lsmask.oisst.nc` (included; NOAA public domain).
2. NOAA OISST v2.1 daily NetCDF cache: `data/cache/oisst_bob_20210101.nc` through `oisst_bob_20251231.nc` (1,826 files, ~111 MB). The cache is **not stored in Git**; regenerate it from NOAA NCEI with the resumable ingestion script:
   ```powershell
   .\.venv\Scripts\python.exe scripts\ingest_oisst_multiyear.py --start-date 2021-01-01 --end-date 2025-12-31 --workers 4
   ```
   `data/cache/cache_manifest.json` (included) records the NOAA source URL and SHA-256 digest for every expected file, so completeness and integrity can be audited with `--audit-only`.
3. Calibration reproduction data: `docs/remediation/SEASONAL_FINAL_CALIBRATION_HOLDOUT_RAW_RECORDS.json` is included because the Tier-2 calibration-gate benchmark reads it. The larger development raw-record file is not published.

**Data attribution.** NOAA OISST v2.1 and the NOAA land-sea mask are U.S. Government works in the public domain. OceanX redistributes the mask and checksums, and downloads the daily OISST fields directly from NOAA NCEI rather than mirroring them.

### Authentication
- Click **Session Auth** in the top navigation bar and enter a configured `X-API-Key` (default development key: `key-tenant-alpha`, or custom keys configured via `OCEANX_API_KEYS`) and optional `X-Tenant-ID`.
- Credentials are kept strictly in browser memory and `sessionStorage` (never `localStorage`) and enforced server-side with tenant isolation.

### Experiment Configuration & Execution
1. Open **Dataset Explorer** to inspect spatial/temporal coverage (`2021-01-01` to `2025-12-31`), valid ocean area (`1,152,651.66 km²`), domain slices, and SHA-256 checksums.
2. Open **Configure Experiment** (`useFastSynthetic` defaults to **unchecked / Real NOAA**):
   - Specify experiment name, date range, geographic bounds (default `5°N–15°N, 80°E–90°E`), `±PROT` margin (default `0.010 °C/yr`), `bootstrap_replications` (`10–1000`, default `200`), and optional Seasonal Diagnostic settings.
   - All five canonical representations (`REP_0`..`REP_4`) are generated together per experiment.
3. Click **Launch Experiment** to monitor execution via **Execution Monitor** (`QUEUED -> RUNNING -> COMPLETED | PARTIAL_FAILURE | FAILED`). CPU-bound execution and replay pipelines run in isolated spawned child worker processes (`multiprocessing`) with verified OS termination and reap checks; interrupted runs on server shutdown are marked `FAILED` (`INTERRUPTED_RECOVERY`) on next startup.

### Results, Visualizations, Provenance & Replay
- **Stability Analysis:** Inspect baseline vs alternative slopes (`°C/yr`), 90% paired confidence intervals vs `±PROT`, classifications (`STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`), RSI + Temporal/Spatial sub-indices, and Dimension Attribution.
- **Representations:** Compare regional time series across `REP_0`..`REP_4` and view the Seasonal Diagnostic output (note: `0.05 °C` amplitude reference is marked **EXPLORATORY / NON-GATING ONLY**).
- **Provenance & Export:** Inspect runtime environment metadata (`os_platform`, `python_version`, `git_commit`, checksums), download tenant-scoped NetCDF/JSON artifacts or full reports (`.json`, `.csv`, `.md`), and click **Verify Replay** (`POST /api/v1/experiments/{id}/replay`) to re-execute in an isolated child process and verify manifest SHA-256 integrity plus numerical parity (`≤ 1e-12`).

---

## 9. Verification & Test Suites

### Backend & Scientific Engine (`pytest` — `120` test modules)
```powershell
# Complete backend + scientific test suite (using external basetemp to keep workspace clean)
.\.venv\Scripts\python.exe -m pytest tests/ -ra --basetemp="$env:TEMP\oceanx_pytest"

# API, persistence, orchestration, Implementations 1-5 & security suites
.\.venv\Scripts\python.exe -m pytest tests/api tests/orchestration tests/security tests/integration -ra --basetemp="$env:TEMP\oceanx_pytest"

# Scientific engine suites
.\.venv\Scripts\python.exe -m pytest tests/ingestion tests/representation tests/regression tests/analysis -ra --basetemp="$env:TEMP\oceanx_pytest"
```

### Frontend (`frontend/` — `8` Vitest suites, `78` tests + Playwright E2E)
```powershell
cd frontend
npm run lint        # oxlint
npm run typecheck   # tsc -b
npm run build       # tsc -b && vite build
npm test            # vitest unit & React Testing Library component tests
npm run test:e2e    # Playwright Chromium full-stack E2E against live FastAPI
```

---

## 10. Known Limitations & Scope Boundaries

1. **Observational & Multisource Pilot Scope:** Primary longitudinal trend stability evaluation is validated against the 5-year NOAA OISST v2.1 AVHRR-only Daily bulk SST archive (`~0.2 m` depth) over the Bay of Bengal (`2021–2025`). Multisource ingestion & compatibility diagnostics for physical ARGO floats and PMEL RAMA/BOBOA moorings are implemented via `/api/v1/sources/*` (`MultisourceView.tsx`), while cross-sensor TOST equivalence remains restricted by physical depth/geometry comparability.
2. **Legacy Workflow & Multidimensional Controlled Workbench:** The historical 5-representation experiment pipeline (`REP_0`..`REP_4`, `/api/v1/experiments/*`) coexists alongside the Implementation 1-5 **Research Workbench** (`/api/v1/evidence/*`, `/api/v1/representations/generate`, `/api/v1/investigations/*`), which supports configurable multidimensional evidence validation, controlled investigation locks, stability profiles, and evaluation metrics. See [04_SYSTEM_ARCHITECTURE.md](submission/04_SYSTEM_ARCHITECTURE.md) for the integrated architecture.
3. **No In-Place Cloud Imputation:** Satellite observation gaps caused by monsoon cloud cover are preserved and tracked via time-dependent valid ocean support ($A_{\text{valid}}(C, t)$).
4. **Seasonal Diagnostic & Threshold Boundaries:** High-autocorrelation 5-year SST series may trigger `INCONCLUSIVE_HIGH_AUTOCORRELATION` under the null-imposed AR sieve bootstrap without silent fallback to HAC/MBB; the `0.05 °C` amplitude reference is non-gating/exploratory only. The diagnostic's calibration status is **`CALIBRATION_NOT_ACCEPTED`** (see `DEFECT-ISSUE-1.3`); results must not be described as authoritatively validated or fully calibrated.
5. **Single Mathematical Authority:** All statistical computation runs strictly in Python; the frontend is strictly presentational.
6. **Chart CSP Probe Behavior:** Under strict `script-src 'self'` CSP, `plotly.js-dist-min` probes `eval` once during runtime initialization (triggering a benign `securitypolicyviolation` notice in strict DevTools monitors while falling back cleanly and rendering all SVG charts with zero runtime `pageerror` exceptions).

---

## 11. Extensibility: Future Sensor Integrations

The OceanX representation-aware architecture is modular and extensible to additional observational modalities:
- **Argo Profiling Floats:** Point-source vertical profiles mapped to equivalent spatial bins.
- **Ocean Colour (MODIS / Sentinel-3):** Chlorophyll-a and particulate backscattering stability.
- **Copernicus ERA5 / GLORYS12 Reanalysis:** Inter-comparison of physical assimilation models against pure satellite observations.

---

## 12. License & Citation

Distributed under the [MIT License](LICENSE). Developed for the OceanX Scientific Pilot.
```bibtex
@software{oceanx2026,
  author = {OceanX Research Team},
  title = {OceanX: Representation-Aware Stability Analysis Platform for Oceanographic Findings},
  year = {2026},
  url = {https://github.com/Priyan9427/Mini-Project}
}
```
