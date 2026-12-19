# Scientific Decision Briefs (Approved and Implemented)

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-SCIENTIFIC-DECISION-BRIEFS`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Status:** The decisions below were approved by the project owner and
  implemented in this worktree. This document records the decision, the
  implementation, and the residual limitation for each.

---

## Decision summary

| ID | Decision | Implementation status | Scientific governance impact |
|---|---|---|---|
| O3 | Allow nested-subdomain comparisons with an explicit different-estimand qualification; reject genuinely incompatible support | **Implemented** | None; nested results are geographic sensitivity, not same-estimand stability |
| O5 | Reversal requires opposite signs **and** both estimates distinguishable from zero using appropriate uncertainty | **Implemented** | None; strictness increases, thresholds unchanged |
| O6 | Separate `UNSUPPORTED` from `INCONCLUSIVE` end to end | **Implemented** | None; unsupported runs no longer count as evidence |
| O10 | Production-safe Compose defaults; development requires explicit opt-in | **Implemented (Docker runtime not verifiable on this host)** | None |
| O12 | Keep the source catalogue authenticated; correct the misleading banner | **Implemented** | None |
| E1 | Local acceptance on a byte-identical DB copy with read-only artifacts | **Executed and passed** | None; production DB untouched |

---

## O3 — Nested subdomains are a different geographic estimand

**Question.** Is a nested spatial subdomain “the same evidence re-represented”, so
that a trend comparison measures representation stability?

**Decision.** No. A nested subdomain estimates the area-weighted regional mean
over restricted geographic support. It is a legitimate controlled comparison for
*geographic sensitivity*, but it must never be labelled as same-estimand
stability. To prevent accidental use:

1. A nested bounding box is eligible only when the alternative explicitly declares
   `dimension_role="spatial_subdomain"`.
2. The comparison record stores both bounding boxes, both areas, the candidate
   area fraction, nesting status, changed-support status, and a human-readable
   `estimand_qualification`.
3. Partial-overlap, disjoint, or declared-subdomain-without-bbox comparisons are
   `INELIGIBLE_DOMAIN`.
4. When exactly one bounding box is present and no spatial-support change is
   declared, the relationship is `UNKNOWN_SUPPORT`: the comparison stays eligible
   but carries an explicit “identical support unconfirmed” qualification and a
   profile warning.
5. Profiles and reports count nested comparisons separately and warn that they are
   not same-estimand stability.

**Residual limitation.** A nested comparison answers “does the finding persist
over a smaller region?”, not “is the full-domain finding stable under
re-representation”. Results must always be presented with that distinction.

**Evidence.** `oceanx/oceanx_engine/stability/normalizer.py`,
`stability/comparator.py`, `stability/profile.py`, `stability/reporting.py`;
`tests/analysis/test_spatial_support_and_unsupported.py`.

---

## O5 — Reversal must respect uncertainty

**Question.** Should a sign flip be called a `DIRECTIONAL_REVERSAL` when neither
estimate is distinguishable from zero?

**Decision.** No. A directional reversal requires:

- opposite signs, and
- `abs(baseline_effect) >= max(noise_floor, 1.96 × SE_baseline)` and the same for
  the alternative, and
- both SEs present, finite, and strictly positive.

Missing or invalid uncertainty blocks reversal confirmation. The production
classifier and the comparator pass per-trend SEs from `PairedInferenceResult`.

**Residual limitation.** Reversal is a statement under the declared HAC/PMBB
uncertainty model, not a causal claim. Cross-cadence comparisons use the
conservative independent SE, so a reversal may remain unconfirmed where a paired
SE would have confirmed it. That is the intended conservative direction.

**Evidence.** `oceanx/oceanx_engine/analysis/stability.py`;
`tests/analysis/test_uncertainty_aware_reversal.py` (11 tests);
`tests/analysis/test_stability_classification.py`;
`tests/analysis/test_stability_and_attribution.py`;
`tests/test_audit_remediation_regressions.py`.

---

## O6 — `UNSUPPORTED` is a distinct scientific outcome

**Question.** Should runs whose analysis cannot legitimately be performed be
counted as `INCONCLUSIVE`?

**Decision.** No. `UNSUPPORTED` is a separate category throughout normalization,
comparison, profile, report, API payloads, and the frontend. Unsupported
comparisons:

- preserve the original error/diagnostic,
- never count as valid comparisons,
- never contribute to stability, instability, or RSI evidence,
- produce an `UNSUPPORTED` dimension rating and overall status when all
  comparisons are unsupported.

**Residual limitation.** `UNSUPPORTED` is not evidence of stability, instability,
or inconclusiveness. Consumers must not aggregate it into those counts.

**Evidence.** `stability/normalizer.py`, `stability/comparator.py`,
`stability/profile.py`, `stability/reporting.py`,
`orchestration/investigation_engine.py`;
`tests/analysis/test_spatial_support_and_unsupported.py`;
`frontend/src/test/unsupported_status_rendering.test.tsx`.

---

## O10 — Production-safe container defaults, explicit development opt-in

**Question.** Should copying `.env.example` to `.env` silently run the container
in development mode with seeded credentials?

**Decision.** No. The base `docker-compose.yml` now hardcodes:

```text
OCEANX_ENV=production
OCEANX_DEV_MODE=0
OCEANX_DB_MIGRATION_POLICY=manual
```

A copied `.env` can still supply credentials but cannot switch the container to
development mode or automatic migration. Development mode requires the explicit
override:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Missing production credentials fail closed at startup.

**Residual limitation (host constraint).** Docker is not installed on this
machine, so the compose files were verified structurally (YAML regression tests +
code review), not by launching a container. `.env.example` is still a
development-oriented template because the file is protected by the host
permission layer; the README labels it as local-development-only and the base
Compose defaults neutralise its runtime effect. See `KNOWN_LIMITATIONS.md`.

**Evidence.** `docker-compose.yml`, `docker-compose.dev.yml`, `README.md`,
`Dockerfile`; `tests/security/test_production_hardening.py`;
`scratch/production_fail_closed_check.py` (startup fails closed, exit 0).

---

## O12 — Source catalogue stays authenticated

**Question.** Should the source catalogue be public so the unauthenticated banner
is accurate?

**Decision.** No. The catalogue remains tenant-authenticated. The banner was
corrected to state that the catalogue and NOAA overlay require tenant
authentication. The frontend still avoids firing catalogue/grid queries when
unauthenticated, and the backend rejects unauthenticated catalogue requests with
`401`.

**Residual limitation.** Unauthenticated visitors see the authentication prompt
rather than catalogue metadata. This is the intended product behaviour.

**Evidence.** `oceanx/api/routes/sources.py`, `frontend/src/views/MultisourceView.tsx`,
`frontend/src/test/def036_multisource_history.test.tsx`,
`frontend/src/test/frontend.test.tsx`, `tests/api/test_phase4b_multisource.py`.

---

## E1 — Acceptance on a copied database

**Question.** Can acceptance be run without migrating or repairing the production
database and without modifying the original artifact tree?

**Decision.** Yes, on a byte-identical copy with the artifact tree mounted
read-only:

- source and pre-migration copy SHA-256: `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`
- copy migrated v3 → v7 with a verified durable backup,
- structural acceptance: integrity `ok`, 0 FK violations, 0 orphans, 0 missing
  artifact files (2,517 rows),
- API acceptance: health, catalogue, experiments, artifacts, results,
  comparisons, and report all `200`; catalogue unauthenticated `401`,
- production DB hash unchanged before/after.

**Residual limitation.** The production database remains at schema v3 by design.
Deploying this build against it requires an approved operator migration.

**Evidence.** `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`;
`scratch/acceptance_e1_verify.py`; `scratch/acceptance_e1_api_smoke.py`.

---

## Preserved scientific governance

None of these decisions changed:

- the overall `INCONCLUSIVE` classification,
- `CALIBRATION_NOT_ACCEPTED`,
- `SCIENTIFICALLY_VALIDATED = 0`,
- the canonical RSI `0.5959143907173985` or the reproducible mean
  `0.5995581764290283`,
- PROT `±0.010 °C/yr`, alpha, HAC bandwidth rules, bootstrap settings, or holdout
  evidence.

Any future change to those values requires a separate scientific decision record.
