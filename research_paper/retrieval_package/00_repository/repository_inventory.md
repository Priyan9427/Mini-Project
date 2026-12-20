# Repository Inventory — OceanX

**Root:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`

---

## Top-level directories

| Directory | Purpose |
|---|---|
| `oceanx/` | Scientific engine, API, benchmarks (Python package) |
| `docs/` | Evidence files, research documentation |
| `data/` | Local data cache (OISST NetCDF), artifacts, ancillary files |
| `frontend/` | React SPA |
| `tests/` | Test suite |
| `scripts/` | Experiment and utility scripts |
| `research_paper/` | Paper deliverables (LaTeX, figures, retrieval package) |
| `scratch/` | Scratch/working files |
| `.venv/` | Python virtual environment (Python 3.12.16) |
| `.github/` | CI configuration |
| `.pytest_temp*/` | Temporary test directories (many; test artifacts) |

---

## oceanx/ — Scientific engine

### oceanx/oceanx_engine/ingestion/
| Module | Purpose |
|---|---|
| `oisst.py` | NOAA OISST v2.1 NetCDF download, caching, region extraction |
| `argo.py` | ARGO profiling float data ingestion, QC filtering |
| `rama.py` | RAMA moored buoy ingestion |
| `cache.py` | Local file cache management |
| `multisource_cache.py` | Multi-source data cache |
| `qc.py` | Quality-control filtering |
| `validation.py` | Data validation |
| `dataset_assembly.py` | Dataset assembly from cache |
| `compatibility.py` | Dataset compatibility checking |
| `sources_contracts.py` | Source data contracts |
| `netcdf_lock.py` | NetCDF file locking |

### oceanx/oceanx_engine/preprocessing/
| Module | Purpose |
|---|---|
| `masks.py` | Land-sea mask (lsmask.oisst.nc) |
| `spatial.py` | Spatial aggregation, coarsening |
| `temporal.py` | Temporal resampling (weekly, monthly, etc.) |
| `missing.py` | Missing data handling, dropout simulation |

### oceanx/oceanx_engine/regression/
| Module | Purpose |
|---|---|
| `harmonic.py` | Harmonic regression (Model A annual, Model B annual+semiannual) |

### oceanx/oceanx_engine/analysis/
| Module | Purpose |
|---|---|
| `hac.py` | Newey-West HAC covariance estimation |
| `bootstrap.py` | Moving-block bootstrap (MBB/PMBB) |
| `stability.py` | TOST equivalence testing and stability classification |
| `rsi.py` | Representation Stability Index computation |
| `attribution.py` | Instability attribution |
| `calibration.py` | Type-I error calibration |
| `seasonal_bootstrap.py` | Sieve bootstrap for seasonal diagnostic |
| `paired.py` | Paired comparison utilities |
| `regional.py` | Regional analysis |
| `power.py` | Statistical power utilities |
| `contracts.py` | Analysis contracts |
| `method_b_contract.py` | Model B specific contracts |
| `depth_comparison.py` | Depth-regime comparison (partially implemented) |
| `spatial_comparison.py` | Spatial subdomain comparison |

### oceanx/oceanx_engine/representation/
| Module | Purpose |
|---|---|
| `builder.py` | Representation construction |
| `dimensions.py` | Seven representation dimensions definition |
| `coarsening.py` | Spatial coarsening (authalic spherical) |
| `temporal_selection.py` | Temporal window selection |
| `sampling.py` | Sampling density modification |
| `subdomain.py` | Spatial subdomain extraction |
| `depth.py` | Depth regime (schema-only) |
| `generators/spatial.py` | Spatial resolution generator |
| `generators/temporal.py` | Temporal resolution generator |
| `generators/sampling.py` | Sampling density generator |
| `generators/composition.py` | Source composition generator (feasibility API) |
| `generators/depth.py` | Depth regime generator (schema-only) |

### oceanx/oceanx_engine/stability/
| Module | Purpose |
|---|---|
| `comparator.py` | Pairwise comparison orchestration |
| `attribution.py` | Attribution engine |
| `benchmarks.py` | Stability benchmark utilities |
| `normalizer.py` | Result normalization |
| `profile.py` | Stability profile |
| `reporting.py` | Report generation |

### oceanx/oceanx_engine/orchestration/
| Module | Purpose |
|---|---|
| `runner.py` | Experiment runner |
| `worker.py` | Worker process |
| `lifecycle.py` | Experiment lifecycle management |
| `persistence.py` | SQLite persistence (WAL mode) |
| `migrate.py` | Database migration (schema v7) |
| `manifest.py` | Experiment manifest |
| `provenance.py` | Provenance tracking |
| `replay_parity.py` | Deterministic replay verification |
| `parallel.py` | Parallel execution |

### oceanx/benchmarks/
| Module | Purpose |
|---|---|
| `synthetic_benchmarks.py` | Synthetic benchmark runner |
| `scenarios.py` | 14 benchmark scenario definitions |
| `synthetic_oisst.py` | Synthetic SST time-series generator |
| `reproducibility.py` | Reproducibility checks |

### oceanx/api/
| Module | Purpose |
|---|---|
| `main.py` | FastAPI application |
| `schemas.py` | Pydantic request/response schemas |
| `routes/experiments.py` | Experiment endpoints |
| `routes/results.py` | Results endpoints |
| `routes/dataset.py` | Dataset endpoints |
| `routes/evidence.py` | Evidence endpoints |
| `routes/representations.py` | Representation endpoints |
| `routes/sources.py` | Source catalogue endpoints |
| `routes/investigations.py` | Investigation endpoints |
| `routes/export.py` | Export endpoints |
| `routes/health.py` | Health check |
| `security/auth.py` | API authentication |
| `security/rate_limit.py` | Rate limiting |
| `services/orchestration_service.py` | Orchestration service |
| `services/dataset_service.py` | Dataset service |
| `services/multisource_service.py` | Multisource service |

---

## data/ — Local data files

| Path | Contents |
|---|---|
| `data/cache/oisst_bob_*.nc` | **1,826 daily OISST NetCDF files** (2021-01-01 to 2025-12-31) — PRESENT |
| `data/ancillary/lsmask.oisst.nc` | Land-sea mask |
| `data/artifacts/default_tenant/` | Experiment result NetCDF artifacts (many UUID subdirs) |
| `data/sources/argo/` | ARGO cached data |
| `data/sources/rama/` | RAMA cached data |
| `data/backups/` | Pre-cleanup database backups |

---

## docs/evidence/ — Scientific evidence files

See `provenance_map.md` for detailed per-file content.

Total evidence JSON files: 48 (including reproducibility/ subdirectory)
Total SVG figures: 3

---

## tests/
Test suite for the scientific engine. Run with pytest.

---

## research_paper/
| Path | Contents |
|---|---|
| `research_paper/final/` | First draft (IEEE two-column format) |
| `research_paper/content_complete/` | Second draft (single-column, complete) with LaTeX source and figures |
| `research_paper/retrieval_package/` | This evidence retrieval package |
| `research_paper/TOOLKIT_SETUP_REPORT.md` | Toolkit setup report |
| `research_paper/Academic_Integrity_AI_Writing_Guide.md` | AI writing integrity guidelines |
