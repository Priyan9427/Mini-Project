# Final Evidence Index

- **Document ID:** `DOC-FINAL-EVIDENCE-INDEX`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Purpose:** One map of every artifact, document, test, and command that
  supports the OceanX MVP validation. Start here, then follow the links.

---

## 1. Start here

| Question | Read |
|---|---|
| What is the final verdict? | `OCEANX_MVP_VALIDATION_REPORT.md` |
| What can and cannot be claimed? | `OCEANX_CLAIM_EVIDENCE_REGISTER.md`, `KNOWN_LIMITATIONS.md` |
| What was the scientific decision for each fix? | `SCIENTIFIC_DECISION_BRIEFS.md` |
| Did the implementation match the method? | `SCIENTIFIC_METHOD_AUDIT.md` |
| Which dimensions actually execute? | `REPRESENTATION_DIMENSION_VALIDATION.md` |
| How was the real database protected? | `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| How do I reproduce the results? | `REPRODUCIBILITY_PROTOCOL.md` |
| How do I run the 15-step demo? | `MVP_DEMONSTRATION_RUNBOOK.md` |
| What will a mentor ask? | `MENTOR_QA_EVIDENCE_MATRIX.md` |
| What was previously audited and fixed? | `FINAL_REMAINING_ISSUES_AUDIT.md` |

## 2. Database and acceptance evidence

| Evidence | Path / value |
|---|---|
| Real database (untouched) | `data/oceanx_experiments.db` |
| Real database size | `21,262,336` bytes |
| Real database SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Acceptance copy | `scratch/acceptance_e1/oceanx_experiments.db` (git-ignored) |
| Copy SHA-256 before migration | identical to the real database hash |
| Copy SHA-256 after migration | `D025BFA817845D1ADD043062D2F59BBE22889BF3D5A208F4774C297F13BDA76F` |
| Copy schema after migration | v7 (`schema_version` rows 1–7) |
| Durable migration backup | `scratch/acceptance_e1/backups/oceanx_experiments__v3_to_v7__20261210T030726884493Z__pid21064__d0cd1460a96a.db` |
| Backup SHA-256 | `fe257560aa1850b747b092ca782cf653e48e1fd4b11cf19af1f620cc93ac7a63` |
| Structural verifier | `scratch/acceptance_e1_verify.py` → `STRUCTURAL_ACCEPTANCE: PASS` |
| API smoke | `scratch/acceptance_e1_api_smoke.py` → `API_ACCEPTANCE: PASS` |
| Protocol document | `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| Production fail-closed check | `scratch/production_fail_closed_check.py` → `PRODUCTION_FAIL_CLOSED: PASS` |

The `scratch/` tree is git-ignored. These transcripts are reproducible from the
commands in the protocol document; they are not committed as data.

## 3. Committed scientific evidence

| Evidence | Path |
|---|---|
| Benchmark results and manifests | `docs/evidence/reproducibility/` |
| Calibration dev/holdout results | `docs/evidence/calibration_dev_results.json`, `docs/evidence/calibration_holdout_results.json` |
| Calibration raw records | `docs/evidence/calibration_holdout_raw_records.json` |
| Multisource forest plot | `docs/evidence/figures/multisource_forest_plot.svg` |
| Sensitivity radar | `docs/evidence/figures/sensitivity_representation_radar.svg` |
| Benchmark results summary | `docs/evidence/benchmark_results.json`, `docs/BENCHMARK_RESULTS.json` |
| Scientific governance | `docs/SCIENTIFIC_VALIDATION.md` |
| Methodology | `docs/SCIENTIFIC_METHODOLOGY.md` |
| RSI specification | `docs/RSI_SPECIFICATION.md` |
| Project handover/test log | `docs/PROJECT_TAKEOVER_STATUS.md` |

## 4. Code surfaces changed in this work

| Concern | Code |
|---|---|
| O1 tenant-scoped transformation records | `oceanx/oceanx_engine/orchestration/persistence.py` (schema v7) |
| O2 subdomain labelling | `oceanx/oceanx_engine/representation/generators/protocol.py` |
| O3 spatial support | `oceanx/oceanx_engine/stability/normalizer.py`, `comparator.py`, `profile.py`, `reporting.py` |
| O5 uncertainty-aware reversal | `oceanx/oceanx_engine/analysis/stability.py` |
| O6 `UNSUPPORTED` separation | `normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`, `orchestration/investigation_engine.py`, frontend client/components/views |
| O10 Compose defaults | `docker-compose.yml`, `docker-compose.dev.yml`, `README.md` |
| O11 capability map | `oceanx/oceanx_engine/representation/dimensions.py`, `oceanx/api/services/dataset_service.py` |
| O12 catalogue auth/banner | `oceanx/api/routes/sources.py`, `frontend/src/views/MultisourceView.tsx` |
| Replay terminal-state guard | `oceanx/api/services/orchestration_service.py`, `frontend/src/views/ProvenanceView.tsx` |
| Mobile stepper overflow | `frontend/src/components/DemonstrationStepper.tsx` |
| Lazy chart loading fallback | `frontend/src/components/PlotlyChart.tsx` |

## 5. Regression tests added or updated

| Test file | Purpose |
|---|---|
| `tests/analysis/test_uncertainty_aware_reversal.py` | O5: 11 reversal/uncertainty regressions |
| `tests/analysis/test_spatial_support_and_unsupported.py` | O3 support semantics + O6 unsupported separation, incl. RSI coverage exclusion |
| `tests/orchestration/test_spatial_subdomain_generation.py` | O2: subdomain candidates labelled correctly |
| `tests/orchestration/test_transformation_tenant_isolation.py` | O1: tenant-scoped transformation records |
| `tests/representation/test_capability_map_contract.py` | O11: canonical capability contract |
| `tests/security/test_production_hardening.py` | O10: static Compose safety regressions |
| `frontend/src/test/unsupported_status_rendering.test.tsx` | O6: UI distinguishes `UNSUPPORTED` |
| `tests/api/test_phase4b_multisource.py` | O12: catalogue authentication |
| `frontend/src/test/def036_multisource_history.test.tsx` | O12: banner/auth behaviour |
| `tests/api/test_phase2_targeted_remediation.py` | Replay rejects non-terminal experiments (new deterministic guard test) |

## 6. Verification command ledger

Run from `C:\Users\admin\Desktop\Mini-Project-reconciliation` with the project
Python unless noted. Exact outcomes are recorded in
`OCEANX_MVP_VALIDATION_REPORT.md` §5.

```powershell
# focused backend
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest `
  tests/analysis/test_uncertainty_aware_reversal.py `
  tests/analysis/test_spatial_support_and_unsupported.py `
  tests/orchestration/test_spatial_subdomain_generation.py `
  tests/orchestration/test_transformation_tenant_isolation.py `
  tests/representation/test_capability_map_contract.py `
  tests/security/test_production_hardening.py `
  tests/api/test_phase4b_multisource.py

# replay / guard regressions
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest `
  tests/api/test_phase2_progress_and_replay.py `
  tests/api/test_phase2_targeted_remediation.py::test_replay_rejects_non_terminal_experiment

# full backend (excludes opt-in real NOAA)
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/ -m "not real_noaa"

# real NOAA archive (1,826 files)
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/ -m real_noaa

# frontend unit/component
Set-Location frontend; npm run test

# E2E (synthetic; OCEANX_PYTHON required when the repo-local .venv is absent)
$env:OCEANX_PYTHON="C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe"
npm run test:e2e

# reproducibility
Set-Location ..
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" scripts/run_reproducibility_harness.py --tier tier_1 --out scratch/reproducibility_acceptance/tier_1
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" scripts/run_reproducibility_harness.py --tier tier_2 --out scratch/reproducibility_acceptance/tier_2
```

## 7. Claims that are explicitly not supported

See `OCEANX_CLAIM_EVIDENCE_REGISTER.md` §6 and `KNOWN_LIMITATIONS.md`. In short:
no depth stability, no cross-sensor TOST, no new ARGO/RAMA/BOBOA ingestion, no
causal attribution, no validated oceanographic hypothesis, no generalization
beyond the Bay of Bengal / 2021–2025 / OISST, and no Docker runtime claim.

## 8. Repository state

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| Base HEAD before this remediation | `19865019f9d2ce061560b6c26bb3b40a209aaa68` |
| Release commit | `276524479bac1486333535dc2cc3623aefd2cf87` |
| Documentation commit | follows the release commit on the same branch (recorded in `git log`) |
| Original checkout | `C:\Users\admin\Desktop\Mini-Project` — source tree not modified; artifact root additively extended by 2 new experiment directories (30 files; no existing artifact changed) |
| Push / merge / PR | **none** |
| Secrets | none committed; `.env` git-ignored |
| Real DB / artifacts | DB unchanged: SHA-256 `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` (21,262,336 B); existing artifacts unchanged |
