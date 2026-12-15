# OceanX

**Representation-aware stability analysis for oceanographic trend findings.**

OceanX asks a question that a conventional trend analysis does not answer: *would
this conclusion survive an equally defensible re-expression of the same
observations?* It builds alternative spatial and temporal representations of one
baseline dataset, compares each alternative against the baseline under a fixed
equivalence margin, and reports whether the finding is stable, unstable,
inconclusive, or directionally reversed.

The platform is a research system, not a validated operational service. Its
current scientific status is **`INCONCLUSIVE`**, its seasonal calibration gate is
**`CALIBRATION_NOT_ACCEPTED`**, and **`SCIENTIFICALLY_VALIDATED = 0`**. See
[docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md) before using or
citing any result.

---

## 1. The problem

A single oceanographic trend estimate depends on choices that are often treated
as neutral: the spatial resolution, the temporal cadence, the observation window,
the sampling density, and the spatial domain. Re-running the same regression at a
different resolution can change the estimate, the confidence interval, and even
the sign of the conclusion. Reporting only the baseline representation hides that
sensitivity.

OceanX makes those choices explicit, generates alternatives, and measures whether
the conclusion is invariant to them.

## 2. What the platform does

1. **Ingest** NOAA OISST v2.1 daily SST (and, for descriptive work, ARGO and
   RAMA records) into a validated local cache.
2. **Build representations** of the same baseline: weekly and monthly cadence,
   conservative spatial coarsening, deterministic subsampling, temporal windows,
   and nested spatial subdomains.
3. **Fit** a harmonic regression with an annual cycle to every representation.
4. **Estimate uncertainty** with Newey-West HAC and paired moving-block
   bootstrap.
5. **Test equivalence** between each alternative and the baseline with a
   fixed-margin TOST procedure.
6. **Classify** each comparison as `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or
   `DIRECTIONAL_REVERSAL`.
7. **Compute** the Representation Stability Index (RSI) and dimension-level
   attribution.
8. **Persist** results, provenance, artifacts, and replay metadata in a
   tenant-isolated SQLite/NetCDF store, and expose them through a FastAPI service
   and a React workbench.

## 3. Scientific status

| Item | Status |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Seasonal calibration gate | **`CALIBRATION_NOT_ACCEPTED`** |
| Fully validated claims | **`SCIENTIFICALLY_VALIDATED = 0`** |
| Baseline trend (canonical) | **`0.08073837867954062 °C/year`** |
| RSI Option A (canonical) | **`0.5959143907173985`** |
| Representation dimensions fully executable | **4 of 7** |

The baseline trend is positive and statistically distinguishable from zero
(`+0.080738 °C/year`, HAC SE `0.025396`, 95% CI `[+0.030929, +0.130548]`,
`p = 0.001502`, `R² = 0.4406`, `N = 1,826` days, 1,517 ocean cells). The committed
sensitivity evidence records 3 `STABLE`, 18 `INCONCLUSIVE`, 0 `UNSTABLE`, 0
`DIRECTIONAL_REVERSAL`, and 1 physically unsupported comparison across 22
experiments.

The committed RSI evidence records four scores whose mean is
`0.5995581764290283`; the canonical governance value is `0.5959143907173985`.
The difference is disclosed and unresolved in
[docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md#22-rsi-option-a).
Do not present either value as an approved decision instrument.

The seasonal calibration holdout observed `60 / 3982 = 1.5068%` rejections
(Wilson 95% CI `1.17%–1.93%`), exceeding the predeclared `1.5%` ceiling. The gate
is **NOT APPROVED**. This is a scientific acceptance failure, not a software
defect, and no threshold was relaxed.

## 4. Architecture

```text
React 19 SPA (frontend/)
        |
        |  REST /api/v1/*  (X-API-Key, X-Tenant-ID)
        v
FastAPI application (oceanx/api/)
        |
        +-- dataset, representations, experiments, results, export,
        |   evidence, investigations, sources, health
        |
        v
Scientific engine (oceanx/oceanx_engine/)
        |
        +-- ingestion, preprocessing, representation, regression,
        |   analysis, stability, orchestration, evidence, multisource
        |
        v
SQLite WAL database + NetCDF/JSON artifacts
```

The frontend renders stored values; it never recomputes statistics. The engine
is the single mathematical authority. A full component map and request flow are
in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 5. Methodology

- **Baseline:** daily 0.25° NOAA OISST v2.1 AVHRR-only over the Bay of Bengal
  (5°N–15°N, 80°E–90°E), 2021-01-01 through 2025-12-31.
- **Regression:** OLS with an annual harmonic; regional means use a
  time-dependent valid-area denominator, with no gap filling.
- **Uncertainty:** Newey-West HAC for the trend; paired moving-block bootstrap
  for representation differences.
- **Equivalence:** two one-sided tests against a fixed practical regional
  tolerance (`PROT = ±0.010 °C/year`), with an explicit `INCONCLUSIVE` outcome.
- **Classification:** `DIRECTIONAL_REVERSAL` takes precedence over `STABLE`,
  `UNSTABLE`, and `INCONCLUSIVE`; invalid inputs are rejected.
- **RSI:** Option A, a monotone per-representation score with coverage and
  reversal handling; reported as provisional descriptive guidance.
- **Attribution:** dimension-level shares of the stability outcome.

The authoritative definitions are
[docs/SCIENTIFIC_METHODOLOGY.md](docs/SCIENTIFIC_METHODOLOGY.md) and
[docs/RSI_SPECIFICATION.md](docs/RSI_SPECIFICATION.md).

## 6. Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12+, FastAPI 0.163.1, Uvicorn 0.54.0 |
| Science | NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.1, xarray 2026.9.0, netCDF4 1.7.5.1 |
| Persistence | SQLite (WAL), NetCDF, JSON artifacts |
| Frontend | React 19.3.1, TypeScript 7.0.2, Vite 8.3.6, Tailwind CSS 4.3.5, Plotly |
| Tests | pytest 9.2.0, Vitest 5.1.2, React Testing Library, Playwright 1.65 |
| Packaging | setuptools wheel, multi-stage Docker, hash-pinned requirements |

## 7. Repository layout

```text
.
├── .github/workflows/ci.yml       # Backend, NOAA subset, migrations, security, packaging, frontend
├── data/
│   ├── ancillary/lsmask.oisst.nc  # Official NOAA land-sea mask (tracked)
│   └── cache/cache_manifest.json  # NOAA cache manifest (daily files are not tracked)
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SCIENTIFIC_METHODOLOGY.md
│   ├── SCIENTIFIC_VALIDATION.md
│   ├── RSI_SPECIFICATION.md
│   ├── BENCHMARK_RESULTS.json
│   ├── education/                 # Study guides, glossary, handbook and original research documents
│   └── evidence/                  # Committed scientific evidence and reproducibility results
├── frontend/                      # React SPA, Vitest tests, Playwright E2E
├── oceanx/                        # FastAPI app, scientific engine, benchmarks, reporting
├── scripts/                       # Ingestion, evidence regeneration, reproducibility, packaging
├── tests/                         # Backend, scientific, security, packaging, integration tests
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt               # Runtime, hash-pinned
├── requirements-dev.txt           # Runtime + development, hash-pinned
├── requirements.lock              # Aggregate development lock
├── README.md
└── LICENSE
```

The educational and mentor material is indexed at
[docs/education/README.md](docs/education/README.md); the formal scientific
documents listed above remain authoritative wherever they differ.

## 8. Install and run

> **Running the prepared demonstration?** Follow
> [`docs/DEMONSTRATION_GUIDE.md`](docs/DEMONSTRATION_GUIDE.md). It covers the
> disposable demo database, the `key-tenant-alpha` session, the 15-step click
> script with verified values, and teardown. The general instructions below are
> for a fresh development environment.

### Prerequisites

- Python 3.12 or newer (CI validates 3.12 and 3.13).
- Node.js 24.12.0 and npm 11 (the versions used by CI).
- Windows, Linux, or macOS. The commands below use PowerShell; POSIX
  equivalents are straightforward.

### Backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip install --no-deps -e .
```

For a runtime-only environment, install `requirements.txt` instead of
`requirements-dev.txt`.

### Frontend

```powershell
cd frontend
npm ci
npm run build
cd ..
```

### Environment

`.env.example` is a local-development template; the application reads variables
from the process environment. Copy it to `.env` only for local development, then
load it explicitly or export the variables in your shell:

```powershell
Copy-Item .env.example .env
python -m uvicorn oceanx.api.main:app --env-file .env --host 127.0.0.1 --port 8000
```

`--env-file` is available because `uvicorn[standard]` installs `python-dotenv`.
The essential variables are:

| Variable | Purpose |
|---|---|
| `OCEANX_ENV` | `production` or `development`; production fails closed on missing credentials |
| `OCEANX_DATA_DIR` | Root for cache, artifacts, sources, and the SQLite database |
| `OCEANX_CACHE_DIR` | NOAA OISST daily cache |
| `OCEANX_DB_PATH` | SQLite WAL database path |
| `OCEANX_ARTIFACT_DIR` | Tenant-isolated artifact root |
| `OCEANX_API_KEYS` | API-key registry (required in production) |
| `OCEANX_ADMIN_TOKEN` | Privileged migration/admin token (required in production) |
| `OCEANX_DEV_MODE` | `1` enables documented local development credentials only |
| `OCEANX_DB_MIGRATION_POLICY` | `auto` (development/test only) or `manual` (production) |

Never enable `OCEANX_DEV_MODE=1` in production, and never commit `.env`.
Development mode is always an explicit opt-in: the Docker base compose file
hardcodes production mode, while `docker-compose.dev.yml` is the only supported
way to run the container in development mode.

### Database initialization and migrations

The first backend startup creates the SQLite database and its schema. Development
mode (`OCEANX_DEV_MODE=1`) and `OCEANX_DB_MIGRATION_POLICY=auto` apply pending
upgrades at startup. The production-safe default is `manual`: startup fails
closed when an upgrade is pending. Inspect and apply migrations explicitly:

```powershell
oceanx-migrate --dry-run --json
oceanx-migrate --db-path data/oceanx_experiments.db
```

The command verifies the database, writes a checksum-recorded durable backup,
applies pending migrations in one transaction, and re-validates integrity and
foreign keys. `OCEANX_MIGRATION_BACKUP_DIR` overrides the backup location.

### Start the application

Single server serving the compiled SPA:

```powershell
$env:OCEANX_API_KEYS = "replace-with-key:tenant_alpha:researcher"
python -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`, the health check at
`http://127.0.0.1:8000/api/v1/health`, and the OpenAPI docs at
`http://127.0.0.1:8000/docs` when docs are enabled.

Split development mode:

```powershell
# Terminal 1
$env:OCEANX_DEV_MODE = "1"
python -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000

# Terminal 2
cd frontend
npm run dev
```

The Vite dev server proxies `/api` to `http://localhost:8000` by default; set
`VITE_API_PROXY_TARGET` to override it.

### Docker

Production-safe default (fails closed without real credentials):

```bash
export OCEANX_API_KEYS="replace-with-key:tenant_alpha:researcher"
export OCEANX_ADMIN_TOKEN="replace-with-admin-token"
docker compose up -d --build
curl http://localhost:8000/api/v1/health
```

The base compose file hardcodes `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`,
and `OCEANX_DB_MIGRATION_POLICY=manual`, so a copied `.env` cannot silently turn
the container into development mode. If the required credentials are missing,
startup fails with an explicit error instead of running with defaults.

Explicit local-development container (development keys, auto migrations, docs):

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

The container runs as a non-root user with a read-only root filesystem, dropped
capabilities, and `no-new-privileges`. Runtime state is mounted under
`./data`.

## 9. Dataset setup

The tracked NOAA land-sea mask is `data/ancillary/lsmask.oisst.nc`. The daily
OISST cache is **not** stored in Git. Download the five-year archive with the
resumable ingestion script:

```powershell
python scripts/ingest_oisst_multiyear.py `
  --start-date 2021-01-01 `
  --end-date 2025-12-31 `
  --cache-dir data/cache `
  --staging-dir data/staging
```

The full archive is 1,826 daily files (about 104 MB). CI downloads only an
11-day subset for integration wiring; that subset is not a multi-year scientific
validation.

## 10. Tests and verification

Backend:

```powershell
# Full suite, excluding tests that require the complete NOAA archive
python -m pytest tests/ -m "not real_noaa" -q

# Extended genuine-NOAA tests (require the full local archive)
python -m pytest tests/ -m real_noaa -q

# Packaging and wheel assets
python -m pytest tests/packaging -q
```

Frontend:

```powershell
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

Browser E2E (synthetic fixtures; opt-in):

```powershell
cd frontend
npm run build
npx playwright install chromium
npm run test:e2e
```

The real-fixture E2E workflow is described in
[frontend/e2e/README.md](frontend/e2e/README.md). It requires untracked
production databases and a multi-year NOAA cache.

### Packaging

Build the wheel with the compiled SPA already in `frontend/dist`:

```powershell
cd frontend
npm ci
npm run build
cd ..
python -m pip wheel . --no-deps -w scratch/wheelhouse
$wheel = (Get-ChildItem scratch\wheelhouse\oceanx-*.whl | Select-Object -First 1).FullName
python -m pip install --no-deps $wheel
$env:OCEANX_TEST_WHEEL = $wheel
python -m pytest tests/packaging -q
oceanx-migrate --help
```

The wheel installs the NOAA land-sea mask and the compiled SPA under
`share/oceanx/` so an installed package can serve the application outside the
source tree.

## 11. Reproducibility

The reproducibility harness runs declared benchmarks through production code and
compares them with committed evidence:

```powershell
# Tier 1: fast deterministic component and decision-logic checks
python scripts/run_reproducibility_harness.py --tier tier_1 --out scratch/reproducibility

# Tier 2: seeded scientific regression through production inference
python scripts/run_reproducibility_harness.py --tier tier_2 --out scratch/reproducibility
```

Use `--out` to keep generated output out of `docs/evidence/`. Committed results
and run manifests are in `docs/evidence/reproducibility/`.

Evidence regeneration scripts:

| Script | Purpose |
|---|---|
| `scripts/generate_phase7_synthetic_benchmarks.py` | Seeded synthetic benchmark suite |
| `scripts/run_phase7_2_comprehensive_benchmark.py` | Comprehensive performance and scientific benchmark |
| `scripts/run_phase7_3_multidimensional_evaluation.py` | 22-experiment sensitivity evaluation |
| `scripts/run_phase7_4_multisource_validation.py` | Analytical multisource stress evaluation |
| `scripts/final_acceptance_seasonal_validation.py` | Seasonal calibration gate reproduction |
| `scripts/verify_real_provenance_replay.py` | Provenance and replay verification |

## 12. Results

### Baseline

| Quantity | Value |
|---|---|
| Trend | `+0.080738 °C/year` |
| HAC SE | `0.025396 °C/year` |
| 95% HAC CI | `[+0.030929, +0.130548] °C/year` |
| t statistic | `3.1791` |
| p value | `0.001502` |
| Annual amplitude | `0.720764 °C` |
| R² | `0.4406` |
| RMSE | `0.5832 °C` |
| N | `1,826` days |
| Ocean cells | `1,517` |

### Representation sensitivity

The committed evaluation contains 22 experiments across temporal cadence,
spatial resolution, temporal window, sampling density, missing-data stress,
observation subsets, depth, and cross-dimension interactions. Summary: 3
`STABLE`, 18 `INCONCLUSIVE`, 0 `UNSTABLE`, 0 `DIRECTIONAL_REVERSAL`, and 1
physically unsupported case.

### Multisource descriptive comparison

The only empirical cross-source comparison is ARGO 0–5 m temperature versus
NOAA OISST for January 2024: 294 same-day pairs, 23 unique days, mean difference
`+0.070436 °C`, cluster mean difference `+0.073837 °C`, MAE `0.166129 °C`. It is
descriptive only and spans 30.4 days across 23 unique dates, about 8.3% of one
annual cycle. The broader multisource evaluation is an analytical
parameterization, not observed in-situ evidence.

## 13. Limitations

1. The overall classification is `INCONCLUSIVE`; `SCIENTIFICALLY_VALIDATED = 0`.
2. The seasonal calibration gate is `CALIBRATION_NOT_ACCEPTED`; the holdout rate
   exceeds the predeclared ceiling.
3. Only four of seven representation dimensions are fully executable. Depth is
   unsupported, source composition is schema-only in the production path, and
   temporal window is partial.
4. CI uses an 11-day NOAA subset and is not scientific validation.
5. The empirical multisource evidence is one month of descriptive ARGO data.
6. RSI is provisional descriptive guidance, not an approved decision instrument.
7. The canonical RSI value and the committed-evidence value differ; the
   discrepancy is unresolved.
8. A replay-status race that could return terminal `VERIFIED` with `result=None`
   under concurrent replay is addressed by a state-merge guard and regression
   tests; this is a targeted fix, not a general concurrency audit.
9. The platform is not production-ready and makes no operational forecasting
   claim.

The full disclosure is [docs/SCIENTIFIC_VALIDATION.md](docs/SCIENTIFIC_VALIDATION.md).

## 14. License

MIT. See [LICENSE](LICENSE).

## 15. Citation

If you use this repository, cite it as the OceanX research platform and cite the
underlying NOAA OISST v2.1 dataset separately. Do not cite the current
`INCONCLUSIVE` status as a validated scientific result.
