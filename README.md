# OceanX

**Representation-aware stability testing for sea-surface temperature trend claims.**

![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688)
![React](https://img.shields.io/badge/React-18%2B-61DAFB)
![Tests](https://img.shields.io/badge/tests-63%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-research%20pilot-yellow)

---

## What is OceanX

OceanX asks a question that conventional trend analysis does not: *would this oceanographic conclusion survive an equally defensible re-expression of the same observations?* It builds alternative spatial, temporal, sampling, and subdomain representations of a baseline dataset, compares each against the baseline under a formal TOST equivalence test, quantifies the statistical power of each test, and reports whether the finding is `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or `DIRECTIONAL_REVERSAL`.

The framework introduces the **Representation Stability Index (RSI)** — a provisional composite score that summarises cross-representation agreement across five executable dimensions. OceanX is designed as a research pilot demonstrating the methodology on five years (2021–2025) of NOAA OISST v2.1 sea-surface temperature data for the Bay of Bengal.

> **Research pilot, not operational service.** Results are framework demonstrations. All governance flags are listed below.

---

## Key Findings

| Result | Detail |
|---|---|
| **100% instability detection** | 5 synthetic validation cases (stable, weakened, reversed, source-dependent, joint-interaction) — all classified correctly |
| **0% false-stable rate on stable cases** | Synthetic Case A: REP_3, REP_4 STABLE 100% across 20 seeds |
| **97.34% benchmark accuracy** | 1,204 decided evaluations; false-stable rate 0.46% (3/655) |
| **Spatial stability confirmed** | 3 spatial-resolution comparisons: STABLE across PROT 0.001–0.020 °C/yr range |
| **Power-aware classification** | TOST power quantified per experiment: paired spatial ≈ 100%; cross-cadence temporal ≈ 0% (SE 20× above threshold) |
| **Margin robustness** | 3 STABLE / 18 power-limited pattern identical across 20× PROT range |
| **Calibration: 98.49% pass rate** | 1.507% rejection rate (60/3982) — MA(1) θ=+0.40 scenario marginally exceeds 1.5% ceiling |
| **Baseline SST trend (Bay of Bengal)** | +0.08074 ± 0.02540 °C/yr (HAC SE, 8-lag); p=0.0015 |

---

## Architecture

```
NOAA OISST v2.1 daily NetCDF (1,826 files, 2021–2025)
    │
    ▼
Data Ingestion + QC
    │  (no gap-filling added by OceanX)
    ▼
Representation Engine  ─────────────────────────────────────────────────────────────
    │   spatial_resolution  │  temporal_resolution  │  sampling_density             │
    │   temporal_window     │  spatial_subdomain     │  depth_regime (partial)       │
    │   source_composition (partial)                                                 │
    ▼
Harmonic Regression (OLS) + Newey-West HAC + Moving-Block Bootstrap (B=200)
    │
    ▼
TOST Equivalence Test  ──→  STABLE / INCONCLUSIVE / UNSTABLE / DIRECTIONAL_REVERSAL
    │
    ▼
RSI (Representation Stability Index)  ──→  0.5996 (provisional)
    │
    ▼
FastAPI backend (Python 3.12)
    │
    ▼
React SPA (Vite, TypeScript, Tailwind CSS)
```

---

## Quick Start

**Prerequisites:** Python 3.12+, Node.js 22.12+, npm.

```bash
# Clone repository
git clone <repo-url>
cd Mini-Project-reconciliation

# Backend — create virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements-dev.txt
pip install --no-deps -e .

# Run tests
python -m pytest tests/ -m "not real_noaa" -q

# Start API server (development)
cp .env.example .env              # edit paths, set OCEANX_DEV_MODE=1
python -m uvicorn oceanx.api.main:app --env-file .env --host 127.0.0.1 --port 8000

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
```

Open `http://127.0.0.1:8000/`. Health check: `GET /api/v1/health`.

**Ingest NOAA OISST data** (required for real experiments, ~104 MB):
```bash
python scripts/ingest_oisst_multiyear.py \
  --start-date 2021-01-01 --end-date 2025-12-31 \
  --cache-dir data/cache
```

**Docker (production):**
```bash
export OCEANX_API_KEYS='[{"api_key":"...","tenant_id":"...","username":"..."}]'
export OCEANX_CORS_ORIGINS="https://your-frontend-domain"
docker compose up -d --build
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/health` | System health, engine status, DB liveness |
| `GET` | `/api/v1/version` | API and engine version info |
| `POST` | `/api/v1/experiments` | Create and launch a new stability experiment |
| `GET` | `/api/v1/experiments` | List all experiments (paginated) |
| `GET` | `/api/v1/experiments/history` | Search, filter, sort experiment history |
| `GET` | `/api/v1/experiments/{id}` | Retrieve experiment summary |
| `GET` | `/api/v1/experiments/{id}/status` | Live status and progress |
| `POST` | `/api/v1/experiments/{id}/cancel` | Cancel active or queued experiment |
| `GET` | `/api/v1/experiments/{id}/artifacts` | List experiment artifacts |
| `GET` | `/api/v1/results` | Retrieve experiment results |
| `GET` | `/api/v1/results/{id}/comparisons` | Representation comparisons |
| `GET` | `/api/v1/results/{id}/provenance` | RFC 8785 provenance record |
| `GET` | `/api/v1/representations` | List available representation configs |
| `POST` | `/api/v1/representations` | Register a new representation |
| `GET` | `/api/v1/representations/{id}` | Retrieve a single representation |
| `GET` | `/api/v1/sources` | List data sources |
| `GET` | `/api/v1/dataset` | Dataset metadata and coverage |
| `GET` | `/api/v1/investigations` | List investigations |

Full interactive docs available at `http://127.0.0.1:8000/docs` (Swagger UI) when running.

---

## Representation Dimensions

| Dimension | Status | Description |
|---|---|---|
| `spatial_resolution` | Executable | Coarsened or region-masked spatial grids |
| `temporal_resolution` | Executable | Weekly/monthly resampling vs daily baseline |
| `sampling_density` | Executable | Stratified or reduced observation density |
| `temporal_window` | Executable | Sliding and expanding time windows (≥365.25 days) |
| `spatial_subdomain` | Executable | Sub-region geographic partitions |
| `depth_regime` | Partial | Descriptive slices only; cross-depth inference not supported |
| `source_composition` | Partial | Feasibility API only; no end-to-end comparison runs |

---

## Scientific Governance

| Item | Status |
|---|---|
| Overall pilot classification | `INCONCLUSIVE` (power-limited at 5 years; not a framework failure) |
| Calibration gate | `CALIBRATION_NOT_ACCEPTED` (MA(1) θ=+0.40: 1.507% > 1.5% ceiling; marginally) |
| Scientifically validated claims on real data | 0 |
| Framework validated on synthetic ground truth | Yes — 5-case benchmark, 100% detection |
| Executable representation dimensions | 5 of 7 (depth and source-composition partially implemented) |
| RSI | 0.5996 — provisional descriptive guidance, near design ceiling |
| Equivalence margin (PROT) | ±0.010 °C/yr — exploratory (SDR-011); classifications robust across 20× range |
| Baseline trend (Model A, 8-lag) | +0.08074 °C/yr; HAC SE 0.02540 °C/yr; p=0.0015 |

The 18 power-limited outcomes are **not unexplained failures** — they result from cross-cadence standard error (~0.08 °C/yr) being far above the equivalence threshold (~0.004 °C/yr needed for 50% STABLE power).

---

## Project Structure

```
oceanx/              Backend scientific engine and FastAPI application
  api/               REST API routes, schemas, security, rate limiting
  oceanx_engine/     Core statistical engine: HAC, TOST, bootstrap, RSI
frontend/            React SPA (Vite, TypeScript, Tailwind CSS)
tests/               Backend test suite (63+ tests)
scripts/             Experiment and data ingestion scripts
docs/
  evidence/          Committed scientific evidence (JSON, checksummed — read-only)
  validation/        Known limitations, methodology audit, reproducibility protocol
research_paper/
  content_complete/  LaTeX manuscript (single-column, most complete version)
  final/             IEEE two-column format drafts
data/                OISST cache, database, artifacts (not in Git)
```

---

## Research Paper

The research manuscript is in [`research_paper/content_complete/OceanX_Research_Paper.tex`](research_paper/content_complete/OceanX_Research_Paper.tex).

**To compile:**

- **Overleaf (recommended):** Upload `research_paper/content_complete/` to [overleaf.com](https://overleaf.com). Click Compile.
- **Local TeX Live:** Install from [tug.org/texlive](https://www.tug.org/texlive/) then run `latexmk -pdf OceanX_Research_Paper.tex`.

The paper covers: representation-aware stability methodology, TOST power analysis, 5-case synthetic validation suite, margin robustness, and held-out RMSE results.

---

## Key Documents

| Document | Purpose |
|---|---|
| [`docs/SCIENTIFIC_VALIDATION.md`](docs/SCIENTIFIC_VALIDATION.md) | Complete scientific status and evidence summary |
| [`docs/SCIENTIFIC_METHODOLOGY.md`](docs/SCIENTIFIC_METHODOLOGY.md) | Full methodology with equations |
| [`docs/RSI_SPECIFICATION.md`](docs/RSI_SPECIFICATION.md) | RSI formula and score function |
| [`docs/validation/KNOWN_LIMITATIONS.md`](docs/validation/KNOWN_LIMITATIONS.md) | Honest limitations — read before citing |

---

## Authors

**Varun A, Saileshwaran Ganesan, Priyan A**
Saveetha Engineering College

---

## License

See [`LICENSE`](LICENSE).
