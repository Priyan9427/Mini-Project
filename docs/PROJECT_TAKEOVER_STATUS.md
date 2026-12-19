# OceanX — Project Takeover Status

Persistent engineering handover log. Update it as work proceeds so a later
session can resume without repeating the audit. Last updated: 2026-12-19.

## 0b. Session update (2026-12-19)

Branch is now at `dde5592` (45 commits ahead of `origin/main`). Full backlog
audit completed. See `docs/IMPLEMENTATION_TRACKER.md` for detailed status of
all 15 items. Summary:

- AUD-01 to AUD-08: all complete. AUD-08 fixed a documentation inconsistency
  (`source_composition` was labeled SCHEMA_ONLY in frontend education files and
  docs but is PARTIALLY_IMPLEMENTED in code — corrected across 9 files).
- DEC-01 (D7): complete. DEC-02 (Case C): complete, documented limitation.
- DEC-03 (depth), DEC-04 (composition): blocked by data gaps (unchanged).
- DEC-05 (DB migration), DEC-06 (push/PR): blocked, awaiting owner authorization.
- DEC-07 (Model B default): blocked by SDR-015 governance decision.
- Frontend: 201/201 tests pass. Backend test run in progress.

---

## 0a. Scientific decisions (2026-12-18)

`docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md` records SDR-010 to SDR-012. Where this
log differs, those records win.

- **SDR-010.** The reported provisional RSI is `0.5995581764290283`, the mean of
  the four specified scores. `0.5959143907173985` is withdrawn: no computation
  produces it. For these four alternatives the RSI cannot exceed about 0.60 with
  five years of data, so the value is not evidence of moderate stability. This
  settles decision 4 in §7.
- **SDR-011.** The `±0.010 °C/yr` margin has no derivation and is exploratory.
  The labels (3 stable, 18 inconclusive, 1 unsupported) are the same for every
  margin from 0.001 to 0.020 °C/yr.
- **SDR-012.** The primary trend estimate is `+0.0575 °C/yr` (annual and
  semiannual cycles). The annual-only `+0.0807 °C/yr`, which the app's default
  `model_a` run still shows, is biased upward by about 0.023. The trend is not
  established as different from zero; p values are not evidence of warming.
- Unchanged: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`,
  `SCIENTIFICALLY_VALIDATED = 0`, RSI provisional.

## 0. Current status update (2026-12-17)

This section supersedes the 2026-12-09 status where they differ. Sections 1–9
below are retained as the historical handover record; their findings were true
at that date and are not rewritten.

| Item | Current state |
|---|---|
| Branch / HEAD | `reconcile/local-improvements` at `c6663be` (2026-12-18 engineering session; 39 commits ahead of `origin/main`) |
| Representation dimensions | **5 of 7** fully executable (`spatial_resolution`, `temporal_resolution`, `sampling_density`, `temporal_window`, `spatial_subdomain`); `depth_regime` is `PARTIALLY_IMPLEMENTED` (comparison engine + API endpoint, data-insufficient); `source_composition` is `PARTIALLY_IMPLEMENTED` (composition pipeline + independence checks + API endpoints, data-insufficient and OISST/ARGO non-independent) |
| `temporal_window` execution | D7 fix: bootstrap block length is now cadence-aware — independent Politis-White on seasonal alternative instead of observation-count scaling. Seasonal selections (JJAS, DJF, MAM, OND) added to Configure Experiment view and workbench. |
| Depth evidence | `analysis/depth_comparison.py` added: comparison engine for same-source multi-depth comparison. API route `/sources/depth/feasibility`. Returns `UNSUPPORTED_INSUFFICIENT_DATA` (ARGO 30 days vs 365.25 required). |
| Source-composition evidence | `multisource/composition_pipeline.py` added: independence checks, feasibility assessments. OISST+ARGO non-independence guard. API routes `/sources/composition/status` and `/composition/assess`. Returns `UNSUPPORTED_NOT_INDEPENDENT` or `UNSUPPORTED_INSUFFICIENT_DATA`. |
| Engineering defects fixed | D7 (bootstrap block size), SDR-013 Case C (interaction detection added), ATT-GAP (attribution extended to all 7 dimensions), COMB-DIM (graceful multi-dimension handling), D9-SRC (blank output_config_id fixed), SIG-LOSS (delta-based guard), MODEL-B-UI (radio button in Configure Experiment view), PROD-DB (migration plan at `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`) |
| Production DB / Docker | Production DB at schema v6; code requires v7. Migration plan in `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`. Migration NOT applied; requires explicit authorization. Docker unavailable on this host. |
| New documentation | `docs/DATABASE_STRUCTURE.md`, `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`, updated `docs/ARCHITECTURE.md`, updated `docs/FINAL_SPRINT/SEVEN_DIMENSION_STATUS.md` |

The genuine sweep records baseline `40×40×1,826` trend `+0.08073837867954167
°C/yr`; spatial 0.50°/1.00°, sampling 0.50 and the nested 6–14°N/82–88°E
subdomain are `STABLE`; weekly, monthly, JJAS and 2022-window comparisons are
`INCONCLUSIVE`; RSI final/raw `0.5802624429625265`. Governance remains
`INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`.

## 1. Repository state (verified 2026-12-09)

| Ref | SHA | Notes |
|---|---|---|
| local `main` | `3f73ead8ccd8bd73e3efbc02b17246c3b6cd6f84` | "Initial public release", 2026-12-05 21:33 |
| `origin/main` = `origin/ci-fixes` | `07991412fe0e9495734db8d8e9d0319315569f30` | "Finalize OceanX public release", 2026-12-08 |
| `reconcile/local-improvements` | based on `0799141` | worktree `C:/Users/admin/Desktop/Mini-Project-reconciliation`; this branch |

**Ancestry finding.** Local `main` and `origin/main` have no common ancestor, but
local `3f73ead` has the **identical tree** (`a7a0a51…`) to remote `506cca3`, the
remote root commit made 11 minutes later. Local `main` therefore holds no unique
work. It is the pre-fix snapshot. The remote's five later commits are the real
evolution: dataset-assembly and harmonic fixes, NetCDF serialization, CI repair,
repository cleanup, and finalization. Earlier notes saying "local deleted test X"
read the diff in the wrong direction: the remote *added* those files later.

**Backups (non-destructive, nothing deleted or rewritten):**
- branch `backup/local-main-pre-reconciliation` → `3f73ead` (from a prior session)
- branch `backup/origin-main-0799141` → `0799141`
- tags `backup-local-main-3f73ead-20261209`, `backup-origin-main-0799141-20261209`

**Material removed by remote commit `083c997` ("Clean repository").** 93 files:
`submission/` (academic deliverables), `docs/decisions/`, `docs/operations/`,
`docs/project/`, `docs/research/` (incl. TASK07 validation report), 28 research
scripts, Phase 4C/7 reports. The repository owner deliberately removed them for
the public release. All remain recoverable from `3f73ead` and the backup refs.
Whether to restore any of them needs an owner decision (see §6).

Untracked stray file in the main worktree:
`how -s --format=LOCAL… -T HEAD` (14 KB). It is the output of a mistyped
`git show` command. It was left untouched. Safe to delete manually.

## 2. Source documents

The five academic documents named in the handover (`OceanX(1).pdf`, Review 1
report `.docx`, `Executive Summary.docx`, `Prior Work…docx`, Review 1 `.pptx`)
are **not available**: they are not on disk under `C:/Users/admin`, and the
Google Drive search returned only other teams' files. In-repo proxies were used:
`README.md`, `docs/*.md`, and, from history, `submission/*.md`.

## 3. Environment and capabilities

| Capability | Status |
|---|---|
| Repository and filesystem | Available, verified |
| Terminal (bash/PowerShell) | Available |
| Python 3.13.12 (`Mini-Project/.venv`) | Available. Imports resolve to the worktree when run from it |
| Node 24.12.0 / npm | Available. Matches the CI pin |
| Docker | **Not installed.** Docker build and container checks are blocked |
| `gh` CLI | **Not installed** |
| GitHub MCP | **Failed to connect** (bad Authorization header). Remote state was verified with `git fetch` instead |
| Google Drive connector | Connected. Academic documents not found there |
| Full NOAA OISST archive | **Present locally**: 1,826 files, 2021-01-01 → 2025-12-31, ~115 MB |
| Production DB `data/oceanx_experiments.db` | Present, schema **v3** (code expects v6) |

## 4. Verified scientific state (independently recomputed)

| Item | Result | How verified |
|---|---|---|
| Dataset checksums | 1826/1826 SHA-256 match the tracked manifest, 0 orphans | Hashed every file |
| Sensitivity counts | 22 experiments: 3 STABLE, 18 INCONCLUSIVE, 0 UNSTABLE, 0 reversal, 1 PHYSICALLY_UNSUPPORTED | `docs/evidence/sensitivity_results.json` |
| Calibration holdout | MA(1) θ=+0.40: 60/3982 = 1.5068%; Wilson 95% [1.172%, 1.935%] > 1.5% ceiling | Recomputed Wilson interval |
| Four-score RSI mean | 0.5995581764290283 | Recomputed from evidence. Reported provisional RSI since SDR-010 (2026-12-18) |
| Canonical RSI (as of 2026-12-09) | 0.5959143907173985. **Not reproducible** from committed evidence | Already disclosed in `docs/SCIENTIFIC_VALIDATION.md` §2.2. **Withdrawn by SDR-010** (2026-12-18): no traceable origin |
| Governance | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, 4/7 dimensions | Unchanged. No new evidence justifies a change |

**Terminology conflict.** The removed `docs/research/OCEANX_TASK07_FINAL_SCIENTIFIC_VALIDATION.md`
concludes `PARTIALLY VALIDATED`. That is an auditor verdict outside the canonical
vocabulary. The canonical classification remains `INCONCLUSIVE`. The removed
`submission/` deliverables report RSI `0.599558` (the reproducible mean) while
canonical governance holds `0.5959…`. That needs an academic decision (§6).
*Resolved 2026-12-18 by SDR-010: `0.5995581764290283` is the reported value and
`0.5959…` is withdrawn.*

**DB schema drift (verified).** On-disk v3 vs code v6. Integrity `ok`. 286
experiments, **0 replay verifications**. `oceanx-migrate` v3→v6 was run on a
**scratch copy only**: it took a durable SHA-256 backup, integrity was `ok`, there
were 0 FK violations, all 8 tables kept identical row counts, and it added 6 new
tables. The production DB was not modified.

## 5. Fixes on this branch

### F1 (P0): Unprotected native NetCDF I/O in concurrent paths

Representations run in `investigation_engine`'s `ThreadPoolExecutor` and in
background orchestration threads, so these unlocked calls could race and crash
HDF5 (the same failure class as CI exit 139):
- `orchestration/runner.py`: two artifact `to_netcdf` writes. Fixed with a `_write_netcdf_locked` helper.
- `api/services/multisource_service.py:442`: `netCDF4.Dataset` read.
- `ingestion/argo.py:276`, `ingestion/rama.py:261`: `xr.open_dataset` parse.
- `multisource/experiment.py:102`: `load_oisst_days`.
- `scripts/ingest_oisst_multiyear.py`: the private `_NETCDF_IO_LOCK` was replaced by the shared lock (a prior session's uncommitted work, now verified).
- `ingestion/cache.py` `open_dataset`: returned a **lazy** dataset, so later `.values`/`.load()` did native reads outside the lock. It now loads into memory under the lock and closes the file.

Regression tests are in `tests/orchestration/test_netcdf_lock_coverage.py`:
- a static AST guard over `oceanx/` and `scripts/`, with a self-test and an allowlist audit;
- a behavioral check that the lock is held in `load_oisst_days`;
- a check that the cache returns in-memory data;
- a check that each module uses the shared lock.

`tests/orchestration/test_ingest_netcdf_serialization.py` also gained a
write-serialization assertion. The tests were written RED first, then turned
GREEN. `docs/ARCHITECTURE.md` §4.1 now documents the invariant.

### F2 (P0): Artifact-id collision silently destroyed artifact metadata (observed in production data)

`runner._save_artifact` built `art_{rep_id}_{type}_{sha8}`. Rep ids are the
generic `REP_0..REP_n`, and deterministic artifacts (the regional time-series
JSON) are byte-identical across experiments with the same domain and period.
`result_artifacts` keys on `artifact_id` alone and was written with
`INSERT OR REPLACE`, so a later experiment, in any tenant, took over the earlier
experiment's row. The earlier experiment then lost the artifact from its listing,
and its download returned 404.
- Fix: ids are now `art_{experiment_id}_…`. Persistence refuses to re-point an existing id at another experiment, and same-experiment re-saves remain idempotent. The upsert's `DO UPDATE … WHERE` only touches rows the same experiment owns, and a save that changes no row raises. That closes the gap between the owner pre-check and the write.
- Tests: `tests/orchestration/test_artifact_identity_isolation.py`, cross-tenant and same-tenant (RED, then GREEN), plus a raced-owner-check case.
- **Production impact, measured on a DB copy:** 874 time-series artifacts across 176 experiments lost their metadata. Each has positive collision evidence: the legacy id is held by another experiment. The files are intact on disk. 485 further unregistered files belong to FAILED runs; those were deliberately never registered and are not losses.
- Recovery tool: `scripts/repair_orphaned_artifacts.py`. It is read-only by default and restores only evidenced collision victims (`--apply`).
- Tests: `tests/orchestration/test_repair_orphaned_artifacts.py`.
- Rehearsed on scratch copies: 874 restored, 0 remaining, integrity ok, 0 FK violations. **Not applied to the production DB.**

### F3 (P1): Season selection in the research workbench always failed (HTTP 422)

The workbench sent `seasonal_selections: ["JJAS"]`. The backend contract is
`List[List[int|str]]` (one inner list per alternative), so any ticked season
broke "Generate & Validate". The client type now mirrors the backend, and the
view sends `[["JJAS"], ["DJF"]]`.
- Tests: the frontend workbench test asserts the payload (RED, then GREEN); `tests/orchestration/test_generation_protocol_contract.py` pins the backend side.

### F4 (P1): Registered experiments silently ignored temporal windows and seasons (false STABLE)

`ExperimentRunner` never applies `temporal_windows`/`seasonal_selections`. A
seasonal alternative submitted via `POST /api/v1/evidence/experiments` was
accepted (202) and labelled `temporal_window`, but it was computed on the full
record. That is the baseline compared against itself, a trivially STABLE result.
The production DB copy holds no `temporal_window` comparisons, so no stored
result is affected. The fix fails closed: `UnsupportedOnExperimentPathError`
returns 422 on the evidence route (and 400 via `/experiments`), and points to
controlled investigations, whose materializer does apply windows.
- Test: `tests/orchestration/test_registered_experiment_window_guard.py` (RED, then GREEN).

### F5 (P2/P3): Security hardening (former O7, O8, O9)

- **O7, rate limits.** These POST routes are now classed as expensive:
  - `/evidence/experiments`
  - `/representations/generate`
  - transformation replay
  - investigation replay/resume

  The dead `^…/transformations$` pattern was removed. A drift guard enumerates the OpenAPI routes, including their methods, and fails if any expensive pattern matches no real POST route.
- **O8, local source paths.**
  - Caller-supplied paths are screened for UNC and device prefixes before anything resolves them, so no outbound SMB lookup happens (`MultisourceService._local_allowed_roots_for_tenant`).
  - The allowlist is checked lexically before `resolve()`. An out-of-root path gets the same 422 whether or not it exists, which removes the existence oracle.
  - After resolution, the target must still carry a NetCDF extension, so a `.nc` link pointing at a database file is refused.
  - Server-generated download paths, which have no roots, are not UNC-screened, so a sources dir on a network share keeps working.
- **O9, development keys.** `key-tenant-auditor`, `key-revoked-sample` and `dev-key-replace-me` were added to the production blocklist. A test asserts that every dev-default key is on that list.
- **Tests:**
  - `tests/security/test_local_source_path_hardening.py`
  - additions to `test_production_hardening.py`
  - additions to `test_dataset_auth_and_rate_limits.py`

An independent review of F1–F5 found four issues, all fixed and tested here:
1. A blanket UNC rejection would have broken server-configured share paths.
2. The extension check now runs on the resolved target as well.
3. The upsert no-op race described under F2.
4. A WAL-vacuous "database unchanged" assertion in the repair-tool test. It now compares rows.

## 6. Open findings (verified, not yet fixed)

| ID | Pri | Finding | Why deferred |
|---|---|---|---|
| O1 | P2 | `transformation_records` keys on a global `transformation_id`, built from config content only, and inserts with `ON CONFLICT DO NOTHING`. A second tenant running identical configs never gets its provenance record, so it sees 404 and cannot replay. | **Fixed in code (`persistence.py:1181`): v7 schema uses composite key `(tenant_id, transformation_id)`.** Worktree DB is v7. Production DB is at v6 — fix becomes effective after authorized migration (v6→v7). No data is corrupted; single-tenant deployments are unaffected. |
| O2 | P1 | Investigation path: subdomain candidates are labelled `dimension_role="spatial_resolution"` (`protocol.py:377`), so the validator rejects every one as NOT_COMPARABLE (`validator.py:944`). | **Fixed (prior session).** `protocol.py:428` now assigns `dimension_role="spatial_subdomain"` for bbox changes. |
| O3 | P1 | The stability-profile normalizer marks any bbox change `INELIGIBLE_DOMAIN` (`normalizer.py:150`), which makes `overall_finding_status=UNAVAILABLE`. This contradicts the validator's explicit `spatial_subdomain` dimension. | **Fixed (prior session).** `normalizer.py:345–352` now passes `NESTED_SUBDOMAIN` changes when `dimension_role='spatial_subdomain'`; only changes without that label are blocked. `KNOWN_LIMITATIONS.md §3.3` notes nested subdomains are a different estimand. |
| O4 | P1 | Data-source inclusion/removal and observation subsets are not executable. LOO configs have no production caller, and composition changes are always NOT_COMPARABLE. | A feature gap, not a defect. `source_composition` is `PARTIALLY_IMPLEMENTED` (composition pipeline and feasibility API operational), but no comparison executes end-to-end; LOO and composition TOST are not supported. This is documented in `KNOWN_LIMITATIONS.md` and `SEVEN_DIMENSION_STATUS.md`. |
| O5 | P2 | The directional-reversal check ignores standard errors (`stability.py:394-401`), so a fixed 0.002 °C/yr floor stands in for "statistically distinguishable". No test produces a reversal through a gridded investigation or experiment run. | **Fixed (commit `9185ecc`).** `check_directional_reversal` now uses `max(noise_floor, 1.96 × SE_base)` and `max(noise_floor, 1.96 × SE_alt)` for both estimates. Missing/invalid SE never confirms a reversal. Comment at `stability.py:413` records the fix. |
| O6 | P2 | UNSUPPORTED runs are reported as INCONCLUSIVE in dimension ratings (`profile.py:125`), which collapses two required outcomes. | **Fixed (commit `9185ecc`).** `profile.py` separates UNSUPPORTED comparisons before computing ratings: dimension rating is `"UNSUPPORTED"` when all comparisons were UNSUPPORTED (`profile.py:141`), and `overall_status = "UNSUPPORTED"` is a distinct value (`profile.py:261`). `KNOWN_LIMITATIONS.md §3.6` reflects this. |
| O7 | P2 | Rate-limit list misses costly POSTs: `/evidence/experiments`, `/representations/generate`, transformation replay, and investigation replay/resume. The `^…/transformations$` pattern matches no POST route. | **Fixed: F5.** |
| O8 | P2 | `validate_local_source_path` resolves and checks existence before the allowlist. That gives an existence oracle (500 vs 422), and on Windows a UNC path triggers an outbound SMB resolve. | **Fixed: F5.** |
| O9 | P3 | `KNOWN_DEVELOPMENT_API_KEYS` omits `key-tenant-auditor`, `key-revoked-sample`, and the `.env.example` key `dev-key-replace-me`. | **Fixed: F5.** |
| O10 | P3 | Copying `.env.example` to `.env` makes docker compose run with `OCEANX_ENV=development`, which bypasses the production guard. | Docker is unavailable here, so this cannot be verified. `docker-compose.yml` hardcodes `OCEANX_ENV=production`/`OCEANX_DEV_MODE=0` in the base compose file, mitigating this. |
| O11 | P2 | Dimension capability sources disagree: `dimensions.py:165` (dead code), `dataset_service.py:724`, and the docs. Against the handover's seven dimensions, only 3 are fully executable on the investigation path. On the experiment path, 4 (adding subdomain) work. | **Resolved by AUD-08 (2026-12-19):** `source_composition` corrected from SCHEMA_ONLY to PARTIALLY_IMPLEMENTED in all frontend education/glossary sources. `KNOWN_LIMITATIONS.md` and `SEVEN_DIMENSION_STATUS.md` are consistent. |
| O12 | P3 | `MultisourceView` gated on auth while banner said "Public multisource catalog … visible". | **Fixed (prior session).** `MultisourceView.tsx:352` now reads: "This build exposes no public catalogue endpoint, so nothing about private datasets is implied or shown while signed out." |

## 7. Decisions needed from the owner

1. **Restore removed academic material?** (`submission/`, `docs/decisions/`, TASK07 report.) Recommendation: keep it out of the public branch. If restored, `submission/` must first be aligned with canonical governance (RSI value, `INCONCLUSIVE`).
2. **Migrate the production DB v3→v6?** It was verified safe on a copy. The tool takes its own backup.
3. **Run `scripts/repair_orphaned_artifacts.py --apply` on the production DB** (after #2 and a backup) to restore 874 artifact records.
4. **Canonical RSI 0.5959 vs reproducible 0.5996.** Resolving this needs a scientific decision record. It must not be fixed by editing evidence. **Resolved 2026-12-18 by SDR-010:** 0.5996 is reported; 0.5959 is withdrawn.
5. **Subdomain eligibility (O3), reversal SE test (O5), UNSUPPORTED reporting (O6).** These are scientific-method decisions.
6. **Push** `reconcile/local-improvements` and open a PR to `main`.

## 8. Test log

See §9. Each command was run from the reconciliation worktree with
`OCEANX_DEV_MODE=1 OCEANX_ENFORCE_TEST_ISOLATION=1`.

## 9. Commands and outcomes

| Command | Outcome |
|---|---|
| `npm ci && npm run lint && npm run typecheck` | clean |
| `npm run test` (vitest) | 8 files, 78/78 passed |
| `npm run build` + CI bundle budget | passed. Entry chunk 163.5 kB (budget 600 kB) |
| `pytest tests/orchestration/test_netcdf_lock_coverage.py …serialization.py tests/ingestion tests/preprocessing` | all passed, 1 skipped (symlink creation not permitted on Windows) |
| `oceanx-migrate --dry-run` / migrate on scratch DB copy | v3→v6 MIGRATED, integrity ok |
| Baseline (pre-change) `pytest tests/ -m "not real_noaa"` | exit 0. 4 environment skips: symlink, real 2024 archive absent, wheel toolchain, production DB absent |
| After F1–F4, with data copied into the worktree: `pytest tests/ -m "not real_noaa"` | **1264 passed**, 2 skipped (symlink, wheel toolchain), 0 failed |
| Same tree: `pytest tests/ -m real_noaa` on the full 2021–2025 archive | **17/17 passed** |
| After O7–O9: `pytest tests/security` | 126 passed, 1 skipped (symlink) |
| Multisource and ingestion subset after O8 | 112 passed, 2 skipped (symlink) |
| After the review fixes: every test file touching multisource, local paths or artifact persistence (30 files, `-m "not real_noaa"`) | **239 passed**, 2 skipped (symlink), 3 deselected (real_noaa) |
| Final tree (F1–F5, before the four review fixes): `pytest tests/ -m "not real_noaa"` | **1284 passed**, 3 skipped (2 symlink, 1 wheel toolchain), 0 failed, exit 0 |
| Same run: `pytest tests/ -m real_noaa` (full 2021–2025 archive) | **17/17 passed**, exit 0 |
| `tests/api/test_backend_completion.py` | Failed once while the full suite was saturating CPU, then passed 3 separate runs. Treated as timing-sensitive, not a regression |
| Independent baseline recomputation from the 1,826 raw files (`assemble_multi_year_dataset` → `compute_regional_sst_series` → `fit_harmonic_regression_with_hac`) | trend `0.08073837867954167` °C/yr: bit-identical to committed evidence, and `1.05e-15` from canonical. HAC SE 0.025396, p 0.001502, R² 0.4406. This is the annual-only model; since SDR-012 the primary estimate is +0.0575 °C/yr and the trend is not established as different from zero |
| Playwright synthetic (`npm run test:e2e`) | **2/2 passed**, including the full Phase 4A workflow from dataset to replay |
| Playwright real fixtures (`npm run test:e2e:real`, worktree data copies) | 6/7 passed. The failure is pre-existing finding O12 |
| `scripts/repair_orphaned_artifacts.py`: dry run on the real tree, apply on scratch copies | 874 victims in 176 experiments, 0 unexplained, 485 aborted-run files excluded. Apply: 874 restored, 0 remaining, integrity ok |

**Not run (environment):**
- Docker build and container health checks: Docker is not installed.
- Wheel packaging test: setuptools build backend unavailable in the venv. CI covers it.
- Symlink-escape tests: this Windows account cannot create symlinks. They run on Linux CI.
- `pip-audit` / `npm audit`: not run, to avoid network-dependent advisory calls without need. CI has an advisory job.

**O12 (P3, pre-existing).** `MultisourceView` gates the public `/sources/catalog`
query on authentication (`enabled: isAuthenticated`), but the banner says
"Public multisource catalog … visible". The unit test `frontend.test.tsx:1959`
asserts the catalog is *not* fetched when unauthenticated, while the opt-in E2E
`multisource_auth.spec.ts:227` expects it to render. The tests contradict each
other, and the behaviour has been unchanged since the initial release. A product
decision is needed: either drop the gate (the endpoint is public, static data)
or fix the banner text and the E2E.
