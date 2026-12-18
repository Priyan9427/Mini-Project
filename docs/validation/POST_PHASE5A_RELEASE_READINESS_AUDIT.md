# OceanX Post-Phase 5A Release Readiness Audit

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-POST-PHASE5A-RELEASE-READINESS-AUDIT`
- **Date:** 2026-12-15
- **Branch:** `reconcile/local-improvements`
- **HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
- **Worktree:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
- **Scope:** Independent, read-only release-readiness audit of the current worktree after Phase 5A/5B.
- **Fixes implemented in this pass:** None.
- **Release database, backups, artifacts, migration scripts, manifests and evidence modified:** None.
- **Single final verdict:** Recorded in §14 only.

> **Evidence rule.** Every pass or fail below is tied to a command, a read-only
> probe, a code reference, or a test run. Claims inherited from earlier phase
> reports are labelled `REPORTED BUT NOT INDEPENDENTLY VERIFIED`. This audit did
> not modify the release database, run the artifact mover against real
> artifacts, or perform any Git history or worktree operation.

> **Current status (2026-12-15, post-remediation).** This document is the
> historical read-only audit. The code, artifact, CLI and E2E-isolation findings
> it records have since been remediated and re-verified in the same worktree.
> Docker runtime verification remains blocked, and the release-database path
> rebase remains pending explicit authorization; see §15. Section 15 supersedes
> §2, §13 and §14 for current release readiness. The historical findings and
> verdict below are preserved unchanged.

---

## 1. Authorization, scope and boundaries

This audit was authorized to inspect the current worktree and produce **one**
new report: this file. It was not authorized to implement corrections, start
another phase, edit existing validation documents, run a migration, move
artifacts, or commit/push/merge/switch branches.

The release database was opened read-only throughout the audit. The artifact
mover (`ExperimentDatabase.migrate_legacy_artifacts`) was reviewed statically
but not executed against `data/artifacts` or the release database. Browser E2E
was not executed because its global setup resets fixed, pre-existing
`scratch/e2e_pw*` fixtures (see §11).

The prior Phase 5A classification, `READY FOR EXPLICIT MIGRATION APPROVAL`,
remains intact in `docs/validation/UI_WORKFLOW_PHASE5A_MIGRATION_READINESS.md`
and remains scoped to the **v3 → v7 migration procedure**. The current release
database is already schema v7, so no v3 → v7 migration is pending for it. That
prior classification does not establish artifact availability or overall
release readiness.

### Classification and evidence legend

| Classification | Meaning in this report |
|---|---|
| `PASS` | Verified by inspection, command, probe, or executed test; no blocking discrepancy found. |
| `FAIL` | Confirmed defect, contradiction, or unmet release requirement. |
| `WARNING` | Hardening concern, historical/stale statement, or coverage limitation that should be corrected or accepted explicitly. |
| `NOT VERIFIED` | Could not be independently verified in this audit for the stated reason. |
| `NOT APPLICABLE` | Does not apply to the current release database or was deliberately not run under the audit boundary. |

Evidence labels used below: `VERIFIED IN CODE`, `VERIFIED BY TEST`,
`VERIFIED BY READ-LINE PROBE`, `VERIFIED BY READ-ONLY PROBE`,
`REPORTED BUT NOT INDEPENDENTLY VERIFIED`, `INFERRED`, and `UNKNOWN`.

---

## 2. Executive assessment

| Area | Result | Summary |
|---|---|---|
| Repository baseline | `PASS` | Exact branch and HEAD; 72 uncommitted entries = 31 modified + 41 untracked; 0 staged; 0 deleted. All 72 entries were inspected individually; untracked directories expand to 205 files. |
| Release database schema and integrity | `PASS` | Schema v7 (rows 1–7), 21,360,640 bytes, `integrity_check=ok`, 0 foreign-key violations, 15 tables, 18 indexes, WAL 0 bytes, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461`. |
| Migration implementation and recovery policy | `PASS` | Transactional upgrade, verified pre-migration backup, snapshot guard, row-count validation, rollback tests, and targeted test suite (42 passed) are present. No migration is pending on the current v7 release DB. |
| Artifact availability and containment | `FAIL` | All 2,517 `result_artifacts` paths are absolute paths into the **original** checkout; **0 of 2,517** are inside the active worktree artifact root, which contains **0 files**. Downloads fail the tenant containment check with HTTP 403. This is the decisive release blocker. |
| CLI error contract | `FAIL` | Documented migration failures return exit 2, but unhandled `sqlite3.Error` paths can return exit 1; `argparse` usage errors also return 2, colliding with `EXIT_MIGRATION_FAILED`; post-commit artifact-mover errors are discarded. |
| Artifact mover safety | `FAIL` | The legacy artifact mover lacks the reparse/symlink guard used by `save_artifact_metadata`; it commits per file and ignores its returned error list at the migration call site. Only one narrow idempotency test exists. |
| Frontend static checks and unit tests | `PASS` | `npm run typecheck` exit 0; `npm run lint` exit 0 with 4 warnings; `npm run test` 17 test files, 185/185 tests, exit 0. |
| Backend targeted tests | `PASS` | Migration policy, v3→v7 migration, and artifact tenant-isolation suites: 42 passed, exit 0. Full backend suite was not run (`NOT VERIFIED`). |
| Scientific governance consistency | `PASS` | Frontend constants, backend presentation mapping, and documentation align on the frozen governance values and six-category presentation. |
| Documentation consistency | `FAIL` | Multiple current-state documents still describe the release DB as v3/v6, newer reports overstate artifact resolvability/recovery readiness, phase status contradicts later completion records, and Git counts are stale. |
| Browser E2E | `NOT VERIFIED` | Not executed: `frontend/e2e/globalSetup.ts` invokes `scripts/seed_e2e_fixtures.py`, which resets fixed existing `scratch/e2e_pw*` fixtures and may overwrite `frontend/test-results/.last-run.json`. |
| Docker/runtime deployment | `NOT VERIFIED` | `docker version` is unavailable on the host (command not found, exit 1). Static inspection also shows the container artifact root would not match the database's Windows absolute paths. |
| Full backend suite / production build rerun | `NOT VERIFIED` | Not executed in this audit; prior phase totals remain historical claims. |

The single final verdict is intentionally recorded only in §14. The decisive
blocker is the active artifact-root containment failure, not the schema version
(the release DB already meets v7).

---

## 3. Method and executed evidence

### 3.1 Read-only rules applied

- No `git reset`, `git clean`, `git checkout`, branch switch, merge, rebase,
  commit, or push was performed.
- No file under `oceanx/`, `tests/`, `data/`, `docs/`, or `frontend/` was
  modified except this report.
- The release DB was queried using a read-only/immutable SQLite URI and
  `Get-FileHash`; no write transaction was opened on it.
- The artifact mover was not run. Artifact path checks were read-only filesystem
  and DB queries.
- Tests and static checks were executed earlier in the audit; no code changes
  followed them, so no rebuild or retest was necessary merely to write this
  report.

### 3.2 Evidence command ledger

| Check | Command / method | Result | Evidence label |
|---|---|---|---|
| Branch / HEAD | `git branch --show-current`, `git rev-parse HEAD` | `reconcile/local-improvements`; `26c756090eaae06cd4a15acec73342bba72f3d18` | `VERIFIED BY COMMAND` |
| Worktree state | `git status --porcelain=v1` (and counts by status prefix) | 72 entries: 31 ` M`, 41 `??`, 0 staged, 0 deleted | `VERIFIED BY COMMAND` |
| Expanded untracked inventory | `git status --porcelain=v1 -uall` and per-entry expansion | 236 file-level entries = 31 modified + 205 untracked files | `VERIFIED BY COMMAND` |
| Release DB hash | `Get-FileHash data/oceanx_experiments.db -Algorithm SHA256` | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` | `VERIFIED BY READ-ONLY PROBE` |
| Release DB schema / integrity | SQLite `mode=ro&immutable=1` queries | versions `[1,2,3,4,5,6,7]`; integrity `ok`; 0 FK violations; 15 tables; 18 indexes | `VERIFIED BY READ-ONLY PROBE` |
| Artifact path containment | Read-only query of `result_artifacts` (`2,517` rows) plus filesystem containment check | 2,517 absolute paths; 2,517 exist at original path; **0 inside active root**; active root has **0 files** | `VERIFIED BY READ-ONLY PROBE` |
| Artifact backup presence | Filesystem count under `data/backups/phase5b_20261214T054757Z/artifacts_backup` | 3,906 files; backup is not the active artifact root | `VERIFIED BY READ-ONLY PROBE` |
| Artifact lookup probe | Disposable-copy call to `resolve_artifact_file` | `PermissionError: Artifact access blocked: resolved path outside tenant experiment scope.` | `VERIFIED BY DISPOSABLE PROBE` |
| CLI exception paths | Static inspection of `oceanx/oceanx_engine/orchestration/migrate.py` | Exit constants 0/1/2; `argparse` default exit 2; unhandled exceptions return 1 | `VERIFIED IN CODE` |
| Artifact mover | Static inspection of `persistence.py:2012-2125` and tests | No reparse/symlink guard in mover; returned errors ignored at caller; one mover test | `VERIFIED IN CODE` |
| Backend targeted tests | `pytest tests/orchestration/test_migration_policy.py tests/orchestration/test_migration_v3_to_v6.py tests/security/test_artifact_tenant_isolation.py -q` | 42 passed, exit 0 | `VERIFIED BY TEST` |
| Frontend typecheck | `npm run typecheck` | exit 0 | `VERIFIED BY TEST` |
| Frontend lint | `npm run lint` | exit 0, 4 warnings | `VERIFIED BY TEST` |
| Frontend tests | `npm run test` | 17 test files, 185/185 passed, exit 0 | `VERIFIED BY TEST` |
| Docker availability | `docker version` | exit 1, command not recognized on host | `VERIFIED BY COMMAND` |
| Browser E2E | Not run; inspected `playwright.config.ts`, `e2e/globalSetup.ts`, `scripts/seed_e2e_fixtures.py` | Fixture reset hazard documented in §11 | `VERIFIED IN CODE` / `NOT VERIFIED` |
| Untracked asset integrity | PNG signatures, JSON parsing, binary ZIP/PDF signatures, text secret-like literal scan | No invalid signatures; capture metrics and `phase1-matrix.json` parse; 0 secret-like candidates | `VERIFIED BY READ-ONLY PROBE` |

---

## 4. Repository baseline and complete 72-entry change audit

### 4.1 Baseline state

| Item | Verified value |
|---|---|
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Uncommitted entries before this report | **72** |
| Modified tracked files | **31** |
| Untracked entries | **41** (directories expand to **205 files**) |
| Staged changes | **0** |
| Deleted files | **0** |
| `git status -uall` expanded count | **236** = 31 modified + 205 untracked files |

All 72 entries below were inspected individually. `PASS` in the change-audit
tables means the diff or file content is coherent with the stated change and
contains no newly found release-blocking defect. Runtime coverage is recorded
separately in §10–§11; several test/e2e files were not executed in this audit.

### 4.2 Modified tracked files (31)

| ID | Path | Diff | Observed change | Audit |
|---|---|---:|---|---|
| M01 | `README.md` | +5/-0 | Adds `docs/education/` to the repository tree and points readers to the education index; formal scientific documents remain authoritative. | `PASS` |
| M02 | `docs/validation/FINAL_EVIDENCE_INDEX.md` | +197/-5 | Adds Phase 5B/v7 evidence and education references; however line 418 still says the five source documents do not exist, and line 357's independent re-check claim does not cover artifact downloading. | `WARNING` |
| M03 | `frontend/e2e/responsive_layout.spec.ts` | +29/-2 | Adds navigation overflow checks at 320/390 px and helper setup. Source reviewed; browser execution not independently verified. | `PASS` (source review) |
| M04 | `frontend/src/App.tsx` | +281/-123 | Integrates `ScreenGuide`, canonical `DEMONSTRATION_STAGES`, workflow step navigation, data-state retry callbacks, and view wiring. | `PASS` |
| M05 | `frontend/src/api/client.ts` | +3/-0 | Adds optional workspace summary counts (`unsupported_count`, `missing_or_ineligible_count`) and optional `conclusion_category` to `ComparisonDetailSchema`; matches backend schema. | `PASS` |
| M06 | `frontend/src/components/ControlledOrchestrationPanel.tsx` | +6/-3 | Replaces raw RSI text with `RsiSourceLabel` so RSI source identity stays explicit. | `PASS` |
| M07 | `frontend/src/components/DemonstrationStepper.tsx` | +40/-25 | Derives stepper display from canonical stages and adds accessible step navigation/disabled final state. | `PASS` |
| M08 | `frontend/src/components/InvestigationOverview.tsx` | +7/-2 | Uses `RsiSourceLabel` for persisted investigation RSI presentation. | `PASS` |
| M09 | `frontend/src/components/Navigation.tsx` | +282/-65 | Derives workflow/workspace tabs from canonical `navigationState` definitions; adds responsive/accessible navigation behavior. | `PASS` |
| M10 | `frontend/src/components/demonstrationStages.ts` | +2/-2 | Replaces approximate RSI wording with the canonical RSI and four-score mean and states they are distinct and non-interchangeable. | `PASS` |
| M11 | `frontend/src/test/def036_multisource_history.test.tsx` | +74/-23 | Expands AUTH_REQUIRED/FORBIDDEN and error-state assertions for multisource views; included in passing Vitest run. | `PASS` |
| M12 | `frontend/src/test/frontend.test.tsx` | +92/-4 | Adds/adjusts view tests for new data-state, disclosure, and presentation behavior; included in passing Vitest run. | `PASS` |
| M13 | `frontend/src/test/investigation_presentation.test.tsx` | +1/-1 | Updates persisted-RSI assertion to the source-labelled wording; included in passing Vitest run. | `PASS` |
| M14 | `frontend/src/test/multisource.test.tsx` | +32/-10 | Adds depth-UNSUPPORTED and stepper behavior assertions; included in passing Vitest run. | `PASS` |
| M15 | `frontend/src/test/research_workbench_evaluation.test.tsx` | +25/-2 | Adds populated Workbench rendering test coverage; included in passing Vitest run. | `PASS` |
| M16 | `frontend/src/views/AttributionView.tsx` | +96/-33 | Adds workflow banner, scientific scope disclosure, and RSI source presentation. | `PASS` |
| M17 | `frontend/src/views/ConfigureExperimentView.tsx` | +182/-14 | Adds configured/alternative representation count helpers, capability notes, and method/sampling disclosures. | `PASS` |
| M18 | `frontend/src/views/DashboardView.tsx` | +372/-48 | Adds data-state handling, workflow navigation, scope disclosures, six-category summary counting, and RSI source label. | `PASS` |
| M19 | `frontend/src/views/DatasetExplorerView.tsx` | +264/-102 | Replaces misleading empty/error assumptions with explicit AUTH_REQUIRED/EMPTY/ERROR states and scoped queries. | `PASS` |
| M20 | `frontend/src/views/ExecutionMonitorView.tsx` | +2/-2 | Fixes header layout overflow with flex wrapping and `min-w-0`/`max-w-full`. | `PASS` |
| M21 | `frontend/src/views/ExperimentsHistoryView.tsx` | +20/-4 | Adds scientific scope disclosure to history presentation. | `PASS` |
| M22 | `frontend/src/views/InterpretationView.tsx` | +52/-10 | Adds scope disclosures and `RsiSourceLabel` in interpretation results. | `PASS` |
| M23 | `frontend/src/views/MultisourceView.tsx` | +326/-80 | Add AUTH_REQUIRED/error gates, tenant/query scope isolation, workflow banner, and cross-sensor scope disclosure. | `PASS` |
| M24 | `frontend/src/views/ProvenanceView.tsx` | +49/-18 | Adds scientific scope disclosures to provenance sections. | `PASS` |
| M25 | `frontend/src/views/ReportsView.tsx` | +55/-9 | Adds reference/live distinction, scope disclosure, and RSI source label to reports. | `PASS` |
| M26 | `frontend/src/views/RepresentationsView.tsx` | +144/-34 | Adds workflow banner, capability guide, scope disclosures, and population-clear representation/comparison counts. | `PASS` |
| M27 | `frontend/src/views/ResearchWorkbenchView.tsx` | +213/-64 | Adds authenticated empty/auth state, scope disclosure, tenant-scoped query handling, and Workbench state fixes. | `PASS` |
| M28 | `frontend/src/views/StabilityAnalysisView.tsx` | +158/-26 | Adds six-category comparison accounting, Method B disclosures, sampling defaults, RSI source label, and explicit UNSUPPORTED/missing semantics. | `PASS` |
| M29 | `frontend/src/views/experimentConfig.ts` | +30/-0 | Adds `countAlternativeRepresentations` and `countConfiguredRepresentations` helpers with baseline counting. | `PASS` |
| M30 | `oceanx/api/schemas.py` | +3/-0 | Adds optional `unsupported_count`, `missing_or_ineligible_count` to workspace summary and optional `conclusion_category` to `ComparisonDetailResponse`. | `PASS` |
| M31 | `oceanx/api/services/orchestration_service.py` | +88/-8 | Adds six-category presentation mapping with legacy fallback, exposes the new counts/category fields, and preserves presentation-only legacy handling. | `PASS` |

### 4.3 Untracked entries (41 entries / 205 files)

| ID | Entry | Size / expansion | Observed content and audit | Audit |
|---|---|---|---|---|
| U01 | `docs/education/` | 16 files, 2,067,307 B | 11 top-level education documents (7 guides, handbook, generated beginner guide/screen map, README) + 5 source documents; binary files have valid ZIP/PDF signatures; governance values align with canonical docs. | `PASS` |
| U02 | `docs/validation/BEGINNER_FRIENDLY_EXPERIENCE_DELIVERY.md` | 17,705 B | Delivery report for Simple/Research view and shared education layer; claims phase complete and scoped; uses correct governance values. | `PASS` |
| U03 | `docs/validation/OCEANX_DOCUMENTATION_INTEGRATION.md` | 14,429 B | Pack relocation report; preserves 13/14 pack files and documents README replacement. However lines 199–203 and 244–245 say Phases 2–4 remain pending despite later delivery reports, and line 221 records stale Git counts; line 233 points to the wrong `FINAL_EVIDENCE_INDEX` line number after edits. | `WARNING` |
| U04 | `docs/validation/UI_NAVIGATION_ALIGNMENT_DELIVERY.md` | 15,409 B | Navigation alignment delivery; records schema v7 and unchanged release DB hash; consistent with current navigation source. | `PASS` |
| U05 | `docs/validation/UI_WORKFLOW_PHASE0_BASELINE.md` | 71,804 B | Historical Phase 0 runtime baseline and defect audit. Line 1241 records schema v3 as an open blocker; valid as history but not current state. | `WARNING` (historical) |
| U06 | `docs/validation/UI_WORKFLOW_PHASE1_DELIVERY.md` | 19,861 B | Historical Phase 1 delivery. Lines 260 and 321 still state release DB schema v3; accurate only for that phase's snapshot. | `WARNING` (historical) |
| U07 | `docs/validation/UI_WORKFLOW_PHASE2_DELIVERY.md` | 36,760 B | Phase 2 truthful data-availability delivery; explicitly scopes genuine-populated-fixture scenarios as `NOT VERIFIED`/`BLOCKED`. | `PASS` |
| U08 | `docs/validation/UI_WORKFLOW_PHASE3_DELIVERY.md` | 33,570 B | Phase 3 scientific presentation/disclosure delivery; six-category and legacy mapping described consistently with backend service. | `PASS` |
| U09 | `docs/validation/UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md` | 32,535 B | Phase 4 final verification report; reports 39/39 synthetic E2E and 185/185 Vitest. Re-execution of browser E2E is not independently verified in this audit. | `WARNING` (prior claim) |
| U10 | `docs/validation/UI_WORKFLOW_PHASE5A_MIGRATION_READINESS.md` | 37,364 B | Independent Phase 5A re-verification; correctly scopes its classification to the v3→v7 procedure and records current v7 state; left intact. | `PASS` |
| U11 | `docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md` | 24,000 B | Records authorized v3→v7 migration, backups, and migration verification. Artifact claims in lines 409 and 472–473 overstate active availability/recovery readiness given the containment blocker. | `WARNING` |
| U12 | `docs/validation/UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md` | 24,606 B | Consolidated Phases 0–5B summary. Lines 41 and 643 say all 2,517 artifacts resolve without active-root containment; lines 794–795 record 29 modified/30 untracked instead of current 31/41. | `WARNING` |
| U13 | `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` | 90,465 B | Historical 23-finding UI/UX stabilization audit with status taxonomy and evidence references; treated as diagnostic history, not current release status. | `PASS` |
| U14 | `docs/validation/beginner-experience-assets/` | 25 files, 3,241,361 B | Screenshots and `beginner-capture-metrics.json`; PNG signatures valid and JSON parses. | `PASS` |
| U15 | `docs/validation/nav-alignment-assets/` | 18 files, 1,326,377 B | Navigation screenshots and capture metrics; PNG signatures valid and JSON parses. | `PASS` |
| U16 | `docs/validation/phase0-assets/` | 22 files, 6,338,680 B | Phase 0 evidence assets; valid image/JSON content, no secret-like literals found. | `PASS` |
| U17 | `docs/validation/phase1-assets/` | 11 files, 1,531,010 B | Phase 1 evidence assets; valid image/JSON content, no secret-like literals found. | `PASS` |
| U18 | `docs/validation/phase1-matrix.json` | 23,623 B | Parses as JSON; contains 13 direct steps, 12 forward/reverse/history entries, refresh/legacy/shared/workspace/resumed/responsive records. | `PASS` |
| U19 | `docs/validation/phase2-assets/` | 22 files, 9,539,144 B | Phase 2 evidence assets; valid image/JSON content, no secret-like literals found. | `PASS` |
| U20 | `docs/validation/phase3-assets/` | 21 files, 8,277,329 B | Phase 3 evidence assets; valid image/JSON content, no secret-like literals found. | `PASS` |
| U21 | `docs/validation/phase4-assets/` | 20 files, 6,041,512 B | Phase 4 evidence assets; valid image/JSON content, no secret-like literals found. | `PASS` |
| U22 | `frontend/e2e/beginner_experience.spec.ts` | 14,707 B | 9 browser tests for Simple/Research behavior; source reviewed; not executed in this audit. | `PASS` (source review) |
| U23 | `frontend/e2e/phase2_data_states.spec.ts` | 13,929 B | 8 browser tests for auth/empty/error/populated data states; source reviewed; not executed. | `PASS` (source review) |
| U24 | `frontend/e2e/phase3_scientific_scope.spec.ts` | 15,237 B | Browser tests for scientific scope/disclosure behavior; source reviewed; not executed. | `PASS` (source review) |
| U25 | `frontend/e2e/phase4_final_verification.spec.ts` | 19,942 B | Phase 4 final browser tests; source reviewed; not executed. | `PASS` (source review) |
| U26 | `frontend/e2e/workflow_navigation.spec.ts` | 14,517 B | Workflow navigation browser tests; source reviewed; not executed. | `PASS` (source review) |
| U27 | `frontend/src/components/DataStatePanel.tsx` | 5,778 B | Shared six-state data panel (`AUTH_REQUIRED`, `LOADING`, `EMPTY`, `SUCCESS`, `ERROR`, `FORBIDDEN`) and HTTP failure classification. | `PASS` |
| U28 | `frontend/src/components/RsiSourceLabel.tsx` | 2,209 B | Explicit RSI source label component distinguishing canonical, four-score, persisted, and other source identities. | `PASS` |
| U29 | `frontend/src/components/ScientificScopeDisclosure.tsx` | 13,520 B | Shared scope/limitation disclosure for scientific claims and unsupported contexts. | `PASS` |
| U30 | `frontend/src/components/StabilityCategorySummary.tsx` | 6,569 B | Six-category comparison count presentation and comparison-to-category counting helper. | `PASS` |
| U31 | `frontend/src/components/WorkflowStepBanner.tsx` | 2,938 B | Canonical workflow-step banner/navigation control. | `PASS` |
| U32 | `frontend/src/components/education/` | 9 files, 24,533 B | Screen guide, term help, plain-language/research details, interpretation, next-step guidance, and view toggle components. | `PASS` |
| U33 | `frontend/src/components/navigationState.ts` | 7,471 B | Single canonical 13-step workflow sources for step/tab mapping, URL state parsing, and validation. | `PASS` |
| U34 | `frontend/src/education/` | 10 files, 121,407 B | Shared glossary, screen explanations, classification meanings, view-mode store/hook, and application glossary data. | `PASS` |
| U35 | `frontend/src/test/beginner_experience.test.tsx` | 10,809 B | Component tests for beginner experience; included in passing Vitest run. | `PASS` |
| U36 | `frontend/src/test/data_states_phase2.test.tsx` | 24,495 B | Component tests for data-state behavior; included in passing Vitest run. | `PASS` |
| U37 | `frontend/src/test/navigationState.test.ts` | 8,189 B | Tests for canonical navigation state mapping; included in passing Vitest run. | `PASS` |
| U38 | `frontend/src/test/navigation_order.test.tsx` | 5,156 B | Tests for navigation ordering; included in passing Vitest run. | `PASS` |
| U39 | `frontend/src/test/scientific_scope_phase3.test.tsx` | 37,600 B | Tests for scientific scope/disclosure behavior; included in passing Vitest run. | `PASS` |
| U40 | `frontend/src/test/workbench_identity_phase2.test.tsx` | 16,226 B | Tests for Workbench identity/auth state behavior; included in passing Vitest run. | `PASS` |
| U41 | `frontend/src/utils/scientificGovernance.ts` | 10,384 B | Frozen governance constants, capability/disclosure definitions, and canonical dimension order; values match documented governance. | `PASS` |

---

## 5. Release database verification

The release database was opened read-only with SQLite
`mode=ro&immutable=1` and hashed separately. No write operation was issued.

| Item | Verified value | Classification |
|---|---|---|
| Path | `data/oceanx_experiments.db` | — |
| Size | 21,360,640 bytes | `PASS` |
| SHA-256 | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` | `PASS` |
| `schema_version` rows | `1, 2, 3, 4, 5, 6, 7` (v7) | `PASS` |
| `PRAGMA integrity_check` | `ok` | `PASS` |
| `PRAGMA foreign_key_check` violations | `0` | `PASS` |
| User tables | 15 | `PASS` |
| User indexes | 18 | `PASS` |
| WAL size | 0 bytes | `PASS` |
| SHM size | 32,768 bytes | `PASS` |

### 5.1 Row counts

| Table | Rows |
|---|---:|
| `experiments` | 286 |
| `comparisons` | 1,128 |
| `representations` | 1,410 |
| `result_artifacts` | 2,517 |
| `provenance_records` | 282 |
| `lifecycle_events` | 1,421 |
| `validation_diagnostics` | 3,083 |
| `schema_version` | 7 |
| `replay_verifications` | 0 |
| `evidence_configurations` | 0 |
| `evidence_validation_history` | 0 |
| `experiment_evidence_links` | 0 |
| `transformation_records` | 0 |
| `controlled_investigations` | 0 |
| `controlled_investigation_runs` | 0 |

`result_artifacts` rows span 280 distinct experiments. All 2,517 rows have
non-empty paths (the earlier query `COUNT(*) WHERE file_path IS NULL OR
TRIM(file_path)=''` returned 0).

### 5.2 Tables and indexes

Tables (15): `comparisons`, `controlled_investigation_runs`,
`controlled_investigations`, `evidence_configurations`,
`evidence_validation_history`, `experiment_evidence_links`, `experiments`,
`lifecycle_events`, `provenance_records`, `replay_verifications`,
`representations`, `result_artifacts`, `schema_version`,
`transformation_records`, `validation_diagnostics`.

Indexes (18): `idx_artifacts_exp`, `idx_comps_exp`, `idx_ctrl_inv_tenant`,
`idx_ctrl_runs_inv`, `idx_evcfg_tenant_hash`, `idx_evcfg_tenant_parent`,
`idx_evlink_exp`, `idx_evval_tenant_cfg`, `idx_experiments_created`,
`idx_experiments_status`, `idx_experiments_tenant`, `idx_lifecycle_exp`,
`idx_prov_exp`, `idx_replay_exp`, `idx_reps_exp`, `idx_trans_tenant_dim`,
`idx_trans_tenant_parent`, `idx_val_exp`.

### 5.3 Backup presence

| Backup | Size | Status |
|---|---:|---|
| `data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db` | 21,262,336 B | Present |
| `data/backups/phase5b_20261214T054757Z/release_v7_post_migration_backup.db` | 21,360,640 B | Present |
| `data/backups/phase5a_recheck_20261214/current_v7_verified_backup.db` | 21,360,640 B | Present |
| `data/backups/phase5b_20261214T054757Z/artifacts_backup` | 3,906 files | Present, not active artifact root |

The backups are recovery assets, not substitutes for an active artifact root.
No backup was created, deleted, or modified by this audit.

---

## 6. Migration implementation, backup and transaction audit

### 6.1 Verified migration behavior

`VERIFIED IN CODE` in `oceanx/oceanx_engine/orchestration/persistence.py` and
`migrate.py`:

- Schema versions 4, 5, and 6 are additive table/index migrations; version 7
  re-keys `transformation_records` to `(tenant_id, transformation_id)`, copies
  rows, and drops/renames inside the migration transaction.
- Explicit migration performs integrity validation, reads the persisted schema
  version, rejects newer or non-contiguous versions, obtains a read-only
  snapshot guard, verifies the `data_version` token, creates and verifies a
  durable pre-migration backup, checks expected row counts, and applies pending
  schema changes inside `BEGIN IMMEDIATE`.
- The transaction re-checks the snapshot under the write lock, rejects a writer
  that committed after backup, verifies expected schema shape inside the
  transaction, commits atomically, then re-validates integrity and foreign keys.
- Failure during the transaction rolls back pending changes; a verified backup
  remains as a recovery point. There is no automatic reverse migration.

### 6.2 Tests and scope

`VERIFIED BY TEST`: the targeted backend run

```text
pytest tests/orchestration/test_migration_policy.py tests/orchestration/test_migration_v3_to_v6.py tests/security/test_artifact_tenant_isolation.py -q
```

returned **42 passed, exit 0**. The suites cover:

- policy defaults (`manual` in production, `auto` in development);
- explicit migration, dry-run, already-current reporting, and CLI JSON output;
- backup failure/unwritable destination and validation failure;
- v3→v7 row/table/column/index preservation and foreign-key declarations;
- rollback after injected failure, backup retention, concurrent initializers,
  concurrent writer preservation, and stale-snapshot rejection;
- credential/tenant isolation for artifact paths and the existing legacy
  artifact-mover idempotency test.

The full backend test suite was not rerun in this audit; its status is
`NOT VERIFIED`. Docker runtime verification is `NOT VERIFIED` (Docker is not
installed on the host).

### 6.3 Prior Phase 5A classification and pending migration

The prior Phase 5A result `READY FOR EXPLICIT MIGRATION APPROVAL` remains
correctly scoped to the v3→v7 migration procedure and is not contradicted by
this audit. Because the release DB is already v7, a v3→v7 migration is
`NOT APPLICABLE` to the current release database. The unresolved issue is not
schema migration; it is artifact-root ownership and release-path readiness.

---

## 7. Artifact availability and containment — decisive release blocker

### 7.1 Observed state

| Check | Result | Classification |
|---|---|---|
| `result_artifacts` rows | 2,517 | — |
| Rows with non-empty path | 2,517 | `PASS` |
| Paths absolute | 2,517 / 2,517 | `FAIL` (portability) |
| Paths existing at original checkout location | 2,517 / 2,517 | — |
| Paths inside active worktree root `data/artifacts` | **0 / 2,517** | **`FAIL`** |
| Files currently in active worktree `data/artifacts` | **0** | **`FAIL`** |
| Paths under original checkout `C:\Users\admin\Desktop\Mini-Project\data\artifacts` | 2,517 / 2,517 | `FAIL` |
| Artifact backup files under `data/backups/phase5b_20261214T054757Z/artifacts_backup` | 3,906 | `WARNING` (inactive backup) |
| Phase 5B artifact backup active in worktree root | No | `FAIL` |
| `resolve_artifact_file` containment probe | `PermissionError: Artifact access blocked: resolved path outside tenant experiment scope.` | `FAIL` |
| API download route behavior | `oceanx/api/routes/experiments.py:235-236` maps `PermissionError` to HTTP 403 | `VERIFIED IN CODE` |

The 2,517 stored paths are absolute Windows paths pointing into the original
checkout:

```text
C:\Users\admin\Desktop\Mini-Project\data\artifacts\<tenant>\<experiment>\...
```

The active worktree is `C:\Users\admin\Desktop\Mini-Project-reconciliation`,
whose `data/artifacts` directory is empty. Therefore every artifact download
that reaches `resolve_artifact_file` fails the tenant/experiment containment
check even though the files continue to exist at the original path.

### 7.2 Why metadata checks did not catch the blocker

The Phase 5B compatibility record reports `GET
/api/v1/experiments/{id}/artifacts` returning 200 for 15 artifacts. That
endpoint verifies metadata/listing; it does not exercise the file download
path's resolved-path containment against the active artifact root. A 200 from
the metadata endpoint is not evidence that `GET .../artifacts/{artifact_id}/
download` can serve a file.

The earlier `FINAL_REMAINING_ISSUES_AUDIT.md` already identified this exact
operational blocker at lines 339–350 (the worktree artifact root is empty and
downloads fail containment even after migration). Phase 5B migrated the schema
and created an artifact backup, but did not rebase the database paths or make
the backed-up artifact tree active. The newer consolidated and Phase 5B reports
do not carry that unresolved blocker forward accurately (see §12).

### 7.3 Container deployment implication

`docker-compose.yml` sets:

```text
OCEANX_ARTIFACT_DIR=/app/data/artifacts
OCEANX_DB_PATH=/app/data/oceanx_experiments.db
```

and bind-mounts `./data:/app/data`. The database contains absolute Windows paths
into the original checkout. In a Linux container, those paths do not resolve
inside `/app/data/artifacts`; even if files were copied, the stored absolute
Windows paths would not match the container root. Therefore container artifact
serving remains broken unless the database paths are rewritten to a canonical
root and the artifacts are mounted at that root. `docker version` failed on
this host (exit 1, command not recognized), so container runtime behavior is
`INFERRED` from configuration and `NOT VERIFIED` by execution.

### 7.4 Required corrective direction (not implemented)

1. Choose one canonical release artifact root and make it authoritative.
2. Either:
   - restore/copy the 3,906-file artifact backup into the active worktree
     `data/artifacts` and rewrite all 2,517 `result_artifacts.file_path` values
     under a transaction after a fresh verified DB backup, with SHA-256
     verification and collision checks; **or**
   - explicitly configure and document `OCEANX_ARTIFACT_DIR` to the original
     read-only artifact root and verify that deployment path end-to-end.
   For release packaging and Docker, normalizing stored paths to a
   root-relative or configured-root form is the durable solution.
3. Add a fails-closed preflight check that verifies all artifact paths resolve
   inside the configured root and match recorded hashes before declaring the
   service ready.
4. Add at least one authenticated download test per tenant against a
   disposable copy, including SHA-256 verification and HTTP 200, and run a
   read-only download smoke test against the real root only after explicit
   approval.
5. Do not start the artifact mover on real artifacts until its safety gaps in
   §9 are corrected.

---

## 8. CLI exit-code contract — confirmed gap and proposed correction

### 8.1 Verified current behavior

`VERIFIED IN CODE` in `oceanx/oceanx_engine/orchestration/migrate.py`:

| Condition | Current exit code | Verified source |
|---|---:|---|
| Success / already current / dry run | 0 (`EXIT_OK`) | `migrate.py:36` |
| Caught documented migration exceptions (`MigrationBackupError`, `MigrationSchemaError`, `MigrationValidationError`, `SchemaMigrationRequiredError`, `SchemaVersionMismatchError`, `ValueError`) | 2 (`EXIT_MIGRATION_FAILED`) | `migrate.py:132-154` |
| Any other exception, including unhandled `sqlite3.Error` from transaction/guard/read paths | 1 (`EXIT_UNEXPECTED`) | `migrate.py:155-166` |
| Invalid CLI argument / missing required option | 2 (argparse default) | `argparse` behavior via `_build_parser()` at `migrate.py:41-74` |

Consequences:

1. A caller that treats exit 2 as "migration failed" cannot distinguish a
   migration failure from an invocation/usage error because argparse also
   exits 2.
2. A genuine SQLite failure during the migration transaction, snapshot guard,
   or read path can be reported as "unexpected" (exit 1) instead of the
   documented migration-failure code 2.
3. `ExperimentDatabase._run_migration_transaction()` commits the schema and
   then calls `self.migrate_legacy_artifacts()` at `persistence.py:1060-1063`;
   the returned `errors` list is discarded. A post-commit artifact-migration
   warning is therefore invisible to the CLI report and can be misclassified
   as success or as an unexpected exit 1 if an exception escapes after commit.
4. The same post-commit mover runs after application startup migration
   transactions, including when the schema is already current and no
   pre-migration backup is taken (`persistence.py:791-797, 1060-1063`).

### 8.2 Proposed correction (not implemented)

1. **Stable exit-code taxonomy.** Keep 0 for success, 1 for truly unexpected
   programmer/runtime errors, 2 for all migration failures, and introduce
   `EXIT_USAGE = 64` (POSIX `EX_USAGE`) for invocation errors. Subclass or
   configure `ArgumentParser` to return 64 instead of argparse's default 2;
   document the table in the CLI docstring and runbooks.
2. **Catch database/filesystem failures as migration failures.** Add
   `sqlite3.Error` (and filesystem `OSError` where it represents a migration
   I/O failure) to the explicit migration-failure branch so the JSON/error
   contract returns `ok: false`, `error_type`, `error`, and exit 2. Do not
   catch `KeyboardInterrupt` or `SystemExit`.
3. **Surface post-commit artifact-mover results.** Capture the return value
   from `migrate_legacy_artifacts()` in `_run_migration_transaction()` or
   `migrate_explicit()`, include it in the migration report (for example
   `artifact_migration: {migrated, skipped, errors}`), and log/emit errors.
   Because the schema transaction has already committed, define a distinct
   non-success outcome such as `EXIT_POST_MIGRATION_ATTENTION = 3` (or an
   explicitly documented partial-success status) instead of silently treating
   the run as fully clean. Never roll back a committed schema change merely
   because artifact post-processing failed.
4. **Preserve JSON contracts.** Ensure all failure branches emit the same
   machine-readable fields with correct exit codes, and that moving the
   artifact step after commit does not cause the CLI to claim full success
   when `errors` is non-empty.

### 8.3 Required regression tests (to add with the correction)

- **SQLite error inside migration transaction:** construct a disposable v3
  database, monkeypatch `_apply_schema_v5` (or the transaction cursor) to raise
  `sqlite3.OperationalError` after a verified backup, invoke `migrate_cli.main`,
  and assert exit 2, JSON `ok=false`/`error_type=OperationalError`, schema
  remains v3, DB logical dump unchanged, backup retained and valid.
- **SQLite error in guard/read path:** inject `sqlite3.OperationalError` in a
  preflight/snapshot path and assert exit 2 (not 1).
- **Usage error:** invoke `main(["--unknown-option"])` or missing required
  argument via subprocess/`SystemExit` capture; assert exit 64 (not 2 and not
  1) and no database write.
- **Post-commit artifact errors:** monkeypatch `migrate_legacy_artifacts` to
  return a non-empty `errors` list on a disposable migration; assert the
  migration report contains the errors, schema committed, exit is the agreed
  attention code (3), and no false full-success output.
- **Existing behavior regression:** keep/extend success, dry-run,
  already-current, backup-failure, rollback, concurrency, and JSON tests.

---

## 9. Artifact mover safety and safe disposable-fixture test strategy

### 9.1 Audit findings

`VERIFIED IN CODE` in `oceanx/oceanx_engine/orchestration/persistence.py`:

- `migrate_legacy_artifacts()` (`2012-2125`) scans direct children of the
  configured artifact root, maps legacy experiment directories by DB tenant,
  moves files into `<tenant>/<experiment>/`, verifies SHA-256 before/after,
  updates `result_artifacts.file_path`, and preserves unmapped directories
  under `unassigned/`.
- Unlike `save_artifact_metadata()` (`1652-1667`) and
  `resolve_artifact_file()` (`2992-3003`), the mover does **not** call
  `_is_reparse_or_symlink()`. A symlink/junction directory or file inside a
  legacy experiment directory can therefore be traversed or moved without the
  explicit reparse guard used on writes/downloads.
- Each file update uses a fresh DB connection and `conn.commit()`
  (`2098-2113`), so a multi-file migration is not atomic at the experiment
  level. Failures can leave a partially moved directory.
- The method returns an `errors` list, but the caller at `persistence.py:1063`
  ignores it; no artifact backup is taken before the mover runs on startup.
- Only one mover test exists: `test_idempotent_legacy_migration` in
  `tests/security/test_artifact_tenant_isolation.py:125-156`, covering a basic
  successful/idempotent run. Collisions, mismatches, unassigned preservation,
  symlink rejection, partial failures, and error propagation are not covered.

Classification: **`FAIL`** (security/hardening and observability gaps). The
mover was **not** run against real artifacts during this audit. These gaps
reinforce why a real-artifact rebase must not be attempted before correction
and disposable-fixture verification.

### 9.2 Safe disposable-fixture test strategy

All tests must use pytest `tmp_path` only. Never point a test at
`data/artifacts`, `data/oceanx_experiments.db`, backups, or any real fixture
root. Suggested test matrix:

1. **Successful migration and path rewrite:** create a disposable DB and a
   legacy unpartitioned `<artifact_root>/<experiment_id>/` directory with known
   files and checksums; run the mover; assert files exist under
   `<artifact_root>/<tenant_id>/<experiment_id>/`, DB `file_path` values are
   updated to resolved targets, SHA-256 values are unchanged, and the empty
   legacy directory is removed.
2. **Idempotent second run:** immediately run again; assert 0 migrations,
   0 errors, no file changes, and no DB path changes.
3. **Collision with identical destination:** pre-create the target with the
   same bytes; assert source is removed, target remains, no error, DB path
   correct.
4. **Collision with different destination:** pre-create target with different
   bytes; assert error is reported, target and source are not silently
   overwritten/deleted, and no incorrect DB rewrite occurs.
5. **Unassigned directory:** create a legacy experiment directory with no
   matching DB experiment; assert it moves under `unassigned/<experiment_id>/`,
   `skipped` increments, and no result-artifact path is rewritten.
6. **Symlink/junction containment:** where host policy permits symlink/junction
   creation (otherwise monkeypatch the reparse predicate or skip with explicit
   platform reason), place a link inside a legacy experiment directory and/or
   at the root child level; after correction, assert the mover rejects it,
   records an error, does not follow it, does not modify outside `tmp_path`,
   and preserves the linked target.
7. **Partial failure handling:** inject a move or DB-update failure mid-way
   through a multi-file experiment; assert successful files remain recoverable,
   errors are surfaced in the returned result, and no DB row points to a
   nonexistent path. After the proposed transaction/rollback improvement,
   assert experiment-level atomicity or an explicit recoverable state.
8. **Path containment:** include a stored path or crafted directory name that
   would escape the artifact root; assert no write/update escapes `tmp_path`
   and no outside file is hashed, moved, or deleted.
9. **Error propagation:** assert the caller/report exposes `errors` and the CLI
   exit behavior defined in §8.3 rather than discarding them.
10. **Isolation assertion:** add a test guard that refuses to run if
    `artifact_dir` or `db_path` resolves to repository `data/` or any real
    backup path, making accidental production-fixture use impossible.

All fixture DBs should use the existing migration fixture helpers or minimal
`ExperimentDatabase` setup in `tmp_path`; no test should rely on or mutate
`scratch/` or the release data directory.

---

## 10. Frontend, backend and scientific consistency

### 10.1 Frontend gates

| Check | Result | Classification |
|---|---|---|
| `npm run typecheck` | Exit 0 | `PASS` |
| `npm run lint` | Exit 0, 4 warnings | `PASS` (warnings noted) |
| `npm run test` | 17 files, 185/185 tests, exit 0 | `PASS` |
| Production build rerun | Not rerun in this audit; existing `frontend/dist` assets present | `NOT VERIFIED` |
| Browser E2E rerun | Not run due fixture-reset hazard; see §11 | `NOT VERIFIED` |

The 17 Vitest files correspond to the 17 `.test.ts`/`.test.tsx` files under
`frontend/src/test/` (`setup.ts` is setup, not a test file), so the six
untracked test files are included in the passing count.

### 10.2 Backend targeted verification

`VERIFIED BY TEST`: 42 passed across migration policy, v3→v7 migration, and
artifact tenant-isolation suites. The full backend suite and unrun API/real-DB
smoke tests are `NOT VERIFIED`. No backend code was modified after the test
run.

### 10.3 Cross-subsystem contract consistency

- `frontend/src/api/client.ts` optional workspace counts and
  `ComparisonDetailSchema.conclusion_category` match `oceanx/api/schemas.py`
  (`WorkspaceLatestScientificSummary` optional fields at lines 499–504 and
  `ComparisonDetailResponse.conclusion_category` at line 680).
- `oceanx/api/services/orchestration_service.py` exposes six presentation
  categories (`STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`,
  `UNSUPPORTED`, `MISSING_OR_INELIGIBLE`) and maps legacy statuses at
  presentation time rather than rewriting persisted status (`224-245`,
  `1734`, `2251`). `ComparisonDetailResponse` includes the optional
  `conclusion_category` field; no missing model field was found.
- `frontend/src/utils/scientificGovernance.ts` freezes:
  - overall status `INCONCLUSIVE`;
  - calibration `CALIBRATION_NOT_ACCEPTED`;
  - `SCIENTIFICALLY_VALIDATED = 0`;
  - canonical RSI `0.5959143907173985`;
  - four-score mean `0.5995581764290283`.
  These values align with `docs/education/README.md:73-79` and the current
  governance documentation.
- `frontend/src/components/DataStatePanel.tsx` defines the six explicit data
  states and HTTP failure classification; modified views use it for
  `AUTH_REQUIRED`, `FORBIDDEN`, `EMPTY`, and `ERROR` rather than fabricating
  zero/empty scientific claims.
- `frontend/src/components/navigationState.ts` derives the 13 workflow steps
  from `demonstrationStages.ts`; browser/component tests cover ordering and
  step identity, though browser execution remains `NOT VERIFIED` here.

---

## 11. Browser E2E and deployment verification status

### 11.1 Browser E2E — `NOT VERIFIED`

Not executed in this audit. The code inspection found:

- `frontend/playwright.config.ts` sets `globalSetup: './e2e/globalSetup.ts'`
  and targets `http://127.0.0.1:8019` with synthetic or explicitly selected
  fixtures.
- `frontend/e2e/globalSetup.ts` always invokes
  `scripts/seed_e2e_fixtures.py` with the fixed `scratch/e2e_pw*` paths from
  `frontend/e2e/paths.ts`.
- `scripts/seed_e2e_fixtures.py:199-204` calls `_reset_sqlite(db_path)`,
  `_reset_path(artifact_dir)`, `_reset_path(sources_dir)`, and in synthetic
  mode `_reset_path(data_dir)`, deleting/recreating those targets.
- Existing fixture state is present: `scratch/e2e_pw.db` (520,192 B),
  `scratch/e2e_pw_data/` (16 files), `scratch/e2e_pw_artifacts/` (30 files),
  `scratch/e2e_pw_sources/` (1 file). Playwright can also rewrite
  `frontend/test-results/.last-run.json` (currently present, 45 B).

Although the Playwright server targets scratch paths and not the release DB,
running it now would destructively reset pre-existing scratch fixtures and
would not be a clean non-destructive audit action. Therefore browser E2E is
`NOT VERIFIED`. The prior phase reports' 39/39 synthetic E2E figure is
`REPORTED BUT NOT INDEPENDENTLY VERIFIED`. A future authorized E2E run should
use a disposable worktree/copy or parameterized scratch paths and should not
overwrite existing developer fixtures.

### 11.2 Docker and runtime deployment — `NOT VERIFIED`

- `docker version` exited 1: `docker` is not recognized on this host.
- Static inspection of `docker-compose.yml` shows container
  `OCEANX_ARTIFACT_DIR=/app/data/artifacts` and a `./data:/app/data` bind
  mount. The release DB's absolute Windows artifact paths cannot resolve
  inside that container root. This is `INFERRED` from configuration and the
  database query; runtime container behavior is `NOT VERIFIED`.
- The real API was not started against the release DB in this audit. No
  production service was launched or modified.

---

## 12. Documentation contradictions

Documentation was not edited in this audit. The following contradictions are
recorded for a separate documentation-correction pass.

### 12.1 Stale current-state schema claims (tracked, pre-existing)

| Document and lines | Contradiction with verified v7 release DB | Classification |
|---|---|---|
| `docs/validation/KNOWN_LIMITATIONS.md:93-96` | Says "The real database is schema v3" and remains at v3; actual release DB is v7. | `FAIL` / `WARNING` (stale current-state doc) |
| `docs/PROJECT_TAKEOVER_STATUS.md:59, 78-79, 189, 208` | Says production DB is schema v3 (code expects v6) and migration v3→v6 is pending; actual DB is v7 and no migration is pending. | `WARNING` |
| `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md:34, 207-208` | Says source/real database is schema v3 and remains at v3; actual DB is v7. | `WARNING` |
| `docs/validation/MVP_DEMONSTRATION_RUNBOOK.md:16` | Warns never point demo at `data/oceanx_experiments.db` (v3); current DB is v7 (though artifact-root caution still applies). | `WARNING` |
| `docs/validation/MENTOR_DEMONSTRATION_RUNBOOK.md:15` | Describes real DB as schema v3; actual is v7. | `WARNING` |
| `docs/validation/BACKEND_FINAL_VERIFICATION_REPORT.md:350-353, 562` | Says production DB remains schema v3 by design; superseded by authorized Phase 5B migration to v7. | `WARNING` |
| `docs/validation/SCIENTIFIC_DECISION_BRIEFS.md:185-186` | Residual limitation says production DB remains schema v3; actual is v7. | `WARNING` |

### 12.2 Historical documents with unlabelled/outdated references

| Document and lines | Issue | Classification |
|---|---|---|
| `docs/validation/FINAL_REMAINING_ISSUES_AUDIT.md:39, 340, 466` | Correctly identifies the artifact-root blocker, but still describes DB as schema v3/v6; this audit confirms the artifact blocker remains while schema is now v7. | `WARNING` (historical) |
| `docs/validation/UI_WORKFLOW_PHASE0_BASELINE.md:1241` | Records schema v3 as an open blocker; valid historical baseline but not current state. | `WARNING` (historical) |
| `docs/validation/UI_WORKFLOW_PHASE1_DELIVERY.md:260, 321` | Records release DB schema v3 during Phase 1; superseded by Phase 5B. | `WARNING` (historical) |

### 12.3 Newer reports that overstate artifact/release state

| Document and lines | Contradiction / overstatement | Classification |
|---|---|---|
| `docs/validation/UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md:41, 643` | Says all 2,517 referenced artifacts remain resolvable / "2,517 of 2,517 resolve" without distinguishing existence at the original path from containment in the active root. In the release worktree 0/2,517 are inside the active root and downloads fail. | `FAIL` (documentation accuracy) |
| `docs/validation/UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md:794-795` | Reports 29 modified / 30 untracked; current baseline is 31 modified / 41 untracked (72 entries before this report). | `WARNING` |
| `docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md:472-473` | Says migration limitations do not affect "artifact integrity or recovery readiness"; the active-root containment failure and inactive artifact backup contradict release artifact readiness. | `FAIL` (documentation accuracy) |
| `docs/validation/FINAL_EVIDENCE_INDEX.md:357` | Claims independent re-check found "no discrepancy" for schema/hashes/row counts/backups/build artifact; that scope does not include artifact-download containment, which currently fails. | `WARNING` |
| `docs/validation/FINAL_EVIDENCE_INDEX.md:418` | Says the five named research documents do not exist on this machine; five source documents are now stored under `docs/education/source-material/`. | `WARNING` (stale entry) |
| `docs/validation/OCEANX_DOCUMENTATION_INTEGRATION.md:199-203, 244-245` | Says Phases 2, 3, and 4 remain pending despite later Phase 2/3/4 delivery and verification documents in this worktree. (The document's own line 221 also records an older 71-entry / 30-modified snapshot.) | `WARNING` |

**Disposition:** Do not edit these documents in the audit pass. A later
documentation correction should mark historical snapshots as historical,
update current-state schema claims to v7, add the artifact-root blocker to the
consolidated/Phase 5B release status, and correct the stale missing-document
statement.

---

## 13. Findings, corrective actions and release gate matrix

### 13.1 Findings

| ID | Severity | Finding | Classification |
|---|---|---|---|
| F-01 | **Major — release blocker** | Active worktree artifact root contains 0 of 2,517 artifact files; all stored paths point to the original checkout; API downloads fail containment with HTTP 403; Docker root is incompatible. | `FAIL` |
| F-02 | Moderate | CLI exit-code contract conflates migration failure (2) with argparse usage failure (2), maps unhandled SQLite errors to exit 1, and discards post-commit artifact-mover errors. | `FAIL` |
| F-03 | High | Artifact mover lacks reparse/symlink guard, commits per file, ignores returned `errors`, has no mover backup, and has only one narrow test. | `FAIL` |
| F-04 | Moderate | Release documentation contains stale v3/v6 claims, overstates artifact resolvability/recovery readiness, contains stale Git counts, and has contradictory phase-status statements. | `FAIL` / `WARNING` (per document table) |
| F-05 | Verification gap | Browser E2E was not independently executed because global setup destructively resets pre-existing fixed `scratch/e2e_pw*` fixtures. | `NOT VERIFIED` |
| F-06 | Verification gap | Docker is unavailable; container runtime behavior is not executed and is inferred to fail artifact path resolution. | `NOT VERIFIED` |
| F-07 | Verification gap | Full backend suite and production frontend build rerun were not executed in this audit. | `NOT VERIFIED` |
| F-08 | Coverage / hardening | There is no release preflight that checks all `result_artifacts` paths against the configured artifact root and hashes before serving. | `WARNING` |

### 13.2 Release gate matrix

| Gate | Result | Basis |
|---|---|---|
| Branch/HEAD and 72-entry change baseline | `PASS` | Exact Git verification and individual inventory in §4. |
| Release DB schema v7, integrity, foreign keys, hash | `PASS` | Read-only SQLite and SHA-256 checks in §5. |
| Migration backup/transaction/rollback policy | `PASS` | Code inspection and 42 targeted tests in §6. |
| v3→v7 migration pending on release DB | `NOT APPLICABLE` | Release DB is already v7. |
| Artifact paths inside configured active root | **`FAIL`** | 0/2,517 inside active root; 0 active files; download probe PermissionError; HTTP 403 mapping in §7. |
| Artifact backup availability as active recovery/serving root | **`FAIL`** | 3,906-file backup exists but is inactive; DB paths were not rewritten. |
| CLI exit-code/error contract | `FAIL` | Exit-code collision and unhandled SQLite/artifact-error paths in §8. |
| Artifact mover safety and test coverage | `FAIL` | Missing symlink/reparse guard, ignored error list, per-file commits, one narrow test in §9. |
| Frontend typecheck/lint/Vitest | `PASS` | Typecheck exit 0; lint exit 0 (4 warnings); 17 files / 185 tests passed. |
| Backend targeted migration/security tests | `PASS` | 42 passed, exit 0. |
| Scientific governance consistency | `PASS` | Frozen RSI/status values and six-category mapping align across frontend/backend/docs. |
| Documentation consistency | `FAIL` | Contradictions and overstatements listed in §12. |
| Browser E2E independence | `NOT VERIFIED` | Fixture-reset hazard in `globalSetup`; not run in this audit. |
| Docker/runtime deployment | `NOT VERIFIED` | `docker` unavailable; path mismatch inferred from Compose config. |
| Full backend suite / production build rerun | `NOT VERIFIED` | Not run in this audit. |
| Real-artifact mover execution | `NOT APPLICABLE` | Prohibited for this audit; safe `tmp_path` test strategy specified in §9. |

### 13.3 Corrective actions required before release review can resume

1. **Resolve F-01 first:** establish the active artifact root, restore/rebind the
   artifacts, rebase or normalize the 2,517 database paths with a verified
   backup, and prove download behavior for both desktop and container paths.
2. **Close F-02 and F-03:** fix CLI exit codes/error propagation and harden the
   artifact mover (reparse guard, error surfacing, experiment-level transaction
   or recoverable semantics, preflight) with the disposable-fixture tests in
   §8.3 and §9.2.
3. **Correct F-04:** update current-state release documents and clearly label
   historical phase reports; remove or qualify "all artifacts resolve" claims
   unless containment is also demonstrated.
4. **Re-run verification after corrections:** full backend suite, frontend
   typecheck/lint/Vitest/build, browser E2E in a non-destructive disposable
   environment, and container/runtime smoke tests if Docker becomes available.
5. **Do not mutate the release DB or artifacts as part of a read-only audit or
   documentation-only change.**

---

## 14. Final verdict and post-publication re-verification

### 14.1 Final verdict

**`NOT READY — MAJOR ISSUES`**

**Basis:** The release database is valid schema v7 with clean integrity and a
verified backup history, and the migration/tests/frontend governance work is
substantially complete. Release readiness nevertheless fails because the
active worktree artifact root contains 0 of the 2,517 referenced files, all
stored paths point to the original checkout, and API downloads fail the
containment check with HTTP 403; container defaults also cannot resolve the
absolute Windows paths. The CLI exit-code/mover hardening gaps and
documentation contradictions remain open, and browser E2E/Docker/full-suite
verification is not independently established.

### 14.2 Post-publication re-verification

The following checks were executed after this report was saved:

| Post-write check | Verified result | Classification |
|---|---|---|
| Release DB SHA-256 | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` (unchanged) | `PASS` |
| WAL / SHM size | WAL 0 bytes; SHM 32,768 bytes | `PASS` |
| `git status --porcelain=v1` before this report | 72 entries = 31 modified + 41 untracked; 0 staged; 0 deleted | `PASS` |
| `git status --porcelain=v1` after this report | 73 entries = 31 modified + 42 untracked; 0 staged; 0 deleted | `PASS` |
| Removal of this report from the post-write inventory | Leaves exactly the original 72-entry baseline (31 modified + 41 untracked) | `PASS` |
| Report as the only additional non-ignored worktree file | `?? docs/validation/POST_PHASE5A_RELEASE_READINESS_AUDIT.md` is the sole new entry; `git check-ignore -v` returns exit 1 (not ignored) | `PASS` |

No existing tracked or untracked file changed status during this audit. No
fixes were implemented. The audit stops here and awaits authorization for any
corrective phase.

---

## 15. Post-audit remediation and current release state (2026-12-15)

> **Superseding addendum.** Sections 1–14 record the read-only audit as it was
> executed and are preserved unchanged. The work below was implemented and
> independently re-verified afterwards in the same worktree. For current release
> readiness, this section supersedes §2 (executive assessment), §13 (findings and
> gate matrix) and §14 (verdict).

### 15.1 Scope, safety and preserved boundaries

Remediation was performed in the authoritative worktree
`C:\Users\admin\Desktop\Mini-Project-reconciliation` on branch
`reconcile/local-improvements` at HEAD
`26c756090eaae06cd4a15acec73342bba72f3d18`. No stage, commit, push, reset,
clean, stash, checkout, merge, rebase or history rewrite was performed. All
pre-existing modified and untracked work was preserved.

`data/oceanx_experiments.db` was never written by this remediation. It remains
21,360,640 bytes with SHA-256
`DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461`. The
existing Phase 5B backup tree was not modified.

Documentation changes are limited to this report and
`FINAL_EVIDENCE_INDEX.md`; earlier phase reports are preserved as historical
records.

### 15.2 Artifact availability — finding F-01 closed

The 2,517 referenced artifacts were restored from the verified original
checkout into the active artifact root and re-hashed after copying. No
artifact content, tenant, experiment or artifact-identity association was
changed.

| Check | Verified result |
|---|---|
| Referenced artifacts restored | **2,517 / 2,517** |
| Restored bytes | 16,273,546,325 |
| Missing references | **0** |
| Duplicate or conflicting identities | 0 |
| Path/size/SHA-256 mismatches | 0 |
| Experiments / tenants covered | 280 / 2 |
| Restore manifest | `docs/validation/artifact-reconciliation-manifest.json` (2,092,327 B; 2,517 `restored` outcomes; `verified_in_active_root=2517`) |
| Live read-only re-probe (2026-12-15) | 2,517 rows; 2,517 legacy absolute references; 0 unmapped; 0 missing files; 0 size mismatches |
| Backup tree | `data/backups/phase5b_20261214T054757Z/artifacts_backup`, 3,906 files / 16,770,623,219 B, untouched |
| Unreferenced backup extras | 1,389 files documented, deliberately not activated |

The active artifact root now contains exactly the 2,517 referenced files. The
1,389 additional files that exist only in the backup are not referenced by the
release database and were not restored.

### 15.3 Portable resolution, containment and mover safety — F-03/F-08 closed

`ExperimentDatabase` now stores new artifact metadata as a canonical
root-relative POSIX reference (`tenant_id/experiment_id/filename`) and resolves
stored references through one validated path:

- canonical relative references;
- legacy absolute paths mapped through `OCEANX_LEGACY_ARTIFACT_ROOTS`, then
  deterministically through the `/data/artifacts/` segment;
- explicit tenant and experiment re-validation after mapping;
- traversal, NUL, encoded-traversal, drive/stream, symlink and NTFS-junction
  rejection with containment under the configured artifact root;
- SHA-256 verification when a file is served.

`migrate_legacy_artifacts` now rejects nested/reparse-point sources, copies and
verifies before opening the per-experiment database transaction, commits before
deleting any source, preserves conflicting destinations, and surfaces errors so
retries are idempotent and recoverable. `verify_artifact_inventory` exposes a
preflight inventory with per-row status.

Verification: the artifact path-resolution, mover-hardening, tenant-isolation,
rebase and persistence suites passed **44 tests with 2 environment skips**
(symlink creation is not permitted on this host); the junction-containment test
passed on Windows. The earlier audit's F-01/F-03/F-08 gaps are closed in code
and by test.

One ordering regression found during re-verification was fixed: a traversal
attempt against a non-existent experiment previously reported "unknown
experiment" before containment. Absolute-path containment is now enforced before
the ownership lookup, and the junction-containment regression test passes.

### 15.4 Release path rebase — rehearsed, not applied

`scripts/rebase_artifact_paths.py` converts legacy absolute references to
canonical relative references. It defaults to dry-run, requires a verified
backup, fails closed, and requires `--allow-release-db` for the release
database. A full rehearsal was executed on a disposable byte-copy of the
release database:

| Rehearsal check | Result |
|---|---|
| Dry run | 2,517 ready, 0 failures, 0 writes |
| Apply | 2,517 updated, 0 already canonical, 0 failures |
| Verified backup | SHA-256 `3a1147d8ae4b5a8cb788e9adb2c56ffc2cfba7db6744c3d45c11893e62e225ad`, 21,360,640 B |
| Integrity / foreign keys | `ok` / 0 violations |
| Row counts | `result_artifacts` 2,517 before and after, preserved |
| Post-rebase inventory | 2,517 canonical relative paths, 2,517 verified, 0 failures |
| Metadata preservation | artifact ids, experiments, tenants, types, sizes and checksums unchanged |
| Resolver sample | 11/11 resolved |
| Negative probes | cross-tenant `KeyError`, unknown artifact `KeyError`, traversal `ValueError` |
| Rollback | verified backup restored byte-identically; legacy paths restored |
| Evidence | `C:\Users\admin\AppData\Local\Temp\opencode\rebase_rehearsal\` |

The release database itself still stores its 2,517 legacy absolute references.
Runtime resolution works through the validated compatibility mapping, so this is
not a serving blocker. Applying the rebase to the release database remains a
separate write that requires explicit authorization.

### 15.5 CLI exit-code and partial-completion contract — F-02 closed

`oceanx/oceanx_engine/orchestration/migrate.py` now implements a distinct exit
taxonomy:

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Unexpected internal error |
| `2` | Migration or database failure |
| `3` | Migration committed but post-commit artifact work needs attention |
| `64` | Usage / argument error |

Post-commit artifact errors are no longer discarded: they are reported in JSON
and human output and mapped to exit `3`, so automation cannot mistake partial
completion for success. `tests/orchestration/test_migration_policy.py` covers
success, dry run, usage errors, SQLite failures, post-commit artifact failures
and unexpected exceptions.

### 15.6 Browser E2E isolation — F-05 closed

Playwright now claims a run-specific directory under the temporary root before
the web server starts, records an ownership marker, writes all fixtures and
results inside it, and prunes only directories whose marker records a completed
cleanup. Fixed `scratch/e2e_pw*` fixtures, the release database, the backup tree
and `frontend/test-results/.last-run.json` are unreachable from the seeder. The
seeder additionally requires `--run-root` and `--run-id`, rejects repository and
protected targets, and refuses non-empty unowned directories.

Verification: the full synthetic Playwright suite passed **39/39 in 6.1 minutes,
exit 0**. A previously completed run directory was pruned; the new run directory
was reduced to its ownership marker plus `.last-run.json`. Repository fixtures
were byte-identical before and after (`scratch/e2e_pw.db` SHA-256
`29a05632b79836e8a4fc536e187c6830026b50c9fe9e5adc55e0c998776779e7`,
`frontend/test-results/.last-run.json` SHA-256
`91d1c43004802cd49950d78eb11c8fa7d05da8ffffe219a8b13b2f561bc00903`).
Real-fixture E2E remains opt-in and was not exercised.

### 15.7 Frontend gates — F-07 (frontend) closed

| Gate | Result |
|---|---|
| `npm run typecheck` | exit 0 (app + E2E projects) |
| `npm run lint` | exit 0, 4 pre-existing warnings |
| `npm test` | 18 files, 200/200 tests passed |
| `npm run build` | exit 0 |

### 15.8 Backend suite — F-07 (backend) closed

The earlier 1,354-pass/30-fail run was invalid: the test interpreter's virtual
environment was partially deleted mid-run by an external temporary-directory
cleanup, and the failures were dominated by spawned processes that could no
longer import `pydantic`. No repository code path that performs that deletion
was found; the surviving files were exactly those locked by a stale server
process, which is consistent with an external cleanup that could not remove
open executables and DLLs.

A fresh, hash-pinned Python 3.12.16 environment was built at `.venv` and the
suite re-run at the same scope (`-m "not real_noaa"`):

| Run | Result |
|---|---|
| 30 previously failed tests, rerun | 29 passed; 1 genuine ordering regression found |
| Regression fix re-verification | artifact/security/rebase suites: 44 passed, 2 environment skips |
| Full backend suite | **1,384 passed, 6 skipped, 0 failed** (1,390 selected), exit 0, 32m21s |

The redirected log omitted pytest's final count line. The result is established
by exit code `0`, zero `FAILED` entries, six `SKIPPED` entries, and an
independent collection pass totalling 1,390 selected tests; 1,390 − 6 skipped =
1,384 passed. All six skips are host-policy skips (symlink/junction creation not
permitted, wheel build unavailable without `pip`). Log:
`C:\Users\admin\AppData\Local\Temp\opencode\backend_full_pytest_venv.log`.

### 15.9 Docker and container runtime — still blocked

`docker version` is unavailable on this host (command not found). Container
runtime verification therefore remains **`BLOCKED — DOCKER UNAVAILABLE`**. The
new canonical reference format and `/data/artifacts/` mapping remove the static
path incompatibility identified in §7.3, but they have not been executed in a
container.

### 15.10 Scientific governance — unchanged

No result, threshold, calibration, seed, bootstrap configuration,
classification or artifact content was recomputed or altered. The immutable
values remain:

- `INCONCLUSIVE`
- `CALIBRATION_NOT_ACCEPTED`
- `SCIENTIFICALLY_VALIDATED = 0`
- canonical RSI `0.5959143907173985`
- four-score mean `0.5995581764290283`

The synthetic E2E suite displayed a synthetic RSI of `0.633`; that is a
disposable test fixture and is not the canonical release value.

### 15.11 Current release gate matrix

| Gate | Result | Basis |
|---|---|---|
| Artifact files present in active root | `PASS` | 2,517/2,517 restored; manifest and live re-probe. |
| Stored references resolvable | `PASS` | 2,517/2,517 mapped; 0 missing; 0 size mismatch. |
| Traversal / symlink / junction containment | `PASS` | Code + Windows junction test + negative probes. |
| Portable canonical storage for new records | `PASS` | Relative references + resolver tests. |
| Release DB byte-integrity | `PASS` | SHA-256 and size unchanged. |
| CLI exit-code and partial-completion contract | `PASS` | Exit taxonomy 0/1/2/3/64 with tests. |
| Artifact mover safety and retry idempotency | `PASS` | Copy-verify-commit, guards, hardening tests. |
| Browser E2E isolation | `PASS` | 39/39 synthetic, fixtures unchanged. |
| Frontend typecheck / lint / tests / build | `PASS` | 200/200 tests; exit 0 all gates. |
| Backend full suite | `PASS` | 1,384 passed, 6 skipped, 0 failed, exit 0. |
| Docker / container runtime | **`BLOCKED — DOCKER UNAVAILABLE`** | `docker` not installed. |
| Release DB path normalization write | `PENDING AUTHORIZATION` | Rehearsed on disposable copy only. |
| Real-fixture browser E2E | `NOT VERIFIED` | Opt-in; production fixtures not exercised. |

### 15.12 Final classification

**`DEMONSTRABLE WITH LIMITATIONS`**

Basis: every executable software gate in the verified desktop scope passes —
2,517/2,517 artifacts are present and resolve, containment is enforced, the CLI
contract is deterministic, the E2E suite is isolated and green, and the frontend
and backend suites pass. The release database is byte-identical.

The higher classification, `MVP SCIENTIFICALLY DEFENSIBLE WITHIN DECLARED
SCOPE`, is not justified: scientific validity remains explicitly unestablished
(`INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`),
Docker/runtime verification is blocked, and real-fixture browser E2E is
unverified. `NOT READY` would understate the evidence, because no known
release-blocking defect remains in the demonstrated desktop scope.

Raising the classification requires: Docker runtime execution of the artifact
resolution path; explicit authorization for and execution of the release path
rebase with its verified backup; and real-fixture browser E2E.
