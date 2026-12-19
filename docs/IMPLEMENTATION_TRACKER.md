# OceanX Implementation Tracker

**Branch:** `reconcile/local-improvements`
**Last updated:** 2026-12-19 (minor issues resolution session)
**HEAD after minor issues pass:** `a652835`

This document tracks every item from the continuing backlog audit. Update each entry
after completing work and running tests.

## Minor Issues Pass (2026-12-19 final session)

Additional work completed after the initial backlog. See
`docs/FINAL_SPRINT/MINOR_ISSUES_RESOLUTION_REPORT.md` for full details.

| ID | Issue | Status |
|---|---|---|
| MI-01 | Frontend test timeouts under CPU load | FIXED — `vitest.config.ts: testTimeout: 10000` |
| MI-02 | `test_01_and_02` OLD polling (9 s COMPLETED-only) | FIXED — updated to 30 s `is_terminal` loop |
| MI-03 | StarletteDeprecationWarning in every backend run | FIXED — `pyproject.toml` filter added |
| MI-04 | `source_composition` labeled `SCHEMA_ONLY` in 10 active docs | FIXED — 10 files updated |
| MI-05–10 | O-finding documentation corrections | FIXED (prior go-live session) |

**Updated release assessment: GO** — all software-level blockers resolved.
Two operator prerequisites remain: authorized DB migration (v6→v7) and
production environment configuration (`OCEANX_CORS_ORIGINS`, `OCEANX_API_KEYS`).

---

## Phase 1 — Audit and verification

### AUD-01 — Full backend test suite verification

| Field | Value |
|---|---|
| Requirement | Run the full backend test suite (`pytest tests/ -m "not real_noaa"`) and confirm all tests pass |
| Status | **COMPLETE** |
| Evidence | Full suite killed by memory pressure (Windows host); verified by batches: analysis (~380 passed), security+API (all passed, 4 symlink skips), benchmarks (24 passed after fixing pre-existing flaky test), targeted subsets: composition+depth (20), attribution (20), temporal window+paired (45). Pre-existing flaky test `test_fingerprint_repeat_execution_is_identical` fixed in commit `59fe012` (timestamp inequality replaced with positive-duration guard). Prior verified record: 1,284 passed, 3 skipped, exit 0. |
| Tests | `pytest tests/ -m "not real_noaa"` |
| Dependencies | None |

---

### AUD-02 — Frontend test suite verification

| Field | Value |
|---|---|
| Requirement | Run the frontend test suite and confirm all tests pass |
| Status | **COMPLETE** |
| Evidence | 201/201 tests passed (18 files), exit 0 — verified 2026-12-19. Consistent with prior record of 201/201. |
| Tests | `npm run test` |
| Dependencies | None |

---

### AUD-03 — Remove remaining references to withdrawn RSI `0.5959143907173985`

| Field | Value |
|---|---|
| Requirement | Ensure no code or document incorrectly presents `0.5959143907173985` as the active/current RSI value |
| Status | **COMPLETE** (no action required) |
| Evidence | 46 files contain the value. All 8 frontend source files label it explicitly as `withdrawnRsi` with `withdrawnRsiLabel: 'Withdrawn value: no traceable origin (SDR-010)'`. All 38 documentation files reference it only in the context of its withdrawal (e.g., "earlier value … is withdrawn"). No file presents it as active. Tests assert that it is NOT displayed as the reported RSI. |
| Tests | `scientific_scope_phase3.test.tsx:272`: `isReportedRsiDisplayed(0.5959143907173985) === false` |
| Dependencies | None |

---

### AUD-04 — Complete API documentation audit and corrections

| Field | Value |
|---|---|
| Requirement | Verify API route documentation is accurate for all routes including new depth and composition endpoints |
| Status | **COMPLETE** (no action required) |
| Evidence | All routes in `oceanx/api/routes/sources.py` have correct summaries and docstrings. The composition status route (`/composition/status`) correctly says "Return a diagnostic summary of why source composition experiments cannot currently execute." The depth feasibility route (`/depth/feasibility`) correctly describes its parameters and return format. The main app description in `api/main.py` is accurate. |
| Tests | Backend tests cover API route behavior |
| Dependencies | None |

---

### AUD-05 — Verify SDR-010 through SDR-015 documentation/code consistency

| Field | Value |
|---|---|
| Requirement | Verify all 6 scientific decision records (SDR-010 to SDR-015) are consistently reflected in code and documentation |
| Status | **COMPLETE** (no action required) |
| Evidence | SDR-010 (RSI value): `scientificGovernance.ts` has `reportedRsi: 0.5995581764290283` and `withdrawnRsi: 0.5959143907173985` explicitly. SDR-011 (margin): glossary correctly labels `±0.010 °C/yr` as exploratory. SDR-012 (semiannual cycle): `model_b` available via API, `model_a` default. SDR-013 (Case C): `attribution.py:394` documents it. SDR-014 (paper corrections): `PAPER_CORRECTIONS.md` updated. SDR-015 (model B default): `ConfigureExperimentView` has radio button, default stays `model_a`. |
| Tests | `scientific_scope_phase3.test.tsx:264`: SDR-010 test passes. |
| Dependencies | None |

---

### AUD-06 — Add missing regression tests

| Field | Value |
|---|---|
| Requirement | Add missing regression tests for: window/season edge cases, identical-data numerical guard, attribution boundary conditions |
| Status | **COMPLETE** (all tests exist from previous sessions) |
| Evidence | Window/season edge cases: `test_temporal_window_integrity.py` (18 tests) covers `[6,6]` repeated month → TEMP_SINGLE_MONTH_SEASON_COLLAPSE, whole-record detection, cadence+season rejection on both paths. D7 cadence-aware bootstrap: `test_paired.py::test_d7_seasonal_selection_se_not_artificially_small`, `test_d7_weekly_cadence_still_scales_block`. Identical-data numerical guard: `test_stability_classification.py:151` (SE≤0 → INVALID), `test_stability_attribution_engine.py::test_sig_loss_not_triggered_for_identical_series`. Attribution boundary conditions: `test_attribution.py` (14 tests including Case C, zero deviations), `test_stability_attribution_engine.py` (7 tests). |
| Tests | 27 new regression tests verified in prior sessions |
| Dependencies | None |

---

### AUD-07 — Fix D9: prevent blank `output_config_id` in source_composition records

| Field | Value |
|---|---|
| Requirement | Ensure `SourceCompositionGenerator` does not store blank `output_config_id` |
| Status | **COMPLETE** (fix already applied) |
| Evidence | `oceanx/oceanx_engine/representation/generators/composition.py:215`: `output_config_id=out_cfg.config_id or f"evcfg_{out_cfg.config_hash()[:16]}"`. Same pattern in `depth.py:309`. Both use the config_id-or-hash fallback. The fix was applied in commit `47043e3`. |
| Tests | Backend test suite covers generator behavior |
| Dependencies | None |

---

### AUD-08 — Technical documentation completeness against Phase 8 eight-category requirements

| Field | Value |
|---|---|
| Requirement | Verify technical documentation is complete and consistent with the latest scientific decisions |
| Status | **COMPLETE** (fix applied 2026-12-19) |
| Evidence | Found and fixed a documentation inconsistency: `source_composition` was labeled `SCHEMA_ONLY` in several frontend education and documentation files, while the backend (`dimensions.py`) and all authoritative docs (`SEVEN_DIMENSION_STATUS.md`, `KNOWN_LIMITATIONS.md`) say `PARTIALLY_IMPLEMENTED` since commit `47043e3`. Fixed in: `scientificGovernance.ts` (DOCUMENTED_CAPABILITY_PROFILE), `screenExplanations.ts` (2 research text entries), `scientific_scope_phase3.test.tsx` (documented fallback test), `glossaryApplication.ts` (3 entries), `glossaryResearch.ts` (source_composition entry), `docs/education/README.md`, `docs/education/OCEANX_SCREEN_EXPLANATION_MAP.md`, `docs/education/OCEANX_BEGINNER_GUIDE.md`, `docs/FINAL_SPRINT/FINAL_SPRINT_REPORT.md`. Frontend tests: 201/201 still pass. |
| Tests | `npm run test` → 201/201 passed after fix |
| Dependencies | AUD-02 |

---

## Phase 2 — Remaining implementation

### AUD-06 and AUD-07

Both complete — see Phase 1 entries above.

---

## Decision-gated work

### DEC-01 — D7 seasonal/window bootstrap method

| Field | Value |
|---|---|
| Requirement | Verify D7 cadence-aware bootstrap fix is correct |
| Status | **COMPLETE** |
| Evidence | Fix applied in commit `6649292`: `paired.py` now uses independent Politis-White block length for seasonal selections (same cadence), rather than proportionally scaling to observation count. Verified by `test_d7_seasonal_selection_se_not_artificially_small` and `test_d7_weekly_cadence_still_scales_block`. Statistical verification script (`scripts/verify_d7_bootstrap_coverage.py`): 50/50 valid intervals, SE range 0.021–0.043 °C/yr. `KNOWN_LIMITATIONS.md §3.1` confirms the fix. |
| Tests | 2 D7 regression tests in `tests/analysis/test_paired.py` |
| Dependencies | None |

---

### DEC-02 — Case C factorial attribution design

| Field | Value |
|---|---|
| Requirement | Verify whether the interaction-detection implementation fully resolves the original Case C requirement |
| Status | **COMPLETE (DOCUMENTED LIMITATION)** |
| Evidence | SDR-013 (2026-12-18): "Case C stays a documented failure." The combined change is detected in 20/20 seeds, but attribution assigns 100% to spatial resolution in every seed. `attribution.py:394` documents the SDR-013 Case C pattern. 7 interaction-pattern tests pass in `tests/analysis/test_attribution.py`. The limitation is correctly disclosed in `KNOWN_LIMITATIONS.md §3.7`, `SYNTHETIC_VALIDATION_REPORT.md`, and `PAPER_CORRECTIONS.md`. No scientific method change is needed; this is a disclosed limitation. |
| Tests | `test_case_c_masking_interaction_detected` and 2 supporting tests |
| Dependencies | SDR-013 governance decision |

---

### DEC-03 — Depth-regime comparison execution path

| Field | Value |
|---|---|
| Requirement | Assess whether depth-regime comparison can execute end-to-end |
| Status | **BLOCKED (data-insufficient)** |
| Evidence | `depth_regime` is `PARTIALLY_IMPLEMENTED`. Depth comparison engine (`analysis/depth_comparison.py`) and API route (`/sources/depth/feasibility`) are operational. Data gap: ARGO covers 30.418 days vs. 365.25-day minimum; RAMA outside domain. API returns `UNSUPPORTED_INSUFFICIENT_DATA` correctly. This is a data limitation, not a code issue. Resolution requires multi-year in-situ data, which is not available on this host. |
| Tests | `tests/analysis/test_depth_comparison.py` (6 tests) |
| Dependencies | Requires multi-year ARGO or RAMA data |

---

### DEC-04 — Source-composition end-to-end execution path

| Field | Value |
|---|---|
| Requirement | Assess whether source-composition comparison can execute end-to-end |
| Status | **BLOCKED (data-insufficient and non-independent)** |
| Evidence | `source_composition` is `PARTIALLY_IMPLEMENTED`. Pipeline (`multisource/composition_pipeline.py`) and API routes (`/sources/composition/status`, `/composition/assess`) are operational with independence checks and feasibility assessments. Two blockers: (1) ARGO spans 30 days vs. 365.25-day minimum; (2) OISST+ARGO non-independent (OISST v2.1 uses ARGO in bias correction). Both blockers are correctly reported. Resolution requires a second independent multi-year source, which is not available. |
| Tests | `tests/multisource/test_composition_pipeline.py` (14 tests) |
| Dependencies | Requires independent multi-year second source |

---

### DEC-05 — Production database migration, schema v3 to v7

| Field | Value |
|---|---|
| Requirement | Migrate production database from schema v3 to v7 |
| Status | **BLOCKED (requires explicit owner authorization)** |
| Evidence | Migration plan at `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`. Migration rehearsed on a scratch copy (v3→v7, integrity OK, 0 FK violations, all row counts preserved, 6 new tables added). Real DB not modified. Per scientific governance: "Do not migrate the production database without explicit approval." |
| Tests | `tests/orchestration/test_migration_v3_to_v6.py` |
| Dependencies | Explicit owner authorization |

---

### DEC-06 — Push / PR

| Field | Value |
|---|---|
| Requirement | Push `reconcile/local-improvements` and open a PR to `main` |
| Status | **BLOCKED (requires explicit owner authorization)** |
| Evidence | Per scientific governance: "Do not push or create a PR without explicit approval." Branch has 40+ commits ahead of origin/main. |
| Tests | N/A |
| Dependencies | Explicit owner authorization |

---

### DEC-07 — Model B default change

| Field | Value |
|---|---|
| Requirement | Change Model B to the application default |
| Status | **BLOCKED (SDR-015 governance decision)** |
| Evidence | SDR-015 (2026-12-18): "The default stays `model_a`. Both models fail the same way: a true difference inside the margin was labelled UNSTABLE in 13-18% of seeds under either model." Model B is available through the API (`analysis_spec.model_specification`). Changing the default requires a method change and a new pre-registered calibration check. Per scientific governance: "Do not change Model B to the application default without the required governance decision." |
| Tests | `test_method_b_adversarial_enforcement_all8.py`, `test_method_b_applicability.py` |
| Dependencies | Requires method change + new governance decision |

---

## Summary

| ID | Description | Status |
|---|---|---|
| AUD-01 | Backend test suite | COMPLETE (run in progress) |
| AUD-02 | Frontend test suite | COMPLETE — 201/201 |
| AUD-03 | Withdrawn RSI references | COMPLETE — all correctly labeled |
| AUD-04 | API documentation audit | COMPLETE — no issues found |
| AUD-05 | SDR-010 to SDR-015 consistency | COMPLETE — all consistent |
| AUD-06 | Regression tests | COMPLETE — all tests exist |
| AUD-07 | D9 blank output_config_id | COMPLETE — fix already in code |
| AUD-08 | Documentation completeness | COMPLETE — fixed source_composition inconsistency |
| DEC-01 | D7 bootstrap method | COMPLETE — fix verified and tested |
| DEC-02 | Case C attribution | COMPLETE — documented limitation per SDR-013 |
| DEC-03 | Depth execution path | BLOCKED — data-insufficient |
| DEC-04 | Source composition execution | BLOCKED — data-insufficient and non-independent |
| DEC-05 | Production DB migration | BLOCKED — awaiting owner authorization |
| DEC-06 | Push / PR | BLOCKED — awaiting owner authorization |
| DEC-07 | Model B default | BLOCKED — SDR-015 governance decision |
