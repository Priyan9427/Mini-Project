# OceanX — Full Technical Demonstration Instructions

**Who this is for:** Presenter doing the live demo (viva, mentor review, project evaluation)  
**Duration:** 25–30 minutes full walk-through  
**URL:** `http://127.0.0.1:8000/`  
**API Key:** `key-tenant-alpha`

---

## BEFORE YOU START — The 5 Prerequisite Commands

Run these in PowerShell from `C:\Users\admin\Desktop\Mini-Project-reconciliation`:

```powershell
# 1. Verify the release database is intact (never modify this file)
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
# Expected: DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461

# 2. Create a fresh disposable demo copy (server writes here, NOT to release DB)
New-Item -ItemType Directory -Force scratch\demo | Out-Null
@'
import sqlite3
src = sqlite3.connect("file:data/oceanx_experiments.db?mode=ro", uri=True)
dst = sqlite3.connect("scratch/demo/oceanx_demo.db")
src.backup(dst)
dst.close(); src.close()
print("demo copy ready")
'@ | .\.venv\Scripts\python.exe -

# 3. Set environment variables and start the server
$env:OCEANX_DEV_MODE = "1"
$env:OCEANX_DB_PATH = "scratch\demo\oceanx_demo.db"
$env:OCEANX_ARTIFACT_DIR = "data\artifacts"
$env:OCEANX_DATA_DIR = "data"
$env:OCEANX_DB_MIGRATION_POLICY = "auto"
.\.venv\Scripts\python.exe -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8000

# 4. Verify server is healthy (in a second terminal)
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health

# 5. Open browser
Start-Process "http://127.0.0.1:8000/"
```

**Why the demo copy?** The release database (`data/oceanx_experiments.db`) contains the locked, SHA-256 verified evidence. Writes to it would change its hash and break integrity verification. The demo copy is identical but disposable — you can delete it after.

---

## STEP 1 — Authenticate (Tab: Overview)

**What to do:** Click **Authenticate API** (top right) → enter `key-tenant-alpha` → Save.

**What is happening technically:**  
The API uses SHA-256 hashed API keys stored in `oceanx/api/security/auth.py`. Each key is bound to a tenant ID (`tenant_alpha`), a role (`RESEARCHER`), and rate limits. Every API call requires this header: `X-API-Key: key-tenant-alpha`. Without it, all endpoints return HTTP 401.

**Why it exists:**  
OceanX is multi-tenant. Multiple researchers can run separate investigations on the same server without seeing each other's data. The key system enforces that isolation. In production, keys would be rotated; in dev mode this key is static.

**What to say:**  
> "Authentication is tenant-scoped. All results you'll see belong to the `tenant_alpha` workspace — 247 experiments, 148 completed, 99 failed. The 99 failures are synthetic development runs — the system stores them deliberately so you can audit what went wrong."

---

## STEP 2 — Select the Empirical Experiment (Tab: Experiments)

**What to do:**  
Open `http://127.0.0.1:8000/?tab=stability&step=7&exp=exp_noaa_oisst_20210101_20251231`  
OR: Experiments tab → search `exp_noaa_oisst_20210101_20251231` → Open.

**What is this experiment?**  
The empirical flagship: a full five-year NOAA OISST v2.1 stability study over the Bay of Bengal (2021–2025). Everything else in the workspace is synthetic development runs. This one used real satellite data.

| Field | Value |
|---|---|
| Experiment ID | `exp_noaa_oisst_20210101_20251231` |
| Status | `COMPLETED` |
| Mode | `full_archive` (real NOAA data, not synthetic) |
| Manifest hash | `37c561d0946d0ce5177095d6f35e56f0654432ba52414edf540fc317a16a9fda` |

**Why the manifest hash matters:**  
The hash is computed over the experiment configuration, software version, and all input parameters. If anything changes — even a single parameter — the hash changes. It binds the result to the exact configuration that produced it. This is what makes the science reproducible.

**What to say:**  
> "The manifest hash proves this result was produced by this exact configuration. Any change — grid size, model, margin — produces a different hash and a different result entry. We're not looking at an overwritten result; we're looking at the original locked one."

---

## STEP 3 — The Research Question and Scientific Scope (Tab: Overview)

**What to show:** Scientific scope disclosure card at the bottom of the Overview tab.

**What is the research question?**  
*"Does the Bay of Bengal SST warming trend (+0.08074 °C/yr) remain stable across different spatial resolutions, temporal aggregations, and sampling strategies?"*

The question is NOT "is there warming?" (that was already answered — p=0.0015). The question is "if another researcher made defensible but different analytical choices, would they get the same conclusion?"

**The 7 representation dimensions:**

| Dimension | What it tests | Status |
|---|---|---|
| Spatial resolution | Does the trend change if you coarsen from 0.25° to 0.5°, 1.0°, 2.0°? | ✅ Executable |
| Temporal resolution | Does it change if you aggregate daily → weekly or monthly? | ✅ Executable |
| Sampling density | Does it change if you subsample 3-day, 5-day, 10-day? | ✅ Executable |
| Temporal window | Does it change over sub-periods (2021–23, 2023–25)? | ✅ Executable |
| Spatial subdomain | Does it change in coastal vs. open-ocean subregions? | ✅ Executable* |
| Depth regime | Does it match ARGO subsurface profiles? | ⚠️ PARTIALLY_IMPLEMENTED (ARGO spans only 30 days, needs 365) |
| Source composition | Does it agree with a second independent SST product? | ⚠️ PARTIALLY_IMPLEMENTED (no second product in archive) |

*Subdomain comparisons change the geographic estimand — noted in results.

**What to say:**  
> "We're testing seven ways to represent the same evidence. Five are fully executable with this five-year archive. Two are blocked by data availability — ARGO only covers 30 of the 365 days needed, and we have no second independent SST product. That's not a framework limitation — the infrastructure is ready. It's a data gap."

---

## STEP 4 — The Dataset (Tab: Dataset Explorer)

**What to show:** 
- Bay of Bengal domain: 5°N–15°N, 80°E–90°E
- Grid: 0.25°, 40×40 = 1,600 cells, 1,517 ocean, 83 land-masked
- Period: 2021-01-01 to 2025-12-31 — 1,826 daily files
- Coverage: 100% temporal, 100% mean spatial — COMPLETE ARCHIVE COVERAGE
- Effective ocean area: 1,152,651.66 km²

**What is NOAA OISST v2.1?**  
NOAA Optimum Interpolation Sea Surface Temperature v2.1 — a daily 0.25° global satellite product using AVHRR infrared sensors, bias-corrected using in-situ buoy and ARGO float data. It is the gold-standard near-real-time SST product, freely available from NCEI.

**Technical pipeline behind this screen:**  
1. `scripts/ingest_oisst_multiyear.py` downloaded 1,826 `.nc` files from NCEI
2. Each file was validated (dimensions, variable presence, fill values)
3. Land/sea masking applied using NOAA's official `lsmask.oisst.nc`
4. Each cell's area computed on the WGS84 authalic sphere (R=6371.0072 km) for proper area-weighting
5. Daily regional mean SST computed: `T(t) = Σ(A_i × T_i) / Σ(A_i)` over valid ocean cells

**Honesty note:** 3 invalid files and 1 duplicate exist in the raw cache — they're excluded. 1,826 unique valid dates remain. The archive is complete, not error-free.

**What to say:**  
> "1,826 daily NetCDF files, five years, one domain. Each file was validated and checksummed. The area-weighted mean uses exact cell areas — not equal weighting, not approximate. The 83 land cells are masked using NOAA's official mask, not our own."

---

## STEP 5 — Baseline Finding (Tab: Representations → REP_0)

**What to show:** REP_0 card (0.25°, daily) — the BASELINE representation.

**The numbers:**
| Metric | Value |
|---|---|
| Baseline trend (Model A) | **+0.08074 °C/yr** |
| HAC standard error | **0.02540 °C/yr** |
| p-value at m=8 lags (default) | **0.0015** (significant at α=0.05) |
| p-value at m=30 lags | **0.0637** (NOT significant) |
| R² | 0.441 |
| N | 1,826 days |

**What is HAC SE and why does it matter?**  
HAC = Heteroscedasticity and Autocorrelation Consistent standard error (Newey-West 1987). Daily SST residuals have lag-1 autocorrelation ρ₁ = 0.993 — extremely high serial correlation. If you ignore it, naive OLS gives SE ≈ 0.0009 °C/yr (p ≈ 0). That's wrong by 28×. HAC corrects for this using a Bartlett kernel with bandwidth m = 8 lags (automatically selected via Politis-White rule for N=1,826).

**Why does p-value change at different bandwidths?**  
At m=8: p=0.0015 (significant). At m=30: p=0.0637 (not significant). This is bandwidth sensitivity — a known property of time-series with high autocorrelation. The significance is real at the default bandwidth but fragile. This is why we report both and use Model B (annual + semiannual) as the preferred specification:

| Model | Trend | p at m=8 | p at m=30 | p at m=90 |
|---|---|---|---|---|
| A (annual only) | +0.08074 °C/yr | 0.0015 | 0.0637 | 0.113 |
| B (annual + semiannual) | +0.0575 °C/yr | <0.001 | 0.0048 | 0.025 |

Model B is the primary estimate. It's statistically established at ALL tested bandwidths.

**What to say:**  
> "The trend of +0.08074 °C/yr is statistically significant only at the default 8-lag bandwidth. At 30 lags the p-value jumps to 0.0637 — no longer significant. This is the bandwidth sensitivity problem. Model B (which accounts for the semiannual cycle) gives +0.0575 °C/yr and stays significant through m=90 lags — that's the preferred result. Neither model constitutes evidence the ocean is warming; it shows a linear trend over five years, which is insufficient for climate attribution."

---

## STEP 6 — Alternative Representations (Tab: Representations → REP_1 to REP_4)

**What to show:** Four alternative representations alongside REP_0.

| Rep | Config | N (obs) | Trend |
|---|---|---|---|
| REP_0 | 0.25°, daily | 1,826 | +0.08074 °C/yr |
| REP_1 | 0.25°, weekly | 262 | +0.08063 °C/yr |
| REP_2 | 0.25°, monthly | 60 | +0.08075 °C/yr |
| REP_3 | 0.50°, daily | 1,826 | +0.08182 °C/yr |
| REP_4 | 1.00°, daily | 1,826 | +0.07944 °C/yr |

**Key observation:** Max Δtrend = 0.00130 °C/yr. The point estimates barely move.

**What is happening technically:**  
Each alternative representation runs the full pipeline on the same NOAA OISST archive with one parameter changed. For spatial coarsening, the NetCDF is bilinearly resampled to the target resolution. For temporal aggregation, daily values are averaged to weekly/monthly. Each then gets its own HAC regression using the same Model A specification and the same PROT threshold.

**Why this matters:**  
The point estimates being close does NOT prove stability. Close estimates could have wide uncertainty intervals that overlap — or not. TOST is what formally tests whether the difference is negligible. This is the core insight: significance testing (p < 0.05) tests if something IS different. TOST tests if something IS NOT different. These require completely separate machinery.

**What to say:**  
> "Notice the trends barely change. +0.07944 to +0.08182 is a span of only 0.00130 °C/yr against a 0.010 °C/yr margin. You'd think they're obviously stable. But the temporal alternatives — weekly and monthly — have SE so large that we can't statistically prove they're equivalent. That distinction between 'point estimates are close' and 'equivalence is established' is exactly what OceanX is built to enforce."

---

## STEP 7 — TOST Equivalence Testing (Tab: Stability Analysis)

**What is TOST?**  
Two One-Sided Tests (Schuirmann 1987). Standard significance test: H₀: Δ=0 (is there a difference?). TOST: H₀: |Δ| ≥ PROT (is the difference too large to be negligible?). You need BOTH one-sided tests to pass for STABLE classification.

**The math:**
```
t₁ = (Δ + PROT) / SE(Δ)       — lower bound test
t₂ = (PROT - Δ) / SE(Δ)       — upper bound test
p_TOST = max(p₁, p₂)           — conservative p-value

STABLE if p_TOST < 0.05 (90% CI entirely within ±PROT)
INCONCLUSIVE if p_TOST ≥ 0.05
```

**The results:**

| Comparison | Δ | SE(Δ) | 90% CI | TOST p | Verdict |
|---|---|---|---|---|---|
| REP_1 (weekly) | -0.0001 | 0.0818 | [-0.136, +0.133] | 0.456 | **INCONCLUSIVE** |
| REP_2 (monthly) | +0.0001 | 0.0813 | [-0.128, +0.130] | 0.457 | **INCONCLUSIVE** |
| REP_3 (0.50°) | -0.0001 | 0.000054 | tiny | <0.001 | **STABLE** |
| REP_4 (1.00°) | +0.0001 | 0.000054 | tiny | <0.001 | **STABLE** |

**Why are temporal comparisons INCONCLUSIVE?**  
The SE for cross-cadence comparisons (daily vs. weekly) is computed as:  
`SE(Δ) = √(SE₀² + SEₖ²)`  
For weekly: SE₀ = 0.0254 (daily), SE_weekly ≈ 0.0774 → SE(Δ) ≈ 0.0818 °C/yr.  
The 90% CI spans ±0.135 °C/yr — 13.5× larger than the ±0.010 margin. TOST is structurally impossible.

**The power calculation:**  
For 80% TOST power at δ=0: `SE* = PROT/(z₀.₉₀ + z₀.₉₅) = 0.010/2.927 = 0.00342 °C/yr`  
Current SE: 0.0818. Ratio: 0.0818/0.00342 = 23.9.  
Required record length: `T* = 5 × (0.0818/0.00342)^(2/3) ≈ 42 years`.  
This is not ambiguity. It is a precise data-length calculation.

**PROT = ±0.010 °C/yr — what is it and where does it come from?**  
Practical Relevance of Trend threshold. Set before the study. It is **exploratory** — declared so in every screen and report. It numerically coincides with the GCOS SST data-record stability requirement (SDR-011), but that standard measures temporal drift of a data record, not agreement between two analyses. We have a GCOS-consistent derivation (from pixel noise and spatial averaging) but no formal Bayesian derivation yet.

**What to say:**  
> "STABLE and INCONCLUSIVE are not good and bad outcomes. INCONCLUSIVE is a precise statement: the data requirement for temporal equivalence at this margin is 42 years of daily SST. We have 5. The framework computed that number from first principles. That's a usable scientific result — it tells the next researcher exactly how much data they need."

---

## STEP 8 — Representation Stability Index (Tab: Stability Analysis, RSI panel)

**What is the RSI?**  
A provisional composite descriptor (SDR-008 Option A) that aggregates TOST outcomes, power, and dimension coverage into a single number between 0 and 1.

**The score function:**
- STABLE comparison: `S_k = 1 - 0.4 × r_k` where r_k = |Δ|/PROT (near 1 for near-zero Δ)
- INCONCLUSIVE: `S_k = 0.5 × max(0.4, min(1, PROT/W₉₀))` (penalized by CI width)
- UNSTABLE: `S_k = 0.2/max(r_k, 1)`
- DIRECTIONAL_REVERSAL: S_k = 0 (caps aggregate RSI at 0.30)

**The numbers (Option A, 4 pre-specified reps):**
```
RSI = (S_T01 + S_T02 + S_S01 + S_S02) / 4
    = (0.200 + 0.200 + 0.9986 + 0.9996) / 4
    = 2.3982 / 4
    = 0.5996
```

The temporal comparisons each get floor score 0.200 (INCONCLUSIVE with wide CI). Spatial comparisons get near-maximum scores.

**Why is 0.5996 "near the design ceiling"?**  
With this exact set of 4 representations (2 INCONCLUSIVE temporals + 2 near-maximum STABLE spatials), the theoretical maximum RSI ≈ 0.60. The score cannot meaningfully distinguish near-ceiling from actually high stability. It is **not a probability**, not a confidence score, not a validated metric. It is provisional and design-dependent.

**Four RSI options exist:**
| Option | Reps | RSI |
|---|---|---|
| A (pre-specified) | T01, T02, S01, S02 | 0.5996 |
| B (all spatial) | 5 spatial | 0.6796 |
| C (all 21 eligible) | all | 0.3144 |
| D (dimension averages) | 5-dimension means | 0.3600 |

The design dependence is striking — same data, four different RSIs. This is why it's called provisional.

**What to say:**  
> "0.5996 is near the structural ceiling for this design. It's not evidence of moderate stability — it's the highest achievable score when two of four reps are underpowered INCONCLUSIVE. We report it as a provisional descriptor. It tells you something, but comparing it across studies with different representation sets is not valid."

---

## STEP 9 — Attribution (Tab: Attribution)

**What to show:**
- Temporal averaging: mean |Δ| = 0.001188 °C/yr
- Spatial coarsening: mean |Δ| = 0.000022 °C/yr
- Largest difference: REP_1, |Δ| = 0.001296 °C/yr

**What is attribution in OceanX?**  
Single-factor sensitivity — which dimension contributes most to the observed trend difference? This is NOT causal attribution. It measures which analytical choice produces the largest Δ, using one factor at a time.

**Technical implementation:**  
Each comparison's Δ is normalized by dimension. The attribution score = mean |Δ_k| per dimension across all comparisons in that dimension. The screen shows fractional shares summing to 100%.

**Critical caveat:** Both |Δ| values (0.001188 and 0.000022) are well below the ±0.010 margin. The shares tell you which dimension moved the number *more*, not whether that movement matters scientifically. With all differences below margin, the attribution supports no scientific conclusion.

**What to say:**  
> "Temporal aggregation moves the trend about 50× more than spatial coarsening. But both movements are below the ±0.010 margin — so this is a sensitivity ranking, not a finding. We don't model interaction effects. If temporal and spatial together cause something the individual changes don't, we don't capture that."

---

## STEP 10 — ARGO Colocation Comparison (Tab: Multisource)

**What to do:** Multisource tab → Select overlay: **BoB Genuine ARGO Surface 0-5m (Jan 2024)**

**What to show:**
| Metric | Value |
|---|---|
| Status | COMPATIBLE_WITH_LIMITATIONS |
| Colocated pairs | **294** |
| Matched dates | 23 |
| Mean bias (ARGO − OISST) | **+0.070 °C** |
| Cluster-weighted mean | +0.074 °C |
| RMSE | **0.257 °C** |
| MAE | 0.166 °C |
| SD | 0.248 °C |
| Cross-sensor TOST | **UNSUPPORTED** |

**What is happening technically:**  
Nearest-cell colocation: for each ARGO float profile dated within the study window, find the OISST grid cell within 25 km on the same day. Extract both temperatures. Compute statistics over all matched pairs. The colocation uses a spatial KD-tree search over the ocean-cell centroids.

**Two critical caveats — say both:**

1. **Non-independence:** OISST v2.1 incorporates ARGO observations in its own bias correction step. When OISST was quality-controlled, ARGO data influenced the product. ARGO-OISST agreement is therefore NOT independent source validation — it's comparing a product partly to its own input.

2. **Why TOST is UNSUPPORTED:** Cross-sensor TOST requires the two series to be on the same temporal support (same cadence, same spatial resolution, same depth) so that TOST test statistics are interpretable. ARGO measures point profiles at irregular times; OISST is a daily gridded product. The comparison geometry breaks the TOST assumptions. The framework correctly refuses to run it.

**What to say:**  
> "294 matched pairs, mean bias +0.070 °C. That's the ARGO float reading about 0.07 degrees warmer than the satellite grid cell on the same day — plausible given near-surface physics. But we cannot call this validation. OISST was bias-corrected using ARGO data. We're not comparing independent sources; we're comparing a product to part of its own training signal. The framework knows this and marks TOST as UNSUPPORTED."

---

## STEP 11 — Researcher Interpretation (Tab: Interpretation)

**What to show:** Synthesis cards bound to persisted results.
- Report RSI card: 0.5996, Representation-Sensitive, provisional
- Replay card: NOT_RUN
- Overall verdict: INCONCLUSIVE
- Governance: CALIBRATION_ACCEPTED, SCIENTIFICALLY_VALIDATED = 0

**What is this tab doing?**  
It renders structured interpretation from the locked evidence. Every sentence displayed here is generated from the persisted JSON — not free text. This prevents post-hoc narrative that contradicts the actual results.

**What is CALIBRATION_ACCEPTED?**  
The seasonal diagnostic filter uses a sieve bootstrap to test whether a detected seasonal pattern is statistically real (not spurious autocorrelation). It was tested against 15 null scenarios (pure noise, AR, MA models). All 15 passed the pre-registered type-I error gate: unconditional false-alarm rate = 60/4000 = 1.500%, at the inclusive 1.5% ceiling. The conditional rate (60/3982 = 1.507%) marginally exceeds by 0.007 pp — this is disclosed transparently.

**What is SCIENTIFICALLY_VALIDATED = 0?**  
Exactly what it says. Zero findings from this study have been formally peer-reviewed and validated. The spatial stability finding (3/3 STABLE) is reproducible and correctly computed, but scientific validation requires independent replication, peer review, and community acceptance. None of that has happened yet. The governance flag prevents overclaiming.

**What to say:**  
> "Three statuses are fixed and cannot be overridden by any screen in this application: INCONCLUSIVE overall, CALIBRATION_ACCEPTED for the seasonal diagnostic, and SCIENTIFICALLY_VALIDATED = 0. The calibration passing is a good sign — the test method is properly calibrated. But it doesn't validate the scientific finding. We haven't validated anything yet. The platform tells you exactly what it has and hasn't established."

---

## STEP 12 — Provenance and Reproducibility (Tab: Provenance)

**What to show:**
- Canonical provenance SHA-256: `c25ff2166947849a9a4fcd072e0fd84a39508b5c1fd783a103e5261ebb2758ce`
- Source file checksum: `e87563593974ffe819dd43fa501512b19be769ff73a24c4df2b363929c135635`
- 15 artifacts (5 representations × 3 artifact types: NetCDF, stats JSON, coefficients)
- Replay status: NOT_RUN

**What is provenance technically?**  
A canonical JSON record (RFC 8785 canonical form, then SHA-256 hashed) that captures:
- Exact software version + git commit hash
- All experiment parameters
- Input file checksums (1,826 NetCDF checksums)
- Python dependency lock file hash
- Output artifact checksums
- Timestamp

If ANY input, parameter, or software version changes — the provenance hash changes. This makes the result non-repudiable: you cannot swap parameters and claim the same result.

**What is the reproducibility claim?**  
Deterministic replay is possible: PCG64 random seeds are derived as SHA-256(global_seed ‖ rep_id) truncated to int64. The same seeds produce the same bootstrap samples. The same software + data + parameters produces byte-for-byte identical artifacts. 13/13 evidence-persistence regression tests confirm this.

**What is NOT claimed:**  
Replay has NOT been run in this demo. We show provenance digests and artifact checksums. We do not claim live replay reproducibility — only that the infrastructure supports it.

**What to say:**  
> "The provenance hash binds every input, parameter, and software version to this result. If you change the grid size, the hash changes, and you get a new experiment entry — you can't silently update an old result. We have 13 regression tests that verify the evidence files don't drift. What we haven't done in this demo is run the live replay verification — that would require re-executing the full five-year analysis, which takes time. The checksums prove the artifacts are the originals."

---

## STEP 13 — Reports and Exports (Tab: Reports)

**What to show:** Three download formats.

| Format | Size | Use |
|---|---|---|
| Markdown | 17,611 B | Human-readable audit trail, paper appendix |
| JSON | 286,018 B | Machine-readable for downstream analysis |
| CSV | 895 B | Quick table for publication |

**What does the JSON contain?**  
The full structured report: 11+ sections covering baseline finding, all 22 comparisons with Δ, SE, 90% CI, TOST p-value, classification, RSI scores, attribution weights, provenance digest, governance flags, and replay status. Every field in the UI has a source entry in this JSON.

**Key things to point at in the Markdown report:**
- Overall verdict: INCONCLUSIVE
- Max |Δtrend|: 0.001296 °C/yr
- PROT: ±0.010 °C/yr (explicitly labelled exploratory)
- UNSUPPORTED is counted separately from INCONCLUSIVE
- Governance disclosure at the end

**What to say:**  
> "The report is the audit surface. Everything in the dashboard is a summary of this. If a reviewer asks 'where does that number come from?' — it's in the JSON. If they ask 'what exactly did you do?' — it's in the Markdown. The CSV is for paper tables."

---

## STEP 14 — Honest Failure Demo (Optional, 2 min)

**What to do:** Experiments → search `Alpha Confidential Experiment`

**What it shows:**
- Status: FAILED
- Mode: SYNTHETIC
- Diagnostic: insufficient valid observations for HAC inference (minimum 30 required; runs had 10, 2, 1, 10, 10 observations)

**Why this matters:**  
The system does not approximate or paper over failures. When a representation has insufficient data, the pipeline stops and stores the failure reason. You can audit exactly what went wrong. The diagnostic is machine-readable and queryable.

**What to say:**  
> "The pipeline failed closed. It didn't fabricate a result. It stored the diagnostic: each representation had fewer than 30 valid observations, which is below the minimum for reliable HAC inference. You can query every failed experiment and get the reason. That's the auditable failure mode."

---

## STEP 15 — Close and Governance Statement

**Say this verbatim (or close to it):**

> "OceanX is demonstrable. The empirical workflow executes a full five-year representation-sensitivity study on real NOAA OISST data. It correctly identifies that spatial choices don't matter at these scales, and that temporal equivalence is a 42-year data problem, not an ambiguity. The system is calibrated, the results are reproducible from first principles, and the governance flags — INCONCLUSIVE, CALIBRATION_ACCEPTED, SCIENTIFICALLY_VALIDATED = 0 — accurately describe what the evidence supports and doesn't support. The platform doesn't claim more than the data can deliver."

**What to NOT say under any circumstances:**
- "The warming trend is proven" — the study doesn't establish this
- "The RSI indicates moderate stability" — it's provisional and near its ceiling
- "The ±0.010 margin is justified" — it's exploratory
- "ARGO confirms the OISST trend" — OISST used ARGO in its bias correction; this is not independent
- "Replay has been verified" — it hasn't been run in this demo

---

## TEARDOWN (3 commands)

```powershell
# Stop the server
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess }

# Verify release DB is unchanged (critical — check the hash)
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
# Must still be: DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461

# Delete demo copy
Remove-Item scratch\demo\oceanx_demo.db -Force -ErrorAction SilentlyContinue
```

---

## QUICK Q&A CHEAT SHEET

| Question | Answer |
|---|---|
| Why is the result INCONCLUSIVE? | Spatial: STABLE. Temporal: data requirement is 42 years, we have 5. Mathematically necessary INCONCLUSIVE, not ambiguity. |
| What does the RSI mean? | Provisional composite 0–1 score. 0.5996 is near the structural ceiling for 2 INCONCLUSIVE + 2 STABLE. Not a confidence score. |
| Why not call the trend robust? | TOST equivalence requires the 90% CI to fit inside ±0.010. Temporal CIs span ±0.135. Mathematically impossible. |
| Is depth dimension broken? | No — ARGO spans 30 days, needs 365. Data gap, not framework gap. |
| Is source composition working? | Feasibility checks and independence tests work. End-to-end comparison blocked: no second independent SST product in archive. |
| Why does p-value change at different bandwidths? | Lag-1 autocorrelation ρ₁=0.993. HAC SE grows with bandwidth. This is why Model B (semiannual correction) is preferred — stays significant through m=90. |
| Can we run the experiment live? | Yes — it takes 10–15 minutes on this hardware with the full archive. The demo uses the locked pre-computed result. |
| Why 99 failed experiments? | Synthetic development runs — intentionally stored to show the auditable failure path. The empirical pilot is a separate entry. |
| What's Docker status? | BLOCKED — Docker not installed on this host. Not required for demo. The API runs directly. |
| Is the ARGO comparison validation? | No. OISST uses ARGO in bias correction — not independent. 294 pairs, +0.070 °C mean bias, RMSE 0.257 °C. Descriptive only. |
