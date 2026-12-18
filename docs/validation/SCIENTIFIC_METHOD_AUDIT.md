# Scientific Method Audit

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-SCIENTIFIC-METHOD-AUDIT`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Scope:** Independent audit of the implemented statistical method against the
  claims in `docs/SCIENTIFIC_METHODOLOGY.md`, `docs/RSI_SPECIFICATION.md`, and
  `docs/SCIENTIFIC_VALIDATION.md`, including the O3/O5/O6 remediation in this
  worktree.
- **Governance position (unchanged):** overall `INCONCLUSIVE`,
  `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI provisional.

---

## 1. Audit question

Does the implemented code compute what the methodology and the user-facing
report claim it computes, and are the remaining gaps disclosed honestly?

This audit verifies implementation semantics. It does **not** certify the
scientific hypothesis, the calibration corridor, or the RSI decision value.

---

## 2. Method inventory and implementation map

| Method element | Specification | Implementation | Audit result |
|---|---|---|---|
| Harmonic regression with annual cycle | §4, `y = β0 + β1 t + β2 cos ωt + β3 sin ωt + ε` | `oceanx/oceanx_engine/analysis/harmonic.py`, `analysis/contracts.py` | Implemented as specified; QR solve with condition-number/rank guards |
| HAC (Newey–West, Bartlett kernel) | §5.1 | `oceanx/oceanx_engine/analysis/hac.py` | Implemented; cadence-specific bandwidth rules present |
| Moving-block bootstrap | §5.3 | `oceanx/oceanx_engine/analysis/bootstrap.py` | Implemented; seed-controlled; paired and independent paths exist |
| Same-cadence paired SE (PMBB) | §6.1 | `analysis/inference.py`, `orchestration/investigation_engine.py` | Implemented; stored as `paired_se` with `se_method="paired"` |
| Cross-cadence independent SE | §6.2 | `analysis/inference.py` | Implemented as the operational fallback; documented as conservative, not proof |
| TOST equivalence | §6.3, PROT ±0.010 °C/yr | `oceanx/oceanx_engine/analysis/tost.py` | Implemented; fixed margin; one-sided tests combined |
| Four-way stability classification | `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL` | `analysis/stability.py` | Implemented; precedence covered by regression tests |
| Directional reversal uncertainty gate (O5) | Approved decision | `analysis/stability.py::check_directional_reversal` | Implemented: reversal requires opposite signs **and** both estimates distinguishable from zero using `max(noise_floor, 1.96 × SE)`; missing/non-finite/non-positive SE blocks reversal |
| Geographic support assessment (O3) | Approved decision | `stability/normalizer.py::assess_spatial_support` | Implemented: `SAME_SUPPORT`, `NESTED_SUBDOMAIN`, `INCOMPATIBLE_SUPPORT`, `UNKNOWN_SUPPORT`; nested requires `dimension_role="spatial_subdomain"` |
| Unsupported separation (O6) | Approved decision | `normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`, `investigation_engine.py` | Implemented: `UNSUPPORTED` is distinct from `INCONCLUSIVE` and is excluded from stability/instability evidence |
| RSI Option A | `docs/RSI_SPECIFICATION.md` | `analysis/rsi.py` | Implemented; canonical governance value remains unreproducible (see §5) |
| Seasonal calibration gate | `docs/SCIENTIFIC_VALIDATION.md` §6 | calibration evidence + gate | `CALIBRATION_NOT_ACCEPTED`; not altered |
| Dimension attribution | OAT decomposition | `analysis/attribution.py` | Implemented as a share of observed differences. The pilot differences (about `0.001` and `0.00002 °C/yr`) are below the margin, so no percentage split is claimed |

---

## 3. O5 audit — uncertainty-aware reversal

**As found.** `check_directional_reversal` compared point estimates and a fixed
`noise_floor`; it did not consume the per-trend standard errors, so a
`+0.004 / −0.004 °C/yr` pair with `SE = 0.004` could be declared a reversal even
though neither estimate was distinguishable from zero.

**Implemented rule.**

1. A candidate reversal requires opposite signs.
2. Each estimate must be distinguishable from zero:
   `abs(effect) >= max(noise_floor, 1.96 × SE)`.
3. Both SEs must be present, finite, and strictly positive. Missing or invalid
   uncertainty can never confirm a reversal.
4. The comparator and `classify_finding_stability` both pass
   `PairedInferenceResult.se_baseline` and `se_alternative` into the check.

**Evidence.**

- `tests/analysis/test_uncertainty_aware_reversal.py` — 11 tests, including the
  exact `+0.004 / −0.004 / SE=0.004` non-reversal regression.
- `tests/analysis/test_stability_classification.py`,
  `tests/analysis/test_stability_and_attribution.py`,
  `tests/test_audit_remediation_regressions.py` — fixtures now carry per-trend
  SEs and assert non-reversal without them.
- Production call sites verified: no path calls the reversal check with point
  estimates only.

**Residual limitation.** A confirmed reversal remains a statement under the
declared HAC/PMBB uncertainty model; it is not a causal claim. Cross-cadence
comparisons use the conservative independent SE, which can make reversal
confirmation harder, not easier.

---

## 4. O3 audit — geographic support and estimand

**As found.** Any bounding-box change was `INELIGIBLE_DOMAIN`; correctly labelled
subdomains could never be compared.

**Implemented semantics.**

| Relationship | Condition | Eligibility | Reporting |
|---|---|---|---|
| `SAME_SUPPORT` | Both bboxes equal, or neither declares one | Eligible | No qualification |
| `NESTED_SUBDOMAIN` | Candidate bbox strictly inside baseline and strictly smaller; `dimension_role="spatial_subdomain"` | Eligible | Explicit different-geographic-estimand qualification; area fraction recorded |
| `NESTED_SUBDOMAIN` without role | Nested bbox but role not declared | `INELIGIBLE_DOMAIN` | Reason states the role must be explicit |
| `INCOMPATIBLE_SUPPORT` | Partial overlap, disjoint, or declared subdomain without verifiable bbox | `INELIGIBLE_DOMAIN` | Reason recorded; bboxes recorded |
| `UNKNOWN_SUPPORT` | Exactly one bbox present and no declared spatial-support change | Eligible | Explicit “support unconfirmed” qualification and profile warning |

Nested acceptance is **not** treated as same-estimand stability. The comparison
record stores both bounding boxes, areas, nesting, area fraction, changed-support
flag, and the qualification; the profile and Markdown report surface nested counts
and warnings.

**Evidence.**

- `tests/analysis/test_spatial_support_and_unsupported.py` — same support, nested
  with/without role, partial overlap, disjoint, missing-bbox unknown support,
  declared-subdomain-without-bbox rejection.
- `tests/orchestration/test_spatial_subdomain_generation.py` — O2 generation
  labels subdomains correctly.
- `tests/analysis/test_stability_attribution_engine.py` — the legacy bbox-change
  test now expects `INELIGIBLE_DOMAIN` without an explicit role.

**Residual limitation.** “Area-weighted regional mean over restricted support” is
a different estimand from the full-domain mean. Nested comparisons answer a
geographic-sensitivity question; they do not measure replicate stability.

---

## 5. O6 audit — `UNSUPPORTED` is not `INCONCLUSIVE`

**As found.** Runs whose analysis could not legitimately be performed were folded
into the “inconclusive” count, inflating the apparent amount of evidence.

**Implemented semantics.**

- `EligibilityStatus` and `ComparisonCategory` include a distinct `UNSUPPORTED`.
- `normalize_alternative_run` maps `InvestigationRunOutcome.UNSUPPORTED_ANALYSIS`
  to `comparison_eligibility="UNSUPPORTED"` and preserves the run's error message.
- The comparator returns an `UNSUPPORTED` record with
  `approved_stability_status="UNSUPPORTED"`, excluded from valid comparisons.
- The profile reports `unsupported_count`, an `UNSUPPORTED` overall status when
  every comparison is unsupported, and a distinct `UNSUPPORTED` dimension rating.
  Unsupported comparisons are excluded from stability, instability, and RSI
  evidence.
- The investigation engine reports `overall_stability="UNSUPPORTED"` when all
  alternatives are unsupported, instead of `UNAVAILABLE` or `INCONCLUSIVE`.
- The report and frontend schema/render path carry the same distinction.

**Evidence.**

- `tests/analysis/test_spatial_support_and_unsupported.py` — normalization,
  comparison, profile, report.
- `tests/orchestration/test_controlled_investigation_engine.py` — all-unsupported
  investigation outcome.
- `frontend/src/test/unsupported_status_rendering.test.tsx` — run badge,
  overall stability text, schema acceptance of `UNSUPPORTED` ratings and counts.
- `tests/benchmarks/test_phase3_benchmarks.py` — `T1-DEPTH-UNSUPPORTED`.

**Residual limitation.** `UNSUPPORTED` means “this analysis cannot legitimately be
performed with the available evidence”. It is not evidence of stability,
instability, or scientific inconclusiveness, and reports must never aggregate it
into those counts.

---

## 6. Canonical values and unresolved governance items

| Item | Canonical value | Status |
|---|---|---|
| Baseline regional trend | `0.08073837867954062 °C/year` | Verified (committed evidence differs by 1.05e-15 due to summation order) |
| RSI Option A | `0.5959143907173985` | **Not reproducible** from the four committed scores; preserved as governance value |
| Reproducible four-score mean | `0.5995581764290283` | Verified arithmetic |
| Overall classification | `INCONCLUSIVE` | Unchanged |
| Calibration status | `CALIBRATION_NOT_ACCEPTED` | Unchanged |
| Fully validated claims | `SCIENTIFICALLY_VALIDATED = 0` | Unchanged |
| Fully executable dimensions | 4 of 7 | Unchanged |

The RSI is **provisional descriptive guidance**, not a decision instrument. No
threshold, calibration parameter, holdout result, or canonical value was changed
by this work.

---

## 7. Depth, multisource, and cross-sensor boundaries

- NOAA OISST is a **surface** product (~0.2 m). No depth-resolved stability claim
  is made, and depth alternatives are `UNSUPPORTED`.
- Cross-sensor TOST (ARGO/RAMA/BOBOA vs OISST) is **UNSUPPORTED**. Descriptive
  colocation diagnostics are not equivalence tests.
- The acceptance run did not ingest new ARGO/RAMA/BOBOA observations. The
  multisource tab shows committed/previously ingested descriptive evidence only.
- `source_composition` remains schema-only in the production path;
  `temporal_window` is partially implemented.

---

## 8. Audit conclusion

The implemented statistics match the declared methodology within the documented
scope. The O3/O5/O6 changes close real semantic gaps without changing thresholds,
formulas, calibration, or evidence. The platform remains **scientifically
`INCONCLUSIVE`** by governance: implementation correctness is not scientific
validation, and no result in this audit justifies changing the governance
classification.
