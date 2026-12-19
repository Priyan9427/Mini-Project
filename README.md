# OceanX

**Representation-aware stability testing for sea-surface temperature trend claims.**

OceanX asks a question that a conventional trend analysis does not: *would this oceanographic conclusion survive an equally defensible re-expression of the same observations?* It builds alternative spatial, temporal, sampling, and subdomain representations of one baseline dataset, compares each against the baseline under a fixed equivalence margin, and reports whether the finding is `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or `DIRECTIONAL_REVERSAL`.

---

## Scientific status

> **This is a research prototype, not a validated operational service.** Results are currently `INCONCLUSIVE`. Read the limitations before citing any number.

| Item | Value |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Calibration gate | **`CALIBRATION_NOT_ACCEPTED`** |
| Scientifically validated claims | **0** |
| Representation dimensions executable | **5 of 7** |
| Reported provisional RSI | **0.5996** (mean of 4 scores; near design ceiling; not evidence of moderate stability) |
| Primary trend estimate | +0.058 °C/yr with semiannual correction; not established ≠ 0 |
| Equivalence margin | ±0.010 °C/yr — **exploratory**, no derivation (SDR-011) |

The 22 sensitivity experiments on five years of Bay of Bengal OISST give 3 STABLE (spatial coarsening only), 18 INCONCLUSIVE, and 0 UNSTABLE. Weekly and monthly comparisons are always INCONCLUSIVE at five years because the independent SE (~0.08 °C/yr) far exceeds the margin.

See [`docs/SCIENTIFIC_VALIDATION.md`](docs/SCIENTIFIC_VALIDATION.md) and [`docs/validation/KNOWN_LIMITATIONS.md`](docs/validation/KNOWN_LIMITATIONS.md) before using or citing any result.

---

## Research paper

A conference manuscript is in [`research_paper/final/`](research_paper/final/):

- **`OceanX_IEEE_Paper.tex`** — full LaTeX source (IEEE two-column format)
- **`OceanX_IEEE_Paper.pdf`** — compiled draft
- **`references.bib`** — bibliography (20 entries)
- **`figures/`** — 5 data-driven figures
- Supporting documents: evidence audit, claims register, reviewer assessment, reproducibility instructions

To compile the proper IEEE PDF:
```bash
cd research_paper/final
pdflatex OceanX_IEEE_Paper.tex && bibtex OceanX_IEEE_Paper && pdflatex OceanX_IEEE_Paper.tex && pdflatex OceanX_IEEE_Paper.tex
```
Requires TeX Live or MiKTeX.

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
tests/               Backend test suite (~1,284 tests)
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
| [`research_paper/final/OceanX_IEEE_Paper.tex`](research_paper/final/OceanX_IEEE_Paper.tex) | Conference paper LaTeX source |

---

## License

See [`LICENSE`](LICENSE).
