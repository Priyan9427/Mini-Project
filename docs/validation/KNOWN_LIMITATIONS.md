# Known Limitations

- **Document ID:** `DOC-KNOWN-LIMITATIONS`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Scope:** Limitations that a mentor, reviewer, or operator must know before
  using or judging this MVP.

This document does not change any scientific value or threshold. It records
what the implementation and evidence cannot support.

---

## 1. Scientific status (governance, unchanged)

| Item | Status |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Seasonal calibration gate | **`CALIBRATION_NOT_ACCEPTED`** |
| Fully validated scientific claims | **`SCIENTIFICALLY_VALIDATED = 0`** |
| RSI (provisional) | `0.5995581764290283`, the mean of the four specified scores (SDR-010). `0.5959143907173985` is withdrawn. |
| Equivalence margin | `±0.010 °C/year`, exploratory (SDR-011) |
| Trend | `+0.0575 °C/year` with annual and semiannual cycles, statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags; preferred specification) |
| Governance scope | The MVP demonstrates implementation correctness, not a validated oceanographic finding |

The RSI is descriptive guidance under `docs/RSI_SPECIFICATION.md`; it is **not**
a decision instrument. No threshold, calibration parameter, holdout result, or
canonical value was changed by the O1/O2/O3/O5/O6/O10/O11/O12 work or by E1.

## 2. Data-product limits

1. **Surface-only observations.** NOAA OISST v2.1 is a bulk sea-surface
   temperature product (~0.2 m). No depth-resolved stability claim is made, and
   cross-depth TOST is `UNSUPPORTED`. Depth-resolved OISST values are never
   fabricated; the materializer refuses them explicitly.
2. **Genuine in-situ observations are short and geographically limited.** The
   ARGO source cache covers January 2024 only: 8,152 accepted observations over
   23 unique dates, a span of 30.418 days (8.328% of one annual cycle), with
   11 accepted observations deeper than 2000 m disclosed outside the seven
   explicit bins. RAMA 2021 (BOBOA) retains 0 QC-accepted observations (735 rows,
   1 finite value, QC unavailable/missing); RAMA 2024 retains 1,141 observations at 8.0°S,
   65.0°E, outside the Bay of Bengal domain. Trend-estimand feasibility is
   therefore `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE` for ARGO and RAMA 2024,
   and `UNSUPPORTED_INSUFFICIENT_OBSERVATIONS` for RAMA 2021. No non-OISST
   trend/TOST/stability inference is possible from these sources.
3. **Cross-sensor TOST is unsupported.** ARGO/RAMA/BOBOA versus OISST
   colocation diagnostics are descriptive (294 pairs, 23 dates, mean delta
   `+0.070436 °C`); they are not equivalence tests, sensor fusion, or stability
   inference. The separate 2021-2025 source experiment ran outside the application
   and resolved no effect; its night-only check gave a different answer (see
   `SCIENTIFIC_VALIDATION.md` §7.1).
4. **OISST assimilates in-situ data including ARGO.** NOAA OISST v2.1 bias
   correction incorporates in-situ observations including ARGO. ARGO–OISST
   agreement is therefore not independent source validation.
5. **Committed multisource text is partly historical.** The deterministic
   multisource payload retains stale limitations text (31 days / 8.5%, RAMA at
   8°S, 80.5°E) unchanged to preserve its deterministic SHA-256; corrected
   values are recorded separately in the seven-dimension evidence package.
   `docs/evidence/multisource_results.json` remains an analytical
   parameterisation, not empirical ingestion.
6. **Domain.** The pilot is the Bay of Bengal box 5.0°N–15.0°N, 80.0°E–90.0°E
   over 2021-01-01 to 2025-12-31. Results do not generalize to other regions or
   periods without a separate study.
7. **One dataset family.** Conclusions are conditional on the OISST product and
   its processing; they are not a multi-product robustness claim.

## 3. Statistical and representation limits

1. **Five of seven dimensions are fully executable.**
   `depth_regime` is `PARTIALLY_IMPLEMENTED`: in-situ ingestion, QC, descriptive slices, and
   depth comparison engine (`analysis/depth_comparison.py`) are operational. No comparison
   executes end-to-end: ARGO covers 30 days vs. 365.25-day minimum; RAMA covers 0–3 days.
   API route `/api/v1/sources/depth/feasibility` returns the data gap.
   `source_composition` is `PARTIALLY_IMPLEMENTED`: independence checks, feasibility
   assessments, and composition pipeline (`multisource/composition_pipeline.py`) are
   operational. No comparison executes: OISST and ARGO are non-independent (OISST v2.1
   uses ARGO in bias correction); no second multi-year source is available. API routes
   `/api/v1/sources/composition/status` and `/composition/assess` return the status.
   Cross-depth and cross-sensor statistical inference remains `UNSUPPORTED`.
   Temporal windows are limited to daily cadence, more than one calendar month and a
   span of at least 365.25 days. D7 (bootstrap block size for seasonal selections) is
   now fixed: block length uses independent Politis-White on the alternative series when
   cadences match, rather than scaling proportionally to observation count.
   See `REPRESENTATION_DIMENSION_VALIDATION.md` and `SEVEN_DIMENSION_STATUS.md`.
2. **Weekly and monthly equivalence is not testable with five years of data.**
   Cross-cadence comparisons use the independent SE (about `0.08 °C/year`), while
   `STABLE` at the `±0.010 °C/year` margin needs an SE below about `0.006`. These
   alternatives are therefore `INCONCLUSIVE`. That is a limit of the record length
   and method. It is not evidence of stability, of instability or of a small effect.
3. **Nested subdomains are a different estimand.** O3 makes them eligible, but a
   nested result is an area-weighted regional mean over restricted support. It
   must never be reported as same-estimand stability.
4. **`UNKNOWN_SUPPORT` is not verified same-support.** When exactly one
   bounding box is available and no spatial change is declared, the comparison
   is eligible but carries an explicit "identical support unconfirmed"
   qualification and a profile warning.
5. **Reversal is model-conditional.** O5 requires opposite signs and both
   estimates distinguishable from zero under `max(noise_floor, 1.96 × SE)`. A
   reversal remains a statement under the declared HAC/PMBB uncertainty model,
   not a causal claim.
6. **`UNSUPPORTED` is not inconclusiveness.** O6 keeps unsupported runs out of
   stability, instability, and RSI evidence. It is also not evidence of
   stability or instability.
7. **Attribution is a share of observed differences.** It compares the
   differences seen when one dimension is varied at a time; it does not establish
   causation, and it is not meaningful for differences below the margin. In synthetic
   Case C it gave one dimension 100% although the instability needed two changes
   together, so Case C fails its registered pass rule.
8. **Single-seed sensitivity.** Bootstrap results are seed-controlled; the
   committed evidence uses the recorded seeds. Different seeds may move
   borderline classifications, which is why the calibration gate remains
   `CALIBRATION_NOT_ACCEPTED`.
9. **Testing one change at a time can miss a joint effect.** If two changes
   are only tested one at a time, a joint instability is missed. In Case C the summary
   score still read "Robustly Stable". The attribution statement now says when joint
   changes were not tested.
10. **Five-year intervals are too narrow.** In a synthetic check of the rule used for
   the source and depth experiments, nominal 95% intervals contained the true value
   69% to 87% of the time, depending on persistence.
11. **The equivalence margin is exploratory.** No published requirement for agreement
   between analyses supports ±0.010 °C/year. Labels are the same for any margin from
   0.001 to 0.020 (`docs/evidence/margin_sensitivity/results.json`).
12. **The annual-only model inflates the annual-only trend estimate by approximately 0.023 °C/yr.** Leaving out the semiannual
   cycle adds about +0.023 °C/year. The application still runs the annual model by
   default; Model B is available through the API only. Under Model B, nominal 95%
   intervals covered the true trend 37% to 85% of the time in simulation.
13. **`UNSTABLE` is unreliable for smaller-region comparisons.** In a planned synthetic check,
   a true difference inside the margin was labelled `UNSTABLE` in 13% to 18% of seeds under
   either seasonal model (SDR-015, `docs/FINAL_SPRINT/LABEL_CALIBRATION_MODEL_B.md`). Grid
   coarsening was labelled correctly; monthly averaging could decide nothing.
14. **Effective sample size is ~260, not 1826.** The 1826 daily SST observations are
   serially correlated (lag-1 AC = 0.993), yielding N_eff ≈ 260 (computed as
   N × (SE_OLS / SE_HAC)²). The HAC standard error accounts for this, but users
   citing the observation count should be aware that independent information is
   substantially lower.
15. **Minimum AR(1) enforcement in sieve bootstrap.** The null-imposed AICc sieve AR
   selection (`seasonal_bootstrap.py`) now enforces a minimum of AR(1) when the
   residual lag-1 autocorrelation exceeds 0.15, as a safeguard against AR(0) under-fitting
   for positive short-memory processes. However, verification against the holdout
   calibration evidence shows this enforcement does NOT fire for the gate-failing
   scenario (MA(1) θ=+0.40): AICc already selects AR(2)+ in 99% of those trials
   (AR order distribution: AR(1)=40, AR(2)=2517, AR(3)=896 of 3982 evaluated).
   The 1.507% over-rejection has a different root cause (AR sieve finite-sample
   calibration bias at high orders). Re-running the holdout calibration is needed
   to identify and fix the actual cause (C2, pending).

## 4. Operational and environment limits

1. **Docker is not installed on this host.** `docker-compose.yml` and
   `docker-compose.dev.yml` were verified by YAML regression tests and code
   review, not by launching a container. See
   `tests/security/test_production_hardening.py`.
2. **`.env.example` remains development-oriented.** The host permission layer
   denies edits to `.env.example` (`Permission denied: edit`). It was not
   bypassed. Mitigations: the base Compose file hardcodes
   `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`, and
   `OCEANX_DB_MIGRATION_POLICY=manual`, and `README.md` labels the template as
   local-development-only. A copied `.env` cannot switch the container to
   development mode or automatic migration.
3. **Production startup fails closed.** With `OCEANX_ENV=production`,
   `OCEANX_DEV_MODE=0`, and no `OCEANX_API_KEYS`, startup raises
   `API startup blocked: OCEANX_API_KEYS must be configured in production`.
   Verified by `scratch/production_fail_closed_check.py` (exit 0 for the
   expected failure).
4. **The real database is schema v6.** The application requires v7. Acceptance
   was run on a byte-identical copy migrated to v7; the production database is at
   v6 as of 2026-12-19 (earlier text said v3; that was the initial takeover state,
   since migrated). Deploying this build against it requires an approved
   operator migration with a verified backup.
5. **Acceptance used the original artifact tree read-only.** No artifact repair
   (`--apply`) was run. If an operator repairs artifacts later, that is a
   separate, approved operation.
6. **Windows authoring-host Python import shim.** Importing pandas/oceanx on the
   authoring host can hang in `platform._syscmd_ver -> subprocess cmd /c ver`.
   The evidence generator locally replaces `platform._syscmd_ver` and
   `platform.win32_ver` before scientific imports; no scientific code, data,
   threshold or statistical engine was modified. This is disclosed in the
   package reproducibility report.
7. **Branch published without merge.** `reconcile/local-improvements` was pushed
   to `origin` without force under explicit user authorization. No merge, PR, or
   history rewrite was performed.

## 5. Evidence-scope limits

1. **Real-NOAA tests are opt-in.** The full suite excludes `real_noaa` by
   default. The marked tests require the 1,826-file cache and are run separately
   for acceptance.
2. **CI success is not scientific validation.** Passing tests demonstrate
   implementation behaviour, not a validated oceanographic claim.
3. **Local, single-host acceptance.** E1 is a local structural and API
   acceptance on a copied database. It does not constitute a production
   deployment, load test, or multi-tenant security audit beyond the covered
   tests.
4. **Frontend evidence is component/E2E-level.** The UI correctly renders
   `UNSUPPORTED` distinctly from `INCONCLUSIVE`, but no independent usability
   study was performed.

## 6. What would change this assessment

A future assessment could change the governance classification only with:

- an accepted seasonal calibration gate,
- a justified equivalence margin in place of the exploratory one (SDR-011),
- a labelling method whose `UNSTABLE` errors pass the planned check (SDR-015),
- a pre-registered holdout evaluation, and
- peer/mentor scientific review.

None of those is claimed here. Until then, the correct classification is
**`INCONCLUSIVE`**.
