# OceanX: Initial Project State (Phase 0)

- **Date:** 2026-12-17
- **Scope:** Read-only reconnaissance before the multi-agent audit. Items marked
  *recorded* are copied from existing project documents and were not re-verified here.
- **Governance (unchanged):** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`,
  `SCIENTIFICALLY_VALIDATED = 0`.

## 1. Repository state

| Item | Verified value |
|---|---|
| Working location | `C:/Users/admin/Desktop/Mini-Project-reconciliation`, branch `reconcile/local-improvements` |
| HEAD | `a7328db` (README freeze), one commit ahead of `origin/main` |
| `origin/main` | `4bf9d3e` (committed 2026-12-16 03:12 +0530; the handover recorded 2026-12-15) |
| Original folder | `C:/Users/admin/Desktop/Mini-Project`, local `main` at `3f73ead`. Unrelated history, stale, holds the real database. Treated as read-only |
| Uncommitted work at start | 45 modified and 9 new files, last written 2026-12-17 02:40. Not produced by this audit |
| Snapshot of that work | `refs/backup/wip-20261217` (`a5e0775`), local only |
| Disk | 16 GB free on C: (97% used) |

## 2. The handover baseline is out of date

| Handover statement | Current repository |
|---|---|
| 4 of 7 dimensions executable | Committed code says 4 of 7. The **uncommitted** work raises this to 5 of 7 by making `temporal_window` run on the registered-experiment path |
| Depth and multisource are analytical only | Real ARGO and RAMA files are cached and were processed. The uncommitted work marks both dimensions `PARTIALLY_IMPLEMENTED`: descriptive execution only, statistical inference blocked |
| NetCDF serialization regression outstanding | A shared `NETCDF_IO_LOCK` is used at the I/O call sites found by search, with a static guard test (*recorded* as fix F1). Needs adversarial checking, not assumed re-implementation |
| Academic documents unavailable (takeover log §2) | Present in `docs/education/source-material/` |

## 3. Architecture

React 19 SPA -> FastAPI (`oceanx/api`) -> scientific engine (`oceanx/oceanx_engine`)
-> SQLite (WAL) plus NetCDF/JSON artifacts. See `docs/ARCHITECTURE.md`. All statistics
are computed in Python; the frontend only renders them.

| Concern | Location |
|---|---|
| Dimension taxonomy and capability map | `oceanx_engine/representation/dimensions.py` |
| Representation generators | `oceanx_engine/representation/generators/`, `builder.py` |
| Registered-experiment path | `oceanx_engine/orchestration/runner.py` |
| Controlled-investigation path | `oceanx_engine/orchestration/investigation_engine.py` |
| Inference and classification | `oceanx_engine/analysis/`, `oceanx_engine/stability/` |
| Ingestion (OISST, ARGO, RAMA) | `oceanx_engine/ingestion/` |
| Multisource descriptive comparison | `oceanx_engine/multisource/`, `api/services/multisource_service.py` |
| Persistence, provenance, replay | `oceanx_engine/orchestration/` |
| Benchmarks | `oceanx/benchmarks/` |

## 4. The seven evidence dimensions

Names are from `RepresentationDimension`. Status is what the **uncommitted** code claims;
Agent 1 verifies it.

| Dimension | Claimed capability |
|---|---|
| `spatial_resolution` | `IMPLEMENTED_AND_EXECUTABLE` |
| `temporal_resolution` | `IMPLEMENTED_AND_EXECUTABLE` |
| `sampling_density` | `IMPLEMENTED_AND_EXECUTABLE` |
| `temporal_window` | `IMPLEMENTED_AND_EXECUTABLE` (was `PARTIALLY_IMPLEMENTED`) |
| `spatial_subdomain` | `IMPLEMENTED_AND_EXECUTABLE` |
| `depth_regime` | `PARTIALLY_IMPLEMENTED` (was `UNSUPPORTED`) |
| `source_composition` | `PARTIALLY_IMPLEMENTED` (was `SCHEMA_ONLY`) |

## 5. Data on disk

| Source | Coverage |
|---|---|
| NOAA OISST v2.1 | 1,826 daily files, 2021-2025, Bay of Bengal 5-15N 80-90E, surface only |
| ARGO | January 2024 only (*recorded:* 8,152 accepted observations, 23 dates) |
| RAMA / BOBOA | BOBOA 2021-01-01 to 2021-04-04 (*recorded:* 0 accepted observations); RAMA hourly 2024-01-01 to 2024-01-03 (*recorded:* located outside the study domain) |

In-situ coverage is the main limit on depth and source-composition inference. Whether
longer, quality-controlled records can be retrieved is the key open question.

## 6. Test status

Baseline run of this exact tree, including the uncommitted work:

| Suite | Result |
|---|---|
| Frontend typecheck, lint, vitest | Running at time of writing; see `MASTER_REMAINING_WORK.md` |
| Backend `pytest tests/` (excludes `real_noaa`) | Running at time of writing; see `MASTER_REMAINING_WORK.md` |
| Playwright synthetic E2E | Not run in Phase 0 |

## 7. Immediate concerns

1. 54 files of uncommitted work need review before anything is built on them.
2. Three RSI values are in circulation: `0.59591` (canonical, not reproducible),
   `0.59956` (four-score mean) and `0.58026` (new seven-dimension sweep).
3. The production database is schema v3 and the code requires v7 (*recorded*). Migration
   needs owner approval.
4. `pytest` uses a shared `--basetemp=.pytest_temp`, which each run wipes. Parallel runs
   must pass their own `--basetemp`.

## 8. Work allocation and dependencies

Phase A runs seven read-only audits in parallel. Phase C order:

```text
Agent 2 (in-situ data) ----> Agent 3 (depth) ----+
Agent 1 (dimensions)  ---------------------------+--> Agent 5 (E2E) --> integration
Agent 4 (NetCDF)      ---------------------------+                          |
Agent 6 (synthetic validation; reports method issues, changes none) --------+
                                                                            v
                                                                  Agent 7 (paper)
```
