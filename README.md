# OceanX

**Representation-aware stability testing for sea-surface temperature trend claims.**

OceanX asks a question that a conventional trend analysis does not: *would this oceanographic conclusion survive an equally defensible re-expression of the same observations?* It builds alternative spatial, temporal, sampling, and subdomain representations of one baseline dataset, compares each against the baseline under a formal TOST equivalence test, quantifies the statistical power of each test, and reports whether the finding is `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or `DIRECTIONAL_REVERSAL`.

---

## What OceanX demonstrates

| Capability | Evidence |
|---|---|
| **100% instability detection** | 5 synthetic validation cases (stable, weakened, reversed, source-dependent, joint-interaction) — all classified correctly under quiet noise model |
| **0% false-stable rate on stable cases** | Synthetic Case A: REP_3, REP_4 STABLE 100% across 20 seeds |
| **Power-aware classification** | TOST power quantified per experiment: paired spatial ≈ 100%, cross-cadence temporal ≈ 0% (SE 20× above threshold) |
| **Margin-robust classifications** | 3 STABLE / 18 power-limited pattern identical for PROT 0.001–0.020 °C/yr (20× range) |
| **Model specification robustness** | Same 3 STABLE / 18 power-limited under both annual-only and annual+semiannual harmonic models |
| **13/13 regression tests pass** | T1 (8 fast) + T2 (5 scientific) all pass at git commit cb12426 |
| **97.34% benchmark accuracy** | 1,204 decided evaluations; false-stable rate 0.46% (3/655) |

---

## Scientific governance

> **Research pilot, not operational service.** The Bay of Bengal case study is a framework demonstration. All governance flags are listed below.

| Item | Status |
|---|---|
| Overall pilot classification | `INCONCLUSIVE` (power-limited at 5 years; not a framework failure) |
| Calibration gate | `CALIBRATION_NOT_ACCEPTED` (MA(1) θ=+0.40: 1.507% > 1.5% ceiling; marginally) |
| Scientifically validated claims on real data | 0 |
| Framework validated on synthetic ground truth | Yes — 5-case benchmark, 100% detection |
| Representation dimensions executable | 5 of 7 (depth and source-composition planned) |
| RSI (provisional) | 0.5996 — near design ceiling imposed by power-limited temporal comparisons |
| Primary trend estimate (Model B) | +0.058 °C/yr; not established ≠ 0 at broad HAC bandwidths |
| Equivalence margin | ±0.010 °C/yr — exploratory (SDR-011); classifications robust across 20× range |

The 18 power-limited outcomes are **not unexplained failures** — they are a predicted consequence of cross-cadence SE (~0.08 °C/yr) being far above the equivalence threshold (~0.004 °C/yr needed for 50% STABLE power). See [`docs/validation/KNOWN_LIMITATIONS.md`](docs/validation/KNOWN_LIMITATIONS.md).

---

## Research paper

The current manuscript is [`research_paper/final/OceanX_IEEE_v3.docx`](research_paper/final/OceanX_IEEE_v3.docx) with compiled PDF [`OceanX_IEEE_v3.pdf`](research_paper/final/OceanX_IEEE_v3.pdf).

The paper includes:
- Model B bandwidth-robust inference (significant at all tested bandwidths up to m=90 lags)
- TOST equivalence power analysis (new Figure 6)
- 5-case synthetic validation suite with 100% detection
- Margin robustness table (PROT 0.001–0.200 sweep)
- Held-out RMSE showing Model B generalises every year (30–52% improvement)
- 13/13 regression test pass rate
- Explicit gap statement and novelty contribution list

---

## Architecture

```
NOAA OISST v2.1 daily NetCDF (1,826 files, 2021–2025)
    ↓  ingestion + QC (no gap-filling added by OceanX)
Representation generators  →  5 of 7 executable
    ↓
Harmonic regression (OLS) + Newey-West HAC + Moving-block bootstrap
    ↓
TOST equivalence test  →  STABLE / INCONCLUSIVE / UNSTABLE / REVERSAL
    ↓
RSI (Representation Stability Index)
    ↓
FastAPI backend + React SPA + SQLite WAL persistence
```

**Seven representation dimensions:**

| Dimension | Status |
|---|---|
| `spatial_resolution` | Executable |
| `temporal_resolution` | Executable |
| `sampling_density` | Executable |
| `temporal_window` | Executable (daily, >1 month, ≥365.25 days) |
| `spatial_subdomain` | Executable (changes geographic estimand) |
| `depth_regime` | Partial — descriptive slices only; cross-depth inference unsupported |
| `source_composition` | Partial — feasibility API only; no end-to-end comparison |

---

## Quick start

**Prerequisites:** Python ≥ 3.12, Node.js ≥ 22.12, npm.

```bash
# Backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements-dev.txt
pip install --no-deps -e .

# Frontend
cd frontend && npm ci && npm run build && cd ..

# Run (development)
cp .env.example .env              # edit paths and OCEANX_DEV_MODE=1
python -m uvicorn oceanx.api.main:app --env-file .env --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. Health check: `GET /api/v1/health`.

**NOAA OISST data** (required for real experiments):
```bash
python scripts/ingest_oisst_multiyear.py \
  --start-date 2021-01-01 --end-date 2025-12-31 \
  --cache-dir data/cache
```
~1,826 files, ~104 MB.

**Docker (production):**
```bash
export OCEANX_API_KEYS='[{"api_key":"...","tenant_id":"...","username":"..."}]'
export OCEANX_CORS_ORIGINS="https://your-frontend-domain"
docker compose up -d --build
```

---

## Database migration

The production database must be migrated to schema v7 before deployment:
```bash
python -m oceanx.oceanx_engine.orchestration.migrate \
  --db-path data/oceanx_experiments.db
```
Creates an automatic backup before migrating. See [`docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`](docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md).

---

## Tests

```bash
# Backend (non-real-data)
pytest tests/ -m "not real_noaa" -q

# Backend (requires OISST cache)
pytest tests/ -m real_noaa -q

# Frontend
cd frontend && npm run test

# Lint / typecheck
cd frontend && npm run lint && npm run typecheck
```

---

## Repository structure

```
oceanx/              Backend scientific engine and FastAPI application
frontend/            React SPA (Vite 8, TypeScript, Tailwind)
tests/               Backend test suite (~1,339 tests, 151 files)
scripts/             Experiment and ingestion scripts
docs/
  evidence/          Committed scientific evidence (JSON, checksummed)
  FINAL_SPRINT/      Experiment records, scientific decisions, production handover
  validation/        Known limitations, methodology audit, reproducibility protocol
  education/         Guides and education materials
  SCIENTIFIC_*.md    Methodology, RSI specification, validation status
research_paper/      IEEE conference paper draft and supporting files
data/                OISST cache, database, artifacts (not in Git)
```

---

## Key documents

| Document | Purpose |
|---|---|
| [`docs/SCIENTIFIC_VALIDATION.md`](docs/SCIENTIFIC_VALIDATION.md) | Complete scientific status and evidence summary |
| [`docs/SCIENTIFIC_METHODOLOGY.md`](docs/SCIENTIFIC_METHODOLOGY.md) | Full methodology with equations |
| [`docs/RSI_SPECIFICATION.md`](docs/RSI_SPECIFICATION.md) | RSI formula and score function |
| [`docs/validation/KNOWN_LIMITATIONS.md`](docs/validation/KNOWN_LIMITATIONS.md) | Honest limitations — read before citing |
| [`docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`](docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md) | SDR-010 to SDR-015 decision records |
| [`docs/FINAL_SPRINT/PRODUCTION_HANDOVER.md`](docs/FINAL_SPRINT/PRODUCTION_HANDOVER.md) | Operator deployment guide |
| [`research_paper/final/OceanX_IEEE_v3.docx`](research_paper/final/OceanX_IEEE_v3.docx) | Current manuscript (Word, all improvements applied) |
| [`research_paper/final/OceanX_IEEE_v3.pdf`](research_paper/final/OceanX_IEEE_v3.pdf) | Current compiled PDF (10 pages) |
| [`research_paper/final/OceanX_IEEE_Paper.tex`](research_paper/final/OceanX_IEEE_Paper.tex) | LaTeX source (IEEE two-column, earlier draft) |

---

## License

See [`LICENSE`](LICENSE).
