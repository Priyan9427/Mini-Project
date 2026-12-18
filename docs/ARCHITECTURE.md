# OceanX Architecture

This document describes the implemented system at the current revision. It is a
map of the code, not a development plan. The authoritative scientific
definitions live in [SCIENTIFIC_METHODOLOGY.md](SCIENTIFIC_METHODOLOGY.md) and
[RSI_SPECIFICATION.md](RSI_SPECIFICATION.md).

## 1. Design invariants

1. **Single mathematical authority.** Every statistical estimate, confidence
   interval, p-value, stability disposition, attribution share, and index value
   is computed in Python under `oceanx/oceanx_engine/`. The React frontend
   renders values and never recomputes them.
2. **Evidence before presentation.** A result is stored with its input identity,
   manifest, environment metadata, and artifact hashes. A report is a view of
   stored evidence, not a separate calculation.
3. **Fail closed.** Missing data, unsupported depth, non-finite inputs, invalid
   uncertainty inputs, and unauthorized tenant or production-database access
   are rejected explicitly rather than silently repaired.
4. **No silent imputation.** Satellite gaps are preserved. Regional means use a
   time-dependent valid-area denominator.
5. **Deterministic replay.** Seeds, canonical JSON hashing, and artifact
   manifests are explicit so a completed run can be re-executed and compared.

## 2. Runtime layers

```text
React 19 SPA (frontend/)
        |
        |  REST /api/v1/*  (X-API-Key, X-Tenant-ID)
        v
FastAPI application (oceanx/api/)
        |
        +-- routes: dataset, representations, experiments, results, export,
        |           evidence, investigations, sources, health
        |           (sources also exposes: /composition/status, /composition/assess,
        |            /depth/feasibility)
        +-- services: dataset, orchestration, multisource
        +-- security: API-key authentication, tenant isolation, rate limits
        |
        v
Scientific engine (oceanx/oceanx_engine/)
        |
        +-- ingestion/       NOAA OISST, ARGO, RAMA, cache, validation, QC
        +-- preprocessing/   masks, spatial and temporal aggregation, missingness
        +-- representation/  typed generators, coarsening, sampling, subdomains,
        |                    temporal windows (seasonal + dated), depth slices,
        |                    source composition specs
        +-- regression/      harmonic OLS: model_a (annual), model_b (annual+semiannual)
        +-- analysis/        HAC, MBB/PMBB, TOST, stability, RSI, attribution
        |                    (D7 fix: cadence-aware block length for seasonal windows;
        |                     Case C: InteractionEffect detection in attribution;
        |                     depth_comparison: same-source multi-depth HAC+TOST)
        +-- stability/       comparison, normalisation, profiles, reporting
        +-- orchestration/   contracts, runner, persistence, provenance, replay
        +-- evidence/        evidence registry, schemas, validation
        +-- multisource/     cross-source harmonisation, descriptive agreement,
        |                    composition_pipeline (independence checks, feasibility)
        |
        v
SQLite WAL database (schema v7) + NetCDF/JSON artifacts
```

`oceanx/benchmarks/` contains the seeded scientific regression scenarios used by
the reproducibility harness. `oceanx/reporting/` builds researcher-readable
reports from persisted results.

## 3. Request and experiment flow

1. **Dataset inspection.** `/api/v1/dataset/*` reads the configured NOAA cache
   and mask, validates coverage, and exposes grid, checksums, and completeness.
2. **Experiment creation.** `/api/v1/experiments/*` validates an
   `AnalysisSpecification` (domain, period, `PROT`, bootstrap count, seed,
   representation choices) and writes a queued run.
3. **Execution.** The orchestration runner assembles the multi-year dataset,
   builds the baseline and alternative representations, fits harmonic
   regressions, computes HAC and paired bootstrap inference, classifies each
   comparison, assembles RSI and attribution, and persists artifacts.
4. **Retrieval.** `/api/v1/results/*`, `/api/v1/export/*`, and the reporting
   module return stored results. The frontend views are lazy-loaded by route.
5. **Replay.** A completed run can be re-executed from its manifest and compared
   by canonical hash and numerical parity. Replay status is persisted; a replay
   that cannot establish parity must not be reported as verified.

## 4. Persistence and isolation

- SQLite in WAL mode stores experiments, representation rows, comparisons,
  provenance, replay records, and multisource metadata.
- NetCDF and JSON artifacts are written under a tenant-scoped artifact root:
  `<artifact_root>/<tenant>/<experiment_id>/`.
- The database path, artifact root, cache root, and sources root are configured
  independently. Production paths are blocked under test isolation.
- Migrations are explicit (`oceanx-migrate`); the application does not silently
  upgrade a database.
- Authentication uses API keys mapped to tenant and role. Tenant identity is
  enforced server-side on every data-bearing route.

### 4.1 Native NetCDF concurrency

Representation runs execute concurrently (the investigation engine's
`ThreadPoolExecutor`, background orchestration threads, FastAPI worker threads,
and the multi-year ingestion download pool). `libnetcdf`/`libhdf5` are not
thread-safe, so every native NetCDF open, read, and write in `oceanx/` and
`scripts/` holds the single process-wide reentrant lock
`oceanx.oceanx_engine.ingestion.netcdf_lock.NETCDF_IO_LOCK`. Modules must import
that lock rather than define their own. `NetCDFCache.open_dataset` loads data
into memory under the lock and closes the file, so callers never trigger lazy
native reads outside it. HTTP downloads stay concurrent.
`tests/orchestration/test_netcdf_lock_coverage.py` statically fails the build
if a new unlocked `xr.open_dataset`, `netCDF4.Dataset`, or `.to_netcdf` call
is added.

## 5. Frontend

The frontend is a Vite/React 19 single-page application. Routes cover dashboard,
dataset explorer, multisource inspection, experiment configuration, execution
monitoring, representations, stability analysis, attribution, interpretation,
provenance, reports, research workbench, and evaluation. Charting is isolated in
a lazy-loaded chunk; the initial bundle does not include Plotly.

## 6. Deployment

- `Dockerfile` is a multi-stage build: Node builds the SPA, Python installs the
  hash-pinned runtime and serves the compiled assets.
- `docker-compose.yml` runs the service with a non-root user, read-only root
  filesystem, dropped capabilities, and `no-new-privileges`.
- The NOAA land-sea mask is shipped as package data. The daily OISST cache is
  downloaded at runtime and is never committed.
- `scripts/build_release_bundle.py` assembles a wheel, the compiled SPA, the
  mask, and deployment files into a checksum-manifested directory.

## 7. Test surfaces

- `tests/` covers ingestion, preprocessing, representation, regression,
  analysis, orchestration, persistence, API, security, packaging, and
  reproducibility.
- `frontend/src/test/` covers API-boundary validation and view behaviour with
  Vitest and React Testing Library.
- `frontend/e2e/` contains Playwright workflows. The full-stack E2E job is
  opt-in because it needs a live backend and a synthetic or real cache.
- CI also runs a minimal genuine-NOAA subset (11 days). That subset verifies
  integration wiring; it is not a multi-year scientific validation.
