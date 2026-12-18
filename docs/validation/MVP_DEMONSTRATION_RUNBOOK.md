# MVP Demonstration Runbook (15 Steps)

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-MVP-DEMONSTRATION-RUNBOOK`
- **Date:** 2026-12-11
- **Branch:** `reconcile/local-improvements`
- **Purpose:** Reproduce a 15-step mentor demonstration from the acceptance copy,
  and distinguish every required outcome: **Stable, Weakened, Disappeared,
  Reversed, Different explanation, Inconclusive, Unsupported**.

> **Update 2026-12-17.** Current capability is **5 of 7 fully executable**;
> `depth_regime` is partial (descriptive slices only) and `source_composition` is
> `SCHEMA_ONLY`, with cross-depth and cross-sensor inference `UNSUPPORTED`. The genuine re-execution records
> ARGO−NOAA mean bias `+0.070436 °C` (RMSE `0.257068 °C`); the 2026-12-11
> acceptance snapshot below displayed `+0.0729 °C` / `0.2595 °C` and is retained
> as historical. ARGO–OISST agreement is not independent source validation
> because OISST bias correction incorporates in-situ observations including ARGO.

> **Data safety.** Every command below points at
> `scratch/acceptance_e1/oceanx_experiments.db` (v7 copy). The original artifact
> tree and NetCDF cache under `C:\Users\admin\Desktop\Mini-Project\data` are
> **read-only**. ARGO/RAMA metadata is read from
> `scratch/acceptance_e1/sources_live`, a writable copy of the original sources
> catalogue; the original catalogue is never opened for writes. Never point the
> demo at `data/oceanx_experiments.db` (v3) and never run artifact repair
> `--apply`.

## Verified run (2026-12-11)

| Item | Result |
|---|---|
| Instance | `127.0.0.1:8021`, acceptance DB copy, original artifacts/cache read-only, `sources_live` copy |
| UI checks | **16/16 passed** (session + 15 demonstration steps) |
| Runtime errors | 0 console errors, 0 page errors, 0 failed HTTP responses |
| Evidence | `scratch/final_audit/demo/demo_15_ui.json`, `*.png`, `downloads/` |
| Security probes | **48/48 passed** against the same instance (`scratch/final_audit/security_acceptance/`) |

---

## 0. Preconditions

| Item | Requirement |
|---|---|
| Python | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Acceptance DB | `scratch/acceptance_e1/oceanx_experiments.db`, schema v7 |
| Artifacts | `C:\Users\admin\Desktop\Mini-Project\data\artifacts` (read-only, 3,906 files / 16,770,623,219 bytes) |
| Cache | `C:\Users\admin\Desktop\Mini-Project\data\cache` (1,826 NetCDF files + manifest, 109,526,766 bytes) |
| Sources | `scratch/acceptance_e1/sources_live` (copy of the original catalogue/records) |
| Frontend deps | `frontend/node_modules` installed (`npm ci` if absent) |
| Production build | `frontend/dist` built (`npm run build` if absent) |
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
$env:OCEANX_CACHE_DIR = "C:\Users\admin\Desktop\Mini-Project\data\cache"
$env:OCEANX_SOURCES_DIR = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\acceptance_e1\sources_live"
$env:OCEANX_ENFORCE_TEST_ISOLATION = "0"
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8021
```

Expected log lines: `Mounted static frontend from ...\frontend\dist`,
`Database integrity verified: ok (foreign_key_violations=0)`,
`Uvicorn running on http://127.0.0.1:8021`.

Port `8021` was used for the verified run to avoid the synthetic instances on
`8000`/`8020`; the production build in `frontend/dist` is mounted by the API, so
no separate dev server is required. The NetCDF cache must point at the **original
1,826-file archive**; the scratch cache copy contains only the manifest and
would make the coverage panel report zero files.

## 2. Optional frontend dev server (terminal 2)

Only needed when demonstrating unbuilt frontend source changes:

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend
npm run dev
```

The Vite dev server proxies `/api` to `http://localhost:8000`; set
`VITE_API_PROXY_TARGET=http://127.0.0.1:8021` if the backend runs on `8021`.
The verified demonstration used the built `frontend/dist` at
`http://127.0.0.1:8021/`.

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
- **Show:** 1,826 daily cache files and verified manifest/geographic bounds; the
  panel reports `COMPLETE ARCHIVE COVERAGE` for all 1,826 calendar days.
- **Say:** the acceptance run did not re-download or synthesize a substitute
  archive.
- **Evidence:** `C:\Users\admin\Desktop\Mini-Project\data\cache` (1,826 files,
  109,526,766 bytes); `cache_manifest.json`; real-NOAA test suite. The worktree's
  own `data/cache` is not used by the demo.

### Step 4 — Baseline observational finding
- **Tab:** Experiments, or the deep link
  `http://127.0.0.1:8021/?tab=dashboard&exp=exp_noaa_oisst_20210101_20251231`.
- **Find the row:** enter `exp_noaa_oisst_20210101_20251231` in `#history-search`
  on the Experiments tab. The pilot is older than the 50 most recent
  experiments, so it is **not** in the default recent selector.
- **Show:** REP_0 (0.25° daily) trend `+0.08074 °C/yr`, HAC SE `0.02540`,
  p `0.0015`.
- **Say with it:** that p value holds only at the default 8-day HAC bandwidth
  (`0.064` at 30 days), and a semiannual cycle lowers the trend to
  `+0.0575 °C/yr`. See [README §8.1](../../README.md).
- **Note:** this acceptance copy has no persisted replay record
  (`Replay Status: NOT_RUN`). Do not launch replay during the demonstration.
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
- **Say:** weekly and monthly equivalence at this margin is not testable with five
  years of data, because the cross-cadence SE is too wide. It does not show that
  the effect is small, reversed or gone.

### Step 8 — Representation Sensitivity Index
- **Tab:** Stability Analysis (RSI panel below the TOST table), not Attribution.
- **Show:** `RSI = 0.600 (Representation-Sensitive)`; evaluated across 4/4
  representations (100% coverage); temporal sub-index `0.200`, spatial
  sub-index `0.999`; "Provisional guidance" shown with the band.
- **Detailed value:** Interpretation Section D prints the canonical `0.5996`;
  the Stability panel rounds it to `0.600`.
- **Say:** the canonical governance value is `0.5959143907173985` and is
  **not reproducible** from the four committed scores; the discrepancy is
  disclosed, not edited away.

### Step 9 — Multidimensional attribution
- **Tab:** Attribution.
- **Show:** mean observed differences `I_temp=0.001188` and `I_spat=0.000022`
  °C/yr. Do not quote the percentages on screen: both differences are below the
  `±0.010 °C/yr` margin.
- **Say:** these are shares of observed differences, not causes, and at this size
  the split supports no conclusion.

### Step 10 — Multisource catalogue
- **Tab:** Multisource.
- **Show:** the banner correctly states that the source catalogue and NOAA
  overlay require tenant authentication.
- **Show:** ARGO 18 floats / 57 profiles / 8,152 QC levels; BOBOA 2021
  735 rows, 1 finite value, 0 accepted; RAMA 8s65e 1,141 measurements / 16 depths.
- **Say:** these are previously ingested, descriptive inventories; this work did
  not ingest new observations.

### Step 11 — Descriptive colocation diagnostic
- **Tab:** Multisource.
- **Show:** ARGO − NOAA mean bias `+0.070436 °C` (RMSE `0.257068 °C`; 294 pairs, 23 dates). The 2026-12-11 snapshot displayed `+0.0729 °C` / `0.2595 °C`; the genuine re-execution supersedes it and the historical payload is disclosed.
- **Say:** cross-sensor TOST is **`UNSUPPORTED`**; colocation is descriptive and
  does not establish equivalence. ARGO–OISST agreement is not independent source
  validation because OISST bias correction incorporates in-situ observations
  including ARGO.

### Step 12 — Researcher interpretation
- **Tab:** Interpretation.
- **Show:** synthesis sections A–H bound to the active results, intervals,
  attribution, multisource accounting, and replay ledger.
- **Say:** every statement is traceable to a persisted artifact or comparison.

### Step 13 — Provenance and replay
- **Tab:** Provenance.
- **Show:** provenance ledger status and replay verification target `< 1e-12`;
  the panel reports `Replay Status: NOT_RUN` for this pilot copy.
- **Say:** replay recomputes from recorded inputs; it does not invent evidence.
  A replay demonstration requires an experiment that already has a persisted
  replay; do not start one during this run.

### Step 14 — Reports
- **Tab:** Reports.
- **Show:** generate/download Markdown, JSON, and CSV.
- **Verified downloads (2026-12-11):** Markdown `17,392 B`, JSON `285,845 B`,
  CSV `895 B`, all with substantive content and correct filenames.
- **Verify in the report:** overall `INCONCLUSIVE`; `UNSUPPORTED` is a separate
  count from `INCONCLUSIVE`; nested-subdomain warnings (if present) state the
  different geographic estimand.
- **Say:** the report is the audit surface; the dashboard is the summary.

### Step 15 — Decision summary and limitation statement
- **Tab:** Overview / mentor discussion (no new screen required).
- **State:** the implementation is demonstrable, but the scientific hypothesis
  remains `INCONCLUSIVE`, calibration is `CALIBRATION_NOT_ACCEPTED`, and
  `SCIENTIFICALLY_VALIDATED = 0`.
- **State the claim boundary:** surface-only OISST, single region/period, 5/7
  dimensions fully executable, depth partial (descriptive slices only), source
  composition schema only, cross-depth/cross-sensor inference unsupported, RSI provisional.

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

1. Stop the backend (`Ctrl+C` or `Stop-Process` on the `:8021` process).
2. Stop the Vite server if one was started (`Ctrl+C`).
3. Confirm the real database, cache manifest, and original sources catalogue are
   unchanged:

```powershell
(Get-FileHash C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db -Algorithm SHA256).Hash
# expected: 687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D

(Get-FileHash C:\Users\admin\Desktop\Mini-Project\data\cache\cache_manifest.json -Algorithm SHA256).Hash
# expected: C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5

(Get-FileHash C:\Users\admin\Desktop\Mini-Project\data\sources\multisource_catalog.db -Algorithm SHA256).Hash
# expected: C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43
```

4. No artifact file was modified; the artifact tree was read-only. The
   acceptance copy is unchanged at
   `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`.

## 8. Fallback if a live screen is unavailable

| Failure | Fallback |
|---|---|
| Port 8021 occupied | Stop the other process, or use `--port 8022` and open that URL |
| Acceptance copy missing | Rebuild per `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| Frontend build error | Run `npm ci && npm run build`; the API serves `frontend/dist` at `http://127.0.0.1:8021/` |
| Docker expected by mentor | State that Docker is not installed; show static YAML tests and the fail-closed startup evidence |
| Pilot missing from recent list | Use `#history-search` or the deep link in Step 4 |
| RSI looks rounded | Show Interpretation Section D for `0.5996`; Stability displays `0.600` |
