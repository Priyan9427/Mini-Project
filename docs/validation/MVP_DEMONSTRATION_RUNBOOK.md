# MVP Demonstration Runbook (15 Steps)

- **Document ID:** `DOC-MVP-DEMONSTRATION-RUNBOOK`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Purpose:** Reproduce a 15-step mentor demonstration from the acceptance copy,
  and distinguish every required outcome: **Stable, Weakened, Disappeared,
  Reversed, Different explanation, Inconclusive, Unsupported**.

> **Data safety.** Every command below points at
> `scratch/acceptance_e1/oceanx_experiments.db` (v7 copy) and the original
> artifact tree **read-only**. Never point the demo at
> `data/oceanx_experiments.db` (v3) and never run artifact repair `--apply`.

---

## 0. Preconditions

| Item | Requirement |
|---|---|
| Python | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Acceptance DB | `scratch/acceptance_e1/oceanx_experiments.db`, schema v7 |
| Artifacts | `C:\Users\admin\Desktop\Mini-Project\data\artifacts` (read-only) |
| Frontend deps | `frontend/node_modules` installed (`npm ci` if absent) |
| Docker | **not required**; not installed on this host |

If the acceptance copy is missing, rebuild it with
`docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` §8. Do not migrate the
real database.

## 1. Start the backend (terminal 1)

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation
$env:OCEANX_ENV = "development"
$env:OCEANX_DEV_MODE = "1"
$env:OCEANX_DB_MIGRATION_POLICY = "manual"
$env:OCEANX_DATA_DIR = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\acceptance_e1"
$env:OCEANX_DB_PATH = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\acceptance_e1\oceanx_experiments.db"
$env:OCEANX_ARTIFACT_DIR = "C:\Users\admin\Desktop\Mini-Project\data\artifacts"
$env:OCEANX_CACHE_DIR = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\acceptance_e1\cache"
$env:OCEANX_SOURCES_DIR = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\acceptance_e1\sources"
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000
```

Expected log lines: `Database integrity verified: ok (foreign_key_violations=0)`,
`Uvicorn running on http://127.0.0.1:8000`.

## 2. Start the frontend (terminal 2)

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend
npm run dev
```

Open `http://127.0.0.1:5173/`. The Vite dev server proxies `/api` to
`http://localhost:8000`.

## 3. Authenticate

1. Click **Session / API key** in the top navigation.
2. Enter `key-tenant-alpha` (documented local-development credential).
3. Leave tenant blank (server assigns `tenant_alpha`).
4. Save. The navigation should show the masked session key.

---

## 4. The 15 steps

### Step 1 — Project framing and research question
- **Tab:** Overview.
- **Show:** the research question — does the warming trend remain stable under
  alternative spatial/temporal representations of identical satellite evidence?
- **Say:** this is a representation-sensitivity study, not a causal study.
- **Evidence:** `frontend/src/components/demonstrationStages.ts` step 1.

### Step 2 — Study definition and domain horizon
- **Tab:** Dataset Explorer.
- **Show:** Bay of Bengal 5.0°N–15.0°N, 80.0°E–90.0°E; 1,600 grid cells
  (1,517 ocean / 83 land); 2021-01-01 to 2025-12-31.
- **Evidence:** dataset metadata API; demo stage 2.

### Step 3 — Physical NetCDF archive
- **Tab:** Dataset Explorer.
- **Show:** 1,826 daily cache files and verified manifest/geographic bounds.
- **Say:** the acceptance run did not re-download or synthesize a substitute
  archive.
- **Evidence:** `data/cache/` (1,826 files, 109,526,766 bytes);
  `data/cache/cache_manifest.json`; real-NOAA test suite.

### Step 4 — Baseline observational finding
- **Tab:** Experiments → select the persisted pilot experiment.
- **Show:** REP_0 (0.25° daily) trend `+0.08074 °C/yr`, HAC SE `0.02540`,
  p `0.0015`.
- **Evidence:** persisted `tenant_alpha` pilot experiment
  (`exp_noaa_oisst_20210101_20251231`) and artifacts; independent
  recomputation in `docs/PROJECT_TAKEOVER_STATUS.md` §9.

### Step 5 — Controlled alternative representations
- **Tab:** Representations.
- **Show:** REP_1 weekly (N=262), REP_2 monthly (N=60), REP_3 0.50°, REP_4 1.00°.
- **Say:** each alternative changes one factor at a time (OAT) under SDR-003.

### Step 6 — Re-estimation matrix
- **Tab:** Representations.
- **Show:** trend span `+0.07944` to `+0.08182 °C/yr`; max |Δtrend|
  `0.00130 °C/yr`.
- **Say:** all point estimates stay close; the inferential question is whether
  they are *equivalent* under uncertainty.

### Step 7 — TOST stability analysis
- **Tab:** Stability Analysis.
- **Show:** 2 `STABLE` (spatial grids, paired SE), 2 `INCONCLUSIVE` (temporal
  aggregation, independent SE), 0 reversals, PROT ±0.010 °C/yr.
- **Say:** temporal alternatives are inconclusive because the conservative
  cross-cadence SE is wide — not because the trend reversed or disappeared.

### Step 8 — Representation Sensitivity Index
- **Tab:** Attribution (RSI panel).
- **Show:** RSI Option A `0.5996` in the 5-year pilot (coverage 1.00, 0
  reversals), provisional band.
- **Say:** the canonical governance value is `0.5959143907173985` and is
  **not reproducible** from the four committed scores; the discrepancy is
  disclosed, not edited away.

### Step 9 — Multidimensional attribution
- **Tab:** Attribution.
- **Show:** 98.17% temporal (`I_temp=0.001188`) vs 1.83% spatial
  (`I_spat=0.000022`); associational, not causal.
- **Say:** this identifies which representation axis moves the finding, not why
  the ocean is warming.

### Step 10 — Multisource catalogue
- **Tab:** Multisource.
- **Show:** the banner correctly states that the source catalogue and NOAA
  overlay require tenant authentication.
- **Show:** ARGO 18 floats / 57 profiles / 8,152 QC levels; BOBOA 1/735; RAMA
  8s65e 1,141 profiles / 16 depths.
- **Say:** these are previously ingested, descriptive inventories; this work did
  not ingest new observations.

### Step 11 — Descriptive colocation diagnostic
- **Tab:** Multisource.
- **Show:** ARGO − NOAA mean bias `+0.0729 °C` (294 pairs, 23 dates).
- **Say:** cross-sensor TOST is **`UNSUPPORTED`**; colocation is descriptive and
  does not establish equivalence.

### Step 12 — Researcher interpretation
- **Tab:** Interpretation.
- **Show:** synthesis sections A–H bound to the active results, intervals,
  attribution, multisource accounting, and replay ledger.
- **Say:** every statement is traceable to a persisted artifact or comparison.

### Step 13 — Provenance and replay
- **Tab:** Provenance.
- **Show:** provenance ledger status and replay verification target `< 1e-12`.
- **Say:** replay recomputes from recorded inputs; it does not invent evidence.

### Step 14 — Reports
- **Tab:** Reports.
- **Show:** generate/download JSON and Markdown.
- **Verify in the report:** overall `INCONCLUSIVE`; `UNSUPPORTED` is a separate
  count from `INCONCLUSIVE`; nested-subdomain warnings (if present) state the
  different geographic estimand.
- **Say:** the report is the audit surface; the dashboard is the summary.

### Step 15 — Decision summary and limitation statement
- **Tab:** Overview / mentor discussion (no new screen required).
- **State:** the implementation is demonstrable, but the scientific hypothesis
  remains `INCONCLUSIVE`, calibration is `CALIBRATION_NOT_ACCEPTED`, and
  `SCIENTIFICALLY_VALIDATED = 0`.
- **State the claim boundary:** surface-only OISST, single region/period, 4/7
  dimensions executable, cross-sensor TOST unsupported, RSI provisional.

---

## 5. Distinguishing all seven outcomes

The live pilot demonstrates `STABLE` and `INCONCLUSIVE` directly. The platform
also demonstrates `UNSUPPORTED` directly when a depth-resolved alternative is
requested (live refusal), and the persisted unsupported-profile fixture reports
`unsupported_count=1` with `valid_comparisons=0`. `WEAKENED`, `DISAPPEARED`,
`REVERSED`, and `DIFFERENTLY_EXPLAINED` are deterministic engine outcomes
demonstrated by the controlled synthetic benchmark and the comparison-engine
regression. None of the synthetic outcomes is presented as an empirical NOAA
result.

| Outcome | Where to show it | What proves it | Category / status |
|---|---|---|---|
| **Stable** | Stability Analysis: REP_3/REP_4 spatial alternatives; Evaluation tab scenario `S1_KNOWN_STABLE` | TOST within PROT; `T1-TOST-BOUNDARY-MATRIX` | `STABLE` |
| **Weakened** | Evaluation tab scenario `S2_EFFECT_ATTENUATION` (`+0.080 → +0.030`) | `test_comparison_detects_all_flip_types...` asserts `WEAKENED` | `WEAKENED` |
| **Disappeared** | Evaluation tab scenario `S3_FINDING_DISAPPEARANCE` (`+0.050 → +0.001`, p=0.92) | Same regression asserts `DISAPPEARED` | `DISAPPEARED` |
| **Reversed** | Evaluation tab scenario `S4_DIRECTIONAL_REVERSAL` (`+0.060 → −0.050`) | O5 regression: reversal requires both SEs and significance | `DIRECTIONAL_REVERSAL` |
| **Different explanation** | Comparison-engine fixture: near-null baseline (`+0.003`, p=0.55) becomes a significant condition-specific JJAS finding (`+0.045`) | `test_comparison_detects_all_flip_types...` asserts `DIFFERENTLY_EXPLAINED` + `EMERGENT_FINDING` + `CONDITION_SPECIFIC` | `DIFFERENTLY_EXPLAINED` |
| **Inconclusive** | Stability Analysis: REP_1/REP_2 temporal alternatives; Evaluation scenario `S5_INCONCLUSIVE` | Wide interval vs PROT; `T2-CROSS-CADENCE-INCONCLUSIVE` | `INCONCLUSIVE` |
| **Unsupported** | Configure a depth-resolved alternative (live refusal), or benchmark `T1-DEPTH-UNSUPPORTED`; UI badge `UNSUPPORTED_ANALYSIS` | O6 tests; `frontend/src/test/unsupported_status_rendering.test.tsx` | `UNSUPPORTED`, excluded from stability/instability/RSI |

### Critical distinction

- `INCONCLUSIVE` = the comparison was valid but uncertainty is too wide.
- `UNSUPPORTED` = the analysis cannot legitimately be performed with this data
  product. It is **not** weak evidence for stability or instability.
- `DIFFERENTLY_EXPLAINED` = the baseline finding was null and the alternative
  reveals a significant condition-specific finding; it is not a reversal.

## 6. Traceability checklist

For each claim shown, the presenter can open:

1. the experiment/comparison ID in the UI,
2. the persisted artifact under the experiment's artifact list,
3. the report JSON/Markdown section,
4. the corresponding test or benchmark ID above.

## 7. Teardown

1. Stop the Vite server (`Ctrl+C`).
2. Stop uvicorn (`Ctrl+C`).
3. Confirm the real database hash is unchanged:

```powershell
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
# expected: 687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D
```

4. No artifact file was modified; the artifact tree was read-only.

## 8. Fallback if a live screen is unavailable

| Failure | Fallback |
|---|---|
| Port 8000/5173 occupied | Stop the other process, or use `--port 8001` and `VITE_API_PROXY_TARGET` |
| Acceptance copy missing | Rebuild per `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| Frontend build error | Run `npm ci && npm run build`; use the backend-mounted `frontend/dist` at `http://127.0.0.1:8000/` |
| Docker expected by mentor | State that Docker is not installed; show static YAML tests and the fail-closed startup evidence |
