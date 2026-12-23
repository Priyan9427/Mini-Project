# OceanX Demonstration Guide

- **Document ID:** `DOC-DEMONSTRATION-GUIDE`
- **Date:** 2026-12-15
- **Branch:** `reconcile/local-improvements`
- **Status:** Authoritative live-demo instructions for the current release candidate
- **Audience:** Mentor / reviewer / project evaluator
- **Duration:** 20-25 minutes for the full 15-step narrative
- **Readiness classification:** `DEMONSTRABLE WITH LIMITATIONS`

> **Supersedes** the live-demo instructions in
> `docs/validation/MVP_DEMONSTRATION_RUNBOOK.md` and
> `docs/validation/MENTOR_DEMONSTRATION_RUNBOOK.md`. Those documents remain as
> historical evidence. Their acceptance database, port `8021`, investigation
> IDs, and hashes do not describe the current demonstration.

---

## 0. One-page quick card

| Item | Value |
|---|---|
| Start command | See §4 (five commands) |
| URL | `http://127.0.0.1:8000/` |
| API key | `key-tenant-alpha` |
| Tenant override | **Leave blank** (server assigns `tenant_alpha`) |
| Empirical experiment | `exp_noaa_oisst_20210101_20251231` |
| Headline finding | Screen shows `+0.08074 °C/yr` (HAC SE `0.02540`; p `0.0015` at the default 8-day bandwidth only, see [README §8.1](../README.md)). This is the annual-only run. The primary estimate is `+0.0575 °C/yr` with the semiannual cycle, and the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification). |
| Stability result | 3 `STABLE` (all spatial resolutions), 18 `INCONCLUSIVE` (temporal + sampling + windows), 1 `PHYSICALLY_UNSUPPORTED` (depth), 0 reversals |
| RSI | `0.5996` (Option A, 4 pre-specified reps); **provisional**; near ceiling ~0.60 for this design |
| Overall classification | `INCONCLUSIVE` |
| Governance | `CALIBRATION_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` |
| Do **not** | Launch replay, point at the release DB, repair artifacts, or claim causality |

**Safety line to remember:** the demo writes only to
`scratch/demo/oceanx_demo.db`. The release database at
`data/oceanx_experiments.db` is never opened for writes.

---

## 1. What the audience will see

The demonstration runs one complete representation-sensitivity study on a real,
five-year NOAA OISST archive:

1. A fixed study domain and period: Bay of Bengal, 2021-01-01 to 2025-12-31.
2. One baseline representation and four controlled alternatives (weekly,
   monthly, 0.50°, 1.00°).
3. Four TOST equivalence comparisons against a practical relevance threshold
   of `±0.010 °C/yr`. The threshold is exploratory: no source justifies it
   (SDR-011).
4. A Representation Sensitivity Index, the share of observed differences by dimension, one
   descriptive ARGO–OISST comparison (January 2024), a researcher interpretation, provenance, and
   report exports.
5. An honest scientific result: the trend is `STABLE` under coarser grids,
   weekly and monthly equivalence is **not testable with five years of data**,
   and the overall verdict is `INCONCLUSIVE`.

The point of the demonstration is not that the hypothesis was confirmed. The
point is that the platform executes the full study, preserves the evidence, and
refuses to overstate what the evidence supports.

---

## 2. Claim boundary

Say these things. Do not go beyond them.

| Can say | Must not say |
|---|---|
| The platform executes a full representation-sensitivity workflow on real NOAA OISST data. | The platform has validated the scientific hypothesis. |
| The spatial alternatives are `STABLE`; the temporal alternatives are `INCONCLUSIVE`. | The warming trend is "robust" or "proven" across all representations. |
| The point estimates are close: span `+0.07944` to `+0.08182 °C/yr`. | Close point estimates prove equivalence; the TOST result decides that. |
| The RSI is a provisional descriptive index (`0.5996` at 4 dp), near its ceiling of about 0.60 for this design. | The RSI is a calibrated, ratified decision metric, or evidence of moderate stability. |
| The primary trend estimate is `+0.0575 °C/yr`; it is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags). | The p value shows the ocean is warming. |
| The `±0.010 °C/yr` margin is exploratory. | The margin is a justified or standard threshold. |
| Multisource colocation is descriptive (`294` pairs, `+0.070436 °C` mean bias; RMSE `0.257068 °C`). | The cross-sensor comparison is a TOST equivalence test; it is `UNSUPPORTED`. |
| Provenance digests and artifact checksums bind the inputs, code, and outputs. | Replay reproducibility has been demonstrated in this demo; replay is `NOT_RUN`. |
| The system fails closed: a bad run is persisted as `FAILED` with a diagnostic. | Every experiment in the workspace is a valid empirical result. |
| ARGO–OISST agreement is descriptive and not independent source validation. | ARGO–OISST agreement proves sensor equivalence or independent corroboration. |

**Governance values that must remain unchanged in the narrative:**
`INCONCLUSIVE`, `CALIBRATION_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`.

**Source-independence limitation:** NOAA OISST v2.1 bias correction incorporates
in-situ observations including ARGO profiles. ARGO–OISST agreement is therefore
**not independent source validation**.

**Scope limitations:** surface-only OISST (nominal ~0.2 m), one region, one
five-year period, five of seven representation dimensions fully executable
(`depth_regime` is partial, with descriptive slices only; `source_composition` is
`PARTIALLY_IMPLEMENTED` (independence checks, feasibility API, and composition pipeline operational; no end-to-end comparison runs); cross-depth/cross-sensor statistical inference is `UNSUPPORTED`), Docker unavailable on this host.

---

## 3. Before you start

Run everything from the reconciliation worktree:

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation
```

### 3.1 Prerequisite checks

| Prerequisite | Check | Expected |
|---|---|---|
| Python environment | `.\.venv\Scripts\python.exe --version` | `Python 3.12.x` |
| Backend packages | `.\.venv\Scripts\python.exe -c "import uvicorn, fastapi; print(uvicorn.__version__, fastapi.__version__)"` | `0.54.0 0.163.1` (or compatible) |
| Compiled UI | `Test-Path frontend\dist\index.html` | `True` |
| Release database | `(Get-Item data\oceanx_experiments.db).Length` | `21360640` bytes |
| Release database hash | `(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash` | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Artifact tree | `(Get-ChildItem data\artifacts -Recurse -File).Count` | `2517` |
| Artifact bytes | `(Get-ChildItem data\artifacts -Recurse -File \| Measure-Object Length -Sum).Sum` | `16273546325` |
| NetCDF cache | `(Get-ChildItem data\cache -Filter *.nc -File).Count` | `1826` |
| Cache manifest | `Test-Path data\cache\cache_manifest.json` | `True` |
| Land-sea mask | `(Get-Item data\ancillary\lsmask.oisst.nc).Length` | `4157776` bytes |
| Multisource catalogue | `Test-Path data\sources\multisource_catalog.db` | `True` |
| Port 8000 free | `Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue` | no output |

If `frontend/dist/index.html` is missing, rebuild it once:

```powershell
Set-Location frontend
npm ci
npm run build
Set-Location ..
```

> **Important:** `.venv`, `data/`, and `frontend/dist` are intentionally
> gitignored and are not part of the pushed repository. This guide assumes the
> prepared workstation. A fresh clone needs the private data/artifact bundle,
> a rebuilt virtual environment, and a rebuilt frontend.

### 3.2 Data-safety model

| Path | Role | Write access |
|---|---|---|
| `data/oceanx_experiments.db` | Release evidence database | **Never written** |
| `scratch/demo/oceanx_demo.db` | Disposable demo copy | Read/write (demo only) |
| `data/artifacts/` | 2,517 persisted artifacts | Read-only during demo |
| `data/cache/` | 1,826 NetCDF files + manifest | Read-only during demo |
| `data/sources/` | Multisource catalogue/records | Read-only during demo |

The server may run artifact reconciliation on startup. On the demo copy this
logged `0 directories, 0 files, 0 rows updated`; even if it updates rows, it can
only touch the demo copy.

---

## 4. Start the demo server

### 4.1 Stop a previous demo server on port 8000

Only stop a process you recognize as a previous OceanX demo server.

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess }
```

### 4.2 Verify the release database before copying

```powershell
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
```

Expected:

```text
DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461
```

### 4.3 Create a fresh disposable copy (read-only source)

This uses SQLite's backup API with the source opened read-only, so the release
database cannot be modified and any WAL content is included.

```powershell
New-Item -ItemType Directory -Force scratch\demo | Out-Null
@'
import sqlite3
src = sqlite3.connect("file:data/oceanx_experiments.db?mode=ro", uri=True)
dst = sqlite3.connect("scratch/demo/oceanx_demo.db")
src.backup(dst)
dst.close(); src.close()
print("demo copy ready")
'@ | .\.venv\Scripts\python.exe -
```

The demo copy contains evidence for two tenants. After signing in as
`tenant_alpha`, the workspace reports **247** experiments (`148` completed,
`99` failed). The database as a whole contains `286` experiments; the remaining
`39` belong to `default_tenant`. This is expected and is a tenant-isolation
feature, not missing data.

### 4.4 Start the API and compiled UI

```powershell
$env:OCEANX_DEV_MODE = "1"
$env:OCEANX_DB_PATH = "scratch\demo\oceanx_demo.db"
$env:OCEANX_ARTIFACT_DIR = "data\artifacts"
$env:OCEANX_DATA_DIR = "data"
$env:OCEANX_DB_MIGRATION_POLICY = "auto"
.\.venv\Scripts\python.exe -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000
```

Leave this terminal open. The environment variables apply to this process only.

Expected startup lines include:

```text
Mounted static frontend from ...\frontend\dist
Database integrity verified: ok (foreign_key_violations=0)
Uvicorn running on http://127.0.0.1:8000
```

### 4.5 Verify the server

In a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
(Invoke-WebRequest http://127.0.0.1:8000/ -UseBasicParsing).StatusCode
```

Expected: health status `healthy`, version `0.5.0`; root status `200`.

Open the browser at `http://127.0.0.1:8000/`.

---

## 5. Authenticate

1. Click **Authenticate API** in the top-right navigation.
2. In the **Session API Authentication** dialog, enter the API key:
   `key-tenant-alpha`.
3. Leave **Tenant Context Override** blank.
4. Click **Save Credentials**.
5. The navigation chip changes to a masked **Session** label.

If the request fails, clear the tenant field and re-enter the key. The
development key is defined in `oceanx/api/security/auth.py`; it is a local demo
credential, not a production secret.

---

## 6. Select the empirical flagship experiment

The most recent experiments in this database are synthetic development runs.
The empirical NOAA pilot is older and is **not** in the default recent
selector. Select it explicitly; every number in §7 assumes it is active.

### Option A - deep link (fastest)

Open:

```text
http://127.0.0.1:8000/?tab=stability&step=7&exp=exp_noaa_oisst_20210101_20251231
```

This selects the experiment and opens Stability Analysis at step 7. Then click
**Overview** to begin at step 1. The canonical URL becomes
`?tab=dashboard&step=1&exp=...` as you navigate.

### Option B - manual selection

1. Click **Experiments**.
2. In the search box labeled **Search name, ID, or manifest hash**, enter
   `exp_noaa_oisst_20210101_20251231`.
3. Click the blue **Open** button on the matching row.
4. The app opens Stability Analysis with the empirical experiment active.

Expected identity:

| Field | Value |
|---|---|
| Name | Representation-Aware Stability Analysis of NOAA OISST v2.1 (2021-01-01 to 2025-12-31) |
| Status | `COMPLETED` |
| Execution mode | `full_archive` |
| Manifest hash | `37c561d0946d0ce5177095d6f35e56f0654432ba52414edf540fc317a16a9fda` |

The in-app **Demonstration Stepper** (bottom of the screen) follows the same 13
workflow steps and can move between them. The presenter may click the tabs
directly; the script below names the exact tab for each step.

---

## 7. The 13-step guided demonstration

### Step 1 - Project framing and research question

- **Tab:** Overview.
- **Point at:** the research question and the scientific-scope disclosure.
- **Say:** "We have one satellite product and identical evidence. We ask
  whether the detected warming trend remains stable when that evidence is
  represented at different spatial and temporal scales. This is a
  representation-sensitivity study, not a causal study."
- **Context if asked:** the workspace totals (`247` experiments, `148`
  completed, `99` failed) include synthetic development runs. The selected
  experiment is the empirical five-year NOAA pilot.

### Step 2 - Study definition and domain horizon

- **Tab:** Overview, then Dataset Explorer.
- **Point at:** Bay of Bengal `5°N-15°N, 80°E-90°E`; `0.25°` grid; `1,600` grid
  cells (`1,517` ocean, `83` land-masked); `2021-01-01` to `2025-12-31`;
  `1,826` expected days; effective ocean area `1,152,651.66 km²`.
- **Say:** "The domain and period are fixed. Only the representation changes.
  That is what makes the comparison controlled."

### Step 3 - Physical NetCDF archive

- **Tab:** Dataset Explorer.
- **Point at:** `1,826` daily NetCDF files, the cache manifest, and
  `COMPLETE ARCHIVE COVERAGE`; temporal and mean spatial coverage are both
  `100%`; missing dates `0`.
- **Honesty note:** the coverage endpoint also reports `3` invalid files and
  `1` duplicate file. They are excluded; `1,826` unique valid dates remain and
  the manifest carries `1,826` checksums. The archive is complete, not
  error-free on disk.
- **Say:** "The run uses the real archive. It does not download or synthesize a
  substitute during the demo."

### Step 4 - Baseline observational finding

- **Tab:** Representations.
- **Point at:** `REP_0` (`0.25°`, daily), the `BASELINE` card.
- **Show:** trend `+0.08074 °C/yr`; HAC SE `0.02540`; p `0.0015`.
- **Say:** "The baseline estimate is a positive trend over five years. Its p value
  of 0.0015 holds only at the default 8-day HAC bandwidth; at 30 days it is
  0.0637. Adding a semiannual cycle lowers the trend to 0.0575 °C per year.
  That is the primary estimate. The screen shows the annual-only run. The trend
  is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags), so the p value is not evidence of
  warming."
  The full table is in [README §8.1](../README.md).
- **Do not:** confuse this with the synthetic experiments in the workspace
  summary; the active experiment is the empirical pilot.

### Step 5 - Controlled alternative representations

- **Tab:** Representations.
- **Show:** `REP_1` weekly (`W-MON`, `N=262`), `REP_2` monthly (`MS`, `N=60`),
  `REP_3` `0.50°`, `REP_4` `1.00°`.
- **Say:** "Each alternative changes one factor at a time under SDR-003. The
  source evidence and the domain are held fixed."

### Step 6 - Re-estimation matrix

- **Tab:** Representations.
- **Show:** trend span `+0.07944` to `+0.08182 °C/yr`; maximum absolute
  discrepancy `|Δtrend| = 0.00130 °C/yr` (exact `0.001296`).
- **Say:** "The point estimates barely move. The scientific question is whether
  they are *equivalent* once uncertainty is accounted for. That is the job of
  the TOST analysis."

### Step 7 - TOST stability analysis

- **Tab:** Stability Analysis.
- **Show:** configured margin `PROT = ±0.010 °C/yr` (exploratory, SDR-011); `2 STABLE` (`REP_3`,
  `REP_4`), `2 INCONCLUSIVE` (`REP_1`, `REP_2`), `0` directional reversals.
- **Detailed values:** the temporal comparisons use an independent
  cross-cadence SE and return TOST p-values near `0.46` (`0.4563` for weekly,
  `0.4574` for monthly).
- **Say:** "Spatial aggregation is stable. Weekly and monthly equivalence at this
  margin is not testable with five years of data, because the cross-cadence
  uncertainty is too wide. It does not show that the effect is small, reversed
  or gone."

### Step 8 - Representation Sensitivity Index

- **Tab:** Stability Analysis (the full RSI panel is below the TOST table).
- **Show:** `RSI = 0.600` at 3 dp; `0.5996` at 4 dp; category
  `Representation-Sensitive`; temporal sub-index `0.200`; spatial sub-index
  `0.999`; coverage `4/4` (`100%`); dimension weights `50% / 50%`.
- **Cross-check:** the Interpretation card labeled
  **EXPERIMENT REPORT RSI (SDR-008 OPTION A)** prints `0.5996`.
- **Navigation note:** the in-app stepper's step 8 opens Attribution, where the
  RSI weights and source label are shown. Click **Stability Analysis** for the
  full panel.
- **Say:** "This is a provisional descriptive index, not a calibrated decision
  metric. The value reflects the two temporal inconclusives. With five years of
  data it cannot exceed about 0.60 for these four alternatives, so 0.5996 is not
  evidence of moderate stability. It does not establish scientific validation."

### Step 9 - Multidimensional attribution

- **Tab:** Attribution.
- **Show:** mean observed difference `0.001188 °C/yr` for temporal averaging and
  `0.000022 °C/yr` for spatial coarsening; largest difference in `REP_1`
  (`|Δ| = 0.001296 °C/yr`).
- **Do not quote** the percentages on screen. Both differences are below the
  `±0.010 °C/yr` margin.
- **Say:** "These are shares of observed differences, not causes. Both
  differences are below our margin, so the split supports no conclusion.
  Interactions are not modeled."

### Step 10 - Multisource catalogue and inventory

- **Tab:** Multisource.
- **Show:** the authenticated catalogue (NOAA OISST, ARGO, RAMA/BOBOA) and the
  tenant's six source datasets.
- **Key inventory:**
  - ARGO Full (`argo_b12b502e0dbd`): `18` floats, `57` profiles, `8,152`
    QC-accepted measurements, `7` explicit vertical bins from `0` to `2,000 m`;
    `11` accepted observations deeper than `2,000 m` (observed maximum
    `2,014.696 m`) are disclosed outside the bins.
  - RAMA 8s65e (`rama_492a38ce44cd`): `1,141` QC-accepted measurements across
    `3` profiles, station at `8°S, 65°E` (outside the Bay of Bengal box).
  - BOBOA (`rama_d8316ed2aa34`): `735` raw measurements, **`0` QC-accepted**
    values (Jan 2021); only `1` value is finite, and it has no QC flag; `734` are missing/NaN.
- **Say:** "These are previously ingested, descriptive inventories. This demo
  does not ingest new observations."
- **If asked why the default overlay is `NOT_COMPATIBLE`:** RAMA 8s65e is
  outside the study box; the compatibility engine correctly refuses spatial
  and temporal overlap. That is a feature, not a failure.

### Step 11 - Descriptive colocation diagnostic

- **Tab:** Multisource.
- **Action:** in **Select overlay dataset**, choose
  **BoB Genuine ARGO Surface 0-5m (Jan 2024)** (`argo_b404b0150aa7`).
- **Show:** overall `COMPATIBLE_WITH_LIMITATIONS`; diagnostic status
  `DESCRIPTIVE_ONLY`; `294` colocated pairs; `23` matched NOAA dates; mean bias
  `+0.070436 °C` (in-situ minus NOAA); RMSE `0.257068 °C`; near-surface cutoff
  `≤ 5.0 m`.
- **Disclosure if the UI still shows older values:** the 2026-12-15 demo
  payload displayed `+0.0729 °C` / `0.2595 °C`. The genuine re-execution in
  `docs/evidence/seven_dimension_representation_evidence/` records
  `+0.070436 °C` / `0.257068 °C` (cluster mean `+0.073837 °C`, MAE `0.166129 °C`,
  `57` platform-day clusters, `18` platforms). The deterministic payload is
  preserved byte-for-byte, so its historical limitations text is not rewritten.
- **Say:** "This is nearest-cell, point-to-grid colocation. It is descriptive.
  Cross-sensor TOST is `UNSUPPORTED`, because the sampling geometries and depth
  semantics do not support an equivalence claim. ARGO–OISST agreement is also
  not independent source validation, because OISST bias correction uses in-situ
  observations including ARGO."

### Step 12 - Researcher interpretation

- **Tab:** Interpretation.
- **Show:** synthesis cards bound to persisted results; the report RSI card
  (`0.5996`, `Representation-Sensitive`, provisional); the replay card
  (`NOT_RUN`).
- **Say:** "Every statement here is traceable to a persisted artifact,
  comparison, or provenance record. The interpretation layer does not invent
  free-text claims."

### Step 13 - Provenance and replay status

- **Tab:** Provenance.
- **Show:** canonical provenance SHA-256
  `c25ff2166947849a9a4fcd072e0fd84a39508b5c1fd783a103e5261ebb2758ce`;
  source file checksum
  `e87563593974ffe819dd43fa501512b19be769ff73a24c4df2b363929c135635`;
  `15` artifacts (`5` representations × `3` artifact types).
- **Optional live proof:** download the `REP_0` NetCDF artifact and compare its
  checksum (see §11.3). Expected size `99,430,132` bytes; SHA-256
  `2710ad4adf41cd6a8123cd029c40b3f8d6d4fc55104d4be85c9901faf1c40cf2`.
- **Replay:** there is no replay record for this experiment. Reports and the
  Interpretation replay card show `Replay Status: NOT_RUN`.
- **Say:** "Provenance binds the inputs, software context, and artifacts.
  Replay has not been run in this demo, so we do not claim replay
  reproducibility. The checksum proves the artifact is the persisted one."

---

## 8. Closing steps 14 and 15

### Step 14 - Reports and exports

- **Tab:** Reports.
- **Show:** the preview and the three download buttons.
- **Verified exports (2026-12-15):**

| Format | Filename | Size |
|---|---|---|
| Markdown | `oceanx_stability_report_exp_noaa_oisst_20210101_20251231.md` | `17,611` B |
| JSON | `oceanx_experiment_exp_noaa_oisst_20210101_20251231.json` | `286,018` B |
| CSV | `oceanx_comparisons_exp_noaa_oisst_20210101_20251231.csv` | `895` B |

- **Point at in the report:** overall `INCONCLUSIVE`; maximum absolute trend
  discrepancy `0.001296 °C/yr`; `PROT ±0.0100 °C/yr`; `UNSUPPORTED` is counted
  separately from `INCONCLUSIVE`; the governance disclosure.
- **Say:** "The report is the audit surface. The dashboard is the summary."

### Step 15 - Decision summary and limitation statement

No new screen is required. State:

1. The platform is `DEMONSTRABLE WITH LIMITATIONS`.
2. The scientific hypothesis remains `INCONCLUSIVE`.
3. Calibration is `CALIBRATION_ACCEPTED`; `SCIENTIFICALLY_VALIDATED = 0`.
4. Docker is unavailable on this host and is not required for the demo.
5. Replay is `NOT_RUN`; real-fixture Playwright E2E is opt-in and was not run
   for this demo.
6. Claim boundary: surface-only OISST, one region and period, five of seven
   representation dimensions fully executable, `depth_regime` partial
   (descriptive slices only), `source_composition` `PARTIALLY_IMPLEMENTED` (independence checks/feasibility API operational; no end-to-end comparison),
   cross-depth/cross-sensor statistical inference `UNSUPPORTED`, RSI provisional. ARGO–OISST agreement is not independent
   source validation.

---

## 9. Optional honest-failure demonstration (2 minutes)

Use this if the mentor asks how failures are handled.

1. **Experiments** → search `28684860-c09c-4c08-97d7-fd81254d88ca` (or
   `Alpha Confidential Experiment`).
2. Point at: status `FAILED`, mode `SYNTHETIC`, created `2026-11-27`.
3. Click **Open**, then click **Execution Monitor**.
4. Show: stage label `Failed - execution halted`; `0/5` representations,
   `0/4` comparisons; diagnostic: insufficient valid observations to compute
   HAC inference (minimum `30`; the run had `10`, `2`, `1`, `10`, `10`).
5. **Say:** "The pipeline failed closed. It persisted the failure and the
   diagnostic instead of fabricating a result. This is a synthetic development
   run, not the empirical pilot."

After this optional section, reselect the empirical experiment with the §6 deep
link before any further discussion.

---

## 10. Likely mentor questions

| Question | Answer |
|---|---|
| Why is the overall result `INCONCLUSIVE`? | The spatial comparisons are stable, but weekly and monthly equivalence at `±0.010 °C/yr` is not testable with five years of data: the cross-cadence uncertainty is too wide. |
| Why not call the trend robust? | Point estimates are close, but TOST equivalence is not established for the temporal alternatives. `STABLE` requires the equivalence interval to fit inside the margin. |
| Are the 99 failed experiments a problem? | They are persisted synthetic/development runs. The empirical pilot is a separate `full_archive` experiment. The failure path is visible by design. |
| What is the difference between `INCONCLUSIVE` and `UNSUPPORTED`? | `INCONCLUSIVE` means the comparison was valid but uncertainty is too wide. `UNSUPPORTED` means the analysis cannot legitimately be performed with this data product. |
| Why does the RSI show `0.600` and `0.5996`? | The Stability panel rounds to 3 dp; the Interpretation/report card prints 4 dp. Both come from the same persisted score `0.5995581764290283`. |
| Is there a separate canonical governance RSI? | No. The reported provisional RSI is `0.5995581764290283`, the mean of the four specified scores (SDR-010). An earlier value, `0.5959143907173985`, is withdrawn: no computation produces it. |
| Is the `±0.010 °C/yr` margin justified? | No. It is exploratory (SDR-011). It equals the GCOS threshold for the stability of an SST data record, but that concerns drift of a record, not agreement between analyses. In the 22 committed sensitivity comparisons the labels are the same for every margin from 0.001 to 0.020 °C/yr. |
| Is the ocean warming? | The study does not establish that. The primary estimate is `+0.0575 °C/yr` with the semiannual cycle; it is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification). |
| Why 3 invalid files and 1 duplicate in the cache? | They are excluded from the valid-date count. `1,826` unique valid dates remain, matching the five-year calendar. The cache manifest records `1,826` checksums. |
| Can we run replay now? | No. There is no replay record (`NOT_RUN`), and starting one would write new verification data. The demo relies on provenance digests and artifact checksums instead. |
| Why is the Research Workbench empty? | The release database has `0` controlled investigations. This demo uses the experiment workflow. The Workbench is a separate evidence path and is intentionally not populated for this release. |
| Is Docker required? | No. Docker is not installed on this host; the API and compiled SPA run directly. Docker readiness remains `BLOCKED - DOCKER UNAVAILABLE`. |
| Is the multisource comparison a validation? | No. It is a descriptive nearest-cell diagnostic (`294` pairs, `+0.070436 °C`, RMSE `0.257068 °C`). Cross-sensor TOST is `UNSUPPORTED`, and ARGO–OISST agreement is not independent source validation because OISST bias correction incorporates in-situ observations including ARGO. |
| Why does the "latest scientific" card show a synthetic run? | The workspace summary reports the latest persisted record across development runs. The active empirical experiment is selected explicitly in §6. |

---

## 11. Verification and teardown

### 11.1 Stop the server

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess }
```

### 11.2 Verify the release database is unchanged

```powershell
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
(Get-Item data\oceanx_experiments.db).Length
```

Expected:

```text
DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461
21360640
```

### 11.3 Optional artifact checksum proof

```powershell
$headers = @{ "X-API-Key" = "key-tenant-alpha" }
$out = Join-Path $env:TEMP "oceanx_rep0.nc"
Invoke-WebRequest `
  "http://127.0.0.1:8000/api/v1/experiments/exp_noaa_oisst_20210101_20251231/artifacts/art_REP_0_netcdf_dataset_2710ad4a/download" `
  -Headers $headers -OutFile $out
(Get-Item $out).Length
(Get-FileHash $out -Algorithm SHA256).Hash
```

Expected: `99,430,132` bytes and
`2710AD4ADF41CD6A8123CD029C40B3F8D6D4FC55104D4BE85C9901FAF1C40CF2`.

### 11.4 Verify the artifact tree

```powershell
(Get-ChildItem data\artifacts -Recurse -File).Count
(Get-ChildItem data\artifacts -Recurse -File | Measure-Object Length -Sum).Sum
```

Expected: `2517` files, `16,273,546,325` bytes.

### 11.5 Cleanup

`scratch/` is gitignored. The demo copy may be kept for a repeat run or removed:

```powershell
Remove-Item scratch\demo\oceanx_demo.db -Force -ErrorAction SilentlyContinue
```

Do **not** delete `data/artifacts`, `data/cache`, or `data/sources`.

---

## 12. Fallback table

| Failure | Fallback |
|---|---|
| Port 8000 occupied | Inspect with `Get-NetTCPConnection -LocalPort 8000`; stop only your own demo server, or use `--port 8001` and change the URL |
| `frontend/dist` missing or stale | `cd frontend; npm ci; npm run build`; restart the API |
| UI loads but API calls return 401 | Re-enter `key-tenant-alpha`; leave tenant blank; reload the tab |
| API starts but UI shows a blank page | Confirm `Mounted static frontend from ...frontend\dist` in the server log; hard-refresh with `Ctrl+F5` |
| Flagship experiment not in recent list | Use the §6 deep link or search by exact ID |
| Coverage panel shows zero files | `OCEANX_DATA_DIR` must point at `data`; the demo uses `data/cache` |
| Artifact download fails | Confirm `OCEANX_ARTIFACT_DIR=data\artifacts`; confirm the 15 artifact rows are visible |
| Report generation unavailable | The experiment must be terminal (`COMPLETED`) and selected; reselect the flagship |
| RSI looks rounded | Stability shows `0.600`; Interpretation/report show `0.5996`; both are the same score |
| Mentor asks for Docker | State Docker is unavailable; show the static compose/YAML tests and the fail-closed startup evidence |
| Mentor asks for replay | State `NOT_RUN`; do not launch it during the demo; show the provenance digest and artifact checksum instead |
| Wrong experiment is active | Reopen the §6 deep link; all guide values assume the empirical pilot |

---

## 13. Verification log for this guide

All checks below were executed on 2026-12-15 against the demo server on
`127.0.0.1:8000`, using `scratch/demo/oceanx_demo.db` and the real
`data/artifacts` tree.

| Check | Result |
|---|---|
| Health | `200`, status `healthy`, version `0.5.0` |
| UI root | `200`, compiled SPA served |
| Workspace summary (tenant) | `247` experiments: `148` completed, `99` failed; `1,826` days; `100%` coverage |
| Flagship result | trend `+0.08074 °C/yr` (annual-only run as shown; primary estimate `+0.0575`, SDR-012); HAC SE `0.02540`; RSI `0.5995581764290283`; temporal `0.200`; spatial `0.999`; coverage `4/4` |
| Comparisons | `2 STABLE`, `2 INCONCLUSIVE`, `0` reversals |
| Artifacts | `15` (`5` reps × `3` types) |
| Artifact download | `99,430,132` bytes; SHA-256 matches metadata |
| Report exports | Markdown `17,611` B; JSON `286,018` B; CSV `895` B |
| Multisource (ARGO surface) | 2026-12-15 demo payload: `294` pairs; `23` dates; `+0.0729 °C`; RMSE `0.2595 °C`; `DESCRIPTIVE_ONLY`. Genuine re-execution: `+0.070436 °C`; RMSE `0.257068 °C` (historical demo value retained; see evidence package) |
| Evaluation benchmark | `6/6` synthetic scenarios; accuracy `1.0`; false stable/instability rates `0.0` |
| Failed-run example | `FAILED`, `SYNTHETIC`, diagnostic persisted |
| Release DB | `21,360,640` bytes; SHA-256 unchanged |
| Backend suite (release evidence) | `1,384` passed, `6` skipped, `0` failed |
| Frontend suite (release evidence) | `200` tests in `18` files passed; typecheck, lint, build exit `0` |
| Synthetic E2E | `39/39` passed; repository fixtures byte-identical |

The backend and frontend suite lines are release-candidate evidence from the
same worktree, not checks re-run during the live demonstration. The live demo
checks are the rows above them.

---

## 14. Evidence map

| Claim | Where to find it |
|---|---|
| Release readiness and current limitations | `docs/validation/POST_PHASE5A_RELEASE_READINESS_AUDIT.md` §15 |
| Evidence index | `docs/validation/FINAL_EVIDENCE_INDEX.md` §15 |
| RSI specification and reported value | `docs/RSI_SPECIFICATION.md`; `docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md` (SDR-010 to SDR-012) |
| Scientific methodology | `docs/SCIENTIFIC_METHODOLOGY.md` |
| Claim/evidence register | `docs/validation/OCEANX_CLAIM_EVIDENCE_REGISTER.md` |
| Known limitations | `docs/validation/KNOWN_LIMITATIONS.md` |
| Artifact reconciliation manifest | `docs/validation/artifact-reconciliation-manifest.json` |
| Backend full-suite log | `C:\Users\admin\AppData\Local\Temp\opencode\backend_full_pytest_venv.log` |
| Runtime DB (do not modify) | `data/oceanx_experiments.db` |
| Demo DB (disposable) | `scratch/demo/oceanx_demo.db` |
| Persisted artifacts | `data/artifacts/` |
| NetCDF archive and manifest | `data/cache/` |
| Multisource catalogue | `data/sources/multisource_catalog.db` |

---

## Appendix A - API smoke test (optional, technical audience)

With the demo server running and `key-tenant-alpha`:

```powershell
$h = @{ "X-API-Key" = "key-tenant-alpha" }
$base = "http://127.0.0.1:8000/api/v1"

(Invoke-RestMethod "$base/health").status
(Invoke-RestMethod "$base/experiments/workspace-summary" -Headers $h).experiments
(Invoke-RestMethod "$base/experiments/exp_noaa_oisst_20210101_20251231" -Headers $h) |
  Select-Object experiment_id, status, overall_stability, rsi_score
(Invoke-RestMethod "$base/experiments/exp_noaa_oisst_20210101_20251231/comparisons" -Headers $h).PSObject.Properties.Name
```

Expected: `healthy`; experiment counts `247/148/99`; flagship `COMPLETED`,
`INCONCLUSIVE`, `0.5995581764290283`; four comparison keys
`REP_0_vs_REP_1` through `REP_0_vs_REP_4`.

---

## Appendix B - Presentation checklist

- [ ] Release DB hash verified before the copy.
- [ ] Demo DB created from the read-only source.
- [ ] Server started; health `200`; UI root `200`.
- [ ] Signed in as `key-tenant-alpha`; tenant blank.
- [ ] Empirical flagship selected; identity matches §6.
- [ ] Browser zoom `100%`; window at least `1440 × 900`.
- [ ] Stability tab opened once so the RSI panel is warm.
- [ ] Multisource ARGO surface selected for step 11.
- [ ] Report exports downloaded once to confirm the filenames.
- [ ] Replay left untouched (`NOT_RUN`).
- [ ] Release DB hash re-verified after the demo.
- [ ] Claim boundary stated in the closing summary.

---

*End of guide. The scientific result is `INCONCLUSIVE`; the demonstration is
successful precisely because the platform reports that honestly.*
