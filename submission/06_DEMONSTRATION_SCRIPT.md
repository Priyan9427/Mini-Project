# 06 — LIVE DEMONSTRATION SCRIPT

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**

**Document ID:** `SUB-06-DEMONSTRATION`
**Version:** 1.0.0
**Date:** 2026-12-02
**Duration:** 12–15 minutes (12 steps)
**Audience:** mini-project evaluation panel

---

## 0. Non-negotiable conditions

| # | Condition | Why |
|---|---|---|
| 1 | **Controlled test environment only.** Every `OCEANX_*` path points at a scratch directory, never at `data/`. | `DEF-041` is only partially remediated; some paths can still resolve `OCEANX_DATA_DIR` to the production `data/` tree. |
| 2 | **Never modify, delete, migrate or vacuum** `data/oceanx_experiments.db`. Open it read-only if you need to inspect it. | The archive is evidence. `*.db-wal` / `*.db-shm` hold committed data. |
| 3 | **Never print an API key** on screen, in a terminal, or in a screenshot. Type it into the modal's masked field. | Secret hygiene. |
| 4 | **Every number shown live must be the system's own output.** If a step fails, say it failed and move on. Never narrate an expected value as if it were observed. | The demonstration must not contradict `08_CLAIMS_TO_EVIDENCE_MATRIX.md`. |
| 5 | **Replay will very likely report `NOT_RUN`.** That is the correct, honest outcome for this archive. Do not attempt to "make it pass". | `replay_verifications` contains 0 rows. |

### 0.1 Pre-flight checklist (run 30 minutes before)

- [ ] Directories prepared — **mutable state isolated, read-only inputs shared**:

```powershell
$DemoRoot = Join-Path $env:TEMP "oceanx_demo"
New-Item -ItemType Directory -Force -Path $DemoRoot, "$DemoRoot\artifacts" | Out-Null

# MUTABLE state -> scratch (protects the archive)
$env:OCEANX_DB_PATH      = "$DemoRoot\demo.db"
$env:OCEANX_ARTIFACT_DIR = "$DemoRoot\artifacts"

# READ-ONLY inputs -> the real cache and sources (the engine only reads them)
$env:OCEANX_CACHE_DIR    = (Resolve-Path .\data\cache).Path
$env:OCEANX_SOURCES_DIR  = (Resolve-Path .\data\sources).Path
```

- [ ] **Confirm the two mutable paths are not inside `.\data\`:**

```powershell
$env:OCEANX_DB_PATH; $env:OCEANX_ARTIFACT_DIR
```

  Both must print a path under `$env:TEMP`. If either shows `...\Mini-Project\data\`, stop and fix it — the archive is at risk.

- [ ] **Do not run ingestion during the demo.** `scripts/ingest_*.py` writes into the cache you just pointed at. Ingestion is a pre-demo step, never a live one.
- [ ] If you would rather use a fully isolated cache, copy `cache_manifest.json` and the `cache/` directory into `$DemoRoot\data\` and point `OCEANX_CACHE_DIR` there. This costs ~105 MB and removes all residual write risk (`DEF-041`).
- [ ] Backend starts without an auth error (see step 2).
- [ ] Frontend builds and loads (`npm --prefix frontend run dev`).
- [ ] Browser zoom at 100%; window at least 1440 × 900.
- [ ] Screenshot tool ready (Snipping Tool / Win+Shift+S), saving into `demo_evidence/stepNN_*.png`.
- [ ] The three figures from `submission/figures/` open in a second window as fallback.
- [ ] Close every unrelated window. The panel sees the whole screen.

### 0.2 Start commands

```powershell
# Backend (isolated env vars already set in this shell)
.\.venv\Scripts\python.exe -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000

# Frontend (second terminal)
npm --prefix frontend run dev
```

The SPA is served at the Vite dev URL (default `http://localhost:5173`) and calls `http://127.0.0.1:8000/api/v1`.

### 0.3 Opening statement (20 seconds)

> "This is a research prototype, not a production system. It analyses one satellite record — the Bay of Bengal, 2021 to 2025 — and asks whether the warming trend it finds survives a change of spatial and temporal representation. Everything you see is computed in Python; the browser only renders. I will show you the pipeline end to end, and I will show you two places where it deliberately refuses to give an answer."

### 0.4 Mapping to the in-app Demonstration Stepper

The UI ships a 13-stage stepper (`frontend/src/components/demonstrationStages.ts`). This script has **12 steps**, matching the evaluation brief. They are not identical splits; use this map if the panel follows the on-screen stepper.

| Script step | Closest stepper stage(s) |
|---|---|
| 1 Open app | 1 Framing |
| 2 Authenticate | 1 (no auth stage in the stepper) |
| 3 Dataset discovery | 2 Domain, 3 NetCDF archive, 10–11 Multisource |
| 4 Configure | 5 Alternatives |
| 5 Baseline execution | 4 Baseline formulation |
| 6 Result inspection | 6 Re-estimation matrix |
| 7 Representation variation | 5–6 |
| 8 Stability comparison | 7 TOST |
| 9 RSI and attribution | 8 RSI, 9 Attribution |
| 10 Provenance | 13 Provenance |
| 11 Replay | 13 Replay |
| 12 Limitations | 12 Interpretation |

> The stepper's stage-13 copy advertises a replay parity target of `< 1e-12`. That is the **design intent**. The archived ledger contains **0 rows**, so the live result is `NOT_RUN`. Say so; do not let the UI copy imply a completed verification.

---

## Step 1 — Open the application

| Field | Detail |
|---|---|
| **User action** | Open `http://localhost:5173` in the browser. |
| **Expected screen** | Dark-themed shell. Top navigation with 14 tabs (Dashboard, Dataset, Sources, Experiments, Configure, Monitor, Representations, Stability, Attribution, Interpretation, Provenance, Reports, Workbench, Evaluation). A **Demonstration Stepper** strip ("STEP 1 OF 13"). Footer reads *"OceanX • Representation-Aware Finding Stability Analysis • Bay of Bengal Pilot (5°N–15°N, 80°E–90°E)"*. |
| **Expected result** | Dashboard renders. Health indicator turns green. If not authenticated, an amber notice invites you to configure authentication. No experiment data is rendered yet. |
| **API / backend** | `GET /api/v1/health` (public, polled every 15 s by the app). |
| **Evidence to capture** | `step01_dashboard.png` — full window, showing the footer and the health indicator. |
| **Recovery** | Health red or request error → backend is not running or the port differs. Check the uvicorn terminal; confirm `127.0.0.1:8000`. If the SPA is blank, check the browser console for a Vite/TS error and rebuild (`npm --prefix frontend run build`). |

**Say:** "The tabs are the researcher workflow, not a marketing site. Each one is a stage of the same experiment."

---

## Step 2 — Authenticate

| Field | Detail |
|---|---|
| **User action** | Click **Configure Auth** (or the key icon in the navigation). Enter the tenant ID and API key in the modal. Submit. |
| **Expected screen** | `AuthSessionModal`. Masked key field. On success the amber banner disappears and authenticated tabs (Experiments, Monitor, Reports, Workbench) begin loading. |
| **Expected result** | Requests now carry `X-API-Key` and the tenant header. Role is `researcher` (or `admin`). An **auditor** key would render the same screens but refuse mutating actions with 403 — worth mentioning. |
| **API / backend** | Every subsequent request passes through `oceanx/api/security/auth.py`: API key → SHA-256 registry lookup → `TenantContext(tenant_id, user_id, role)`. Startup is **fail-closed**: the server refuses to boot if neither `OCEANX_API_KEYS` nor `OCEANX_DEV_MODE=1` is set. |
| **Evidence to capture** | **Do not screenshot the key.** Capture only `step02_auth_success.png` showing the dismissed banner and then `step02_forbidden_403.png` if you demo the auditor refusal. |
| **Recovery** | 401 → wrong key or the server was started without credentials. Restart with a key set (generate one, do not display it). 403 → the role lacks permission; that is expected for `auditor` on mutating routes. |

**Say:** "Authentication is fail-closed by design. If nobody configures credentials, the API does not start with a default — it refuses."

> **Never** type a real production key on a projector. Use a throwaway key created for the demo and delete it afterwards.

---

## Step 3 — Dataset discovery

| Field | Detail |
|---|---|
| **User action** | Open **Dataset** tab. Read the metadata card and the coverage panel. Open **Sources** tab afterwards. |
| **Expected screen** | Dataset: product name, variable, domain 5–15°N / 80–90°E, grid 40 × 40, 1,517 ocean / 83 land cells, effective area 1,152,651.66 km², period 2021-01-01 → 2025-12-31, 1,826 days, temporal completeness. Sources: the multisource catalogue with ARGO and RAMA entries and their status. |
| **Expected result** | Completeness shows **1,826 / 1,826**. Ocean-cell count 1,517. The sources panel shows ARGO as ingested and RAMA in-domain as unusable. |
| **API / backend** | `GET /api/v1/dataset/info`, `GET /api/v1/dataset/coverage`, `GET /api/v1/dataset/grid-sample` (mask for the map), `GET /api/v1/sources/catalog`, `GET /api/v1/sources/datasets`. |
| **Evidence to capture** | `step03_dataset_metadata.png`, `step03_dataset_coverage.png`, `step03_sources_catalog.png`. |
| **Recovery** | Zero coverage → the isolated cache directory is empty. Point `OCEANX_CACHE_DIR` at the real cache **read-only** and restart, or present the figures/report for this step and say the isolated cache is empty. Do **not** copy the cache into the scratch tree unless you have disk space and time. |

**Say:** "Complete for this product in this box — not complete for the ocean. The mask is fixed: 83 land cells are excluded by design, and the effective area is computed by exact spherical quadrangle integration, not a cosine approximation."

---

## Step 4 — Configure an experiment

| Field | Detail |
|---|---|
| **User action** | Open **Configure**. Show the pre-filled draft: 2021-01-01 → 2025-12-31, 5–15°N, 80–90°E, harmonic period 365.25 d, `PROT = 0.010`, seed 42. Point at the representation selection. |
| **Expected screen** | Form with dataset/period/domain fields, analysis specification, and the representation catalogue with capability badges. |
| **Expected result** | The capability matrix shows `spatial_resolution`, `temporal_resolution`, `sampling_density`, `spatial_subdomain` as executable; `temporal_window` partial; `source_composition` schema-only; `depth_regime` unsupported. Selecting depth is refused. |
| **API / backend** | `GET /api/v1/representations`, `GET /api/v1/representations/capabilities`, optional `POST /api/v1/representations/generate` (returns accepted/rejected counts and rejection reasons, not data). |
| **Evidence to capture** | `step04_configure.png`, `step04_capabilities.png` — the capability badges are the evidence for the "4 of 7 executable" claim. |
| **Recovery** | Capabilities endpoint 500 → check the engine import. If the generate endpoint rejects a configuration, that is the designed behaviour; read the rejection reason aloud. |

**Say:** "Seven dimensions are defined. Four run end-to-end. If I ask for a depth representation, the generator refuses — it will not invent subsurface structure from a skin-temperature product. That refusal is a feature."

---

## Step 5 — Execute the baseline

| Field | Detail |
|---|---|
| **User action** | Launch the observational pilot (Dashboard quick-launch, or Submit in Configure). Then open **Monitor**. |
| **Expected screen** | Monitor shows the experiment ID, a lifecycle timeline (`CREATED → VALIDATING → QUEUED → RUNNING → COMPLETED`), progress, and a lifecycle event list. Polling continues until terminal. |
| **Expected result** | Terminal state `COMPLETED`. If the archive experiment `exp_noaa_oisst_20210101_20251231` already exists, it can be opened directly instead of re-running — the screens are identical. |
| **API / backend** | `POST /api/v1/experiments` → 202 with `experiment_id`; `GET /api/v1/experiments/{id}/status`; `GET /api/v1/experiments/{id}/events`. Internally: `OrchestrationService` → `lifecycle.FSM` → `ExperimentRunner` on a worker thread → representation build → QR/HAC estimation → paired comparison → TOST → RSI/attribution → persistence. |
| **Evidence to capture** | `step05_monitor_running.png` and `step05_monitor_completed.png` (both, to show the transition). |
| **Recovery** | `FAILED` → open the error message and the event timeline; do not hide it. Common cause in an isolated environment is a missing cache day or a below-minimum observation count. `RUNNING` forever → check the uvicorn terminal for a worker exception; the startup recovery marks stale `RUNNING` rows `FAILED` on restart. If a full observational run is too slow for the slot, use the pre-existing archive experiment and say so explicitly. |

**Say:** "The lifecycle is enforced by a state machine with terminal states. A crash mid-run is reconciled at startup — stale `RUNNING` rows become `FAILED`, they do not stay silently running."

---

## Step 6 — Inspect the result

| Field | Detail |
|---|---|
| **User action** | Open **Stability** (or Results). Read the baseline card, then the representation table. |
| **Expected screen** | Baseline card with trend, HAC SE, 95% CI, t, p, amplitude, phase, R², RMSE. Below it, the five-representation table with per-representation trend, SE, Δβ, 90% CI and disposition badges. |
| **Expected result** | Trend **+0.080738 °C/yr**, HAC SE 0.025396, 95% CI [+0.030929, +0.130548], t 3.1791, p 0.001502, amplitude 0.720764, R² 0.4406, N 1,826. Badges: two `STABLE` (0.50°, 1.00°), two `INCONCLUSIVE` (weekly, monthly). |
| **API / backend** | `GET /api/v1/experiments/{id}/results`, `GET /api/v1/experiments/{id}/comparisons`. All values are computed server-side; the view only formats. |
| **Evidence to capture** | `step06_baseline.png`, `step06_representation_table.png`. |
| **Recovery** | Empty results → the experiment is not terminal yet, or it was created in a different tenant. Check the tenant in the auth modal. 404 → the experiment ID is not in the isolated DB; use the archive ID or run a new experiment. |

**Say:** "These are the pre-fix headline numbers. They predate the last engine correction and were not regenerated; the identified drift is 0.37% and 0.66% of the tolerance — far too small to change a verdict, but they are labelled pre-fix in the report."

---

## Step 7 — Vary the representation

| Field | Detail |
|---|---|
| **User action** | Open **Representations**. Compare `REP_0`–`REP_4`: temporal cadence (weekly, monthly) and spatial block average (0.50°, 1.00°). |
| **Expected screen** | Representation cards/rows with cadence, grid, ocean-cell count, N, trend, HAC SE, and the transform tag (which canonical dimension was perturbed). |
| **Expected result** | `REP_1` +0.079442 (N 262), `REP_2` +0.081818 (N 60), `REP_3` +0.080704 (383 cells), `REP_4` +0.080748 (96 cells). All five estimates inside a 0.002376 °C/yr band. |
| **API / backend** | `GET /api/v1/representations`, `GET /api/v1/representations/transformations` (persisted transformation provenance with dimension tags), `GET /api/v1/experiments/{id}/results`. |
| **Evidence to capture** | `step07_representations.png`, `step07_transformations.png`. |
| **Recovery** | Missing `REP_3`/`REP_4` → the experiment was configured without spatial coarsening; state that and use the figure. |

**Say:** "Every alternative is produced by exactly one typed transform, and the transform is tagged with the dimension it perturbs. That tag is what makes attribution possible later — a table of trends from a hand-built script has no such linkage."

---

## Step 8 — Stability comparison (the core step)

| Field | Detail |
|---|---|
| **User action** | Stay on **Stability**. Walk the four comparisons: Δβ, SE, 90% CI, max TOST p, disposition. Hover/expand `REP_1`. |
| **Expected screen** | Comparison list with the 90% CI drawn against a ±0.010 corridor, and a disposition badge per row. |
| **Expected result** | `REP_3` Δβ −0.000034, SE 0.000051, CI [−0.000119, +0.000050] → `STABLE`. `REP_4` Δβ +0.000010, SE 0.000093, CI [−0.000143, +0.000163] → `STABLE`. `REP_1` Δβ −0.001296, SE 0.079257, CI [−0.131662, +0.129069], max p 0.4563 → `INCONCLUSIVE`. `REP_2` Δβ +0.001080, SE 0.083395, CI [−0.136093, +0.138252], max p 0.4574 → `INCONCLUSIVE`. Reversals: 0/4. |
| **API / backend** | `GET /api/v1/experiments/{id}/comparisons`; classification in `analysis/stability.py` (precedence: `INVALID` → `DIRECTIONAL_REVERSAL` → `STABLE` → `UNSTABLE` → `INCONCLUSIVE`). |
| **Evidence to capture** | `step08_comparisons.png` and, if the UI shows it, `step08_corridor.png`. |
| **Recovery** | No badges → the comparison payload is missing a `stability_class`; check the backend log. Do not infer a verdict from the point estimate alone. |

**Say (the key sentence of the whole demonstration):** "Look at the point estimates: they agree to within a quarter of the tolerance. The verdicts differ because the weekly and monthly intervals are thirteen times wider than the corridor. That is not a disagreement about the ocean — it is arithmetic. With sixty monthly observations you cannot resolve a 0.010 °C/yr corridor, and no amount of additional monthly data at this design will fix it. The correct output is `INCONCLUSIVE`, and the system refuses to call it `STABLE`."

---

## Step 9 — RSI and attribution

| Field | Detail |
|---|---|
| **User action** | Open **Attribution** (the view carries both the index and the decomposition). |
| **Expected screen** | RSI gauge/score with category band, per-representation `S_k` values, and a dimension attribution bar or table. |
| **Expected result** | `S_1 = 0.2000`, `S_2 = 0.2000`, `S_3 = 0.998630`, `S_4 = 0.999602`; mean 0.599558; coverage 4/4; no reversal cap → **RSI 0.599558**, band **Representation-Sensitive**. Attribution: temporal 98.17% (`I = 0.001188`), spatial 1.83% (`I = 0.00002209`). |
| **API / backend** | `GET /api/v1/experiments/{id}/results` (RSI + attribution blocks); `analysis/rsi.py` constants `PROT 0.010`, `REVERSAL_MAX_CAP 0.30`, brackets 0.80/0.60/0.40/0.20. |
| **Evidence to capture** | `step09_rsi.png`, `step09_attribution.png`. |
| **Recovery** | RSI absent → the experiment has fewer than one evaluated representation; check the comparisons count. A different category is possible only if a value changed — read out whatever the system shows and reconcile later; do not assert 0.599558 if the screen differs. |

**Say:** "0.599558 is four ten-thousandths below the 'Moderately Stable' boundary. I am reporting the number, not rounding it up. And read the attribution as a share of the perturbation I deliberately applied — temporal windowing and cadence account for 98.17% of it. That is not a claim that the calendar causes ocean change."

**Say (caveat):** "RSI mixes two different things: disagreement and ignorance. Both undecided cells are at the floor because the data are underpowered, not because the ocean is unstable. So this index is measuring missing power here."

---

## Step 10 — Provenance

| Field | Detail |
|---|---|
| **User action** | Open **Provenance**. Expand the canonical record and the hash fields. |
| **Expected screen** | Provenance panel: experiment ID, config hash, data hash, code hash, environment hash, canonical JSON payload (RFC 8785), and SHA-256 digest. |
| **Expected result** | A populated provenance record. **The digest is not stable across identical runs** — this is `DEF-029A`. If you have time, run the same configuration twice and show the two different digests; that is a demonstration of a known, disclosed defect. |
| **API / backend** | `GET /api/v1/experiments/{id}/provenance`; `orchestration/provenance.py` (RFC 8785 canonicalisation + SHA-256). The `MASTER_PROVENANCE` record embeds a wall-clock timestamp in an immutable field and hashes a placeholder source checksum. |
| **Evidence to capture** | `step10_provenance.png`. If you show the instability, `step10a_hash_run1.png` and `step10b_hash_run2.png`. |
| **Recovery** | Empty panel → the experiment predates the provenance writer or was created in another tenant. State that and move on. |

**Say:** "This is the honest part. The provenance chain is designed and implemented, but the hash is not reproducible because a timestamp sits inside a field that is supposed to be immutable, and the source checksum is a placeholder. Fixing it means splitting scientific identity from execution lineage, which needs governance sign-off. It has not been done, and it is recorded as an open defect rather than hidden."

---

## Step 11 — Replay

| Field | Detail |
|---|---|
| **User action** | Click **Verify replay** (or **Replay**) for the active experiment. Then open the replay history / ledger. |
| **Expected screen** | A replay job starts, polls, and terminates. The ledger lists prior replay verifications — or shows an empty state. |
| **Expected result** | **`NOT_RUN` / empty ledger for the archived pilot.** `replay_verifications` contains **0 rows**. If you start a fresh replay in the isolated environment, it may complete and write a row — that is a *new* verification, not evidence for the archived results. Say which one you are showing. |
| **API / backend** | `POST /api/v1/experiments/{id}/replay`, `POST /api/v1/experiments/{id}/replay/jobs` (202 + `replay_id`), `GET /api/v1/experiments/{id}/replay/jobs/{replay_id}`, `GET /api/v1/experiments/{id}/replays`. The job re-executes from the stored manifest in an isolated worker and compares numerical parity within 1e-12. |
| **Evidence to capture** | `step11_replay_empty.png` — the empty ledger is the evidence. If a fresh replay completes, capture `step11_replay_new.png` **and label it "new run, not the archived result"**. |
| **Recovery** | 400/404 → the experiment has no replayable manifest; report it. Timeout → the replay runs in a worker; poll again or cancel via `POST .../replay/jobs/{replay_id}/cancel`. |

**Say:** "The route exists, the table exists, the report generator reads it — and the row count is zero. So I do not claim bit-for-bit reproducibility of the published numbers. What I can claim is component-level determinism: the bootstrap is seeded and the canonical JSON is order-invariant, and both are tested. End-to-end replay is future work, and it is the first item on the future-work list."

---

## Step 12 — Limitations and close

| Field | Detail |
|---|---|
| **User action** | Open **Interpretation** (synthesis cards A–H), then finish on **Reports** to show the generated Markdown/JSON report. |
| **Expected screen** | Interpretation cards summarising finding, stability, RSI, attribution, multisource accounting and the replay ledger status. Reports view renders the Markdown report and offers export. |
| **Expected result** | A coherent narrative in which the replay card reads `NOT_RUN`. Export produces a downloadable bundle. |
| **API / backend** | `GET /api/v1/investigations/{id}/report` (if a controlled investigation was created), `GET /api/v1/experiments/{id}/report`, `GET /api/v1/experiments/{id}/export`. Report assembly: `reporting/stability_report.py`. |
| **Evidence to capture** | `step12_interpretation.png`, `step12_report.png`, `step12_export.png`. |
| **Recovery** | Cards empty → the results payload is incomplete; fall back to the Stability view. Export fails → check artifact directory permissions under `$DemoRoot`. |

**Closing statement (say it verbatim):**

> "To summarise what you have just seen. The system ingests a complete five-year satellite record, fits a harmonic trend with HAC standard errors, compares four alternative representations against a fixed equivalence margin, returns two stable and two undecided verdicts, aggregates them into an index of 0.599558, and attributes 98.17% of the sensitivity to the temporal dimension.
>
> It also refuses three things: it refuses to call an undecided comparison stable, it refuses to fabricate a depth representation, and it refuses to declare cross-sensor equivalence on one month of data.
>
> And it discloses four things it has not done: the seasonal calibration gate fails at 1.51% against a 1.5% ceiling; no replay verification was ever persisted; the provenance hash is not reproducible across runs; and the headline results predate the last code fix. Those are in the report, in the results appendix, and in the claims matrix.
>
> No claim in this project reaches the level of independent scientific validation. What I am presenting is a working, auditable integration of established methods, evaluated on one record, with its failures disclosed."

---

## 1. Fallback plan if the live stack fails

| Failure | Fallback | What to say |
|---|---|---|
| Backend will not start | Open `01_FINAL_PROJECT_REPORT.md` §24 and the three SVGs | "The environment is not live; here is the same result set from the archived run, with its provenance table." |
| Frontend build fails | Show the API responses in a read-only HTTP client (no keys displayed) | "The service layer is live; the rendering layer is not. Every number is still server-computed." |
| Cache missing | Present steps 3 and 5 from the report and skip to step 6 using the archive experiment | "The isolated cache is empty by design in this environment." |
| Everything fails | Deliver the 20-slide deck (`02`) | Do not invent screenshots. A missing demonstration is a logistical failure; a fabricated one is an integrity failure. |

**Never**: fabricate a screenshot, replay a recording and present it as live, or narrate an expected value as observed.

---

## 2. Question bank (answers you must be able to give without notes)

| Question | Answer |
|---|---|
| "Is this novel?" | No. HAC, MBB, Politis–White, QR, TOST are all established. The contribution is the integration: declared representation space, fixed margin, paired comparison, attribution, first-class `INCONCLUSIVE`. |
| "Why is the trend unstable if the estimates agree?" | It is not unstable. The estimates agree to 24% of the margin. The verdicts are `INCONCLUSIVE` because the intervals cannot resolve the corridor. That is a power statement. |
| "Why not just use a bigger dataset?" | Because the shortfall is a factor of 13.7 in SE; shrinking SE by √N needs ~188× the record. The fix is a validated cross-cadence covariance model or a cadence-invariant estimand. |
| "Can you claim multisource analysis?" | No. One month, 23 dates, 294 pairs, TOST `UNSUPPORTED`, in-domain RAMA unusable. Descriptive comparison only. |
| "Is 97.34% accuracy real?" | It is synthetic, and it is decided accuracy. Across all 1,400 runs it is 83.71%. All three false-stable cases sit exactly on the margin. |
| "Is the calibration gate passing?" | No. 1.5067805% against a 1.5% ceiling. The reproduction harness "PASSED" only means it reproduces the failure exactly. |
| "Which dimension matters?" | Temporal, at 98.17% of the declared perturbation impact. Spatial coarsening contributes 1.83%. |
| "How many dimensions are implemented?" | Seven defined, four executable end-to-end, one partial, one schema-only and one refused. |
| "Is it production-ready?" | No. Research prototype. Open defects `DEF-014`, `DEF-018`, `DEF-029A`, and partial `DEF-041`; plus zero replay rows. |
| "What would you do next?" | Regenerate results with current code and persist replay rows; then implement a fair baseline suite; then a validated cross-cadence covariance model. |

---

**End of demonstration script.**
