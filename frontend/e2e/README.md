# Browser end-to-end tests

Playwright drives the built SPA against a live FastAPI backend on
`http://127.0.0.1:8019`.

## Ordinary synthetic workflow (default)

The default suite seeds deterministic fixtures into `scratch/`:

- ten synthetic OISST days (2021-01-01 through 2021-01-10) aligned to the
  tracked official NOAA land-sea mask;
- a fresh isolated research database and artifact directory;
- an empty isolated multisource catalog.

No untracked developer database, cache, or production record is read. Run:

```bash
cd frontend
npm ci
npm run build
npx playwright install chromium
npm run test:e2e
```

`OCEANX_PYTHON` selects the backend interpreter. When it is unset, the harness
uses the repository `.venv` if present, otherwise `python`/`python3` from PATH.
On GitHub Actions the workflow installs the Python package and sets
`OCEANX_PYTHON=python`.

The synthetic project runs `oceanx.spec.ts` and `multisource.spec.ts`.

## Real-fixture workflow (opt-in)

`phase4c_p1.spec.ts`, `multisource_auth.spec.ts`, and
`workbench_evaluation.spec.ts` assert exact values from the untracked production
5-year research database, multisource catalog, and a 2023-2024 NOAA cache. Those
artifacts are intentionally not published in the repository, so these specs are
excluded from the default project.

To run them, provide the following locally:

- `data/oceanx_experiments.db` containing
  `exp_noaa_oisst_20210101_20251231`;
- `data/artifacts/tenant_alpha/exp_noaa_oisst_20210101_20251231/`;
- `data/sources/multisource_catalog.db` and `data/sources/records/`;
- the genuine cached NOAA days required by `workbench_evaluation.spec.ts`
  (2023-01-01 through 2024-12-31).

Then run:

```bash
cd frontend
npm run build
npx playwright install chromium
npm run test:e2e:real
```

The harness copies the production databases into `scratch/` through read-only
SQLite access and points the API at the repository `data/` cache for genuine
observations. It never writes to the production DB, artifacts, or catalog.
