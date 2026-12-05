# 04 — SYSTEM ARCHITECTURE DOCUMENTATION

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**
**Document ID:** `SUB-04-ARCHITECTURE`
**Version:** 1.0.0
**Date:** 2026-12-02
**Basis:** source files at HEAD `cb12426` (branch `main`)

---

## 0. Reading contract

Every diagram in this document is **derived from code at HEAD**, not from `docs/project/ARCHITECTURE.md`. That document is retained but is **stale**: it lists the ingestion engine as "Planned (Phase 6)" and MBB/TOST as "review pending", although all three are implemented. Where the two disagree, this document follows the code and marks the discrepancy.

| Document | Status | Authority |
|---|---|---|
| `docs/project/ARCHITECTURE.md` (v2) | Stale in §§4–8 | Historical |
| **This document** | Current at HEAD | **Authoritative for the submission** |

### 0.1 Honesty rule for diagrams

A diagram may show a component only if a module implementing it exists. A component whose module exists but is not reachable end-to-end is drawn **dashed** and labelled with its `DimensionExecutionCapability` or its defect identifier. Nothing is drawn as "implemented" on the strength of a design document alone.

### 0.2 Diagram inventory

| # | Diagram | Question it answers |
|---|---|---|
| 1 | Context | Who and what does OceanX talk to? |
| 2 | Component architecture | What are the layers and their contracts? |
| 3 | Ingestion | How does a NetCDF become a validated array? |
| 4 | Source provenance | How is a number traced back to a file? |
| 5 | Representation transformation | How is an alternative generated and tagged? |
| 6 | Experiment execution | What is the exact lifecycle of a run? |
| 7 | Statistical analysis | How is a trend estimated? |
| 8 | TOST and classification | How is a disposition assigned? |
| 9 | RSI | How is the index assembled? |
| 10 | Attribution | How is impact assigned to dimensions? |
| 11 | Persistence and replay | What is stored, and what is not? |
| 12 | API and frontend | How does a click become a verdict? |
| 13 | Security boundaries | Where are the trust boundaries? |

> The count is **13**. An earlier draft of Appendix D in `01_FINAL_PROJECT_REPORT.md` said "twelve" before the security diagram was added; it has been corrected in place and is recorded as erratum **E-1** in `09_PROJECT_STATUS_SUMMARY.md` §4.

---

## 1. Context diagram

```mermaid
flowchart LR
    subgraph ACTORS["Actors"]
        RES["Researcher<br/>role: researcher"]
        ADM["Administrator<br/>role: admin"]
        AUD["Auditor<br/>role: auditor"]
    end

    subgraph SYSTEM["OceanX"]
        SPA["React SPA"]
        API["FastAPI service"]
        ENG["Scientific engine"]
        DB[("SQLite WAL")]
    end

    subgraph EXTERNAL["External systems and data"]
        NOAA["NOAA OISST v2.1<br/>daily NetCDF"]
        ARGO["ARGO profile NetCDF"]
        RAMA["RAMA / BOBOA NetCDF"]
    end

    RES --> SPA
    ADM --> SPA
    AUD --> SPA
    SPA -->|"HTTPS + API key"| API
    API --> ENG
    API --> DB
    ENG --> DB
    NOAA -.->|"offline ingest"| ENG
    ARGO -.->|"offline ingest"| ENG
    RAMA -.->|"offline ingest"| ENG
    ENG -->|"Markdown / JSON / CSV"| RES
```

**Boundary notes.** Data acquisition is **offline and pre-staged**: the engine reads a local cache (`data/cache/`), it does not call NOAA at analysis time. That is a deliberate reproducibility choice and a stated limitation (`07` §4).

---

## 2. Component architecture

```mermaid
flowchart TB
    subgraph L1["L1 Presentation — frontend/src"]
        V["14 views<br/>Dashboard, Dataset Explorer, Configure, Monitor,<br/>Stability, Representations, Attribution, Multisource,<br/>Interpretation, Provenance, Reports, History,<br/>Workbench, Evaluation"]
        Q["TanStack Query / Router<br/>Zod response validation"]
    end

    subgraph L2["L2 Service — oceanx/api"]
        MAIN["main.py<br/>app factory, CORS, headers, error handlers"]
        R["9 routers<br/>health dataset representations experiments<br/>results export sources evidence investigations"]
        SEC["security/auth.py<br/>API-key registry, RBAC, tenant context"]
        SVC["services/<br/>orchestration_service, dataset_service,<br/>multisource_service"]
    end

    subgraph L3["L3 Orchestration — oceanx_engine/orchestration"]
        FSM["lifecycle.py<br/>FSM"]
        RUN["runner.py<br/>ExperimentRunner"]
        INV["investigation_engine.py"]
        PER["persistence.py<br/>schema v6"]
        PRV["provenance.py<br/>RFC 8785 + SHA-256"]
    end

    subgraph L4["L4 Science — oceanx_engine"]
        ING["ingestion/<br/>oisst, argo, rama, cache, qc, validation"]
        PRE["preprocessing/<br/>masks, temporal, missing, spatial"]
        REP["representation/<br/>builder, coarsening, spherical,<br/>sampling, depth, dimensions, generators/"]
        REG["regression/<br/>harmonic QR"]
        ANA["analysis/<br/>hac, bootstrap, paired, stability, rsi, attribution"]
        STB["stability/<br/>comparator, profile, normalizer, attribution"]
        EVD["evidence/<br/>registry, schemas, validator"]
    end

    V --> Q --> MAIN
    MAIN --> R
    R --> SEC
    R --> SVC
    SVC --> FSM
    SVC --> RUN
    SVC --> INV
    RUN --> REP
    RUN --> REG
    RUN --> ANA
    RUN --> STB
    RUN --> PRV
    INV --> REP
    INV --> ANA
    REP --> ING
    REG --> PRE
    ANA --> REG
    RUN --> PER
    PRV --> PER
    STB --> EVD
```

### Source traceability

| Assertion | Source |
|---|---|
| 14 views | `frontend/src/views/*.tsx` (14 files) |
| 9 routers | `oceanx/api/main.py` lines 192–200 |
| Auth and RBAC | `oceanx/api/security/auth.py` |
| Three services | `oceanx/api/services/*.py` (3 files) |
| Engine subpackages | `oceanx/oceanx_engine/{ingestion,preprocessing,representation,regression,analysis,stability,orchestration,evidence,config}` |

---

## 3. Ingestion architecture

```mermaid
flowchart TD
    A["Acquire<br/>NOAA / ARGO / RAMA"] --> B["Staging<br/>data/staging"]
    B --> C{"Structural validation<br/>shape, variable names, time axis"}
    C -->|fail| X["Reject<br/>invalid_files ledger"]
    C -->|pass| D["QC<br/>qc.py"]
    D --> E["SHA-256 per file"]
    E --> F["Atomic write<br/>netcdf_lock.py"]
    F --> G[("data/cache/&lt;file&gt;.nc")]
    E --> H[("cache_manifest.json")]
    G --> I["Assembly<br/>dataset_assembly.py"]
    I --> J["Masked, area-weighted regional series"]
    J --> K["Representation stage"]
```

### Guarantees and limits

| Property | Implementation | Limit |
|---|---|---|
| Atomic cache writes | `ingestion/netcdf_lock.py`, `cache.py` | Single-host filesystem |
| Per-file integrity | SHA-256 into `cache_manifest.json` | Manifest itself unversioned |
| Structural rejection | `ingestion/validation.py` | Rejects the file, not the experiment |
| QC | `ingestion/qc.py` | ARGO accepted 8,152/8,159; RAMA BOBOA 1 valid of 735 records |
| Multisource cache | `ingestion/multisource_cache.py` | Separate catalog DB |

**Not shown, deliberately:** no network client, no scheduler, no retry loop for acquisition. Acquisition is manual/offline by design.

---

## 4. Source provenance flow

```mermaid
flowchart LR
    F[("NetCDF file")] -->|SHA-256| H1["file_sha256"]
    F -->|shape + var check| V["validation record"]
    H1 --> M[("cache_manifest.json")]
    V --> M
    M --> A["dataset_assembly"]
    A --> C["config hash<br/>(region, period, mask, model)"]
    A --> D["data hash<br/>(manifest digest)"]
    C --> P["MASTER_PROVENANCE<br/>canonical JSON (RFC 8785)"]
    D --> P
    P -->|SHA-256| PH["provenance_sha256"]
    PH --> DB[("provenance_records")]
    PH --> ART[("result_artifacts")]
```

### Known defect on this path

`DEF-029A` — `MASTER_PROVENANCE` embeds a wall-clock timestamp in an immutable field and hashes a **placeholder** source checksum. Consequence: `provenance_sha256` is **not** identical across two runs of identical inputs, so provenance identity cannot be used as a replay key. The node `PH` should be read as *execution lineage*, not *scientific identity*. Fixing this requires governance approval to split the hash into `scientific_provenance_sha256` and `execution_lineage_sha256`; it was **not** fixed in this work.

---

## 5. Representation transformation workflow

```mermaid
flowchart TD
    B["Baseline dataset<br/>masked, 40x40 daily"] --> G{"Dimension requested"}

    G -->|spatial_resolution| S1["generators/spatial.py<br/>2x2 / 4x4 block average<br/>>=50% ocean area"]
    G -->|temporal_resolution| T1["generators/temporal.py<br/>W-MON / MS aggregation<br/>>=4 days/wk, >=15 d/mo"]
    G -->|sampling_density| D1["generators/sampling.py<br/>reduced sampling"]
    G -->|temporal_window| W1["preprocessing/temporal.py<br/>inclusive calendar slice"]
    G -->|spatial_subdomain| SUB["representation/builder.py<br/>bounding-box slice"]
    G -->|depth_regime| DEP["generators/depth.py<br/>REFUSES: cannot derive<br/>subsurface from skin SST"]
    G -->|source_composition| CMP["generators/composition.py<br/>SCHEMA ONLY"]

    S1 --> N["Representation object<br/>+ dimension tag + transform params"]
    T1 --> N
    D1 --> N
    W1 --> N
    N --> H["JCS canonical hash<br/>representation/canonicalization.py"]
    H --> REC[("transformation_records")]
    N --> E["Estimate stage"]
```

### Capability truth table (from `representation/dimensions.py`)

| Dimension | Generator module | `DIMENSION_CAPABILITIES` | Can be run end-to-end? |
|---|---|---|---|
| `spatial_resolution` | `generators/spatial.py` | `IMPLEMENTED_AND_EXECUTABLE` | **Yes** |
| `temporal_resolution` | `generators/temporal.py` | `IMPLEMENTED_AND_EXECUTABLE` | **Yes** |
| `sampling_density` | `generators/sampling.py` | `IMPLEMENTED_AND_EXECUTABLE` | **Yes** |
| `temporal_window` | `preprocessing/temporal.py` (slice) | `PARTIALLY_IMPLEMENTED` | Partly — boundary/season semantics restricted |
| `spatial_subdomain` | `representation/builder.py` (slice; invoked by `generators/protocol.py`) | `IMPLEMENTED_AND_EXECUTABLE` | **Yes** (API end-to-end test; Phase 7.3 subbasin runs used a bespoke harness) |
| `depth_regime` | `generators/depth.py` (refusal) | `UNSUPPORTED` | **No** — by design |
| `source_composition` | `generators/composition.py` | `SCHEMA_ONLY` | **No** |

**This table is the single most important honesty check in the package.** The project title and several narrative documents imply seven working dimensions; the code declares four.

---

## 6. Experiment execution sequence

```mermaid
sequenceDiagram
    autonumber
    participant U as Researcher
    participant API as FastAPI
    participant SVC as OrchestrationService
    participant FSM as lifecycle.FSM
    participant RUN as ExperimentRunner
    participant ENG as Engine
    participant DB as SQLite (WAL)

    U->>API: POST /api/v1/experiments
    API->>API: validate schema (Pydantic), auth, tenant
    API->>SVC: create_experiment(config)
    SVC->>FSM: CREATED
    SVC->>DB: INSERT experiments (manifest, config_hash)
    SVC-->>API: 202 + experiment_id
    API-->>U: experiment_id

    SVC->>FSM: VALIDATING
    SVC->>SVC: verify cache, period, mask, N_min
    alt validation fails
        SVC->>FSM: FAILED
        SVC->>DB: UPDATE status, error_message
    else valid
        SVC->>FSM: QUEUED
        SVC->>RUN: submit(worker thread)
        RUN->>FSM: RUNNING
        RUN->>ENG: build REP_0
        RUN->>ENG: build alternatives (per dimension)
        RUN->>ENG: estimate each (QR + HAC)
        RUN->>ENG: pair + TOST + classify
        RUN->>ENG: RSI + attribution
        RUN->>ENG: provenance + artifacts
        RUN->>DB: INSERT representations, comparisons, provenance
        RUN->>FSM: COMPLETED
    end
    U->>API: GET /experiments/{id}/status (poll)
    API-->>U: state + progress
```

### Concurrency model

| Layer | Mechanism | Source |
|---|---|---|
| HTTP ingress | asyncio event loop (`async def` routes) | `api/main.py` |
| Experiment execution | daemon worker thread per experiment | `orchestration/worker.py`, `runner.py` |
| Pixel-wise regression | `ProcessPoolExecutor` | `orchestration/parallel.py` |
| Bootstrap iterations | vectorised resampling | `analysis/bootstrap.py` |
| Startup recovery | stale-row reconciliation on lifespan start | `api/main.py` lines 47–56; `persistence.recover_interrupted_experiments` |

### Failure semantics

| Failure | Behaviour |
|---|---|
| Cache missing days | Explicit `missing_dates`; abort if below `N_min` |
| Ill-conditioned design | Condition-number monitor; SVD fallback or `IllConditionedMatrixError` |
| Non-finite estimate | `INVALID`, not `INCONCLUSIVE` |
| Process crash mid-run | Startup recovery marks stale `RUNNING` rows `FAILED` |
| Cancellation | `RUNNING → CANCELLING → CANCELLED` |

---

## 7. Statistical analysis workflow

```mermaid
flowchart LR
    A["Representation dataset<br/>(time, lat, lon)"] --> B["time-dependent valid mask<br/>A_valid(c,t)"]
    B --> C["area-weighted regional mean<br/>T_bar(t)"]
    C --> D["design matrix X<br/>[1, t, cos wt, sin wt]"]
    D --> E["QR decomposition<br/>R, Q' y"]
    E --> F["beta_hat<br/>(beta1 = trend)"]
    E --> G["residuals e"]
    G --> H["HAC covariance<br/>Bartlett, lag m = floor(4 (N/100)^(2/9))"]
    H --> I["SE(beta1)"]
    G --> J["MBB block length<br/>Politis-White"]
    J --> K["paired MBB<br/>synchronized indices"]
    K --> L["SE(Delta beta) when cadence matches"]
    F --> M["amplitude, phase, R2, RMSE"]
    I --> N["t, p vs H0: beta1 = 0"]
    L --> O["comparison stage"]
```

### Numerical contracts

| Contract | Statement | Source |
|---|---|---|
| Area weighting | `T̄(t) = Σ T(c,t)·A_valid(c,t) / Σ A_valid(c,t)` | `preprocessing/masks.py` |
| Spherical area | `A = R² Δλ (sin φ₂ − sin φ₁)`, `R = 6371.007181 km` | `representation/spherical.py` |
| Phase convention | `θ = atan2(−β₃, β₂)`; peak day reported with the `+1` convention documented as `DEF-044` | `regression/harmonic.py` |
| Amplitude guard | Phase SE suppressed when `A < 0.05 °C` | `regression/harmonic.py` |
| Trend units | °C/yr | throughout |

**Note on `DEF-044`:** the `annual_peak_doy` carries a documented `+1` day convention offset. It is a naming/convention difference, not a numerical defect, and is not treated as an open bug in this package.

---

## 8. TOST and classification flow

```mermaid
flowchart TD
    A["Delta beta, SE, alpha = 0.05"] --> B["90% CI = Delta +/- z_0.95 * SE"]
    B --> C{"CI finite?"}
    C -->|no| X1["INVALID"]
    C -->|yes| D{"sign(beta_k) != sign(beta_0)<br/>and |beta_k| > noise_floor?"}
    D -->|yes| X2["DIRECTIONAL_REVERSAL<br/>S_k = 0.00"]
    D -->|no| E{"CI_upper < +PROT<br/>and CI_lower > -PROT?"}
    E -->|yes| X3["STABLE"]
    E -->|no| F{"CI_lower >= +PROT<br/>or CI_upper <= -PROT?"}
    F -->|yes| X4["UNSTABLE"]
    F -->|no| X5["INCONCLUSIVE"]
    X3 --> G["persist comparison<br/>+ attribution weight"]
    X4 --> G
    X5 --> G
    X2 --> G
    X1 --> G
```

### Precedence rationale

1. **`INVALID` first.** A non-finite estimate must never be classified as a scientific outcome.
2. **Reversal second.** A sign flip with a magnitude above the noise floor is the most consequential finding; it must not be absorbed into `STABLE` or `UNSTABLE`.
3. **Equivalence third.** `STABLE` requires *positive* evidence of equivalence (CI inside the corridor), not merely a non-significant difference.
4. **Non-equivalence fourth.** `UNSTABLE` requires the CI to lie entirely outside the corridor.
5. **`INCONCLUSIVE` last.** It is the residual class and is always available.

**This precedence is the core scientific design decision of the system.** It is what prevents the classic error of reading `p > 0.05` as agreement.

### Routing rule (`se_choice="auto"`)

| Pair type | Estimator | Reason |
|---|---|---|
| Same cadence (`REP_0` vs `REP_3`, `REP_4`) | Paired MBB | Identical daily timestamps; covariance ≈ 1; pairing removes >99.8% of variance |
| Cross cadence (`REP_0` vs `REP_1`, `REP_2`) | Independent multi-scale SE | No contemporaneous pairing exists; assuming a covariance would be unverified |
| Multi-sensor | Method B contract | **Fail-closed** pending a validated calibration model |

---

## 9. RSI calculation flow

```mermaid
flowchart TD
    A["Comparisons for one experiment"] --> B["Per-rep S_k"]
    B --> B1["STABLE: 1 - 0.40 r"]
    B --> B2["INCONCLUSIVE: 0.50 * max(0.40, min(1, PROT / W90))"]
    B --> B3["UNSTABLE: 0.20 / r, floor 0.001"]
    B --> B4["REVERSAL: 0.00"]
    B --> B5["INVALID: NaN (excluded)"]
    B1 & B2 & B3 & B4 --> C["valid scores"]
    C --> D["mean"]
    C --> E["coverage = k_valid / expected"]
    D --> F["RSI_raw = mean"]
    E --> G["RSI = RSI_raw * coverage"]
    F --> G
    G --> H{"any reversal?"}
    H -->|yes| I["min(RSI, 0.30)"]
    H -->|no| J["RSI unchanged"]
    I & J --> K["categorise"]
    K --> K1[">= 0.80 Robustly Stable"]
    K --> K2[">= 0.60 Moderately Stable"]
    K --> K3[">= 0.40 Representation-Sensitive"]
    K --> K4[">= 0.20 Unstable"]
    K --> K5["< 0.20 Severe Instability / Reversal"]
```

### Constants (verified in code)

| Constant | Value | Source |
|---|---|---|
| `DEFAULT_PROT_THRESHOLD` | `0.010` °C/yr | `analysis/rsi.py:27` |
| `REVERSAL_MAX_CAP` | `0.30` | `analysis/rsi.py:28` |
| `INCONCLUSIVE` floor term | `0.40` | SDR-008 |
| `UNSTABLE` numerical floor | `0.001` | `analysis/rsi.py` |
| Category thresholds | 0.80 / 0.60 / 0.40 / 0.20 | `categorize_rsi` |

### Interpretive warning (carried into every document)

`UNSTABLE` and `INCONCLUSIVE` both depress `S_k`. A low RSI therefore does not distinguish *fragile* from *underpowered*. In the pilot study both undecided comparisons are underpowered, so `RSI = 0.599558` is largely an ignorance signal, not a disagreement signal.

---

## 10. Instability attribution flow

```mermaid
flowchart TD
    A["Comparison records<br/>+ changed_dimensions tags"] --> B{"single dimension?"}
    B -->|yes| C["bucket by canonical dimension"]
    B -->|no| D["multi_dimension_interaction bucket"]
    C --> E["per-dimension<br/>|Delta beta| and status counts"]
    D --> E
    E --> F["impact I_d<br/>= aggregated absolute deviation<br/>for experiments changing only d"]
    F --> G["share_d = I_d / sum(I)"]
    G --> H["attribution profile<br/>+ dimension weights"]
    H --> I["profile stored on experiment"]
    I --> J["reported as: temporal 98.17%, spatial 1.83%"]
```

### Dimension resolution rules

| Rule | Behaviour | Source |
|---|---|---|
| Seven canonical identities | Enum with 7 members | `representation/dimensions.py` |
| Ambiguous legacy `"spatial"` | **Raises** — may mean resolution or subdomain | `AmbiguousLegacyDimension` |
| Ambiguous legacy `"temporal"` | **Raises** — may mean cadence or window | `AmbiguousLegacyDimension` |
| Unknown dimension | **Raises** — no silent default | `UnknownRepresentationDimension` |
| Legacy `"observation_subset"` | Deterministically mapped to `source_composition` | `stability/attribution.py` |

The refusal to silently resolve ambiguous buckets is itself a defect-derived design decision: the module docstring records that collapsing these buckets previously "corrupted the RSI sub-index mapping, instability attribution, and Method B routing."

### What attribution is not

It is **not** a causal decomposition. It is the share of the declared perturbation impact. The correct phrasing is "in this experiment set, temporal windowing accounts for 98.17% of the observed sensitivity", never "temporal windowing caused 98.17% of the variation in the ocean".

---

## 11. Persistence and replay architecture

```mermaid
erDiagram
    experiments ||--o{ lifecycle_events : emits
    experiments ||--o{ representations : freezes
    experiments ||--o{ comparisons : records
    experiments ||--o{ provenance_records : stamps
    experiments ||--o{ result_artifacts : produces
    experiments ||--o{ replay_verifications : verifies
    experiments ||--o{ transformation_records : transforms
    controlled_investigations ||--o{ controlled_investigation_runs : contains
    evidence_configurations ||--o{ evidence_validation_history : validates
    experiments ||--o{ experiment_evidence_links : links

    experiments {
        text experiment_id PK
        text status
        text manifest_json
        text config_hash
        text data_hash
        text code_hash
        text env_hash
    }
    comparisons {
        text comparison_id PK
        text experiment_id FK
        text dimension
        real trend_difference
        real trend_diff_se
        real ci_lower_90
        real ci_upper_90
        real p_value_tost
        int directional_reversal
        text stability_class
        real attribution_weight
    }
    replay_verifications {
        text replay_id PK
        text experiment_id FK
        text replay_status
        text details_json
    }
```

### Storage guarantees

| Property | Implementation | Status |
|---|---|---|
| Durability | SQLite WAL, `foreign_keys=ON` | Implemented |
| Schema version | `SCHEMA_VERSION = 6`, idempotent migrations 1–6 | Implemented |
| Lifecycle audit | `lifecycle_events` append-only | Implemented |
| Canonical hashing | RFC 8785 via `rfc8785` | Implemented |
| Replay persistence | `replay_verifications` table + `POST /experiments/{id}/replay` | **Implemented but unused: 0 rows** |
| Crash recovery | `recover_interrupted_experiments` | Implemented |
| On-disk schema | reported as v3 while code declares v6 | **Unverified discrepancy** |

### The replay gap, stated plainly

A replay route exists, a table exists, and the report generator reads the table to emit a `NOT_RUN` / `PASSED` / `FAILED` section. **No replay was ever persisted for the pilot experiment**, so the archive contains `NOT_RUN`. The claim "bit-for-bit replay verified" that appears in `PHASE_7_5` is therefore **not supported** by the database, and this package does not repeat it.

---

## 12. API and frontend interaction

```mermaid
sequenceDiagram
    autonumber
    participant V as View (React)
    participant Q as TanStack Query
    participant C as api client (axios)
    participant A as FastAPI router
    participant S as Service
    participant E as Engine
    participant D as SQLite

    V->>Q: useQuery(key, fetcher)
    Q->>C: GET /api/v1/...
    C->>C: attach X-API-Key + X-Tenant-ID
    C->>A: HTTPS request
    A->>A: security headers middleware
    A->>A: require_role / get_current_tenant
    A->>S: service call (tenant_id)
    S->>D: SELECT ... WHERE tenant_id = ?
    D-->>S: rows
    S->>E: compute if needed
    E-->>S: result
    S-->>A: Pydantic response model
    A-->>C: JSON + no-store
    C-->>Q: typed data
    Q-->>V: render (charts, tables)
```

### View-to-endpoint map

| View | Primary endpoints |
|---|---|
| Dashboard | `/experiments/workspace-summary`, `/dataset/coverage` |
| Dataset Explorer | `/dataset/info`, `/dataset/coverage`, `/dataset/grid-sample` |
| Configure Experiment | `/representations`, `/representations/capabilities`, `POST /representations/generate` |
| Execution Monitor | `/experiments/{id}/status`, `/events`, `POST /{id}/cancel` |
| Stability Analysis | `/experiments/{id}/results`, `/comparisons` |
| Representations | `/representations`, `/representations/transformations` |
| Attribution | `/experiments/{id}/results` (attribution block) |
| Multisource | `/sources/catalog`, `/sources/datasets`, `/sources/compatibility/evaluate` |
| Interpretation | `/experiments/{id}/results`, `/investigations/{id}/report` |
| Provenance | `/experiments/{id}/provenance` |
| Reports | `/experiments/{id}/report`, `/export` |
| History | `/experiments/history` |
| Workbench | `/investigations`, `POST /investigations` |
| Evaluation Platform | `/investigations/evaluation/summary`, `/investigations/benchmarks/stability-evaluation` |

### Frontend discipline

- **No statistics in the browser.** The client validates shapes with Zod and renders values. It does not compute a trend, an SE, a p-value, a CI or an RSI.
- **Query caching** with TanStack Query; mutations invalidate the relevant keys.
- **Error surfaces** map HTTP 401/403/404/422 to user-facing states; the API never leaks internal paths (replay job status is redacted before serialisation).

---

## 13. Security and tenant-isolation boundaries

```mermaid
flowchart TB
    subgraph UNTRUSTED["Untrusted"]
        B["Browser / API client"]
    end

    subgraph EDGE["Edge controls"]
        CORS["CORS allowlist<br/>no wildcard with credentials"]
        HDR["Security headers<br/>CSP, XFO DENY, nosniff, HSTS, no-store"]
    end

    subgraph AUTHN["Authentication"]
        KEY["API key (SHA-256 hash registry)"]
        TEN["Tenant ID format validation<br/>^[A-Za-z0-9_-]{3,64}$"]
        ROLE["RBAC: admin / researcher / auditor"]
    end

    subgraph APP["Application"]
        RT["Routers"]
        SVC["Services (tenant_id required)"]
    end

    subgraph DATA["Data"]
        DB[("SQLite<br/>every query WHERE tenant_id = ?")]
        FS[("Artifacts<br/>path-root confined")]
        SRC[("Source files<br/>allowed-root confined")]
    end

    B -->|"TLS"| CORS --> HDR --> KEY --> TEN --> ROLE --> RT --> SVC
    SVC --> DB
    SVC --> FS
    SVC --> SRC

    subgraph FAILCLOSED["Fail-closed rules"]
        F1["No OCEANX_API_KEYS and no OCEANX_DEV_MODE=1 -> startup refused"]
        F2["Path outside allowed root -> 422, path not echoed"]
        F3["Unauthenticated -> 401; wrong role -> 403"]
        F4["Unhandled exception -> generic message + correlation id"]
    end
```

### Trust boundaries and controls

| Boundary | Control | Source |
|---|---|---|
| Browser → API | API key + tenant header, CORS allowlist | `api/security/auth.py`, `api/main.py` |
| Tenant → tenant | Every query filtered by `tenant_id`; tenant ID format-validated against traversal | `auth.py`, `persistence.py` |
| Role → operation | `require_role(ADMIN, RESEARCHER)` on mutating routes; auditors read-only | `routes/*.py` |
| Request → filesystem | Allowed-root confinement; violation mapped to a generic 422 | `main.py` exception handler; multisource service |
| Response → client | Internal paths redacted; generic 500 with correlation ID | `main.py`, `routes/experiments.py` |
| Test → production data | `OCEANX_ENFORCE_TEST_ISOLATION=1` + isolated `OCEANX_*` paths | `tests/conftest.py` |

### Residual security risks (disclosed)

1. **`DEF-041` partially remediated.** Some configuration paths can still resolve `OCEANX_DATA_DIR` to production `data/`. Mitigation in this package: every instruction in `06` and `07` sets explicit isolated paths.
2. **In-memory key registry.** Keys are seeded at startup and held in process memory; a restart re-reads configuration. There is no key rotation API.
3. **Single-host deployment.** No distributed session store; the architecture is explicitly single-node.

---

## 14. Architecture decision record (summary)

| Decision | Alternative rejected | Why |
|---|---|---|
| Single Mathematical Authority in Python | Statistics in the SPA | One implementation, one test surface, auditable |
| Typed dimensions with refusal on ambiguity | String matching | Prior defect: collapsing `spatial`/`temporal` corrupted attribution and RSI |
| `INCONCLUSIVE` as first-class | Binary stable/unstable | Forcing a decision fabricates evidence |
| Conservative independent SE across cadence | Assume high covariance | Unverified covariance is anti-conservative |
| Fail-closed auth startup | Default dev credentials in production | Prevents accidental open deployment |
| Refuse depth from skin SST | Interpolate a pseudo-profile | Fabrication |
| Offline pre-staged cache | Live download at analysis time | Reproducibility and determinism |

---

## 15. Diagram-to-code audit table

| Diagram | Claim | Verified against |
|---|---|---|
| 1 Context | No live network fetch at analysis time | no HTTP client in `oceanx_engine/ingestion/` analysis path; cache-based assembly |
| 2 Components | 9 routers, 14 views, 3 services | `api/main.py`; `views/*.tsx`; `services/*.py` |
| 3 Ingestion | atomic write + manifest | `ingestion/cache.py`, `netcdf_lock.py` |
| 4 Provenance | RFC 8785 + SHA-256, `DEF-029A` caveat | `orchestration/provenance.py`; `09_PROJECT_STATUS_SUMMARY.md` |
| 5 Representation | 7 dimensions, 4 executable | `representation/dimensions.py::DIMENSION_CAPABILITIES` |
| 6 Execution | FSM order | `orchestration/lifecycle.py` |
| 7 Analysis | QR, HAC lag rule, Politis–White | `regression/harmonic.py`, `analysis/hac.py`, `analysis/bootstrap.py` |
| 8 TOST | precedence order | `analysis/stability.py` |
| 9 RSI | constants and brackets | `analysis/rsi.py` |
| 10 Attribution | canonical resolution + raise-on-ambiguous | `representation/dimensions.py`, `stability/attribution.py` |
| 11 Persistence | schema v6, 0 replay rows | `orchestration/persistence.py`; `09_PROJECT_STATUS_SUMMARY.md` |
| 12 API/UI | routes and no-stats-in-frontend | `api/routes/*.py`, `frontend/src/` |
| 13 Security | fail-closed, RBAC, tenant filter | `api/security/auth.py`, `api/main.py` |

---

**End of architecture document.**
