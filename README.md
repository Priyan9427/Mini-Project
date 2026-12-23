# OceanX

**Representation-aware stability testing for sea-surface temperature trend claims.**

![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688)
![React](https://img.shields.io/badge/React-18%2B-61DAFB)
![Tests](https://img.shields.io/badge/tests-135%20frontend%20%2B%20300%2B%20backend-brightgreen)
![CI](https://img.shields.io/badge/CI-passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![Calibration](https://img.shields.io/badge/calibration-ACCEPTED-success)

---

## What is OceanX

OceanX asks a question that conventional trend analysis does not: *would this oceanographic conclusion survive an equally defensible re-expression of the same observations?*

It builds alternative spatial, temporal, sampling, and subdomain representations of a fixed baseline dataset, compares each against the baseline using two one-sided equivalence tests (TOST), quantifies the statistical power of each test, and reports whether the finding is `STABLE`, `INCONCLUSIVE`, `UNSTABLE`, or `DIRECTIONAL_REVERSAL`.

The framework introduces the **Representation Stability Index (RSI)** — a provisional composite score summarising cross-representation agreement. Applied to five years (2021–2025) of NOAA OISST v2.1 daily data over the Bay of Bengal, OceanX produced two reproducible and distinct classes of findings.

> **Research pilot.** Results demonstrate the methodology. All governance flags are stated explicitly below.

---

## Principal Findings

| Finding | Detail |
|---|---|
| **Spatial stability confirmed** | All 3 spatial-resolution coarsenings (0.5°, 1.0°, 2.0°) are **STABLE** within ±0.010 °C/yr — robust across margin choices from 0.001 to 0.020 °C/yr |
| **Temporal outcomes data-limited** | 18 experiments are **INCONCLUSIVE** — the framework quantifies why: cross-cadence SE ≈ 0.08 °C/yr (20× above threshold), requiring ≈42 years to resolve. Two subdomain experiments need only 8–10 more years |
| **97.3% synthetic benchmark accuracy** | 1,400 ground-truth evaluations; false-stable rate 0.46% (3/655) |
| **100% instability detection** | 5 synthetic validation cases (stable, weakened, reversed, source-dependent, joint-interaction) — all classified correctly |
| **Calibration: 15/15 scenarios pass** | Unconditional false-alarm rate 60/4000 = 1.500% at the inclusive [0.5%, 1.5%] ceiling |
| **Baseline SST trend (Bay of Bengal)** | +0.08074 ± 0.02540 °C/yr (HAC SE, 8-lag); p = 0.0015 |
| **Power-aware classification** | TOST power quantified per experiment: paired spatial ≈ 100%; cross-cadence temporal < 1% |

---

## Architecture

```
NOAA OISST v2.1 daily NetCDF (1,826 files, 2021–2025)
    │
    ▼
Data Ingestion + QC (no gap-filling)
    │
    ▼
Representation Engine
    │  spatial_resolution │ temporal_resolution │ sampling_density
    │  temporal_window    │ spatial_subdomain   │ depth_regime (partial)
    │  source_composition (partial)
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
FastAPI backend (Python 3.12) + React SPA (Vite, TypeScript, Tailwind CSS)
```

---

## Quick Start

**Prerequisites:** Python 3.12+, Node.js 22.12+, npm.

```bash
# Clone
git clone https://github.com/Priyan9427/Mini-Project.git
cd Mini-Project

# Backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements-dev.txt
pip install --no-deps -e .

# Run tests
python -m pytest tests/ -m "not real_noaa" -q

# Start server (option 1 — via Makefile)
cp .env.example .env
make dev-api

# Start server (option 2 — directly)
python -m uvicorn oceanx.api.main:app --env-file .env --host 127.0.0.1 --port 8000 --reload

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
```

Open `http://127.0.0.1:8000/` — the app opens at **Overview**. Enter your API key (`key-tenant-alpha` in dev mode) to start.

Health check: `GET /api/v1/health` — always returns 200 without auth.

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

## Frontend — 10 Tabs

Scientific-first UI: dense tabular layouts, font-mono numbers, all uncertainties and p-values shown.

| Tab | What it shows |
|---|---|
| **Overview** | Governance bar (INCONCLUSIVE · CALIBRATION_ACCEPTED · p-values), RSI, baseline trend, stability counts; two launch buttons |
| **Dataset** | 40×40 SVG ocean mask (Bay of Bengal), dataset spec, archive integrity, coverage timeseries chart |
| **Run** | Form with temporal/spatial coarsening checkboxes, model_a/b radio (SDR refs), Bootstrap B, PROT threshold, synthetic toggle |
| **Monitor** | WebSocket live progress + lifecycle events timeline; Cancel button |
| **Results** | 9-section scientific layout: dimension attribution table, expandable TOST rows (t₁/t₂/p₁/p₂/df/CI90/CI95), Plotly delta-trend error-bar chart, RSI sub-scores, power analysis table, provenance panel, experiment comparison A vs B |
| **History** | Searchable, paginated; stability/RSI/trend ±SE columns; filter by stability/dataset-mode/sort |
| **Investigations** | 3-step investigation creation wizard + 7-dimension stability profile per investigation; export buttons |
| **Admin** | Cache stats, system info, experiment counts by status, Clear Cache button |
| **About** | Framework, team, paper, live calibration status from `/calibration-status`, v0.6.0 |

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Liveness probe — unauthenticated, never rate-limited |
| `GET` | `/api/v1/version` | Version, governance status, supported representations |
| `POST` | `/api/v1/experiments` | Create and launch a stability experiment |
| `GET` | `/api/v1/experiments` | List experiments (paginated) |
| `GET` | `/api/v1/experiments/count` | Lightweight lifecycle counts for dashboard polling |
| `GET` | `/api/v1/experiments/power-summary` | TOST power for all sensitivity experiments |
| `GET` | `/api/v1/experiments/workspace-summary` | Full workspace overview for the Overview tab |
| `GET` | `/api/v1/experiments/history` | Search, filter, sort experiment history |
| `GET` | `/api/v1/experiments/{id}` | Experiment summary |
| `GET` | `/api/v1/experiments/{id}/status` | Live status and progress |
| `POST` | `/api/v1/experiments/{id}/cancel` | Cancel active or queued experiment |
| `GET` | `/api/v1/experiments/{id}/results` | Full scientific results |
| `GET` | `/api/v1/experiments/{id}/comparisons` | Per-representation comparison details |
| `GET` | `/api/v1/experiments/{id}/artifacts` | List artifacts (NetCDF, JSON, reports) |
| `GET` | `/api/v1/representations` | Representation catalog |
| `GET` | `/api/v1/sources` | Data source catalog |
| `GET` | `/api/v1/calibration-status` | Live calibration gate status (unauthenticated) |
| `GET` | `/api/v1/metrics` | Application performance counters (unauthenticated) |
| `GET` | `/api/v1/investigations` | List controlled investigations |
| `POST` | `/api/v1/investigations` | Start a controlled investigation |
| `GET` | `/api/v1/investigations/{id}/stability-profile` | 7-dimension stability profile |
| `GET` | `/api/v1/investigations/{id}/report` | 11-section structured scientific report |
| `POST` | `/api/v1/investigations/{id}/replay` | Replay and verify numerical parity |
| `WS` | `/api/v1/ws/experiments/{id}/progress?token=…` | Live experiment progress stream |

Interactive docs: `http://127.0.0.1:8000/docs` (Swagger UI, development mode only).

---

## Representation Dimensions

| Dimension | Status | Description |
|---|---|---|
| `spatial_resolution` | ✅ Executable | Coarsened or region-masked spatial grids |
| `temporal_resolution` | ✅ Executable | Weekly/monthly resampling vs daily baseline |
| `sampling_density` | ✅ Executable | Stratified or reduced observation density |
| `temporal_window` | ✅ Executable | Sliding and expanding time windows (≥365.25 days) |
| `spatial_subdomain` | ✅ Executable | Sub-region geographic partitions |
| `depth_regime` | ⚠️ Partial | Descriptive slices only; cross-depth inference not supported |
| `source_composition` | ⚠️ Partial | Feasibility API only; no end-to-end comparison runs |

---

## Scientific Governance

| Item | Status |
|---|---|
| Overall pilot classification | **`INCONCLUSIVE`** — data-limited at 5 years; not a framework failure |
| Calibration gate | **`CALIBRATION_ACCEPTED`** — 15/15 scenarios pass; unconditional rate 60/4000 = 1.500% ≤ 1.5% ceiling |
| Scientifically validated claims on real data | **0** — framework validated on synthetic ground truth |
| Synthetic benchmark | 5-case validation, 100% detection; 97.3% accuracy over 1,400 evaluations |
| Executable representation dimensions | **5 of 7** (depth and source-composition partially implemented) |
| RSI | **0.5996** — provisional descriptor; reflects current evidence state |
| Equivalence margin (PROT) | ±0.010 °C/yr — exploratory (SDR-011); classifications robust across 20× range |
| Baseline trend (Model A, 8-lag) | +0.08074 °C/yr; HAC SE 0.02540 °C/yr; p = 0.0015 |

The 18 data-limited outcomes are not unexplained — they result from cross-cadence standard error (~0.08 °C/yr) being far above the equivalence threshold (~0.004 °C/yr needed for 50% STABLE power). OceanX quantifies that ≈42 years of data are needed for full temporal stability confirmation.

---

## Security

The API enforces:
- **Multi-tenant isolation** — experiments, results, and artifacts are strictly scoped per tenant
- **Role-based access control** — `admin`, `researcher`, `auditor` roles; admin-only endpoints protected
- **Input validation** — null bytes, BiDi override characters, invisible Unicode, whitespace-only names, pre-2021/post-2035 dates all rejected with clear error messages
- **Rate limiting** — sliding-window limiter: 600 req/min general, 30 req/min for expensive operations
- **Path traversal** — URL-encoded sequences blocked at middleware level
- **Revoked/expired key rejection** — development keys refused in production mode

---

## Project Structure

```
oceanx/              Backend scientific engine and FastAPI application
  api/               REST API routes, schemas, security, rate limiting
  oceanx_engine/     Core statistical engine: HAC, TOST, bootstrap, RSI
frontend/            React SPA (Vite, TypeScript, Tailwind CSS)
  src/views/         6 clean views: Dashboard, Configure, Monitor, Results, History, About
tests/               300+ backend tests + 135 frontend vitest tests (all passing)
scripts/             Experiment and data ingestion scripts
docs/
  evidence/          Committed scientific evidence (JSON, checksummed — read-only)
  validation/        Methodology audit, reproducibility protocol
research_paper/
  oceanx_ieee_two_column_paper.tex   IEEE two-column conference paper (submission-ready)
  figures/                           All 6 paper figures (fig1–fig6.png)
  content_complete/                  Single-column manuscript (full detail version)
data/                OISST cache, database, artifacts (not in Git)
```

---

## Research Paper

Two versions are available:

### IEEE Conference Paper (Submission-Ready)
**[`research_paper/oceanx_ieee_two_column_paper.tex`](research_paper/oceanx_ieee_two_column_paper.tex)**

Standard IEEE two-column `\documentclass[conference]{IEEEtran}` format. All 6 figures included. Ready to submit.

**To compile on Overleaf:**
1. Zip the `research_paper/` folder
2. Upload to [overleaf.com](https://overleaf.com) → New Project → Upload Project
3. Set main file to `oceanx_ieee_two_column_paper.tex` → Compile

**To compile locally:**
```bash
cd research_paper
pdflatex oceanx_ieee_two_column_paper.tex
bibtex oceanx_ieee_two_column_paper
pdflatex oceanx_ieee_two_column_paper.tex
pdflatex oceanx_ieee_two_column_paper.tex
```

### Single-Column Full Version
**[`research_paper/content_complete/OceanX_Research_Paper.tex`](research_paper/content_complete/OceanX_Research_Paper.tex)**

More detailed, single-column format with extended appendices and evidence tables.

**Key contributions in both versions:**
- Novel representation-aware stability testing methodology (TOST + multiverse analysis)
- First study to formally quantify data-length requirements for temporal representation stability
- RSI — first proposed composite stability index integrating TOST outcomes, power, and diversity
- Full reproducibility: locked dependency versions, deterministic seeds, RFC 8785 canonical JSON provenance

---

## Key Documents

| Document | Purpose |
|---|---|
| [`docs/SCIENTIFIC_VALIDATION.md`](docs/SCIENTIFIC_VALIDATION.md) | Authoritative governance record — calibration, validation status, evidence links |
| [`docs/SCIENTIFIC_METHODOLOGY.md`](docs/SCIENTIFIC_METHODOLOGY.md) | Full methodology with equations |
| [`docs/RSI_SPECIFICATION.md`](docs/RSI_SPECIFICATION.md) | RSI formula, score function, provisional status |
| [`docs/validation/KNOWN_LIMITATIONS.md`](docs/validation/KNOWN_LIMITATIONS.md) | Current scope and future work |

---

## Authors

**Varun A, Saileshwaran Ganesan, Priyan A**  
Saveetha Engineering College, Chennai, India

---

## License

[MIT](LICENSE)
