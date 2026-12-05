# OceanX V2 — Architecture Decision Records (ADRs)

**Document ID:** `DOC-DEC-ARCH`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE ARCHITECTURAL LOG**  

---

## ADR-001: Single Mathematical Authority (SMA) Pattern

### Context
Scientific web applications frequently suffer from split-brain logic: mathematical formulas, spatial aggregations, or significance thresholds implemented in Python are duplicated or reimplemented in TypeScript on the frontend. This causes numerical discrepancies, drift between UI displays and persisted artifacts, and unmaintainable test suites.

### Decision
OceanX establishes Python (`oceanx/oceanx_engine/`) as the **Sole Mathematical Authority**. All regressions, Newey-West HAC covariance matrices, Moving Block Bootstrap resamplings, TOST statistics, and geodetic areas are computed exclusively in Python. The React 19 frontend is strictly presentational, consuming structured JSON payloads and rendering Plotly.js charts.

### Consequences
- **Positive:** Bit-for-bit consistency between persisted NetCDF artifacts, API responses, and UI visualizations; statistical algorithms are tested in Python without JavaScript duplicates.
- **Negative:** Frontend cannot perform real-time local filtering of raw observations without an API round-trip.

---

## ADR-002: SQLite with Write-Ahead Logging (WAL) for Experiment Persistence

### Context
OceanX requires relational persistence for experiment manifests, lifecycle events, representation summaries, and paired comparison metrics. The target environment is a local research workstation or single-server container. Heavy relational databases (PostgreSQL/MySQL) introduce complex operational setup and external daemon dependencies.

### Decision
Use embedded **SQLite 3** configured with Write-Ahead Logging (`PRAGMA journal_mode=WAL`), foreign key enforcement (`PRAGMA foreign_keys=ON`), and immediate transactions. Database file is persisted at `data/oceanx_experiments.db`.

### Consequences
- **Positive:** Zero external services required; embedded atomic ACID transactions; concurrent reads during background writes; complete state survival across process restarts.
- **Negative:** Multi-node distributed clustering is not supported without distributed storage.

---

## ADR-003: ProcessPoolExecutor for Multiprocessing Spatial Pixel Inference

### Context
Fitting harmonic regressions and HAC standard errors across all $1,517$ ocean pixels requires significant CPU time. In standard CPython, multithreading is constrained by the Global Interpreter Lock (GIL).

### Decision
Implement `ParallelInferenceExecutor` in `oceanx/oceanx_engine/orchestration/parallel.py` utilizing Python's `concurrent.futures.ProcessPoolExecutor`. Spatial arrays are partitioned into chunks and distributed across physical CPU cores. Each worker process receives a deterministically derived seed.

### Consequences
- **Positive:** Linear CPU scaling across all available cores; pixel parameter grids compute in $< 3\text{ seconds}$ on standard multi-core hardware.
- **Negative:** Inter-process serialization overhead requires converting Xarray datasets into NumPy arrays before passing to worker processes.

---

## ADR-004: Dual-Path Ingestion (Dynamic Fast Synthetic vs NOAA Assembler)

### Context
Retrieving and assembling a 5-year NOAA OISST daily archive (1,826 files) requires significant network bandwidth and time (~6.3 hours). However, rapid unit testing, CI/CD pipelines, and interactive UI demonstrations require sub-second execution.

### Decision
In `oceanx/api/services/orchestration_service.py`, evaluate the manifest `use_fast_synthetic` flag:
- When `True`: Call `create_synthetic_oisst_dataset` to generate a physically realistic warming dataset matching the exact study-period dates.
- When `False`: Invoke `DatasetAssembler` to assemble real daily NetCDF files from `data/cache`. If required files are missing, raise explicit `MissingDataError` rather than silently substituting synthetic data.

### Consequences
- **Positive:** Fast development and automated testing; absolute integrity on real observational runs with zero silent fallback.
- **Negative:** Requires maintaining two dataset generation paths with identical coordinate and variable contracts.

---

## ADR-005: Dual Artifact Storage (Relational SQLite + NetCDF / JSON Disk Artifacts)

### Context
Scientific oceanographic data consists of multidimensional coordinate grids ($T \times Y \times X$), which are inefficient to store as relational rows in SQLite. Conversely, summary scalar parameters (slopes, standard errors, p-values) require fast relational queries.

### Decision
Implement a hybrid persistence strategy:
- Summary metrics and lifecycle audit logs are persisted in SQLite tables (`representations`, `comparisons`, `lifecycle_events`).
- Multidimensional grids (regridded SST fields, spatial parameter maps) are saved as NetCDF4 files in `data/artifacts/{experiment_id}/`. Regional time series are saved as JSON.

### Consequences
- **Positive:** Relational queries remain lightweight and fast; full scientific multidimensional datasets are exportable and inspectable in standard GIS/Python tools (QGIS, Panoply, Xarray).
- **Negative:** Artifact cleanup requires coordinated file deletion alongside database row deletion.
