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
| RSI canonical value | `0.5959143907173985` — provisional, **not reproducible** from the four committed scores |
| Reproducible four-score mean | `0.5995581764290283` |
| Governance scope | The MVP demonstrates implementation correctness, not a validated oceanographic finding |

The RSI is descriptive guidance under `docs/RSI_SPECIFICATION.md`; it is **not**
a decision instrument. No threshold, calibration parameter, holdout result, or
canonical value was changed by the O1/O2/O3/O5/O6/O10/O11/O12 work or by E1.

## 2. Data-product limits

1. **Surface-only observations.** NOAA OISST v2.1 is a bulk sea-surface
   temperature product (~0.2 m). No depth-resolved stability claim is made, and
   cross-depth TOST is `UNSUPPORTED`.
2. **No new multisource ingestion in this work.** The acceptance run did not
   ingest new ARGO, RAMA, or BOBOA observations. The multisource tab shows
   committed/previously ingested descriptive evidence only.
3. **Cross-sensor TOST is unsupported.** ARGO/RAMA/BOBOA versus OISST
   colocation diagnostics are descriptive; they are not equivalence tests.
4. **Domain.** The pilot is the Bay of Bengal box 5.0°N–15.0°N, 80.0°E–90.0°E
   over 2021-01-01 to 2025-12-31. Results do not generalize to other regions or
   periods without a separate study.
5. **One dataset family.** Conclusions are conditional on the OISST product and
   its processing; they are not a multi-product robustness claim.

## 3. Statistical and representation limits

1. **Four of seven dimensions are fully executable.** `temporal_window` is
   partial, `depth_regime` is unsupported for inference, and
   `source_composition` is schema-only. See
   `REPRESENTATION_DIMENSION_VALIDATION.md`.
2. **Cross-cadence comparisons use the conservative independent SE.** Temporal
   aggregation alternatives are therefore `INCONCLUSIVE` rather than `STABLE`.
   This is a power/conservatism limitation, not evidence of instability.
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
7. **Attribution is associational.** The OAT decomposition attributes
   sensitivity to varied dimensions; it does not establish causation.
8. **Single-seed sensitivity.** Bootstrap results are seed-controlled; the
   committed evidence uses the recorded seeds. Different seeds may move
   borderline classifications, which is why the calibration gate remains
   `CALIBRATION_NOT_ACCEPTED`.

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
4. **The real database is schema v3.** The application requires v7. Acceptance
   was run on a byte-identical copy migrated v3 → v7; the production database
   remains at v3 by design. Deploying this build against it requires an approved
   operator migration with a verified backup.
5. **Acceptance used the original artifact tree read-only.** No artifact repair
   (`--apply`) was run. If an operator repairs artifacts later, that is a
   separate, approved operation.
6. **Branch published without merge.** `reconcile/local-improvements` was pushed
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
- an independently reproduced RSI decision value,
- a pre-registered holdout evaluation, and
- peer/mentor scientific review.

None of those is claimed here. Until then, the correct classification is
**`INCONCLUSIVE`**.
