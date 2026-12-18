# Mentor Demonstration Runbook — Empirical Representation-Aware Stability

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-MENTOR-DEMONSTRATION-RUNBOOK`
- **Date:** 2026-12-12
- **Branch:** `reconcile/local-improvements`
- **Purpose:** Run a 14-step academic mentor demonstration of OceanX using
  persisted empirical investigations, inspectable provenance, exact replay, and
  honest scientific limitations. No demonstration mode, hardcoded result, or
  fabricated evidence is used.
- **Scope:** Research Workbench, controlled investigation
  `inv_21594d304d98`, with backup `inv_37d68b4bb6f3`, against a scratch database.

> **Update 2026-12-17.** Current canonical capability is **5 of 7 fully
> executable**; `depth_regime` is partial (descriptive slices only) and
> `source_composition` is `SCHEMA_ONLY`, with cross-depth/cross-sensor inference
> `UNSUPPORTED`. This runbook's persisted
> investigation (`inv_21594d304d98`) was generated under the 2026-12-12
> capability map; where steps below describe persisted capability metadata as
> "temporal window partial / depth unsupported / source schema only", treat that
> as the historical persisted snapshot and use the current capability guide in
> the app plus `REPRESENTATION_DIMENSION_VALIDATION.md` for current status.

> **Data safety.** Every command in this runbook points at
> `scratch/final_audit/ui_runtime/ui_inspect.db` (schema v7, 24 persisted
> investigations). The real database (`data/oceanx_experiments.db`, schema v3)
> is never opened for writes and is not used for this demonstration. The
> original artifact tree under `C:\Users\admin\Desktop\Mini-Project\data` is
> read-only. Do not run artifact repair `--apply`. Do not commit or push.

---

## 1. At a glance

| Item | Primary | Backup |
|---|---|---|
| Investigation | `inv_21594d304d98` | `inv_37d68b4bb6f3` |
| Display name | `STRESS UI Empirical Investigation mxis5l34` | `STRESS UI 2Y Monthly mxj1m8yl` |
| Evidence | `REAL_NOAA_OISST_EMPIRICAL`, `is_synthetic=false` | `REAL_NOAA_OISST_EMPIRICAL`, `is_synthetic=false` |
| Period | 2021-01-01 → 2023-12-31 | 2021-01-01 → 2022-12-31 |
| Runs / alternatives | 7 persisted runs / 6 alternatives | 7 persisted runs / 6 alternatives |
| Overall status | `INCONCLUSIVE` | `INCONCLUSIVE` |
| Comparisons | 6 valid: 3 `STABLE`, 3 `INCONCLUSIVE`, 0 unsupported, 0 reversals | 6 valid: 3 `STABLE`, 3 `INCONCLUSIVE`, 0 unsupported, 0 reversals |
| Persisted investigation RSI | `0.5947101946403873` | `0.5918686947695138` |
| Replay (verified demo DB) | 2 × `EXACT_REPLAY`, `max_abs_diff=0` | 1 × `EXACT_REPLAY`, `max_abs_diff=0` |
| Report | 11 sections, Markdown + JSON + CSV | 11 sections, Markdown + JSON + CSV |

**Scientific governance values — state these exactly:**

- Overall scientific status: **`INCONCLUSIVE`**
- Calibration gate: **`CALIBRATION_NOT_ACCEPTED`**
- **`SCIENTIFICALLY_VALIDATED = 0`**
- Reported provisional RSI: **`0.5995581764290283`**, the mean of the four
  specified scores (SDR-010 in `docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`). It
  is near its ceiling of about 0.60 for this design and is not evidence of
  moderate stability.
- Withdrawn value: `0.5959143907173985`. No computation produces it (SDR-010).
- The `±0.010 °C/yr` margin is exploratory; no source justifies it (SDR-011).

The displayed investigation RSIs (`0.5947…`, `0.5919…`) are per-investigation
Option A values. They are **not** the reported governance RSI and must not be
presented as such.

---

## 2. Why these investigations were selected

### Primary — `inv_21594d304d98`

Selected because it is the strongest **empirical** controlled investigation
already persisted in the scratch database:

- `is_synthetic=false`; origin `REAL_NOAA_OISST_EMPIRICAL`.
- Seven persisted runs: one baseline and six alternatives.
- Three of the four executable representation dimensions are exercised here:
  spatial resolution, temporal resolution, and sampling density, including 2D
  combinations. Spatial subdomain is executable but is not part of this
  investigation.
- Mixed scientific outcomes: 3 `STABLE` and 3 `INCONCLUSIVE`, with zero
  reversals and zero unsupported comparisons — enough to explain both
  equivalence and inconclusiveness honestly.
- Full provenance: dataset SHA-256, six transformation IDs, config hashes,
  analysis lock, seeds, lineage hashes.
- A persisted exact replay with `max_abs_diff=0`.
- An 11-section report that preserves `INCONCLUSIVE` and
  `CALIBRATION_NOT_ACCEPTED`.
- Three-year window (1,095 daily timesteps) and 1,517 ocean cells, so the
  evidence is substantive without the longer runtime of the 5-year study.

### Backup — `inv_37d68b4bb6f3`

Selected because it is independent, empirical, complete, and simpler to explain:

- Two-year NOAA OISST baseline (2021–2022), 730 timesteps, cooling baseline
  `-0.0245 °C/yr` — useful for showing that the method is not written around a
  warming result.
- Same 7-run / 6-alternative structure and the same 3 `STABLE` / 3
  `INCONCLUSIVE` pattern.
- Exact persisted replay `creplay_inv_37d68b4bb6f3_070f4ae9`.
- Different dataset hash, config IDs, and lineage, so a switch makes stale data
  obvious.

### Deliberately not selected

| Candidate | Why not primary |
|---|---|
| `inv_d661db6a2e67` synthetic 5-year study | `is_synthetic=true`; zero-effect baseline; must be labelled synthetic and cannot prove empirical ocean evidence. |
| `inv_2a82c6c3cc2c` empirical 5-year study | Canonical `+0.0807 °C/yr` baseline (annual-only model; the primary estimate is `+0.0575 °C/yr`, not established as different from zero, SDR-012), but **no persisted replay** (`NOT RUN`); cannot support the replay step. |
| `inv_d5833e4dee5e` partial failure | `PARTIAL_FAILURE`; incomplete run set. |
| `inv_7349f5977a2f` 2-year study | Complete, but superseded by the cleaner 3-year primary and the dedicated 2-year backup. |
| Shorter 6-month `STRESS Concurrent Submission` runs | Only two runs; too little representation coverage. |

No new investigation was created for this demonstration.

---

## 3. Preconditions

| Item | Requirement |
|---|---|
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| Python | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| Node / frontend | `frontend/node_modules` installed; `frontend/dist` already built |
| Scratch DB | `scratch/final_audit/ui_runtime/ui_inspect.db`, schema v7, 24 investigations |
| Scratch DB SHA-256 (after this verification) | `5DFF6F16CF28AAA8C44EF2866FC19B91782DCBCA3D5FC2BB63073DE64CDC4AA5` |
| Data directory | `C:\Users\admin\Desktop\Mini-Project-reconciliation\data` |
| Artifacts | `C:\Users\admin\Desktop\Mini-Project\data\artifacts` (read-only) |
| Browser | Chrome-family browser connected to the workstation; no external network needed |
| Docker | Not required and not used |

The scratch database is git-ignored and is not part of a commit. If it is
missing, **do not build a new investigation to force a demo**. Use the
synthetic-labelled 15-step acceptance walkthrough in
`MVP_DEMONSTRATION_RUNBOOK.md`, or restore the scratch copy from the machine
where it was created. The real database has no investigation tables and cannot
serve this demonstration.

---

## 4. Start the application

Open PowerShell in the worktree:

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation

$env:OCEANX_ENV = "development"
$env:OCEANX_DEV_MODE = "1"
$env:OCEANX_DB_MIGRATION_POLICY = "manual"
$env:OCEANX_DB_PATH = "C:\Users\admin\Desktop\Mini-Project-reconciliation\scratch\final_audit\ui_runtime\ui_inspect.db"
$env:OCEANX_DATA_DIR = "C:\Users\admin\Desktop\Mini-Project-reconciliation\data"
$env:OCEANX_ARTIFACT_DIR = "C:\Users\admin\Desktop\Mini-Project\data\artifacts"
$env:OCEANX_ENFORCE_TEST_ISOLATION = "0"

& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m uvicorn `
  oceanx.api.main:app --host 127.0.0.1 --port 8022
```

Expected startup lines:

```text
Mounted static frontend from ...\frontend\dist
Database integrity verified: ok (foreign_key_violations=0)
Uvicorn running on http://127.0.0.1:8022
```

Health check in a second terminal:

```powershell
(Invoke-WebRequest -Uri "http://127.0.0.1:8022/api/v1/health" -UseBasicParsing).StatusCode
# 200
```

The production build in `frontend/dist` is mounted by the API. No separate Vite
server is needed. The verified URL is:

```text
http://127.0.0.1:8022/?tab=workbench&inv=inv_21594d304d98
```

The `inv` query parameter retains the selected investigation across a reload.
The Workbench may append an `exp=...` parameter; ignore it for the
demonstration.

---

## 5. Authenticate

1. On first load, click **Authenticate API** (top of the page). If already
   authenticated in this tab, the button reads **Session ••••lpha**.
2. Enter the same tenant-alpha local-development key documented in
   `MVP_DEMONSTRATION_RUNBOOK.md` §3. The key is intentionally **not repeated
   in this document**.
3. Leave the tenant override blank; the server derives `tenant_alpha` from the
   key. A mismatched override returns HTTP 403.
4. Click **Save Credentials**. The navigation shows the masked session key and
   the Workbench loads.

The key is stored in session-scoped memory/sessionStorage only. Closing the tab
clears it; re-authenticate after re-opening the browser. Do not place the key in
the demonstration script, screenshots, report, or notes.

---

## 6. The 14-step demonstration

### Step 1 — Introduce the research problem

- **Location:** Research Workbench page intro and Section 3
  (`3. Investigation Summary`).
- **Action:** No clicks. Read the research question and the baseline period.
- **Expected result:** “Does the Bay of Bengal empirical SST trend persist
  across multidimensional observation representations?”; Section 4 below shows
  `2021-01-01 → 2023-12-31`.
- **Supporting evidence:** persisted baseline finding `bf_7b36495e9be6`;
  `scratch/final_audit/prompt5/primary_evidence.txt`.
- **Say:** “A published trend is one representation of the evidence. The
  research question is whether that conclusion survives an equally defensible
  re-expression of the same observations.”
- **Disclose:** This is a stability/sensitivity study, not a causal study of
  why the ocean is warming, and not a global validation.

### Step 2 — Explain the research contribution

- **Location:** Section 1 (`1. Research Question, Dataset Selection & Baseline
  Configuration`) and Section 2 (`2. Multidimensional Representation Generator,
  Capability Guide & Validation Gate`), plus the calibration banner.
- **Action:** Scroll from Section 1 to Section 2. Point at the fixed baseline,
  the capability guide, and the `CALIBRATION_NOT_ACCEPTED` banner.
- **Expected result:**
  - `REAL NOAA OISST v2.1 EMPIRICAL`
  - Baseline configuration `evcfg_84f6dcbfb0209e97`
  - Spatial resolution, temporal resolution, sampling density, temporal window
    and spatial subdomain marked `EXECUTABLE` (this persisted investigation
    exercises the first three; subdomain is executable but not exercised here)
  - Depth regime `PARTIALLY SUPPORTED` and source composition `SCHEMA ONLY` in the
    current canonical map (the persisted 2026-12-12 investigation recorded
    `UNSUPPORTED` / `SCHEMA ONLY`; cross-depth/cross-sensor inference remains
    `UNSUPPORTED`)
  - Banner states the seasonal calibration gate is unresolved.
- **Supporting evidence:** capability contract tests
  (`tests/representation/test_capability_map_contract.py`); persisted
  investigation capability state.
- **Say:** “The contribution is not another trend estimator. It is a controlled
  representation stress test: one baseline, alternatives that change declared
  dimensions, one locked analysis procedure, equivalence testing, and explicit
  accounting of what could and could not be tested.”
- **Disclose:** Not all dimensions are executable; the calibration gate is not
  accepted; this demonstration does not execute new science.

### Step 3 — Open the selected investigation

- **Location:** Workbench investigation selector at the top of the page
  (`Select investigation in workbench`).
- **Action:** Select `inv_21594d304d98`. (The Workbench auto-selects the most
  recent investigation on a fresh load, which may be the backup
  `inv_37d68b4bb6f3`; always verify the ID.)
- **Expected result:** Selected investigation strip shows:
  - `inv_21594d304d98`
  - `STRESS UI Empirical Investigation mxis5l34`
  - `COMPLETED`
  - `7 persisted runs`
  - `EMPIRICAL EVIDENCE`
  - Section 3: overall `INCONCLUSIVE`; baseline warming `+0.0366 °C/yr`;
    `6` alternatives; `6` valid comparisons; `3 STABLE` / `3 INCONCLUSIVE`.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/01_primary_summary.png`;
  `runtime_verification.json`.
- **Say:** “This is an existing, persisted investigation; we are not creating a
  result for the demonstration.”
- **Disclose:** The `STRESS` prefix is a harness label. `is_synthetic=false` and
  `REAL_NOAA_OISST_EMPIRICAL` confirm the evidence is empirical NOAA OISST. The
  baseline configuration’s display name (`… mxis1j31`) is inherited from a
  configuration record and is not the failed investigation
  `inv_b7681029fc6b`.

### Step 4 — Inspect the original evidence and provenance

- **Location:** Section 3 `PROVENANCE TRACE` Steps 1–3; optionally Section 7
  `Inspect` on `REP_0`.
- **Action:** Read the dataset, period, origin, and SHA-256; note the six
  transformations and config hashes. Click `Inspect` on `REP_0` to open the
  Evidence Inspector.
- **Expected result:**
  - Dataset `noaa_oisst_v21_bob`, version `v02r01`
  - Period `2021-01-01 → 2023-12-31`
  - Origin `REAL_NOAA_OISST_EMPIRICAL`
  - Dataset SHA-256
    `0dd8f014c59c272bd5c2675176b44d842be98d18753c192e1a19add428d7fbd1`
  - Six transformation IDs, six hashes, changed dimensions
    `spatial_resolution, temporal_resolution, sampling_density`
  - Baseline config `evcfg_84f6dcbfb0209e97` v1, hash `84f6dcbf…`
  - Analysis lock `eb14c8f43b3889302b4da5d7103441568ea818e0fdd3155284008e015c1e5227`
  - Inspector: coverage `100%`, provider `NOAA High-Resolution Daily OISST v2.1 AVHRR-only`,
    run ID `run_eb6c4bdddf0b`, global seed `42`, lineage hash `bb64b9ad…`
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/03_primary_lineage.png`,
  `09_primary_inspector_alt2.png`, `primary_evidence.txt`.
- **Say:** “Every alternative traces to a recorded transformation and
  configuration. The provenance is read from the persisted investigation, not
  reconstructed from the presentation.”
- **Disclose:** This controlled investigation has no separate
  `experiment_evidence_links` or `result_artifacts` rows; provenance is embedded
  in the persisted runs, dataset hash, config hashes, analysis lock, and replay
  records. Do not claim separately registered result artifacts.

### Step 5 — Explain the baseline representation

- **Location:** Section 4 (`4. Baseline Representation & Reference Finding`).
- **Action:** Read the baseline card and the coverage/sample block.
- **Expected result:**
  - Resolution `0.25°`, temporal aggregation `daily`, sampling `100%`,
    depth representation `SURFACE_0_2M`
  - Period `2021-01-01 → 2023-12-31`; bounding box `5–15° lat, 80–90° lon`
  - Sample size `1,095`; cell observations `1,661,115`
  - Direction `Warming`; effect estimate `+0.0366 °C/yr`
  - Bootstrap 95% CI `[-0.2008, +0.2730] °C/yr`
- **Supporting evidence:** baseline finding `bf_7b36495e9be6`;
  `scratch/final_audit/prompt5/evidence/01_primary_summary.png`.
- **Say:** “The baseline is the fixed reference. It is not an alternative and it
  is excluded from alternative counts.”
- **Disclose:** The persisted baseline JSON records HAC SE `0.059778079236915506`,
  HAC p `0.5403263339989021`, and bootstrap SE `0.12335710822627138`; the
  bootstrap interval includes zero. The UI card shows the bootstrap interval;
  do not present the baseline as a statistically significant warming finding.

### Step 6 — Show the alternative representations

- **Location:** Section 5 (`5. Alternative Representations (6)`).
- **Action:** Scroll through the six cards and read the names, dimensions, and
  status badges.
- **Expected result:**
  - `REP_ALT_1` `1D Spatial (0.5°)` — `STABLE`
  - `REP_ALT_2` `1D Temporal (weekly)` — `INCONCLUSIVE`
  - `REP_ALT_3` `1D Sampling (50%)` — `STABLE`
  - `REP_ALT_4` `2D Spatial(0.5°) + Temporal(weekly)` — `INCONCLUSIVE`
  - `REP_ALT_5` `2D Temporal(weekly) + Sampling(50%)` — `INCONCLUSIVE`
  - `REP_ALT_6` `2D Spatial(0.5°) + Sampling(50%)` — `STABLE`
  - Counts: `SUCCESS 3`, `INCONCLUSIVE 3`, `FAILED 0`, `UNSUPPORTED 0`.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/01_primary_summary.png`;
  persisted config records.
- **Say:** “These are persisted alternative configurations, not copies with
  different labels. Each one changes a declared representation choice.”
- **Disclose:** The 2D cards change two dimensions at once, so they are stress
  tests rather than pure one-factor attributions. `REP_ALT_4`, `REP_ALT_5`, and
  `REP_ALT_6` carry a configuration-gate `WARNING`, but remain eligible
  comparisons.

### Step 7 — Explain which dimensions changed

- **Location:** Section 5, the `CHANGED REPRESENTATION` rows on each card;
  Section 3 provenance Step 2; Section 2 capability guide.
- **Action:** Compare the original and transformed values on each card.
- **Expected result:** Only these dimension changes are present:
  - Spatial resolution: `0.25° → 0.5°`
  - Temporal resolution: `daily → weekly`
  - Sampling density: `100% → 50%`
  - No depth, temporal-window, observation-subset, source-composition, or
    spatial-subdomain change.
- **Supporting evidence:** Section 3 Step 2 (`CHANGED DIMENSIONS`); six
  transformation hashes; `runtime_verification.json`.
- **Say:** “The baseline configuration and the analysis procedure stay fixed;
  only the declared representation dimensions move.”
- **Disclose:** Temporal window now executes (daily cadence, more than one month, span of
  at least 365.25 days),
  spatial subdomain is supported elsewhere, depth and source composition are
  partial (descriptive ingestion/validation only), and cross-depth/cross-sensor
  statistical inference is `UNSUPPORTED`. None of those dimensions is being
  claimed here.

### Step 8 — Inspect the repeated analysis results

- **Location:** Section 7 (`7. Execution Telemetry & Inspectable Runs`).
- **Action:** Read the stats, then click `Inspect` on `REP_ALT_2`.
- **Expected result:**
  - `COMPLETED`; `7 / 7` runs; `3 / 3` success/inconclusive execution outcomes;
    `0 / 0` failed/unsupported; runtime `42.24s`.
  - Table: seven rows `REP_0`…`REP_ALT_6` with effect, delta, and scientific
    stability.
  - `REP_ALT_2` Inspector: effect `+0.0367 °C/yr`, delta `+0.0001`,
    sample `157`, SE method `independent`, independent SE `0.176147`, paired SE
    `0.038422`, paired 95% CI `[-0.3451, +0.3453]`, TOST p `0.477603`,
    stability `INCONCLUSIVE`, comparison `REP_0_vs_REP_ALT_2`, eligibility
    `ELIGIBLE`, counted as evidence `Yes`.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/04_primary_telemetry.png`,
  `09_primary_inspector_alt2.png`.
- **Say:** “Execution status answers ‘did it run?’ Scientific status answers
  ‘what does the comparison support?’ They are deliberately separate.”
- **Disclose:** `SUCCESS` is an execution outcome, not a stability verdict.
  Weekly alternatives have `n=157`, so their intervals are wider.

### Step 9 — Compare findings against the baseline

- **Location:** Section 5 cards and Section 7 table; Section 3 scientific
  comparison counts.
- **Action:** Read each delta and paired interval.
- **Expected result:**
  - Deltas: `-0.0002`, `+0.0001`, `-0.0003`, `-0.0001`, `-0.0009`, `-0.0003 °C/yr`
  - All `|Δtrend| ≤ 0.0009 °C/yr`
  - `3 STABLE` (spatial 0.5°, sampling 50%, spatial+sampling)
  - `3 INCONCLUSIVE` (weekly, spatial+weekly, weekly+sampling)
  - `0` reversals; `0` unsupported; `0` failed/ineligible.
- **Supporting evidence:** Section 5 comparison lines; `primary_evidence.txt`.
- **Say:** “The point estimates are close. The inferential question is whether
  they are equivalent under uncertainty, not whether the decimal values are
  identical.”
- **Disclose:** The inconclusive comparisons are wide, not reversed. `3/6`
  stable does not make the overall finding stable.

### Step 10 — Inspect stability and instability attribution

- **Location:** Section 6 (`6. Multidimensional Stability Profile & Non-Causal
  Attribution`), lower attribution block.
- **Action:** Read the attribution mode, interaction flag, and explanatory text.
- **Expected result:**
  - `Attribution Mode: none_observed`
  - `Interaction Detected: NO`
  - “No statistically established instability or conclusion flip observed
    across valid comparisons.”
  - Text states that all attributions are observational statistical
    associations, not physical causation.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/02_primary_stability_profile.png`;
  stability profile API `attribution`.
- **Say:** “Attribution tells us which representation axis is associated with
  movement in the finding. If there is no established instability, there is
  nothing to attribute.”
- **Disclose:** This is associational. It does not explain why the ocean is
  warming and does not establish a causal mechanism.

### Step 11 — Explain inconclusive and unsupported outcomes

- **Location:** Section 6 warnings and the `Scope limitations (6)` disclosure;
  Section 3 counts; Section 1 unsupported note.
- **Action:** Expand `Scope limitations (6)` and read the warning and the six
  limitations.
- **Expected result:**
  - Warning: `3 valid comparison(s) remained INCONCLUSIVE; precision is
    insufficient to establish equivalence.`
  - `INCONCLUSIVE` count `3`; `UNSUPPORTED` count `0`; failed/ineligible `0`.
  - Scope limitations include:
    1. `CALIBRATION_NOT_ACCEPTED` with the MA(1) θ=+0.40 holdout result
       `60/3982 = 1.51%` (Wilson 95% CI 1.17%–1.93%).
    2. Attribution is associational, not causal.
    3. OISST is surface-only (~0.2 m); depth stability is `NOT_ASSESSED`.
    4. Leave-one-source-out describes source dependency, not instrument
       validity.
    5. `UNSUPPORTED` is not evidence of stability, instability, or
       inconclusiveness.
    6. Nested-subdomain comparisons change the geographic estimand.
  - Four profile dimensions are `NOT_ASSESSED` (Temporal Window, Depth,
    Observation Subset, Spatial Subdomain, Source Composition — five tiles
    including source composition).
- **Supporting evidence:** persisted stability profile
  `scope_limitations`; `runtime_verification.json`.
- **Say:** “`INCONCLUSIVE` means the interval was too wide to establish
  equivalence or a difference. `UNSUPPORTED` means the analysis cannot
  legitimately be performed. `FAILED` is an execution outcome. They are not
  interchangeable.”
- **Disclose:** No unsupported comparison appears in this investigation; the
  unsupported cases are demonstrated elsewhere (for example, depth-request
  refusal). Do not claim depth stability or cross-sensor equivalence.

### Step 12 — Inspect the overall stability profile

- **Location:** Section 6 dimension tiles; Section 3 overall status.
- **Action:** Read all eight tiles and the overall badge.
- **Expected result:**
  - Spatial Resolution `MEDIUM`, `n=3/3`
  - Temporal Resolution `INCONCLUSIVE`, `n=3/3`
  - Sampling Density `MEDIUM`, `n=3/3`
  - Temporal Window / Season `NOT_ASSESSED`, `n=0/0`
  - Depth Regime `NOT_ASSESSED`, `n=0/0`
  - Observation Subset `NOT_ASSESSED`, `n=0/0`
  - Spatial Subdomain `NOT_ASSESSED`, `n=0/0`
  - Source Composition `NOT_ASSESSED`, `n=0/0`
  - Overall `INCONCLUSIVE`; persisted RSI `0.5947`.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/02_primary_stability_profile.png`;
  stability-profile API `dimension_profiles`.
- **Say:** “This is a multidimensional profile, not a single score. It shows
  which dimensions were actually tested and which remain unsupported or
  unassessed.”
- **Disclose:** `0.5947` is the persisted investigation RSI (Option A), not the
  reported provisional RSI `0.5995581764290283` (SDR-010). The earlier value
  `0.5959143907173985` is withdrawn. The temporal axis is `INCONCLUSIVE`, so the
  overall finding cannot be called stable.

### Step 13 — Demonstrate replay verification

- **Location:** Section 8 (`8. Investigation Replay & Research Report Export`).
- **Action:** Read the persisted history, then click `Verify Deterministic
  Replay` once. Wait for the new row; do not double-click.
- **Expected result:**
  - Verified demo DB: history count `(2)`:
    - `creplay_inv_21594d304d98_94663ebd` — `EXACT_REPLAY`,
      `verified=true`, `max_abs_diff=0`
    - `creplay_inv_21594d304d98_0c8c7a46` — `EXACT_REPLAY`,
      `verified=true`, `max_abs_diff=0`
  - Pristine copy: history count `(1)` with `…94663ebd`; clicking replay appends
    a new row.
  - Replay detail table: baseline parity `true`, run parity `true`,
    classification parity `true`, lineage hash parity `true`; every per-config
    effect/delta/outcome/stability/lineage diff is `0`/`true`.
  - Typical duration: roughly 20–40 seconds; the request timeout is 120 s.
- **Supporting evidence:** `scratch/final_audit/prompt5/evidence/05_primary_replay_export.png`;
  `replays` API; `runtime_verification.json`.
- **Say:** “Replay re-executes the persisted investigation from recorded inputs
  and checks numerical and lineage parity. It does not create a new
  investigation or a new scientific finding.”
- **Disclose:** Replay is a reproducibility check, not scientific validation. It
  appends one replay row to the scratch database (never the real database). If
  the replay button is unavailable, see Recovery §8.

### Step 14 — Open the final report and its evidence

- **Location:** Section 8 report traceability block and Markdown preview;
  `Export JSON`, `Export CSV`, `Export Markdown`.
- **Action:** Read the preview header and export all three formats.
- **Expected result:**
  - Report header: `REAL_NOAA_OISST_EMPIRICAL`, `is_synthetic=False`,
    lifecycle `COMPLETED`.
  - Overall `INCONCLUSIVE`; `6` valid comparisons; `3` inconclusive; RSI
    Option A `0.5947101946403873`; replay `EXACT_REPLAY`; replay count `2` on
    the verified DB; limitations present.
  - JSON: 11 section keys, 73,466 B; CSV: 7 data rows, 30 columns, 5,526 B;
    Markdown: 6,254 B.
  - Filenames:
    - `oceanx_investigation_inv_21594d304d98.json`
    - `oceanx_investigation_inv_21594d304d98.csv`
    - `oceanx_investigation_inv_21594d304d98.md`
- **Supporting evidence:** `scratch/final_audit/prompt5/exports/`;
  `verify_exports.py` output; `runtime_verification.txt`.
- **Say:** “The report is the audit surface. It preserves the execution outcomes
  separately from the scientific classifications, includes hashes and replay
  provenance, and states the limitations.”
- **Disclose:** The report still says `INCONCLUSIVE` and
  `CALIBRATION_NOT_ACCEPTED`. Exact replay does not change either. If the demo
  adds a replay, the report count increases; refresh the preview before
  exporting.

---

## 7. Expected-values cheat sheet

| Quantity | Expected |
|---|---|
| Primary baseline effect | `+0.036614824149701415 °C/yr` |
| Primary HAC SE / p | `0.059778079236915506` / `0.5403263339989021` |
| Primary bootstrap SE / 95% CI | `0.12335710822627138` / `[-0.2008, +0.2730]` |
| Primary sample | `1,095` timesteps; `1,661,115` cell observations; `1,517` cells |
| Primary valid comparisons | `6` |
| Primary stable / inconclusive / unsupported / failed | `3` / `3` / `0` / `0` |
| Primary reversals | `0` |
| Primary overall | `INCONCLUSIVE` |
| Primary persisted RSI | `0.5947101946403873` |
| Primary batch runtime | `42.24 s` |
| Primary dataset SHA-256 | `0dd8f014c59c272bd5c2675176b44d842be98d18753c192e1a19add428d7fbd1` |
| Primary analysis lock | `eb14c8f43b3889302b4da5d7103441568ea818e0fdd3155284008e015c1e5227` |
| Backup baseline effect | `-0.024502045667847586 °C/yr` |
| Backup HAC SE / p | `0.10688265041612481` / `0.8187450084264135` |
| Backup period / sample | `2021-01-01 → 2022-12-31`; `730` timesteps |
| Backup overall / RSI | `INCONCLUSIVE` / `0.5918686947695138` |
| Backup replay | `creplay_inv_37d68b4bb6f3_070f4ae9`, `EXACT_REPLAY`, diff `0` |

---

## 8. Recovery procedures

### 8.1 Backend startup fails

1. Check the port:
   `Get-NetTCPConnection -LocalPort 8022 -State Listen`.
2. If a stale instance owns the port, stop **that PID only**:
   `Stop-Process -Id <pid>`; do not kill every Python process.
3. Confirm the DB exists:
   `Test-Path scratch\final_audit\ui_runtime\ui_inspect.db`.
4. Check the schema read-only (must be `7`):
   `python -c "import sqlite3; ... schema_version ..."`.
5. Start uvicorn in the foreground to see the traceback. Keep
   `OCEANX_DB_MIGRATION_POLICY=manual`.
6. Do **not** migrate the real database, run artifact repair `--apply`, or point
   `OCEANX_DB_PATH` at `data/oceanx_experiments.db`.

### 8.2 Frontend cannot connect to the backend

1. Confirm the backend health endpoint returns `200`.
2. Open `http://127.0.0.1:8022/` — the API serves `frontend/dist`; do not open
   `frontend/dist/index.html` from disk.
3. Hard-refresh (`Ctrl+F5`). If using a Vite dev server, set
   `VITE_API_PROXY_TARGET=http://127.0.0.1:8022`; the verified path does not use
   Vite.
4. Check the browser Network panel for `/api/v1/...` failures. A `401` is an
   authentication problem, not a connectivity problem.

### 8.3 Authentication fails

1. Re-open **Session / API key**.
2. Use the existing tenant-alpha local-development key (see §5). Leave the
   tenant override blank.
3. `401`: the key is missing or not recognised; confirm `OCEANX_DEV_MODE=1`.
4. `403`: the tenant override conflicts with the key; clear it.
5. `sessionStorage` is cleared when the tab closes; re-authenticate after a
   restart.

### 8.4 Investigation data fails to load

1. The Workbench shows an error panel with a retry control.
2. Confirm the selected ID is `inv_21594d304d98`; if the list is empty, the
   backend is using the wrong DB or authentication failed.
3. Check the read-only API:
   `GET /api/v1/investigations/inv_21594d304d98` with the dev key.
4. If a deep link points to an ID the store does not contain, the Workbench
   self-heals to the latest persisted investigation and rewrites the URL. A
   blocking 404 panel instead means the store itself is wrong or empty (scratch
   DB path, authentication), not just a stale bookmark; do not substitute a
   different result silently.
5. Switch to the backup `inv_37d68b4bb6f3` and repeat; if both fail, stop and
   fix the environment.

### 8.5 An investigation is still executing

1. The Workbench shows an in-progress panel; replay and report export are
   disabled until a terminal state.
2. Select the `COMPLETED` primary or backup. Do not start a new investigation
   during the mentor demonstration.
3. If a run was started accidentally, let it finish in the scratch DB or select
   another investigation; never present partial output as final.

### 8.6 Replay is unavailable

1. If the replay history is empty, do not claim reproducibility. Use the
   backup, which has a persisted exact replay.
2. If the replay POST fails, read the backend log and the error notice; check
   that the investigation is terminal and the scratch artifacts are reachable.
3. A persisted replay row is enough for the demonstration; a failed new replay
   does not invalidate the original persisted evidence, but say so explicitly.
4. Do not run replay against the real database.

### 8.7 A report download fails

1. Confirm the report preview is visible; report generation needs a terminal
   investigation.
2. Verify the endpoint with `curl` and the dev key:
   `GET /api/v1/investigations/inv_21594d304d98/export?format=markdown`.
3. Check browser download permissions/pop-up blocking; the server returns
   `Content-Disposition: attachment` with the expected filename.
4. Fall back to the Markdown preview or the API export. Do not fabricate a
   report file.

### 8.8 The browser displays stale data

1. Verify the **Selected investigation** strip, not just the dropdown list (the
   dropdown always contains every investigation name).
2. Switch to the backup and back to the primary; React Query refetches on
   selection.
3. Hard-refresh, or use the deep link
   `http://127.0.0.1:8022/?tab=workbench&inv=inv_21594d304d98`.
4. Confirm the period (`2021–2023`), dataset hash (`0dd8…`), and replay count
   match the expected values. If they do not, stop; you are on the wrong
   investigation or the wrong database.

### 8.9 Backup switch

1. Select `inv_37d68b4bb6f3` in the selector.
2. Expected: `STRESS UI 2Y Monthly mxj1m8yl`, `COMPLETED`, 7 runs,
   `EMPIRICAL EVIDENCE`; baseline cooling `-0.0245 °C/yr`; period
   `2021-01-01 → 2022-12-31`; overall `INCONCLUSIVE`; RSI `0.5919`; replay
   history `(1)` with `…070f4ae9`.
3. Confirm no primary content remains: no `inv_21594d304d98`, no `mxis5l34`, no
   `0dd8f014…`, no `evcfg_84f6…`, no `2021-01-01 → 2023-12-31` in the content
   sections. (The names still appear in the selector list; that is not stale
   data.)
4. Switch back to the primary and re-check the selected strip.

---

## 9. Mentor Q&A — concise, evidence-backed answers

| # | Question | Answer | Evidence |
|---|---|---|---|
| 1 | What is the actual research contribution? | A representation-aware stability test: hold the evidence and analysis fixed, re-express the data across declared spatial/temporal/sampling choices, compare each alternative to the baseline under a pre-declared equivalence margin (exploratory, SDR-011), and report stable, inconclusive, unsupported, or reversed outcomes with provenance and replay. | Workbench Sections 2–8; `docs/SCIENTIFIC_METHODOLOGY.md` |
| 2 | What is a representation? | A concrete configuration of the same evidence — spatial resolution, temporal cadence, sampling density, and related choices — registered as an evidence configuration and transformed from the baseline. | `evcfg_*` records; Section 5 `CHANGED REPRESENTATION` |
| 3 | Why are alternative representations necessary? | A trend estimate can depend on choices that are often treated as neutral. Alternatives test whether the conclusion survives equally defensible re-expressions instead of relying on one grid and cadence. | Demo Steps 5–9; `docs/SCIENTIFIC_METHODOLOGY.md` |
| 4 | How does OceanX compare findings? | It computes the trend difference between each alternative and the fixed baseline and applies Schuirmann TOST against `PROT = ±0.010 °C/yr` under a locked harmonic/HAC/MBB procedure. The margin is exploratory: no source justifies it. In the 22 committed sensitivity comparisons the labels are the same for every margin from 0.001 to 0.020 °C/yr (SDR-011). | Section 5 comparison lines; `analysis/tost.py`; analysis lock |
| 5 | How does it distinguish stability from inconclusiveness? | `STABLE` requires the 90% TOST interval for the difference to lie inside `±PROT`. `INCONCLUSIVE` means the interval overlaps the boundary or is too wide; it is not evidence of stability. | Demo Step 9; Section 6 explanation; `RP-*` tests |
| 6 | How does it attribute instability? | Dimension profiles summarize comparisons by changed axis; attribution reports associations between axes and movement. Here the mode is `none_observed` because no instability was established. | Section 6; stability-profile API `attribution` |
| 7 | What makes the investigation reproducible? | Persisted configs, transformation hashes, dataset SHA-256, locked analysis parameters, seeds, lineage hashes, and an exact replay (`max_abs_diff=0`). | Step 4; Step 13; `REPRODUCIBILITY_PROTOCOL.md` |
| 8 | Which dimensions are currently executable? | Five of seven are fully executable: spatial resolution, temporal resolution, sampling density, temporal window and spatial subdomain. This persisted investigation exercises the first three. Depth regime is partial (descriptive slices only) and source composition is schema only (validated, never run); cross-depth/cross-sensor statistical inference is `UNSUPPORTED`. | Section 2 capability guide; `REPRESENTATION_DIMENSION_VALIDATION.md`; `tests/representation/test_capability_map_contract.py` |
| 9 | Which dimensions remain unsupported? | Cross-depth and cross-sensor trend/TOST/stability inference is `UNSUPPORTED` (OISST is surface-only; ARGO Jan 2024 spans 30.418 days; RAMA 2021 has 0 QC-accepted observations; RAMA 2024 is outside the domain). OISST subsurface values are never fabricated. Observation subset and temporal window are not assessed in this persisted investigation. | Section 2; Section 6 `NOT_ASSESSED` tiles; `REPRESENTATION_DIMENSION_VALIDATION.md`; `KNOWN_LIMITATIONS.md` |
| 10 | Why is the current scientific status inconclusive? | Three of six valid comparisons are statistically inconclusive, the temporal axis is inconclusive, and the seasonal calibration gate is not accepted. The baseline interval includes zero. | Steps 9, 11, 12; report §7; `CALIBRATION_NOT_ACCEPTED` |
| 11 | What does the current prototype demonstrate? | An end-to-end, persisted representation stress test: baseline, alternatives, repeated analysis, equivalence classification, multidimensional profile, attribution, exact replay, and multi-format report. | Demo Steps 3–14 |
| 12 | What does it not demonstrate? | It does not establish scientific validity across ocean datasets, depth stability, empirical multisource ingestion, causal attribution, or generalization beyond this product/region/period. | Section 11; `KNOWN_LIMITATIONS.md`; `OCEANX_CLAIM_EVIDENCE_REGISTER.md` |

---

## 10. Non-negotiable scientific disclosures

State these without hedging, and do not let a successful replay or a polished
report overwrite them:

1. **Overall status remains `INCONCLUSIVE`.** Three of six valid comparisons are
   inconclusive; `INCONCLUSIVE` is not `STABLE`.
2. **Calibration is `CALIBRATION_NOT_ACCEPTED`.** The MA(1) θ=+0.40 holdout
   measured `60/3982 = 1.51%` (Wilson 95% CI 1.17%–1.93%); the upper bound
   exceeds the predeclared 0.015 corridor.
3. **`SCIENTIFICALLY_VALIDATED = 0`.** The prototype is demonstrable; the
   scientific hypothesis is not validated.
4. **Reported provisional RSI is `0.5995581764290283`** (SDR-010), the mean of
   the four specified scores. It is near its ceiling of about 0.60 and is not
   evidence of moderate stability. `0.5959143907173985` is withdrawn: no
   computation produces it. The displayed investigation RSIs
   (`0.5947101946403873`, `0.5918686947695138`) are separate persisted Option A
   values and are not the reported governance value.
5. **No depth stability.** NOAA OISST is surface-only (~0.2 m); depth is
   `NOT_ASSESSED`. Do not infer subsurface stability.
6. **No empirical multisource ingestion in this investigation.** The evidence is
   a single NOAA OISST source, `noaa_oisst_v21_bob`; ARGO/RAMA are separate
   catalogues and are not part of this baseline.
7. **No causal attribution.** Attribution is associational.
8. **No generalization beyond this product/region/period.** Do not claim
   stability across all ocean datasets.
9. **Replay is not validation.** It verifies numerical and lineage parity only.
10. **The synthetic investigation is not evidence.** If it appears in the
    selector, it is labelled `SYNTHETIC`; do not present it as empirical ocean
    evidence.

---

## 11. Shutdown

1. Stop the uvicorn process on port 8022 only:

```powershell
$conn = Get-NetTCPConnection -LocalPort 8022 -State Listen -ErrorAction SilentlyContinue
if ($conn) { Stop-Process -Id $conn.OwningProcess }
Start-Sleep -Seconds 2
if (Get-NetTCPConnection -LocalPort 8022 -State Listen -ErrorAction SilentlyContinue) {
  "port 8022 still listening"
} else {
  "port 8022 closed"
}
```

2. Close the demonstration browser tab.
3. Keep `scratch/final_audit/ui_runtime/ui_inspect.db` for the next run; it is
   git-ignored. Do not delete the original evidence or the real database.
4. Do not commit or push the demonstration state.

---

## 12. Verification record (2026-12-12)

| Check | Result |
|---|---|
| Branch / HEAD | `reconcile/local-improvements` / `03b39cb485a5e5bbf3ed295f664dde36005edb83` |
| Runtime | `127.0.0.1:8022`, scratch DB `ui_inspect.db` |
| Health | HTTP 200 |
| API assertions | **43/43 PASS** across primary and backup (`runtime_verification.txt`) |
| Primary endpoints | investigation `200` 37,966 B; profile `200` 24,983 B; replays `200` 2,479 B (2 rows); report `200` 62,308 B |
| Backup endpoints | investigation `200` 36,738 B; profile `200` 24,954 B; replays `200` 1,240 B (1 row); report `200` 61,027 B |
| Browser primary | summary, baseline, 6 alternatives, 3/3 classification, profile, telemetry, replay, report |
| Browser backup | selected; cooling `-0.0245`; period 2021–2022; RSI `0.5919`; no primary content tokens in content sections |
| Replay | new `EXACT_REPLAY` `creplay_inv_21594d304d98_0c8c7a46`, `max_abs_diff=0`, all parity true |
| Console errors | 0 after reload and section scroll |
| Exports | JSON `73,466 B`; CSV `5,526 B` / 7 rows / 30 columns; Markdown `6,254 B` |
| Export content | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, RSI Option A, exact replay, limitations all present; no validation claim |
| Frontend unit tests | `npm run test` → **99/99 passed** (11 files) |
| Frontend typecheck / lint / build | `tsc -b` → exit 0; `oxlint` → exit 0; `vite build` → exit 0 (chunk-size warning only) |
| Synthetic E2E | `npm run test:e2e` → **8/8 passed** (includes Workbench persistence, stale-link recovery, and 14-tab navigation) |
| Backend focus tests | `17 passed` — spatial support/UNSUPPORTED separation, stability attribution, export traceability |
| Final integrated browser audit | `scratch/final_audit/prompt6/ui_prompt6_audit.cjs` → **86/86 checks**, 14/14 tabs, 19 screenshots, 5 downloads, 0 page errors; console/HTTP errors limited to deliberate negative tests |
| Responsive verification | 390 px and 320 px viewports; 320 px horizontal overflow 38 px → **0** after wrapping fixes in provenance values and replay history |
| Audit database | isolated copy `scratch/final_audit/prompt6/ui_inspect_p6.db`; documented demo DB `ui_runtime/ui_inspect.db` left untouched |
| Raw evidence | `scratch/final_audit/prompt5/` and `scratch/final_audit/prompt6/` (git-ignored) |

The scratch database hash above is **after** the demonstration replay was added.
A pristine copy will have a different hash and one replay, not two.

### Evidence inventory

| Path | Contents |
|---|---|
| `scratch/final_audit/prompt5/evidence/01_primary_summary.png` | Primary summary and 3/3 classification |
| `02_primary_stability_profile.png` | Eight dimension tiles and attribution |
| `03_primary_lineage.png` | Seven-stage provenance trace |
| `04_primary_telemetry.png` | 7/7 runs, effect chart, run table |
| `05_primary_replay_export.png` | Replay parity detail, history, report preview |
| `06_primary_header.png` | Selected investigation strip |
| `07_backup_summary.png` | Backup summary (cooling, 2021–2022) |
| `08_backup_replay_export.png` | Backup replay and report |
| `09_primary_inspector_alt2.png` | Evidence Inspector for `REP_ALT_2` |
| `runtime_verification.txt` / `.json` | 43/43 API assertions |
| `exports/oceanx_investigation_inv_21594d304d98.{json,csv,md}` | Verified report exports |
| `primary_evidence.txt`, `candidate_details.txt` | Read-only SQLite evidence extracts |

---

## 13. Remaining demonstration risks

| Risk | Mitigation |
|---|---|
| The scratch DB is git-ignored and may be absent on another machine. | Demonstrate on this workstation; do not fabricate investigations. If absent, use the synthetic-labelled 15-step acceptance walkthrough and say so. |
| The Workbench auto-selects the most recent investigation. | Always verify the selected ID in the strip; use the `inv=` deep link. |
| The demo replay appends a row, changing the history count. | Expect `(2)` on this DB, `(1)` on a pristine copy; refresh the report before exporting. |
| Primary is a 3-year study, while the canonical target is 5 years. | Explain that the 5-year empirical investigation has no persisted replay; the 3-year primary was chosen for a complete replay demonstration. |
| Baseline configuration display name resembles a failed investigation. | Explain the config record name versus the investigation ID; the baseline config is `evcfg_84f6…` and is valid. |
| Calibration and RSI governance values may invite challenge. | State `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` and the reported RSI `0.5996…` (SDR-010) without editing them. `0.5959…` is withdrawn. |
| Browser downloads may be blocked or land in Downloads. | Use the API export recovery command or choose a demo folder; verify filenames. |
| Replay may take longer than expected on a slow host. | The client timeout is 120 s; click once and wait; use the persisted history if it times out. |
| Plotly chart first render may be slow. | It is illustrative; the run table and replay/report sections carry the argument. |

---

## 14. Related documentation

- `MVP_DEMONSTRATION_RUNBOOK.md` — 15-step platform walkthrough, startup, and
  synthetic acceptance path.
- `FINAL_EVIDENCE_INDEX.md` — map of all evidence and verification commands.
- `REPRODUCIBILITY_PROTOCOL.md` — reproducibility classes and replay semantics.
- `MENTOR_QA_EVIDENCE_MATRIX.md` — broader mentor Q&A bank.
- `KNOWN_LIMITATIONS.md` — declared scientific and engineering limits.
- `OCEANX_CLAIM_EVIDENCE_REGISTER.md` — what may and may not be claimed.
- `docs/SCIENTIFIC_VALIDATION.md` — canonical governance status and RSI.
- `docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md` — SDR-010 to SDR-012 (RSI value,
  margin, primary trend).
