# OceanX Scientific Engine — Module Inventory

**Source:** Glob of oceanx/**/*.py, confirmed by reading key files.

---

## Ingestion (`oceanx/oceanx_engine/ingestion/`)

| File | Purpose |
|---|---|
| `oisst.py` | Load NOAA OISST v2.1 NetCDF daily files; apply land-sea mask |
| `cache.py` | File-system cache for loaded NetCDF arrays; LRU-style |
| `dataset_assembly.py` | Assemble multi-day archive from cached files |
| `validation.py` | Schema and coordinate validation of loaded datasets |
| `qc.py` | Quality-control state machine for ingested observations |
| `argo.py` | ARGO float profile adapter: parse, QC-filter, nearest-cell match |
| `rama.py` | RAMA/BOBOA mooring adapter (QC_UNAVAILABLE for 2021 data) |
| `multisource_cache.py` | Cache for multisource ingestion results |
| `sources_contracts.py` | Dataclasses for source catalogue entries |
| `netcdf_lock.py` | Per-file locking for concurrent NetCDF reads |
| `compatibility.py` | Cross-source compatibility checks |

## Preprocessing (`oceanx/oceanx_engine/preprocessing/`)

| File | Purpose |
|---|---|
| `masks.py` | Land-sea mask construction and application |
| `missing.py` | Missing-value handling and dropout simulation |
| `spatial.py` | Spatial aggregation (area-weighted, coarsening) |
| `temporal.py` | Temporal aggregation (daily→weekly/monthly/fortnightly) |

## Representation Generation (`oceanx/oceanx_engine/representation/`)

| File | Purpose |
|---|---|
| `builder.py` | Constructs alternative representation from dimension config |
| `dimensions.py` | Seven-dimension taxonomy definitions |
| `coarsening.py` | Spatial coarsening using authalic spherical cell integrals |
| `spherical.py` | Great-circle distance and spherical area calculations |
| `subdomain.py` | Geographic subdomain extraction |
| `sampling.py` | Sampling density transforms (k-of-n, interval) |
| `temporal_selection.py` | Temporal window and cadence selection |
| `depth.py` | Depth regime interface (schema-only, not end-to-end) |
| `canonicalization.py` | Representation canonical form and ID derivation |
| `contracts.py` | Dataclasses for representation specs |
| `generators/spatial.py` | Spatial resolution generator |
| `generators/temporal.py` | Temporal cadence generator |
| `generators/sampling.py` | Sampling density generator |
| `generators/depth.py` | Depth regime generator (partially implemented) |
| `generators/composition.py` | Source composition generator (feasibility API only) |
| `generators/base.py` | Abstract generator base class |
| `generators/registry.py` | Generator registry |
| `generators/protocol.py` | Generator protocol/interface |

## Regression (`oceanx/oceanx_engine/regression/`)

| File | Purpose |
|---|---|
| `harmonic.py` | Harmonic regression: Model A (annual), Model B (annual+semiannual), QR solver |

## Analysis (`oceanx/oceanx_engine/analysis/`)

| File | Purpose |
|---|---|
| `hac.py` | Newey-West HAC standard errors; Bartlett kernel; bandwidth selection |
| `stability.py` | TOST computation; classification logic |
| `paired.py` | Paired MBB for same-cadence comparisons |
| `bootstrap.py` | General MBB bootstrap implementation |
| `seasonal_bootstrap.py` | Sieve bootstrap for seasonal diagnostic calibration |
| `calibration.py` | Calibration gate evaluation (Wilson CI, acceptance ceiling) |
| `rsi.py` | RSI computation: S_k formulas, coverage discount, aggregation |
| `attribution.py` | Dimension attribution algorithm |
| `regional.py` | Regional SST aggregation (area-weighted) |
| `spatial_comparison.py` | Paired spatial comparison utilities |
| `cross_cadence_uncertainty.py` | Independent SE propagation for cross-cadence comparisons |
| `contracts.py` | Dataclasses for analysis inputs/outputs |
| `depth_comparison.py` | Depth regime comparison (partially implemented) |
| `method_b_contract.py` | Model B applicability contract |
| `power.py` | Statistical power analysis utilities |

## Stability Classification (`oceanx/oceanx_engine/stability/`)

| File | Purpose |
|---|---|
| `comparator.py` | Head-to-head representation comparator |
| `attribution.py` | Multi-dimension attribution engine |
| `profile.py` | Multidimensional stability profile |
| `normalizer.py` | Score normalisation utilities |
| `reporting.py` | Stability report generation |
| `benchmarks.py` | Benchmark evaluation harness |

## Orchestration (`oceanx/oceanx_engine/orchestration/`)

| File | Purpose |
|---|---|
| `runner.py` | Experiment execution runner |
| `worker.py` | Background worker thread for async experiments |
| `parallel.py` | Parallel experiment execution |
| `investigation_engine.py` | Controlled investigation orchestrator |
| `lifecycle.py` | Experiment lifecycle state machine |
| `persistence.py` | SQLite WAL database; schema migrations; integrity checks |
| `migrate.py` | Explicit migration CLI; schema v7 is current |
| `provenance.py` | RFC 8785 provenance record generation |
| `manifest.py` | Experiment manifest construction |
| `contracts.py` | Orchestration dataclasses |
| `investigation_contracts.py` | Controlled investigation dataclasses |
| `multisource_store.py` | Multisource experiment artifact store |
| `replay_parity.py` | Replay parity verification |
| `process_identity.py` | Process-level identity for concurrent safety |

## Evidence (`oceanx/oceanx_engine/evidence/`)

| File | Purpose |
|---|---|
| `registry.py` | Evidence artifact registry (read/write JSON artifacts) |
| `schemas.py` | Pydantic schemas for evidence records |
| `validator.py` | Evidence integrity validator |

## Multisource (`oceanx/oceanx_engine/multisource/`)

| File | Purpose |
|---|---|
| `agreement.py` | Descriptive agreement metrics (non-inferential) |
| `contract.py` | Comparability contract evaluation |
| `harmonization.py` | Cross-source harmonization pipeline |
| `experiment.py` | Multisource experiment runner |
| `composition_pipeline.py` | Source composition pipeline (feasibility only) |

## API (`oceanx/api/`)

| File | Purpose |
|---|---|
| `main.py` | FastAPI app factory, CORS, rate limiting, security headers |
| `schemas.py` | Pydantic request/response schemas |
| `routes/dataset.py` | Dataset metadata and coverage endpoints |
| `routes/experiments.py` | Experiment CRUD and lifecycle endpoints |
| `routes/results.py` | Experiment results retrieval |
| `routes/representations.py` | Representation listing and generation |
| `routes/investigations.py` | Controlled investigation endpoints |
| `routes/evidence.py` | Evidence artifact access |
| `routes/export.py` | Research package export |
| `routes/sources.py` | In-situ source catalogue and ingest |
| `routes/health.py` | Health check |
| `security/auth.py` | JWT/API-key authentication, RBAC, tenant context |
| `security/rate_limit.py` | Token-bucket rate limiter |
| `services/orchestration_service.py` | Orchestration service layer |
| `services/dataset_service.py` | Dataset service layer |
| `services/multisource_service.py` | Multisource service layer |

## Benchmarks (`oceanx/benchmarks/`)

| File | Purpose |
|---|---|
| `synthetic_benchmarks.py` | Synthetic benchmark runner (14 scenarios, 100 seeds) |
| `synthetic_oisst.py` | Synthetic SST data generator |
| `scenarios.py` | Benchmark scenario definitions |
| `reproducibility.py` | Deterministic seed management |

## Reporting (`oceanx/reporting/`)

| File | Purpose |
|---|---|
| `stability_report.py` | Human-readable stability report generation |
