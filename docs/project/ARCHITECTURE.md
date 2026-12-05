# OceanX V2 — Technical System Architecture

**Document ID:** `DOC-PROJ-ARCH`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE**  
**Audience:** Software Architects, Backend Engineers, Frontend Engineers, and AI Agents  

---

## 1. System Topology & Architectural Philosophy

OceanX is designed as a modular, research-grade scientific computing and web application. Its architecture strictly separates **numerical computation**, **asynchronous orchestration**, **relational persistence**, and **visual presentation**.

### 1.1 The Single Mathematical Authority (SMA) Pattern
A foundational architectural rule governs the system:
> **Python is the Sole Mathematical and Scientific Authority.**

- **Backend & Scientific Core:** All physical transformations, geodetic calculations, QR decompositions, Newey-West HAC covariance matrices, Moving Block Bootstrap resamplings, TOST equivalence statistics, and attribution decompositions are executed exclusively in Python (`oceanx/oceanx_engine/`).
- **Frontend Role:** The React 19 interface (`frontend/src/`) is strictly **presentational**. It formats, organizes, and renders Plotly.js charts from API responses. It **never** computes warming rates, standard errors, p-values, or confidence intervals.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TD
    subgraph PRESENTATION["1. Presentation Tier (Browser)"]
        UI["React 19 / Vite SPA"]
        PLOTLY["Plotly.js Chart Engine"]
        ZOD["Zod Schema Client"]
        UI --- PLOTLY
        UI --- ZOD
    end

    subgraph REST_API["2. API & Ingress Tier (FastAPI :8000)"]
        ROUTERS["REST API Routers\n(/experiments, /dataset, /results, /export)"]
        PYDANTIC["Pydantic v2 Request/Response Models"]
        CORS["CORS & Static Files Middleware"]
        ROUTERS --- PYDANTIC
        ROUTERS --- CORS
    end

    subgraph ORCHESTRATION["3. Orchestration & Persistence Tier"]
        OS["OrchestrationService"]
        FSM["Lifecycle Finite State Machine"]
        RUNNER["ExperimentRunner"]
        POOL["ProcessPoolExecutor / Background Worker"]
        DB[("SQLite WAL Database\noceanx_experiments.db")]
        PROV["Cryptographic Provenance Engine\n(RFC 8785 Canonical JSON)"]
        
        OS --- FSM
        OS --- RUNNER
        RUNNER --- POOL
        OS --- DB
        RUNNER --- PROV
    end

    subgraph SCIENTIFIC_ENGINE["4. Scientific Core Engine (Decoupled Python)"]
        INGEST["NOAA OISST Ingestion & Cache\n(oisst.py, cache.py)"]
        GEOM["Spherical Geometry & Masks\n(spherical.py, masks.py)"]
        REP["Representation Builder (REP_0..4)\n(builder.py, coarsening.py)"]
        REG["Harmonic OLS Regression (QR Solver)\n(harmonic.py)"]
        UQ["Uncertainty & Inference\n(hac.py, bootstrap.py, paired.py)"]
        STAB["Stability & Attribution\n(stability.py, attribution.py)"]
        
        INGEST --> GEOM --> REP --> REG --> UQ --> STAB
    end

    subgraph STORAGE["5. File & Artifact Storage"]
        MASK_FILE["Official NOAA Mask\n(data/ancillary/lsmask.oisst.nc)"]
        CACHE_DIR["Daily NetCDF Cache\n(data/cache/*.nc)"]
        ARTIFACTS["Experiment Artifacts\n(data/artifacts/{experiment_id}/*.nc)"]
    end

    ZOD <==>|HTTP JSON REST| ROUTERS
    ROUTERS <==> OS
    RUNNER <==> SCIENTIFIC_ENGINE
    INGEST <==> CACHE_DIR
    GEOM <==> MASK_FILE
    RUNNER ==> ARTIFACTS
```

---

## 3. Subsystem Breakdown & Responsibilities

### 3.1 Presentation Tier (`frontend/`)
- **Technology:** React 19, TypeScript (strict mode enabled), Vite 8, Tailwind CSS.
- **Data Fetching:** TanStack Query (`@tanstack/react-query`) handles query caching, retry logic, and request deduplication.
- **Client Validation:** Zod schemas (`src/api/client.ts`) mirror backend Pydantic models, asserting strict runtime typing on all incoming JSON payloads.
- **Visualization:** `PlotlyChart.tsx` encapsulates Plotly.js charts for 2D spatial SST heatmaps, binary land-sea masks, multi-representation temporal series, forest plots with TOST equivalence intervals, and radar stability summaries.
- **Routing:** TanStack Router provides declarative client-side navigation across views:
  - `DatasetExplorerView.tsx`: Geographic study domain, area cards, spatial/temporal coverage metrics, and partial archive alert banner.
  - `ConfigureExperimentView.tsx`: Study period selector, grid bounds, fast synthetic toggle, bootstrap sample count ($B$).
  - `ExecutionMonitorView.tsx`: Real-time lifecycle polling, stage progress bar, and audit events timeline.
  - `RepresentationsView.tsx`: Tabbed inspector for all 5 representations (spatial maps, temporal series, dimensions).
  - `StabilityAnalysisView.tsx`: Forest plot comparing $\Delta\beta$ against $\pm\text{PROT}$ corridor, paired confidence intervals, and attribution.
  - `ProvenanceView.tsx`: Four-part SHA-256 cryptographic provenance records and environment metadata.

---

### 3.2 REST API Tier (`oceanx/api/`)
- **Technology:** FastAPI 0.115+, Uvicorn, Pydantic v2.
- **Responsibilities:**
  - **Route Handlers:** Clean REST resource paths (`/api/v1/experiments`, `/api/v1/dataset`, `/api/v1/results`, `/api/v1/export`, `/api/v1/representations`, `/api/v1/health`).
  - **Schema Validation:** Strict parsing of query parameters and request bodies; rejects invalid geographic coordinates or malformed date sequences with HTTP 422.
  - **Static Assets:** Serves the compiled production frontend (`frontend/dist/`) seamlessly for unified deployment.

---

### 3.3 Orchestration & Persistence Tier (`oceanx/oceanx_engine/orchestration/`)
- **Technology:** SQLite 3 with Write-Ahead Logging (WAL) enabled (`PRAGMA journal_mode=WAL`), Python `sqlite3` with parameterized statements, standard library `concurrent.futures`.
- **Key Modules:**
  - `persistence.py`: Manages SQLite tables (`experiments`, `lifecycle_events`, `representations`, `comparisons`, `provenance`). Uses foreign keys (`PRAGMA foreign_keys=ON`) and immediate transactions for data integrity.
  - `lifecycle.py`: Implements a deterministic Finite State Machine (FSM) enforcing valid status transitions:
    $$\text{SUBMITTED} \longrightarrow \text{VALIDATING} \longrightarrow \text{RUNNING} \longrightarrow \text{COMPLETED} \quad (\text{or } \text{FAILED} / \text{CANCELLED})$$
  - `runner.py`: High-level experiment orchestrator executing the 8 scientific stages sequentially, persisting intermediate NetCDF datasets, regional JSON timeseries, parameter maps, and comparisons.
  - `parallel.py`: Provides `ParallelInferenceExecutor` managing multi-core execution for CPU-intensive pixel-wise regressions via `ProcessPoolExecutor`.
  - `provenance.py`: Generates the four-part cryptographic provenance record:
    1. `data_hash`: SHA-256 digest of input observational NetCDFs.
    2. `config_hash`: SHA-256 digest of canonical experiment manifest.
    3. `code_hash`: SHA-256 digest of scientific engine source tree.
    4. `env_hash`: SHA-256 digest of OS, Python version, and dependency lockfile.

---

### 3.4 Scientific Core Engine (`oceanx/oceanx_engine/`)
- **Technology:** Python 3.13, Xarray 2024+, NumPy 2.0+, SciPy, Pandas.
- **Sub-packages:**
  - `ingestion/`: NOAA NCEI daily NetCDF downloading (`oisst.py`), coordinate sanity checks (`validation.py`), atomic caching (`cache.py`), and multi-year dataset concatenation (`dataset_assembly.py`).
  - `preprocessing/`: Official NOAA land-sea mask ingestion (`masks.py`), non-imputation missing observation checks (`missing.py`), spatial bounding (`spatial.py`), and calendar temporal aggregation (`temporal.py`).
  - `representation/`: Exact spherical quadrangle authalic area integration (`spherical.py`), spatial coarsening with dynamic ocean area weighting (`coarsening.py`), deterministic representation builder (`builder.py`), and RFC 8785 Canonical JSON hashing (`canonicalization.py`).
  - `regression/`: Multi-variate harmonic OLS regression with reduced QR decomposition solver, condition number monitoring, and delta-method standard errors for amplitude and phase (`harmonic.py`).
  - `analysis/`: Newey-West HAC covariance with Bartlett kernel (`hac.py`), Stationary Moving Block Bootstrap (`bootstrap.py`), paired synchronous bootstrap (`paired.py`), dynamic support regional series (`regional.py`), and spatial circular comparison (`spatial_comparison.py`).
  - `analysis/stability.py` & `attribution.py`: Two One-Sided Tests (TOST) against $\pm\text{PROT}$ margin, directional reversal detection, and single-factor representation dimension attribution.

---

## 4. End-to-End Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Researcher as Human Researcher / UI
    participant API as FastAPI Backend
    participant Orch as OrchestrationService
    participant Runner as ExperimentRunner
    participant Sci as Scientific Engine
    participant DB as SQLite WAL
    participant Disk as NetCDF Artifacts

    Researcher->>API: POST /api/v1/experiments (Manifest JSON)
    API->>Orch: submit_experiment(manifest)
    Orch->>DB: INSERT experiment (status=SUBMITTED)
    Orch-->>API: ExperimentSubmissionResponse (experiment_id)
    API-->>Researcher: 201 Created (experiment_id)

    Orch->>Runner: _execute_runner_job (Background Worker)
    Runner->>DB: record_event(status=VALIDATING)
    Runner->>Sci: validate_manifest() & load_noaa_mask()
    
    Runner->>DB: record_event(status=RUNNING, stage="INGESTION")
    Runner->>Sci: assemble_multi_year_dataset()
    
    Runner->>Sci: build_representations(REP_0..4)
    Sci-->>Disk: Save REP_0..4 NetCDF Datasets
    
    Runner->>Sci: fit_harmonic_regressions()
    Sci-->>Disk: Save parameter_maps.nc & regional_timeseries.json
    
    Runner->>Sci: compute_uncertainty_and_paired_tost()
    Sci-->>Runner: StatisticalResults & StabilityClassifications
    
    Runner->>DB: Persist representations, comparisons & provenance
    Runner->>DB: record_event(status=COMPLETED)

    loop Polling Status
        Researcher->>API: GET /api/v1/experiments/{id}/status
        API->>DB: Query lifecycle status
        DB-->>API: status=COMPLETED
        API-->>Researcher: Execution status & progress
    end

    Researcher->>API: GET /api/v1/results/{id}/stability
    API->>DB: Query comparisons & representations
    DB-->>API: Stability payload
    API-->>Researcher: Forest plot data, TOST p-values, attributions
```

---

## 5. Persistence & Database Schema

The SQLite schema (`data/oceanx_experiments.db`) maintains complete relational integrity across executions:

```sql
-- Core experiment ledger
CREATE TABLE experiments (
    experiment_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('SUBMITTED','VALIDATING','RUNNING','COMPLETED','FAILED','CANCELLED')),
    manifest_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    data_hash TEXT,
    code_hash TEXT,
    env_hash TEXT,
    error_message TEXT
);

-- Real-time lifecycle audit events
CREATE TABLE lifecycle_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    phase TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress REAL NOT NULL,
    message TEXT,
    details_json TEXT,
    FOREIGN KEY(experiment_id) REFERENCES experiments(experiment_id) ON DELETE CASCADE
);

-- Frozen representation outputs
CREATE TABLE representations (
    representation_id TEXT NOT NULL,
    experiment_id TEXT NOT NULL,
    name TEXT NOT NULL,
    temporal_resolution TEXT NOT NULL,
    spatial_resolution REAL NOT NULL,
    trend_slope REAL,
    trend_se REAL,
    trend_p_value REAL,
    annual_amplitude REAL,
    annual_amplitude_se REAL,
    annual_phase REAL,
    annual_phase_se REAL,
    r_squared REAL,
    n_observations INTEGER,
    artifacts_path TEXT,
    PRIMARY KEY(experiment_id, representation_id),
    FOREIGN KEY(experiment_id) REFERENCES experiments(experiment_id) ON DELETE CASCADE
);

-- Paired stability comparisons (REP_k vs REP_0)
CREATE TABLE comparisons (
    comparison_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL,
    baseline_id TEXT NOT NULL,
    alternative_id TEXT NOT NULL,
    dimension TEXT NOT NULL CHECK(dimension IN ('temporal','spatial','interaction')),
    trend_difference REAL NOT NULL,
    trend_diff_se REAL NOT NULL,
    ci_lower_90 REAL NOT NULL,
    ci_upper_90 REAL NOT NULL,
    ci_lower_95 REAL NOT NULL,
    ci_upper_95 REAL NOT NULL,
    p_value_tost REAL NOT NULL,
    is_equivalent INTEGER NOT NULL,
    directional_reversal INTEGER NOT NULL,
    stability_class TEXT NOT NULL CHECK(stability_class IN ('STABLE','UNSTABLE','INCONCLUSIVE')),
    attribution_weight REAL,
    FOREIGN KEY(experiment_id) REFERENCES experiments(experiment_id) ON DELETE CASCADE
);
```

---

## 6. Concurrency, Execution Models & Scalability

### 6.1 Multi-Tier Execution Strategy
1. **Interactive Web Ingress:** Handled by FastAPI's asynchronous event loop (`async def` routes). Requests for dataset metadata, coverage accounting, and experiment status return immediately ($< 50\text{ ms}$).
2. **Background Experiment Orchestration:** Handled via daemon threads in `OrchestrationService`, preventing long-running scientific workflows from blocking API ingress.
3. **CPU-Intensive Scientific Processing:**
   - **Regional Series Regression:** Extremely fast ($< 0.5\text{ s}$ per representation on single core via reduced QR decomposition).
   - **Pixel-Wise Spatial Parameter Grids:** Embarrassingly parallel ($40 \times 40 = 1,600$ independent regressions). Dispatched across all available physical CPU cores using `ProcessPoolExecutor` via `ParallelInferenceExecutor`.
   - **Moving Block Bootstrap:** Vectorized residual resampling; runs in parallel across bootstrap iterations ($B = 50\dots 500$).

---

## 7. Failure Handling & Fault Recovery

| Failure Scenario | Detection Mechanism | System Response & Recovery |
|---|---|---|
| **Corrupt / Non-Conforming NetCDF** | Shape check $(40, 40)$, variable checks (`sst`, `time`), header inspection | File rejected into `invalid_files`; omitted from valid observation count; logged in API response. |
| **Missing Study-Period Observations** | Calendar date range comparison | Explicitly enumerated in `missing_dates`; partial cache warning displayed in UI; clean execution abort if $N_{\text{obs}} < N_{\text{min}}$. |
| **Numerical Multicollinearity** | Condition number monitor $\kappa(X) > 10^{12}$ | Regressor flagged as ill-conditioned; QR solver falls back to SVD pseudoinverse or raises explicit `IllConditionedMatrixError`. |
| **Zero/Near-Zero Amplitude Phase** | Amplitude threshold $A < 0.05^\circ\text{C}$ | Phase standard error suppressed (`None`); prevents numerical explosion ($\lim_{A \to 0} \nabla\theta = \infty$). |
| **Server Crash During Experiment** | Process termination during `RUNNING` status | Upon restart, SQLite WAL recovers state; abandoned experiments marked as `FAILED` with recovery event logged. |

---

## 8. Implemented vs. Planned Architectural Elements

| Architectural Element | Current Status | Notes |
|---|---|---|
| Single Mathematical Authority (Python) | **Fully Implemented** | Zero duplicated statistics in frontend |
| FastAPI REST Ingress & Pydantic Validation | **Fully Implemented** | Strict schema validation on all endpoints |
| SQLite WAL Persistence & FSM Lifecycle | **Fully Implemented** | Full state persistence across restarts |
| Reduced QR Decomposition OLS Solver | **Fully Implemented** | High numerical precision ($\kappa(R) = \kappa(X)$) |
| Newey-West HAC & Bartlett Kernel | **Fully Implemented** | Verified against analytic solutions ($< 10^{-12}$) |
| Moving Block Bootstrap & Politis-White | **Implemented (Phase 2 Review Pending)** | Target of Phase 2 missing-data hardening |
| TOST Equivalence Engine & Attribution | **Implemented (Phase 3 Review Pending)** | Target of Phase 3 consistency audit |
| Offline Resumable 1,826-Day Ingestion Engine | **Planned (Phase 6)** | Offline script to pre-cache remaining 1,815 days |
| Multi-Node Distributed Celery / Redis | **Deferred (Post-V2)** | Single-node multi-core `ProcessPool` sufficient for pilot |
