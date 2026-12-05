# 07 — REPRODUCIBILITY GUIDE

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**

**Document ID:** `SUB-07-REPRODUCIBILITY`
**Version:** 1.0.0
**Date:** 2026-12-02
**Software:** OceanX 0.5.0 · repository HEAD `cb12426` (branch `main`)
**Platform documented:** Windows 10/11 with PowerShell (primary), Linux/macOS differences noted

---

## 0. Read this first: what "reproducible" means in this project

There are four distinct things someone might mean, and they have **different truth values** here. Do not conflate them.

| Tier | Claim | Status | Where verified |
|---|---|---|---|
| T1 | **Deterministic components** — seeded bootstrap, canonical JSON, deterministic block length | **Supported** | `T1-PMBB-SEED-DETERMINISM`, `T1-REPLAY-CANONICAL` (reported PASS) |
| T2 | **The pipeline can be re-run** and produces a result | **Supported in principle** | tested code paths; not executed for this package |
| T3 | **The archived headline numbers can be regenerated bit-for-bit** | **NOT demonstrated** | `replay_verifications` has 0 rows |
| T4 | **Provenance identity is stable across identical runs** | **Fails** | `DEF-029A` |

**Permitted sentence:** *"The pipeline is deterministic at component level; experiment-level replay was not persisted, so bit-for-bit reproduction of the archived results is not claimed."*

> **Warning for whoever runs this.** `DEF-041` is only partially remediated: some configuration paths can still resolve `OCEANX_DATA_DIR` to the production `data/` directory. Follow §5 (isolation) **before** running anything. Never point a test or a demo at the real database.

---

## 1. Verified environment

| Component | Version | How verified |
|---|---|---|
| Python | **3.13.12** in `.venv` (project requires ≥ 3.11) | `README.md` §7 "verified on Python 3.13.12" |
| Node.js | **v24.12.0** (requires ≥ 20) | `README.md` §7 |
| npm | **11.6.2** | `README.md` §7 |
| OS | Windows (PowerShell) | `README.md` §7 |
| Package metadata | `oceanx 0.5.0`, MIT | `pyproject.toml` lines 6–14 |
| Python deps | floor-pinned (`>=`), **no lockfile** | `requirements.txt`, `pyproject.toml` |
| Frontend deps | `package-lock.json` present → `npm ci` is reproducible | `frontend/package-lock.json` |

> **Honest gap.** Python dependencies are floor-pinned with `>=`, not locked. A fresh install months from now may resolve different versions. For an exact rebuild, generate a lock (`pip freeze > requirements.lock.txt`) and note the date. This package does **not** ship such a lock because none existed at HEAD.

### 1.1 Frontend versions (from `frontend/package.json`, verified)

| Package | Constraint |
|---|---|
| react / react-dom | `^19.3.1` |
| typescript | `~7.0.2` |
| vite | `^8.3.6` |
| vitest | `^5.1.2` |
| @playwright/test | `^1.65.1` |
| tailwindcss | `^4.3.5` |
| @tanstack/react-query | `^5.107.1` |
| zod | `^4.6.7` |
| plotly.js-dist-min | `^4.3.0` |
| oxlint | `^1.90.0` |

---

## 2. Backend installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` contents (verified):

```
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
numpy>=1.26.0
scipy>=1.12.0
pandas>=2.1.0
xarray>=2024.1.0
netCDF4>=1.6.5
pydantic>=2.5.0
rfc8785>=0.1.4
requests>=2.31.0
httpx>=0.27.0
pytest>=8.0.0
```

**Linux/macOS:** `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`.

**Install check (no data needed):**

```powershell
.\.venv\Scripts\python.exe -c "import oceanx, oceanx.oceanx_engine, oceanx.api.main; print(oceanx.__version__ if hasattr(oceanx,'__version__') else 'ok')"
```

If this fails, the package is not importable from the repository root. `pyproject.toml` sets `pythonpath = ["."]` for pytest; for ad-hoc scripts run from the repo root.

---

## 3. Frontend installation

```powershell
cd frontend
npm ci          # exact tree from package-lock.json
npm run build   # tsc -b && vite build
cd ..
```

`npm ci` (not `npm install`) is required for a reproducible tree.

---

## 4. Configuration

All configuration is environment variables. **No credentials appear in this document.** Set values in your own shell and never commit them.

| Variable | Default | Purpose | Set it? |
|---|---|---|---|
| `OCEANX_DATA_DIR` | `data` | root for masks, cache, DB, artifacts | **Yes** — point at a scratch dir |
| `OCEANX_CACHE_DIR` | `<DATA_DIR>/cache` | 1,826 daily NetCDF + `cache_manifest.json` | Yes |
| `OCEANX_DB_PATH` | `<DATA_DIR>/oceanx_experiments.db` | SQLite WAL database | **Yes** |
| `OCEANX_ARTIFACT_DIR` | `<DATA_DIR>/artifacts` | tenant-isolated artifact root | **Yes** |
| `OCEANX_SOURCES_DIR` | `<DATA_DIR>/sources` | multisource catalog DB + files | Yes |
| `OCEANX_API_KEYS` | *(required in production)* | `<api_key>:<tenant_id>:<role>` registry, `;`- or `,`-separated | Yes, for a live server |
| `OCEANX_ADMIN_TOKEN` | *(required in production)* | privileged DB token | Only for admin DB calls |
| `OCEANX_DEV_MODE` | `0` | `1` registers documented local dev keys **only when `OCEANX_API_KEYS` is unset** | Local dev only |
| `OCEANX_ENFORCE_TEST_ISOLATION` | unset | `1` makes `tests/conftest.py` refuse to run against production paths | **Yes, for tests** |
| `OCEANX_HOST` / `OCEANX_PORT` | `127.0.0.1` / `8000` | bind defaults | Optional |
| `VITE_API_PROXY_TARGET` | `http://localhost:8000` | Vite dev proxy target | Optional |

**Roles:** `admin`, `researcher`, `auditor`. `auditor` is read-only for mutating routes.

**Fail-closed behaviour.** The API refuses to start if neither `OCEANX_API_KEYS` nor `OCEANX_DEV_MODE=1` is present. This is intentional; do not "fix" it by adding a default key.

---

## 5. Isolated environment (do this before anything else)

```powershell
$DemoRoot = Join-Path $env:TEMP "oceanx_repro"
New-Item -ItemType Directory -Force -Path `
    $DemoRoot, `
    "$DemoRoot\artifacts", `
    "$DemoRoot\data" | Out-Null

$env:OCEANX_DB_PATH     = "$DemoRoot\oceanx_repro.db"
$env:OCEANX_ARTIFACT_DIR= "$DemoRoot\artifacts"
$env:OCEANX_DATA_DIR    = "$DemoRoot\data"
$env:OCEANX_CACHE_DIR   = "$DemoRoot\data\cache"
$env:OCEANX_SOURCES_DIR = "$DemoRoot\data\sources"
$env:OCEANX_ENFORCE_TEST_ISOLATION = "1"
```

Print the resolved paths and confirm none of them contains `\Mini-Project\data\`:

```powershell
Get-ChildItem Env:OCEANX_* | Format-Table -AutoSize
```

> **Exception for a live demonstration.** A demo that must show real numbers needs the real OISST cache and source files as **read-only inputs**, while the database and artifact directories stay in scratch. That split is specified in `06_DEMONSTRATION_SCRIPT.md` §0.1. Tests and synthetic benchmarks do not need the real cache.

**Reading the real archive is allowed read-only**, and only for inspection:

```python
import sqlite3
con = sqlite3.connect("file:data/oceanx_experiments.db?mode=ro&immutable=1", uri=True)
print(con.execute("SELECT COUNT(*) FROM replay_verifications").fetchone())
con.close()
```

Never open it read-write for experiments. Never run `VACUUM`, a migration, or a schema rewrite.

---

## 6. Dataset acquisition and integrity

The analysis reads a **local, pre-staged cache**; it does not download at analysis time.

| Item | Path | Expected |
|---|---|---|
| Daily NetCDF | `data/cache/*.nc` | 1,826 files, 104.45 MB |
| Manifest | `data/cache/cache_manifest.json` | 1,257,234 bytes, SHA-256 per file |
| Land–sea mask | `data/ancillary/lsmask.oisst.nc` | threshold `M_i ≥ 0.50` |
| ARGO | `data/sources/argo/*.nc` | 3 files |
| RAMA | `data/sources/rama/*.nc` | 2 files |

**Verify integrity without modifying anything:**

```powershell
.\.venv\Scripts\python.exe -c @"
import json, hashlib, pathlib, sys
root = pathlib.Path('data/cache')
man = json.loads((root/'cache_manifest.json').read_text())
entries = man.get('files', man)
print('manifest entries:', len(entries))
bad = 0
for name, meta in (entries.items() if isinstance(entries, dict) else []):
    p = root/name
    if not p.exists():
        print('MISSING', name); bad += 1; continue
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    if h != meta.get('sha256'):
        print('MISMATCH', name); bad += 1
print('mismatches:', bad)
sys.exit(1 if bad else 0)
"@
```

> The manifest schema is not documented in the repository; the snippet tolerates both a dict-of-entries and a list. If it prints `manifest entries: 0`, inspect the JSON structure first rather than assuming the archive is empty.

**Acquisition.** The ingestion entry point is `scripts/ingest_oisst_multiyear.py`. Acquisition is **manual and offline**. This package does not automate it and does not include credentials or endpoints.

---

## 7. Running the tests

### 7.1 Backend

```powershell
# Whole suite (documented form; slow)
.\.venv\Scripts\python.exe -m pytest tests/ -ra --basetemp="$env:TEMP\oceanx_pytest"

# API / orchestration / security / integration
.\.venv\Scripts\python.exe -m pytest tests/api tests/orchestration tests/security tests/integration -ra --basetemp="$env:TEMP\oceanx_pytest"

# Scientific core
.\.venv\Scripts\python.exe -m pytest tests/ingestion tests/representation tests/regression tests/analysis -ra --basetemp="$env:TEMP\oceanx_pytest"

# Focused: the equivalence test itself
.\.venv\Scripts\python.exe -m pytest tests/analysis/test_tost.py -v
```

**Expected markers** (from `pyproject.toml`): `integration`, `real_noaa` (needs cached NOAA files), `benchmark_tier2`, `benchmark_tier3` (opt-in, long). `--strict-markers` is on, so an unregistered marker is an error, not a warning.

> **Test-count caution.** Project documents report different totals (**630 passed / 1 skipped** in one place, **~812 collected / 94 modules** in another). This guide does **not** assert a count. Record the number your own run prints and cite it with the date.

### 7.2 Frontend

```powershell
npm --prefix frontend run lint        # oxlint
npm --prefix frontend run typecheck   # tsc -b
npm --prefix frontend run test        # vitest run
npm --prefix frontend run build       # tsc -b && vite build
```

E2E (needs a live backend; only when authorised):

```powershell
npm --prefix frontend run test:e2e    # playwright test
```

`frontend/playwright.config.ts` defines the E2E setup; check its `webServer` block before running so it does not start a second backend on a busy port.

---

## 8. Benchmarks and calibration harnesses

| Script | Purpose | Notes |
|---|---|---|
| `scripts/run_phase7_2_comprehensive_benchmark.py` | 1,400-run synthetic matrix | long; writes evidence JSON |
| `scripts/run_phase7_3_multidimensional_evaluation.py` | 22-experiment sensitivity matrix | uses a **bespoke harness** for subdomains/windows — not the product pipeline |
| `scripts/run_phase7_4_multisource_validation.py` | ARGO/RAMA colocation | needs `data/sources/` |
| `scripts/run_power_analysis.py` | power/detectability | fast |
| `scripts/large_scale_calibration_gate.py` | seasonal type-I gate | **long** (B = 4,999) |
| `scripts/run_reproducibility_harness.py` | cross-checks determinism claims | verifies, does not "fix" |
| `scripts/execute_real_observational_study.py` | the real-data pilot | needs the cache |
| `scripts/inspect_5year_pilot.py` | read-only inspection of the pilot | safe to run |

**Seed discipline.** Harnesses use fixed seeds (`42`, `20260101`, `20261125` depending on harness). Do not change a seed to obtain a different verdict.

**Warning on the calibration harness.** `large_scale_calibration_gate.py` reproduces a **failure** (type-I 1.5067805% vs a 1.5% ceiling). A harness status of `PASSED` means the *reproduction* matched, not that the gate passed. Do not "fix" the gate threshold.

---

## 9. Running the application

### 9.1 Backend

```powershell
# Production-like (set a throwaway key first; never reuse a real one)
$env:OCEANX_API_KEYS = "demo-throwaway-key:tenant_demo:researcher"
.\.venv\Scripts\uvicorn.exe oceanx.api.main:app --host 127.0.0.1 --port 8000
```

- UI (if `frontend/dist` is built): `http://127.0.0.1:8000/`
- Health: `http://127.0.0.1:8000/api/v1/health`
- OpenAPI: `http://127.0.0.1:8000/docs`

### 9.2 Development split mode

```powershell
# Terminal 1
$env:OCEANX_DEV_MODE = "1"
.\.venv\Scripts\uvicorn.exe oceanx.api.main:app --host 127.0.0.1 --port 8000

# Terminal 2
npm --prefix frontend run dev
```

Open `http://localhost:5173`. CORS allows `localhost:5173`, `127.0.0.1:5173`, `localhost:8000`, `127.0.0.1:8000`, `localhost:3000`, `127.0.0.1:3000`.

### 9.3 Docker

`Dockerfile` and `docker-compose.yml` are present at HEAD:

```bash
export OCEANX_API_KEYS="demo-throwaway-key:tenant_demo:researcher"
docker compose up -d --build
curl http://localhost:8000/api/v1/health
```

Mount the cache and database as **volumes**; do not bake data into the image.

---

## 10. Reproducing the key experiment

The canonical pilot: `REP_0`–`REP_4`, Bay of Bengal, 2021–2025, `PROT = 0.010`.

### 10.1 Through the API

```powershell
$headers = @{ "X-API-Key" = "demo-throwaway-key"; "X-Tenant-ID" = "tenant_demo" }

# 1. Confirm health and dataset
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/dataset/coverage -Headers $headers

# 2. Create the experiment
$body = @{
  name        = "Reproduction: Bay of Bengal 2021-2025"
  start_date  = "2021-01-01"
  end_date    = "2025-12-31"
  lat_min     = 5.0
  lat_max     = 15.0
  lon_min     = 80.0
  lon_max     = 90.0
  global_seed = 42
  analysis_spec = @{
    harmonic_period_days      = 365.25
    min_observations          = 30
    bootstrap_replications    = 200
    prot_threshold            = 0.010
    operational_phase_cutoff  = 0.05
  }
  use_fast_synthetic = $false
} | ConvertTo-Json -Depth 5

$exp = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/experiments `
        -Headers $headers -ContentType "application/json" -Body $body
$id = $exp.experiment_id
$id

# 3. Poll until terminal
do {
  Start-Sleep -Seconds 5
  $st = Invoke-RestMethod "http://127.0.0.1:8000/api/v1/experiments/$id/status" -Headers $headers
  $st.status
} while ($st.status -in @('CREATED','VALIDATING','QUEUED','RUNNING','CANCELLING'))

# 4. Results
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/experiments/$id/results" -Headers $headers |
  ConvertTo-Json -Depth 8 | Out-File "$DemoRoot\results.json"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/experiments/$id/comparisons" -Headers $headers |
  ConvertTo-Json -Depth 8 | Out-File "$DemoRoot\comparisons.json"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/experiments/$id/provenance" -Headers $headers |
  ConvertTo-Json -Depth 8 | Out-File "$DemoRoot\provenance.json"
```

### 10.2 What you should see

| Quantity | Expected | Tolerance for "same result" |
|---|---:|---|
| Baseline trend | +0.080738 °C/yr | must match to 1e-5 for byte-identity; **may differ** if code changed since HEAD (see §11) |
| Baseline HAC SE | 0.025396 | " |
| `REP_3` Δβ | −0.000034 | " |
| `REP_4` Δβ | +0.000010 | " |
| `REP_1` disposition | `INCONCLUSIVE` | must match |
| `REP_3`, `REP_4` disposition | `STABLE` | must match |
| RSI | 0.599558 | " |
| Attribution | 98.17% / 1.83% | " |

**Acceptance rule for a reproduction run:**
1. Dispositions must match exactly. A disposition change is a **finding**, not a rounding error — stop and investigate.
2. Point estimates must match to the precision printed by the API. The known pre-fix drift is `−3.717272e-05` and `+6.601417e-05 °C/yr`, i.e. 0.37% and 0.66% of `PROT`. If your run differs by more than ~1e-4 °C/yr, the code changed materially.

### 10.3 Through the UI

Open the **Configure** tab, keep the pre-filled draft, submit, watch **Monitor** until `COMPLETED`, then read **Stability** → **Attribution** → **Provenance**. This is exactly the path in `06_DEMONSTRATION_SCRIPT.md`.

### 10.4 Pre-existing archive experiment

`exp_noaa_oisst_20210101_20251231` is referenced by the frontend demo stepper. If it exists in the archive it can be opened read-only for inspection; it is **not** a fresh reproduction and must be labelled as the archived run.

---

## 11. Known reproducibility gaps (do not paper over these)

| # | Gap | Evidence | Consequence |
|---|---|---|---|
| R1 | Zero replay verifications persisted | `replay_verifications` = 0 rows | bit-for-bit replay of archived results is **not demonstrated** |
| R2 | Headline results predate the `temporal.py` end-date fix | `09_PROJECT_STATUS_SUMMARY.md` | the archived numbers are **pre-fix**; re-running may shift them slightly |
| R3 | Provenance hash unstable | `DEF-029A` | the canonical hash cannot be used as a replay key |
| R4 | Python deps floor-pinned, no lockfile | `requirements.txt` | long-term rebuild is not guaranteed |
| R5 | On-disk schema reported as v3 vs code v6 | governance register | migrations must not be run casually |
| R6 | Test counts inconsistent across documents | 630 vs 812 | cite only your own run's output |
| R7 | `DEFECT-ISSUE-1.3` calibration gate fails | 60/3,982 = 1.5067805% | the seasonal diagnostic is not cleared for use |

### 11.1 Deliberately not done in this package

- No cache files, databases, artifacts, or `.nc` contents were opened or modified.
- No test suite was executed for this submission (runtime access was unavailable). Every "PASS" in the package is **REPORTED**, from a project artifact, not re-verified here.
- No figure was produced by plotting live data; the three SVGs are hand-authored from reported values.
- No credentials were created, read, printed, or stored.

---

## 12. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `RuntimeError: Refusing to start without OCEANX_API_KEYS` | fail-closed auth | set `OCEANX_API_KEYS` or, in local dev only, `OCEANX_DEV_MODE=1` |
| `401 Unauthorized` | key not in registry, or header missing | send both `X-API-Key` and `X-Tenant-ID`; restart the server after changing the registry |
| `403 Forbidden` | role too low | use `researcher`/`admin` for mutating routes; `auditor` is read-only |
| Tests write into `data/` | isolation not enabled | set all `OCEANX_*` paths **and** `OCEANX_ENFORCE_TEST_ISOLATION=1` |
| `dataset/coverage` returns zeros | isolated cache is empty | either populate the scratch cache or point `OCEANX_CACHE_DIR` read-only at the real cache |
| Experiment stuck `RUNNING` | worker crashed | restart the API; startup reconciliation marks stale rows `FAILED` |
| Replay reports `NOT_RUN` | 0 persisted verifications | correct behaviour for this archive — report it, do not force it |
| `pytest` complains about an unknown marker | `--strict-markers` is on | only use registered markers (`integration`, `real_noaa`, `benchmark_tier2`, `benchmark_tier3`) |
| Frontend blank after build | TS error or stale `dist` | `npm --prefix frontend run build` and read the first error |
| Port 8000 busy | another uvicorn | use `--port 8001` and set `VITE_API_PROXY_TARGET` |

---

## 13. Quick command card

```powershell
# --- install ---
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
npm --prefix frontend ci; npm --prefix frontend run build

# --- isolate ---
$DemoRoot = Join-Path $env:TEMP "oceanx_repro"
$env:OCEANX_DB_PATH="$DemoRoot\oceanx_repro.db"; $env:OCEANX_DATA_DIR="$DemoRoot\data"
$env:OCEANX_ARTIFACT_DIR="$DemoRoot\artifacts"; $env:OCEANX_ENFORCE_TEST_ISOLATION="1"

# --- test ---
.\.venv\Scripts\python.exe -m pytest tests/api tests/analysis -q --basetemp="$env:TEMP\oceanx_pytest"
npm --prefix frontend run lint; npm --prefix frontend run typecheck; npm --prefix frontend run test

# --- run ---
$env:OCEANX_DEV_MODE="1"
.\.venv\Scripts\uvicorn.exe oceanx.api.main:app --host 127.0.0.1 --port 8000
npm --prefix frontend run dev
```

---

**End of reproducibility guide.** Companion: `06_DEMONSTRATION_SCRIPT.md` (live walkthrough), `05_EXPERIMENTAL_RESULTS_APPENDIX.md` (all values with provenance), `09_PROJECT_STATUS_SUMMARY.md` (status and errata).
