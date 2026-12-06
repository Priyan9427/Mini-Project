# CI Verification Guide

Workflow: `.github/workflows/ci.yml`

The pipeline separates heavyweight Python suites so they never contend on the
same runner budget. The full backend suite runs first; migration, security,
packaging, real-NOAA, and Python 3.12 jobs depend on it. Frontend jobs use Node
and run independently.

Pinned toolchain: **Python 3.13** for the main jobs, **Python 3.12** for the
declared minimum-version job, and **Node 24.12.0** for every frontend job.

---

## 1. Triggers

| Event | Branches | Notes |
|---|---|---|
| `push` | `main`, `ci-fixes` | Release and stabilization branch commits |
| `pull_request` | any target | Standard review gate |
| `workflow_dispatch` | selected branch | Enables the opt-in Playwright job |

---

## 2. Jobs

| Job | Depends on | Purpose | Blocking |
|---|---|---|---|
| `backend` | - | Complete `pytest tests/` suite with `real_noaa` excluded | yes |
| `real-noaa` | `backend` | Minimal genuine NOAA OISST archive plus archive-compatible integration tests | yes |
| `migrations` | `backend` | Migration policy/CLI, v3-to-v6 upgrade, persistence, data integrity, tenant cache, NetCDF cache | yes |
| `security` | `backend` | `tests/security`, API endpoints, P1 remediation | yes |
| `packaging` | `backend` | SPA build, isolated wheel build, wheel assertions, installed-layout lookup, `oceanx-migrate --help` | yes |
| `python-312-compat` | `backend` | Hash-pinned dependency install and minimum-version regression subset | yes |
| `frontend` | - | oxlint, `tsc -b`, Vitest, production build, initial-bundle budget | yes |
| `frontend-e2e` | - | Synthetic Playwright Chromium workflow | opt-in (`workflow_dispatch`) |
| `dependency-audit` | - | `pip-audit` and `npm audit` | advisory (`continue-on-error`) |

`migrations`, `security`, `packaging`, `real-noaa`, and `python-312-compat`
declare `needs: backend`, serializing them behind the full suite.

---

## 3. Default marker exclusions

`pyproject.toml` sets:

```toml
addopts = '-ra -q --strict-markers --basetemp=.pytest_temp -m "not real_noaa"'
```

Every ordinary `pytest tests/` invocation therefore deselects the 17 tests
marked `real_noaa`. Those tests require genuinely cached NOAA OISST files or
archived observational samples and must be requested explicitly:

```bash
python -m pytest tests/ -m real_noaa -q
```

An explicit command-line `-m real_noaa` overrides the default expression. Do not
weaken or remove the marker; it is the boundary between hermetic tests and
external observational data.

---

## 4. Isolation guarantees

- `OCEANX_DEV_MODE=1` and `OCEANX_ENFORCE_TEST_ISOLATION=1` are set at workflow
  level.
- `tests/conftest.py` redirects `OCEANX_DATA_DIR`, the derived cache
  (`<data_dir>/cache`), sources (`<data_dir>/sources`), and the official mask
  (`<data_dir>/ancillary/lsmask.oisst.nc`) into a pytest-managed session root
  for ordinary tests. The tracked NOAA mask is copied into that root.
- `OCEANX_DB_PATH` and `OCEANX_ARTIFACT_DIR` are rewritten per module and per
  test. Paths resolving to `data/oceanx_experiments.db` or `data/artifacts` are
  rejected.
- Tests marked `real_noaa` opt back into the repository `data/` tree for genuine
  observations; their database and artifact paths stay isolated.
- Tests resolve data through `oceanx.oceanx_engine.config.settings.get_data_dir()`
  rather than CWD-relative `Path("data/...")` literals. A developer
  `data/raw_sample` directory cannot leak into an ordinary run.
- Every suite passes `--basetemp="$RUNNER_TEMP/..."` so no test writes into the
  checkout.

CI never opens the production database or publishes the local cache.

---

## 5. Dedicated `real-noaa` job

The job downloads a minimal genuine archive instead of relying on a developer
cache:

1. Install hash-pinned dependencies and the package.
2. Run `scripts/ingest_oisst_multiyear.py` for `2021-01-01` through
   `2021-01-11` with `--limit 11 --workers 2` into `data/staging` and
   `data/cache`.
3. Create the repository duplicate layout:
   `data/raw_sample/oisst_bob_20210101.nc`.
4. Download three real global files used by the invalid-file audit
   (`20210101`, `20210701`, `20230101`) from NCEI into `data/cache`.
5. Run only the archive-compatible tests:

```bash
python -m pytest \
  tests/api/test_coverage_semantics.py::test_real_noaa_repository_dataset_integration \
  tests/orchestration/test_remediation_phase1_impl1.py::test_real_noaa_assembly_from_disk_cache \
  tests/orchestration/test_e2e_scenarios.py::test_scenario_e_api_frontend_consistency \
  -m real_noaa -q --tb=short
```

This is a **subset**, not full real-NOAA coverage. Fourteen additional
`real_noaa` tests are not exercised by this job: ten require the full
368-day/731-day observational archive, and four are presence-gated checks over
raw NOAA samples. The download step requires outbound HTTPS to
`www.ncei.noaa.gov`.

---

## 6. Packaging job details

1. `npm ci && npm run build` produces `frontend/dist`.
2. `python -m pip wheel . --no-deps -w "$RUNNER_TEMP/oceanx_wheelhouse"` builds
   with **build isolation**. `pyproject.toml` declares
   `setuptools>=61.0` and `setuptools.build_meta`; do not add
   `--no-build-isolation` to work around a missing local backend.
3. `OCEANX_TEST_WHEEL` is exported and `tests/packaging` runs 11 assertions:
   - wheel contains the NOAA mask, SPA `index.html`, `migrate.py`, and the
     `oceanx-migrate` entry point;
   - installed-layout resource discovery resolves the mask and SPA;
   - a genuinely missing mask raises a clear `FileNotFoundError`;
   - the release-bundle dry run writes nothing.
4. The wheel is installed into the runner interpreter, and resource lookup plus
   `oceanx-migrate --help` run from `$RUNNER_TEMP` so the source tree cannot
   mask the installed layout.

---

## 7. Python 3.12 compatibility job

`requires-python = ">=3.12"`. The job installs the same hash-pinned
`requirements-dev.txt` on Python 3.12, installs the package, then runs:

```bash
python -m pytest \
  tests/orchestration/test_migration_policy.py \
  tests/security/test_production_hardening.py \
  tests/test_def043_packaging_docker_hygiene.py \
  tests/analysis/test_tost.py \
  -m "not real_noaa" -q --tb=short
```

This is a compatibility smoke subset, not the full regression suite; the full
`tests/security` and migration/persistence suites remain covered by their
dedicated Python 3.13 jobs. Wheel building and installed-layout assertions live
in the `packaging` job. A version bump must update `pyproject.toml`, this job,
and this document together.

---

## 8. Synthetic E2E fixtures

The default Playwright run uses deterministic data and never reads the
production research database or a multi-year NOAA cache:

1. `frontend/e2e/globalSetup.ts` invokes `scripts/seed_e2e_fixtures.py`.
2. The seeder copies the tracked official mask and writes ten synthetic OISST
   days (`2021-01-01` through `2021-01-10`) into `scratch/e2e_pw_data`.
3. A fresh SQLite database, artifact directory, and empty multisource catalog
   are created under `scratch/`.
4. `frontend/e2e/paths.ts` and `frontend/playwright.config.ts` select the
   synthetic project unless `OCEANX_E2E_REAL_FIXTURES=1`.
5. `OCEANX_PYTHON` selects the backend interpreter. The harness falls back to
   the repository `.venv`, then `python`/`python3` from `PATH`.

The synthetic project runs `oceanx.spec.ts` and `multisource.spec.ts`,
covering authentication, investigation execution, replay, reports, and the
multisource workspace.

Real-fixture specs (`phase4c_p1.spec.ts`, `multisource_auth.spec.ts`,
`workbench_evaluation.spec.ts`) require untracked production artifacts and are
opt-in. See `frontend/e2e/README.md`.

---

## 9. Browser installation

CI installs Chromium with system dependencies:

```bash
npx playwright install --with-deps chromium
```

On Windows, omit `--with-deps`:

```powershell
npx playwright install chromium
```

---

## 10. Initial-bundle budget

The frontend job parses `dist/index.html`, locates the entry `index-*.js`, and
fails when it exceeds **600 kB**. Post-split measurement is ~167 kB, leaving
headroom for incremental features while catching an accidental eager Plotly
import (~4.7 MB).

---

## 11. Local commands

### Backend

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# POSIX:   source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip install --no-deps -e .

# Full ordinary suite (real_noaa deselected by pyproject addopts)
python -m pytest tests/ -q --tb=short

# Explicit real-NOAA run (requires the documented archive)
python -m pytest tests/ -m real_noaa -q --tb=short
```

Focused suites:

```bash
python -m pytest tests/orchestration/test_test_isolation.py \
  tests/ingestion/test_oisst.py tests/preprocessing/test_masks.py -q

python -m pytest tests/orchestration/test_migration_policy.py \
  tests/orchestration/test_migration_v3_to_v6.py \
  tests/orchestration/test_persistence.py -q

python -m pytest tests/security -q
```

### Packaging

```bash
cd frontend && npm ci && npm run build && cd ..
python -m pip wheel . --no-deps -w wheelhouse
OCEANX_TEST_WHEEL="$(pwd)/wheelhouse/oceanx-0.5.0-py3-none-any.whl" \
  python -m pytest tests/packaging -q
```

PowerShell:

```powershell
python -m pip wheel . --no-deps -w wheelhouse
$env:OCEANX_TEST_WHEEL = (Resolve-Path .\wheelhouse\oceanx-0.5.0-py3-none-any.whl)
python -m pytest tests/packaging -q
```

### Frontend

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

### Synthetic E2E

```bash
cd frontend
npm ci
npm run build
npx playwright install chromium
# OCEANX_PYTHON must point at an interpreter with backend dependencies installed
OCEANX_PYTHON=python npm run test:e2e
```

PowerShell:

```powershell
cd frontend
npm ci
npm run build
npx playwright install chromium
$env:OCEANX_PYTHON = "..\.venv\Scripts\python.exe"
npm run test:e2e
```

### Real NOAA acquisition

```bash
python scripts/ingest_oisst_multiyear.py \
  --start-date 2021-01-01 --end-date 2021-01-11 \
  --limit 11 --workers 2 \
  --staging-dir data/staging --cache-dir data/cache
```

For the full archive, widen the date range. Then run the marked tests with
`-m real_noaa`. Do not commit downloaded NetCDF files.

---

## 12. Environmental prerequisites and limitations

- Python 3.12+ and Node 24.12.0 (matching CI); npm 11.x.
- Outbound HTTPS to PyPI, npm, Playwright CDN, and `www.ncei.noaa.gov`.
- The packaging job needs a prebuilt `frontend/dist`; the wheel embeds it.
- Docker image build and launch are **not** part of CI.
- Playwright E2E is opt-in and needs a browser download plus a live backend.
- Ten `real_noaa` tests need the full observational archive and are not run by
  the minimal CI subset.
- `pip-audit` / `npm audit` are advisory and never gate a merge.
- Do not use `--no-build-isolation` to bypass missing build dependencies; the
  declared backend must be installed by the build frontend.
