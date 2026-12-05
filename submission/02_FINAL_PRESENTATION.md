---
marp: true
paginate: true
title: "OceanX V2 — Final Academic Presentation (SUB-02)"
description: "Representation-aware stability analysis of multisource ocean evidence. 21 slides (title + 20 numbered) plus speaker notes and a setup appendix."
author: "[STUDENT NAME — INSERT]"
---

<!-- _class: lead -->

# OceanX V2

## Representation-Aware Stability Analysis of Multisource Ocean Evidence

**Does an oceanographic trend survive a change of representation?**

<br>

**[STUDENT NAME — INSERT]** · **[ROLL NUMBER — INSERT]**
Supervisor: **[SUPERVISOR — INSERT]**
**[DEPARTMENT, INSTITUTION — INSERT]** · **[ACADEMIC YEAR — INSERT]**

<br>

Software: OceanX 0.5.0 · MIT · repository HEAD `cb12426`
Report: `01_FINAL_PROJECT_REPORT.md`

<!-- notes
Open by stating the question, not the technology. "I am going to show you one satellite record of the Bay of Bengal, analysed five legitimate ways, and ask whether the answer is the same answer."

Say the scope boundary in the first 20 seconds: one region, one product, five years, one analyst. This prevents the audience from expecting a global validation study and pre-empts the hardest question.

Do not say "novel". The methods are all established; the contribution is the integration and the audit design.
-->

---

# 1. The problem

A single reported trend is **one draw from a space of defensible analyses**.

| Choice | Common alternatives | Does the conclusion change? |
|---|---|---|
| Temporal cadence | daily · weekly · monthly | **Unknown** unless tested |
| Spatial grid | 0.25° · 0.50° · 1.00° | **Unknown** unless tested |
| Time window | 2021–25 · 2021–23 · 2023–25 | **Unknown** unless tested |
| Domain | full basin · shelf · deep basin | **Unknown** unless tested |

**Conventional inference answers the wrong question.**

`H₀: β₁ = 0` asks *"is there a trend?"*
It does not ask *"is it the same trend when the ocean is viewed differently?"*

> A trend can be **p < 0.001** and still be **unstable** across representations.
> A trend can be **stable** and still be **non-significant** in a short record.

<!-- notes
Use a physical analogy: measuring a table with a ruler at 1 cm resolution and at 10 cm resolution. If the length changes, the problem is the ruler or the table, and either way you need to know.

Emphasise the last two lines — they are the two-by-two that the whole project exists to separate. Significance and stability are orthogonal properties, and almost all published sensitivity analysis conflates them.
-->

---

# 2. Motivation

1. **Epistemic** — significance and stability are different properties; reporting only the first invites overconfidence.
2. **Practical** — grid and cadence are chosen for convenience, not because they are scientifically privileged.
3. **Methodological** — automation makes a sensitivity sweep enumerable and reproducible; hand-built tables are neither.
4. **Pedagogical** — a first-class `INCONCLUSIVE` is a concrete corrective to "absence of evidence is evidence of absence".
5. **Software** — one mathematical authority, an explicit lifecycle, fail-closed guards.

**Scope discipline.** Multi-resolution sensitivity analysis is decades old. OceanX does not claim to have discovered representation sensitivity. It claims to have **operationalized the audit**.

<!-- notes
Point 3 is the one examiners reward: it is a software-engineering contribution to a scientific problem, which is exactly what a mini-project in this format should be.

Point 4 is worth dwelling on. In clinical trials the undecided outcome is normal; in geoscience it is usually coerced into "no significant difference". The classifier in this project refuses to do that.
-->

---

# 3. Research objectives

| ID | Objective | Outcome |
|---|---|---|
| O1 | Typed, enumerable representation space | **Achieved** — 7 defined, 4 executable |
| O2 | Invariance under a pre-declared margin | **Achieved** for 4 alternatives |
| O3 | Attribute non-invariance to dimensions | **Achieved** descriptively (98.17% / 1.83%) |
| O4 | Bounded interpretable index | **Achieved** — RSI 0.599558 |
| O5 | Never coerce `INCONCLUSIVE` | **Achieved and tested** |
| O6 | Configure → execute → inspect → export → replay | Software **achieved**; replay **not demonstrated** |
| O7 | Validate against synthetic ground truth | **Partially** — 1 gate fails |
| O8 | Multisource stability analysis | **Not achieved** — one month, descriptive only |

**O8 is the honest gap between the project title and the demonstrated system.**

<!-- notes
Read O8 aloud and say "this is not achieved". Examiners notice when a candidate volunteers a gap before being asked. It also converts a hostile question into a discussion of future work, which you control.

O7 is "partial" for a specific reason: the classifier metrics are excellent on decided cases but one type-I calibration gate fails at 1.51% against a 1.5% ceiling. Slide 19 covers it.
-->

---

# 4. Prior work and the gap

**Established methods used as-is (none invented here):**

| Method | Reference | Role |
|---|---|---|
| Newey–West HAC | 1987 | serial-correlation-robust SE |
| Moving-block bootstrap | Künsch 1989; Liu & Singh 1992 | paired resampling |
| Automatic block length | Politis–White 2004; Patton et al. 2009 | no hand-set tuning |
| QR-based OLS | standard numerical linear algebra | stable harmonic fit |
| Schuirmann TOST | 1987 | equivalence, not difference |
| Spherical area | Saunders & Fofonoff 1976 | exact cell areas |

**The gap is operational, not conceptual:**

1. No **enumerable** representation space — manual studies pick scales by convenience.
2. No **fixed comparison corridor** — several p-values against zero are not comparable.
3. No **attribution** — a table of four trends does not say which dimension moved the answer.
4. No **undecided class** — binary stable/unstable forces a guess.
5. No **audit trail** — ad hoc sweeps are rarely replayable.

<!-- notes
The single most likely challenge is "isn't this just sensitivity analysis?". Answer: yes, and that is the point — but it is sensitivity analysis with a declared margin, paired inference, dimension attribution and an undecided class, produced by one pipeline and persisted. Say that in one breath.

If pushed on novelty, concede immediately: "the statistics are not novel; the composition is." That is the position stated in the repository's own governance file.
-->

---

# 5. The representation space: seven dimensions, four executable

| # | Dimension | Status in code | Evidence |
|---|---|---|---|
| 1 | Spatial Resolution | **EXECUTABLE** | `REP_3` 0.50°, `REP_4` 1.00° |
| 2 | Temporal Resolution | **EXECUTABLE** | `REP_1` weekly, `REP_2` monthly |
| 3 | Sampling Density | **EXECUTABLE** | Phase 7.3 sampling runs |
| 4 | Temporal Window | **PARTIAL** | Phase 7.3 windows |
| 5 | Spatial Subdomain | **EXECUTABLE** | API end-to-end test; Phase 7.3 subbasin runs used a bespoke harness |
| 6 | Depth Regime | **UNSUPPORTED** | generator refuses |
| 7 | Source Composition | **SCHEMA ONLY** | descriptive only |

> **Seven identities are defined. Four run end-to-end. One is partial. One is schema-only and one is refused.**
> Any claim that "seven dimensions were analysed" is **not supported** by the code.

<!-- notes
This slide is deliberately front-loaded because it is the claim most likely to be misrepresented — including in the project's own earlier documents. Show the source file if asked: `oceanx_engine/representation/dimensions.py`, the `DIMENSION_CAPABILITIES` table.

The depth refusal is a strength, not a gap: the generator will not invent subsurface structure from a skin-temperature product. Say that explicitly — it is a design decision examiners respect.
-->

---

# 6. System architecture

![High-level architecture](figures/architecture_high_level.svg)

**Single Mathematical Authority.** All statistics live in `oceanx/oceanx_engine/`. The React frontend renders numbers; it never computes a trend, SE, p-value, CI or index.

<!-- notes
If the exported image is missing, draw four boxes on the whiteboard: Presentation → Service → Engine → Persistence, and say "the browser is not allowed to do arithmetic".

Mention the lifecycle FSM in one sentence: CREATED → VALIDATING → QUEUED → RUNNING → COMPLETED, with FAILED and CANCELLED terminal. Do not dwell; the detail is in `04_SYSTEM_ARCHITECTURE.md`.

Full diagram set: `04_SYSTEM_ARCHITECTURE.md` contains 13 code-derived Mermaid diagrams.
-->

---

# 7. Data and provenance

**NOAA OISST v2.1 AVHRR-only** — daily bulk SST at ~0.2 m

| Attribute | Value |
|---|---|
| Domain | 5–15°N, 80–90°E |
| Grid | 40 × 40 = 1,600 cells — **1,517 ocean / 83 land** |
| Effective ocean area | **1,152,651.66 km²** (spherical quadrangles) |
| Period | 2021-01-01 → 2025-12-31 |
| Archive | **1,826 / 1,826** daily files (100%) |
| Manifest | SHA-256 per file; **0 mismatches** |

**Secondary evidence (in-situ):**

| Source | Content | Usability |
|---|---|---|
| ARGO | 18 floats, 57 profiles, 8,152/8,159 values | descriptive only |
| RAMA / BOBOA | **1 valid of 735 records** (734 missing) | **unusable** |
| RAMA out-of-domain | 8.0°S 65.0°E | not comparable |

<!-- notes
The 1,826/1,826 completeness is the strongest data statement in the project — say it plainly, then immediately bound it: "complete for this product in this box, not complete for the ocean."

The RAMA line is important. A reviewer will ask why there is no buoy corroboration. The answer is: the only in-domain buoy source has one usable value, and the analysis refuses to pretend otherwise.
-->

---

# 8. Estimation: Model A

`T̄(t) = β₀ + β₁·t + β₂·cos(ωt) + β₃·sin(ωt) + ε(t)`

| Component | Choice |
|---|---|
| Trend | `β₁` in **°C/yr** |
| Annual frequency | `ω = 2π/365.25` rad/day |
| Solver | **QR decomposition** (not normal equations) |
| Standard error | **Newey–West HAC**, Bartlett kernel, automatic lag |
| Derived | amplitude `A = √(β₂²+β₃²)`, phase `θ = atan2(−β₃, β₂)`, R², RMSE |

**Why HAC.** Daily SST is strongly autocorrelated. An i.i.d. standard error would be far too small and would manufacture significance that is not there.

**Why QR.** The design matrix contains a linear term and an annual harmonic over 1,826 points; normal equations square the condition number. QR keeps the fit stable.

<!-- notes
The examiner question here is "why not just use OLS with iid errors?" — answer with the autocorrelation point and give the number: the HAC SE is 0.0254 versus a naive SE that would be several times smaller.

Note the model limitation honestly: linear trend plus one annual harmonic. No regime shifts, no non-linear trend, no semi-annual term. That is limitation L5 in the report.
-->

---

# 9. Equivalence, not difference

**Margin:** `PROT = ±0.010 °C/yr`, fixed before the comparison.
**Test:** Schuirmann two one-sided tests at α = 0.05 → **90% CI containment**.

```
H₀₁: Δβ ≤ −PROT        H₀₂: Δβ ≥ +PROT
Δβ = β̂ₖ − β̂₀
```

**Four dispositions, in this precedence:**

| Order | Check | Verdict |
|---:|---|---|
| 1 | non-finite / unestimable | `INVALID` |
| 2 | sign flip with `|β̂ₖ| > 0.002` | `DIRECTIONAL_REVERSAL` |
| 3 | 90% CI entirely inside corridor | **`STABLE`** |
| 4 | 90% CI entirely outside corridor | `UNSTABLE` |
| 5 | otherwise | **`INCONCLUSIVE`** |

> `STABLE` requires **positive evidence of equivalence** — not merely `p > 0.05`.

<!-- notes
This is the intellectual core of the talk. Spend time here.

Make the p > 0.05 point concretely: "if I fail to reject a difference, that is not evidence that there is no difference. TOST asks the opposite question and requires the interval to be small enough, not just centred on zero."

Precedence matters: reversal is checked before the interval so a sign flip is never absorbed into STABLE. Non-finite input is separated from genuine ignorance.
-->

---

# 10. Uncertainty routing — and why it decides the result

`se_choice = "auto"`

| Pair | Cadence | Estimator | Why |
|---|---|---|---|
| `REP_0` vs `REP_3`, `REP_4` | same (daily) | **paired MBB** | identical timestamps; pairing removes >99.8% of variance |
| `REP_0` vs `REP_1`, `REP_2` | cross | **independent SE** | no contemporaneous pairing exists |
| cross-sensor | — | Method B contract | **fail-closed** pending calibration |

**The arithmetic of undecidability.** For `STABLE` you need `1.645 × SE ≤ 0.010`, i.e. **`SE ≤ 0.0061 °C/yr`**.

| Comparison | SE | 90% half-width | × `PROT` |
|---|---:|---:|---:|
| paired 0.50° | 0.000051 | 0.000084 | 0.008 |
| paired 1.00° | 0.000093 | 0.000153 | 0.015 |
| weekly (indep.) | 0.079257 | 0.130378 | **13.0** |
| monthly (indep.) | 0.083395 | 0.137185 | **13.7** |

> Closing a factor of 13.7 by record length alone needs ≈ 188× more data — about 940 years of monthly SST.

<!-- notes
This is the most important quantitative slide. The undecided verdicts are not a data problem; they are a routing arithmetic problem.

Say the conclusion out loud: "the pipeline is correct to return INCONCLUSIVE, and no amount of additional monthly data in this design will change that. It needs either a validated cross-cadence covariance model or a different estimand."

That statement is a negative insight about the method, and it is the strongest scientific finding in the project. Presenting it as a finding, not a failure, is the difference between a mediocre viva and a good one.
-->

---

# 11. Experimental design: two evidence classes, never mixed

| Class | Purpose | Used for |
|---|---|---|
| **Real observation** — OISST; ARGO descriptive | empirical statements about the Bay of Bengal | baseline, representations, TOST, windowing, RSI, attribution, ARGO bias |
| **Synthetic** — 1,400 Monte Carlo runs | validation of estimator *behaviour* | accuracy, sensitivity, specificity, power gating |

**Real:** 9 experiments — baseline, cadence, coarsening, window, subdomain, sampling, missingness, depth, multisource.
**Synthetic:** 14 scenarios × 100 replications, ground truth by construction, `PROT ∈ {0.005, 0.010, 0.015}`.

**Acceptance gates declared before the experiment:** decided accuracy ≥ 95%, sensitivity ≥ 95%, specificity ≥ 90%, critical false-stable ≤ 5%, calibration type-I ≤ 1.5%, replay drift < 1e-12.

> Synthetic accuracy says nothing about the ocean. Real results say nothing about the classifier's accuracy.

<!-- notes
Pre-declaration is the point to stress. The gates were written down before the numbers were seen; that is what makes "PASS" meaningful. If challenged, point to §23.4 of the report.

The last line is the discipline that keeps the two evidence classes apart. Never let a synthetic number appear on a slide about the Bay of Bengal.
-->

---

# 12. Baseline result

**Table — `REP_0`: daily, 0.25°, N = 1,826**

| Quantity | Value | Unit |
|---|---:|---|
| Trend `β̂₁` | **+0.080738** | °C/yr |
| HAC SE | 0.025396 | °C/yr |
| 95% CI | [+0.030929, +0.130548] | °C/yr |
| t | 3.1791 | — |
| p | 0.001502 | — |
| Annual amplitude | 0.720764 | °C |
| Phase | 2.8356 | rad |
| R² | 0.4406 | — |
| RMSE | 0.5832 | °C |

**Reading:** the Bay of Bengal warmed by ≈ **0.40 °C over five years** in this product — *derived*, `0.080738 × 5`.

<!-- notes
State the caveat here, not later: these headline numbers predate the most recent engine fix (`temporal.py` end-date handling) and were not regenerated. The identified drift is 0.37% and 0.66% of PROT — far too small to change a disposition, but the table is labelled pre-fix in the report.

Volunteering that is much better than being caught by it. It also shows the difference between "reported" and "verified", which is the vocabulary the whole package uses.
-->

---

# 13. Representation results

| Rep | Cadence / grid | N | Trend (°C/yr) | HAC SE | Δβ vs baseline | 90% CI | Verdict |
|---|---|---:|---:|---:|---:|---|---|
| `REP_0` | daily 0.25° | 1,826 | +0.080738 | 0.025396 | — | — | baseline |
| `REP_1` | weekly 0.25° | 262 | +0.079442 | 0.045229 | −0.001296 | [−0.1317, +0.1291] | `INCONCLUSIVE` |
| `REP_2` | monthly 0.25° | 60 | +0.081818 | 0.052714 | +0.001080 | [−0.1361, +0.1383] | `INCONCLUSIVE` |
| `REP_3` | daily 0.50° | 1,826 | +0.080704 | 0.025391 | −0.000034 | [−0.000119, +0.000050] | **`STABLE`** |
| `REP_4` | daily 1.00° | 1,826 | +0.080748 | 0.025404 | +0.000010 | [−0.000143, +0.000163] | **`STABLE`** |

**All five point estimates lie in a band 0.002376 °C/yr wide — 23.8% of the margin.** Directional reversals: **0 / 4**.

![Representation deviation](figures/fig1_representation_delta.svg)

<!-- notes
The key sentence: "the point estimates agree to within a quarter of the margin; the verdicts differ only because the intervals do not."

Point at the figure and note that it deliberately shows point estimates only — the cross-cadence intervals are 13× the axis. If someone tries to read a verdict off the dots, correct them: that is exactly the error the figure is designed to prevent.

Note the secondary finding: REP_1 and REP_2 are individually non-significant against zero (p = 0.080 and 0.126). That is not a contradiction with the baseline; temporal averaging changes N and the serial-correlation structure.
-->

---

# 14. Temporal windowing dominates

| Window | Trend (°C/yr) | Ratio to full period |
|---|---:|---:|
| Full 2021–2025 | +0.080738 | 1.00 |
| Early 2021–2023 | **+0.036615** | 0.45 |
| Middle 2021–2024 | **+0.153248** | 1.90 |
| Late 2023–2025 | **+0.125943** | 1.56 |

Early vs late: `Δβ = +0.0893 °C/yr`, independent SE `0.0827`, `t = 1.08`, **`p = 0.28`** → **not significant**.

![Window trends](figures/fig2_window_trends.svg)

> **Correct reading:** short-window linear trends are unstable estimators.
> **Incorrect reading:** "warming accelerated." The difference is not statistically significant and the windows overlap in 2023.

<!-- notes
This slide is where a careless presenter would overclaim. Do the opposite: show the dramatic-looking bars and then refuse the acceleration claim.

The methodological lesson is the valuable part — a three-year window in a five-year record is roughly 1,000 daily points, which sounds like a lot until the annual cycle and autocorrelation are accounted for.

If asked for the acceleration test: two overlapping windows, unmodelled covariance, p = 0.28, no claim made.
-->

---

# 15. RSI and attribution

**Per-representation scores `S_k`**

| Rep | Verdict | `r = |Δ|/PROT` | `W₉₀` | `S_k` |
|---|---|---:|---:|---:|
| `REP_1` | `INCONCLUSIVE` | 0.1296 | 0.1317 | 0.2000 |
| `REP_2` | `INCONCLUSIVE` | 0.1080 | 0.1383 | 0.2000 |
| `REP_3` | `STABLE` | 0.0034 | — | 0.998630 |
| `REP_4` | `STABLE` | 0.0010 | — | 0.999602 |

`RSI = mean(S_k) × coverage = 0.599558 × 1.00` → **0.599558**, band **"Representation-Sensitive"**
*(0.000442 below the "Moderately Stable" boundary — reported, not rounded)*

**Attribution** — share of declared perturbation impact:

| Dimension | Impact `I_d` | Share |
|---|---:|---:|
| Temporal | 0.001188 | **98.17%** |
| Spatial | 0.00002209 | **1.83%** |

> RSI aggregates **disagreement** and **ignorance**. Here both undecided cells are ignorance, so the index measures **missing power**, not physical fragility.

<!-- notes
The 0.000442 point is a credibility marker: the value is just under a category boundary, and rounding it would silently change the reported category. Saying so shows you are not shopping for a nicer number.

Be explicit that RSI is a project-specific composite, not a validated statistic. It has no external validation, and it deliberately mixes two epistemically different signals. That is disclosed in the claims matrix as NOT_SUPPORTED for "RSI is a validated measure".

Attribution must never be phrased causally: "accounts for" not "caused".
-->

---

# 16. Synthetic validation: behaviour of the classifier

![Synthetic gates](figures/fig3_synthetic_gates.svg)

| Metric | Value | Gate | |
|---|---:|---:|---|
| **Decided** accuracy | **97.34%** (1,172/1,204) | ≥ 95% | PASS |
| Unconditional accuracy (all 1,400) | **83.71%** (1,172/1,400) | — | *reported together* |
| Sensitivity | 99.54% (652/655) | ≥ 95% | PASS |
| Specificity | 94.72% (520/549) | ≥ 90% | PASS |
| Critical false-stable | 0.46% (3/655) | ≤ 5% | PASS |
| Power gating | 93% (93/100) | ≥ 80% | PASS |
| **Type-I calibration** | **1.5067805%** (60/3,982) | ≤ 1.5% | **FAIL** |

**All three false-stable cases fall on the exact boundary (EDGE_02).** Interior unstable cases: **0 / 555**.

<!-- notes
Both accuracy figures must be said in the same breath. 97.34% is conditional on reaching a decision; across all 1,400 runs it is 83.71%. Quoting only the first is the single easiest way to be caught overclaiming.

The false-stable caveat is equally important: all three errors are at Δβ = 0.010, exactly the margin. On the 555 interior unstable cases the rate is zero. That is a much better characterisation than "0.46%".

Say "synthetic only" before anyone asks.
-->

---

# 17. Multisource: an honest negative result

| Quantity | Value |
|---|---:|
| ARGO floats / profiles | 18 / 57 |
| Accepted values | 8,152 of 8,159 |
| Colocated pairs with OISST | **294** over **23 dates** |
| Mean bias (ARGO − OISST) | **+0.0729 °C** |
| RMSE | **0.2595 °C** |
| Cross-sensor TOST | **`UNSUPPORTED`** |
| In-domain RAMA | 1 valid of 735 records (734 missing) |

**Why the bias matters.** `+0.0729 °C` is **≈ 90% of one year's trend increment** (`0.080738 °C/yr`). A sensor substitution could shift the level by nearly a full year of trend.

**Why TOST is refused.** One month, 23 dates, and no test of **bias stationarity** — which is what actually matters for a trend. A constant bias cancels in a difference; a drifting bias of 0.073 °C over five years would map to ≈ **0.0146 °C/yr**, which **exceeds `PROT`**.

<!-- notes
This slide wins points if presented as a negative result rather than a failure. The refusal is the correct scientific outcome.

The bias-stationarity point is the sharpest thing on the slide: the project tests a level difference but never tests whether that difference drifts, and a drift is what would corrupt a trend. That is an open question the project correctly identifies and does not answer.

Do not say "multisource stability analysis". Say "multisource ingestion with a descriptive one-month comparison".
-->

---

# 18. Limitations and failed gates

| Area | Limitation |
|---|---|
| **Scope** | one region, one product, one depth, five years, one trend model |
| **Multisource** | one month, 23 dates, TOST `UNSUPPORTED`, in-domain RAMA unusable |
| **Calibration** | seasonal diagnostic type-I **1.5067805% > 1.5%** → **NOT ACCEPTED** |
| **Replay** | `replay_verifications` contains **0 rows**; end-to-end replay **not demonstrated** |
| **Provenance** | `DEF-029A` — hash changes across identical runs |
| **Results currency** | headline results **not regenerated** after `temporal.py` fix (drift 0.37% / 0.66% of `PROT`) |
| **Baselines** | no fair independent comparator; Baseline B is an unfair straw man → **no superiority claim** |
| **Dimensions** | 4 of 7 executable; 1 schema-only, 1 refused, 1 partial |
| **Metrics** | reversal-detection figure contradictory between two reports → **withdrawn** |

<!-- notes
Read this slide calmly and without apology. Every item is documented in the report and the claims matrix; none is being hidden.

If asked "so what actually works?", the answer is the next slide — and it is a real answer, not a deflection.

The baseline point is important for the viva: you cannot claim the method is better than conventional practice because no fair baseline was implemented. Conceding that is stronger than hand-waving.
-->

---

# 19. Conclusion

**What is demonstrated**

- one auditable pipeline from NetCDF to verdict, on a **complete** five-year record (1,826/1,826 days);
- a **typed representation space** with an explicit capability boundary (4 of 7 executable);
- paired, margin-based comparison that distinguishes four outcomes and **never coerces `INCONCLUSIVE`**;
- spatial invariance established; temporal equivalence shown to be **power-limited, not contradicted**;
- `RSI = 0.599558`, attribution **98.17% temporal / 1.83% spatial**;
- a classifier that gates **93%** of underpowered cases into `INCONCLUSIVE`;
- a refusal to fabricate depth and a refusal to declare cross-sensor equivalence.

**What is not**

- not a validated oceanographic discovery · not a new statistical method
- not a demonstrated multisource system · not production-ready
- **0 claims reach `SCIENTIFICALLY_VALIDATED`**

> The contribution is a **working, honest, auditable integration** of established methods — evaluated on one record, with its failures disclosed.

<!-- notes
Close on the contribution sentence. It is deliberately modest and it is defensible line by line.

If there is time, the single most memorable line is: "we built the instrument that tells you when your conclusion depends on your grid — and on this basin, for this period, the grid does not matter but the calendar does."

Then hand over to the live demonstration (`06_DEMONSTRATION_SCRIPT.md`), or state that the demonstration is available if the environment is live.
-->

---

# 20. Future work

| # | Item | Why it matters |
|---|---|---|
| F1 | Regenerate results with current code; persist replay rows | closes the two highest-severity validity threats |
| F2 | Split scientific provenance from execution lineage (governance approval) | fixes `DEF-029A` |
| F3 | Reconcile the reversal metric | removes an internal contradiction |
| F4 | Implement fair baselines (paired difference; manual sweep; attribution-off) | enables a superiority claim, if one exists |
| F5 | Extend to ≥ 20 years | makes monthly equivalence testable |
| F6 | Multi-year QC'd ARGO/RAMA with objective mapping | instantiates the multisource objective |
| F7 | Second region and second product | external validity |
| F8 | Resolve the AR(p ≤ 6) sieve truncation | enables the seasonal diagnostic |
| F9 | Formal validation study for RSI (separate axes) | makes the index interpretable |
| F10 | Pre-register the next study's gates | removes analyst degrees of freedom |

**Thank you.** Questions.

<!-- notes
Keep this slide short. Pick two items to talk about — F1 and F5 — and let the rest be a menu.

F5 is the one that follows directly from the power arithmetic: if monthly equivalence needs ~188× the record, a 25-year series is still not enough under the independent routing, so the real fix is a validated cross-cadence covariance model. Saying that shows you understand your own negative result.

Final check before leaving the podium: figures 1–3 are vector SVG in `figures/`, the report is `01`, the results package is `05`, the demo is `06`.
-->

---

# Appendix — presenter setup (do not project)

**Document ID:** `SUB-02-PRESENTATION` · Version 1.0.0 · 2026-12-02
**Evidence rule:** every number on every slide comes from `08_CLAIMS_TO_EVIDENCE_MATRIX.md`. Nothing on a slide may carry a stronger status than the matrix permits.

**Rendering.** Install Marp (`npm i -g @marp-team/marp-cli`) or use the VS Code Marp extension.

```bash
marp 02_FINAL_PRESENTATION.md --html --pdf oceanx_presentation.pdf
marp 02_FINAL_PRESENTATION.md --html --pptx oceanx_presentation.pptx
```

Marp does not embed external SVG reliably in PPTX. If the exported deck shows broken figures, paste the SVGs from `figures/` into the slides manually — they are plain vector files and insert cleanly into PowerPoint/LibreOffice.

**Speaker notes.** Each `<!-- notes … -->` block below a slide is the script. Marp hides it from the projected slide; the VS Code extension shows it in presenter view.

**Timing.** 45 s per content slide (19 × 45 s ≈ 14 min), plus 4 min for the demonstration hand-off and 2 min for questions in a 20-minute slot. For a 15-minute slot, drop slides 5, 12 and the future-work table on slide 20.

**Do not add slides with numbers that are not in the deck.** If a question demands a figure that is not present, answer verbally and label it "not measured".
