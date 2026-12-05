# CI Verification Guide

Workflow: `.github/workflows/ci.yml`

The pipeline is designed so heavyweight suites never run concurrently on the same
runner budget, and every database is a throwaway under `$RUNNER_TEMP`.

---

## 1. Jobs

| Job | Depends on | Purpose | Blocking |
|---|---|---|---|
| `backend` | — | complete `pytest tests/` suite | yes |
| `migrations` | `backend` | migration policy/CLI, v3→v6 upgrade, persistence, data integrity, tenant cache, NetCDF cache | yes |
| `security` | `backend` | `tests/security`, API endpoints, P1 remediation | yes |
| `packaging` | `backend` | SPA build → wheel build → wheel asset assertions → installed-layout resource lookup → `oceanx-migrate --help` | yes |
| `frontend` | — | oxlint, `tsc -b`, Vitest, production build, initial-bundle budget | yes |
| `frontend-e2e` | — | Playwright Chromium suite | opt-in (`workflow_dispatch`) |
| `dependency-audit` | — | `pip-audit` + `npm audit` | advisory (`continue-on-error`) |

`migrations`, `security`, and `packaging` declare `needs: backend`, which
serializes them behind the full suite rather than running three Python suites at
once. The frontend uses Node and does not contend with the Python jobs.

---

## 2. Isolation guarantees

- `OCEANX_DEV_MODE=1` and `OCEANX_ENFORCE_TEST_ISOLATION=1` are set at workflow
  level.
- `tests/conftest.py` rewrites `OCEANX_DB_PATH` / `OCEANX_ARTIFACT_DIR` into
  pytest-managed temporary directories and refuses paths that resolve to
  `data/oceanx_experiments.db` or `data/artifacts`.
- Every suite passes `--basetemp="$RUNNER_TEMP/..."` so no test writes into the
  checkout.

CI never opens the production database.

---

## 3. Packaging job details

1. `npm ci && npm run build` produces `frontend/dist`.
2. `python -m pip wheel . --no-deps -w $RUNNER_TEMP/oceanx_wheelhouse` builds with
   build isolation, so `setuptools` comes from the isolated environment.
3. `OCEANX_TEST_WHEEL` is exported and `tests/packaging` runs:
   - wheel contains the NOAA mask, the SPA `index.html`, `migrate.py`, and the
     `oceanx-migrate` entry point;
   - installed-layout resource discovery resolves both the mask and the SPA;
   - a missing mask raises a clear `FileNotFoundError`;
   - the release-bundle dry run writes nothing.
4. The wheel is installed into the runner interpreter, and resource lookup plus
   `oceanx-migrate --help` are executed from `$RUNNER_TEMP` so the source tree
   cannot mask the installed layout.

---

## 4. Initial-bundle budget

The frontend job parses `dist/index.html`, locates the entry `index-*.js`, and
fails when it exceeds **600 kB**. Post-split measurement is ~167 kB, leaving head
room for incremental features while catching an accidental eager Plotly import
(~4.7 MB).

---

## 5. Local equivalents

```bash
# Backend full suite
python -m pytest tests/ -q

# Focused migration suite
python -m pytest tests/orchestration/test_migration_policy.py \
  tests/orchestration/test_migration_v3_to_v6.py -q

# Packaging (prebuilt wheel)
OCEANX_TEST_WHEEL=<wheel> python -m pytest tests/packaging -q

# Frontend
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build

# E2E (opt-in)
npm --prefix frontend run test:e2e
```

---

## 6. Known limitations

- Docker image build/launch is **not** part of CI; add a self-hosted Docker job
  once a runner with Docker is available.
- Playwright E2E is opt-in because it needs a live backend plus browser download.
- `pip-audit` / `npm audit` are advisory by design and never gate a merge.
