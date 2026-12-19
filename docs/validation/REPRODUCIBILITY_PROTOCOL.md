# Reproducibility Protocol

- **Document ID:** `DOC-REPRODUCIBILITY-PROTOCOL`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Scope:** How to reproduce the software verification and the committed
  scientific benchmarks for this MVP, and how to tell whether a difference is an
  environment problem, an input problem, or a real regression.

This protocol does not change any scientific value. It defines the commands and
the expected outcomes.

---

## 1. Reproducibility classes

| Class | Meaning | Examples |
|---|---|---|
| `DETERMINISTIC` | Same inputs and seed produce identical outputs | Unit tests, comparison-engine fixtures |
| `REGENERATED_COMPONENT` | A component is recomputed from declared synthetic inputs | Tier 1 benchmarks |
| `REGENERATED_END_TO_END` | A full pipeline segment is recomputed from synthetic inputs and a declared seed | Tier 2 representation matrix |
| `EVIDENCE_REPLAY` | A persisted result is re-derived from recorded inputs | Provenance replay (`< 1e-12` target) |
| `NOT_REPRODUCIBLE` | Disclosed mismatch; never silently "fixed" | (Historical example) The withdrawn value `0.5959143907173985` could not be reproduced from the four committed scores; `0.5995581764290283` is the traceable mean. Withdrawn by SDR-010 (2026-12-18). |

## 2. Environment

| Item | Value used for acceptance |
|---|---|
| OS | Windows 11 (win32) |
| Python | 3.13.12 |
| Project interpreter | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| pytest | 9.2.0 |
| Node.js | 24.12.0 |
| npm | 11.6.2 |
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Docker | **not installed** (Compose runtime not claimed) |

The project dependencies are already installed in the referenced virtual
environment. Do not create a second environment for acceptance; it would change
resolved package versions and invalidate comparisons.

## 3. Determinism rules

1. Every stochastic benchmark declares a seed in `oceanx/benchmarks/scenarios.py`
   and records it in the run manifest.
2. The comparison-engine fixtures are pure functions of their inputs; no RNG.
3. The real NOAA archive is never re-downloaded during acceptance. Its identity
   is fixed by `data/cache/cache_manifest.json` (1,826 daily files).
4. Replay verification uses the persisted artifact inputs, not a fresh download.
5. Fingerprints are compared to the committed manifests. A fingerprint change
   with unchanged inputs is a regression **unless** the change is an explicitly
   reviewed behaviour change (the O3/O5/O6 work is such a change for affected
   comparison records, not for the committed tier fingerprints).

## 4. Tier 1 — fast regression

**What it proves:** the core classification, TOST boundary, RSI Option A,
precedence rules, cadence routing, depth refusal, PMBB seed determinism,
attribution dimensions, and replay behave as declared.

```powershell
Set-Location C:\Users\admin\Desktop\Mini-Project-reconciliation
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" `
  scripts/run_reproducibility_harness.py --tier tier_1 `
  --out scratch/reproducibility_acceptance/tier_1
```

Expected: 8 benchmarks executed, 8 `PASSED`, exit code `0`.
Committed reference: `docs/evidence/reproducibility/RUN_MANIFEST_tier_1_fast_regression.json`
(`benchmark_count: 8`, `blocked: 0`).

Benchmark IDs: `T1-TOST-BOUNDARY-MATRIX`, `T1-STABILITY-PRECEDENCE`,
`T1-RSI-OPTION-A`, `T1-CADENCE-ROUTING`, `T1-DEPTH-UNSUPPORTED`,
`T1-PMBB-SEED-DETERMINISM`, `T1-ATTRIBUTION-DIMENSIONS`,
`T1-REPLAY-CANONICAL`.

## 5. Tier 2 — scientific regression

**What it proves:** the representation matrix, cross-cadence inconclusiveness,
calibration-gate reproduction, and the two Phase 7 decision regenerations match
their declared expectations.

```powershell
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" `
  scripts/run_reproducibility_harness.py --tier tier_2 `
  --out scratch/reproducibility_acceptance/tier_2
```

Expected: 5 benchmarks executed, 5 `PASSED`, exit code `0`.
Committed reference: `docs/evidence/reproducibility/RUN_MANIFEST_tier_2_scientific_regression.json`
(`benchmark_count: 5`, `blocked: 0`).

Benchmark IDs: `T2-CROSS-CADENCE-INCONCLUSIVE`, `T2-REPRESENTATION-MATRIX`,
`T2-PHASE7.3-DECISION-REGEN`, `T2-PHASE7.4-DECISION-REGEN`,
`T2-CALIBRATION-GATE-REPRODUCTION`.

## 6. Tier 3 — gated, not run

Tier 3 requires `OCEANX_ENABLE_TIER3=1` and is never run implicitly. It is not
part of this acceptance. Do not enable it without an explicit reviewer request.

## 7. Output contract

For every executed benchmark the harness writes:

- `<out>/<BENCHMARK_ID>.result.json` — machine-readable criteria and outcomes,
- `<out>/<BENCHMARK_ID>.summary.md` — human-readable summary,
- `<out>/RUN_MANIFEST.json` — tier, counts, seeds, durations, fingerprints.

Exit codes: `0` all passed, `1` at least one failed, `2` blocked or invalid.

**Never write acceptance output over `docs/evidence/reproducibility/`.** Use the
`scratch/` tree so the committed evidence remains the historical record.

## 8. Backend tests

```powershell
# full suite excluding the opt-in real-NOAA archive
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" `
  -m pytest tests/ -m "not real_noaa" -q

# real-NOAA archive tests (1,826 daily files, no synthetic substitute)
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" `
  -m pytest tests/ -m real_noaa -q
```

Rules:

1. A skipped test is **not** a passed test. Record skips with their reason.
2. `real_noaa` tests require `data/cache` with 1,826 files. Do not substitute
   synthetic data to make them pass.
3. Focused suites may be run first for fast feedback, but the full suite is the
   acceptance gate.

## 9. Frontend tests and E2E

```powershell
Set-Location frontend
npm run test          # unit/component (vitest)
npm run build         # type-check + production build
npm run test:e2e      # Playwright (synthetic fixtures)
```

E2E specs: `oceanx.spec.ts`, `multisource.spec.ts`,
`multisource_auth.spec.ts`, `phase4c_p1.spec.ts`,
`workbench_evaluation.spec.ts`. The multisource auth spec is opt-in and needs a
running backend; the O12 smoke path is covered by the API acceptance script.

## 10. Database acceptance

The real database `data/oceanx_experiments.db` must never be migrated or
modified during verification. Reproduce the E1 procedure from
`LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`:

1. Copy `data/oceanx_experiments.db` to `scratch/acceptance_e1/`.
2. Verify the copy SHA-256 equals the source hash
   `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`.
3. Point `OCEANX_DB_PATH` and `OCEANX_DATA_DIR` at the copy only.
4. Migrate the copy v3 → v7 with the verified backup.
5. Run the structural verifier and API smoke.
6. Re-hash the real database; it must be unchanged.

## 11. Interpreting a mismatch

| Symptom | Likely cause | Action |
|---|---|---|
| Tier fingerprint differs, all criteria pass | Environment/library version drift | Record Python/NumPy/SciPy versions; do not edit the committed fingerprint |
| Tier criterion fails | Real regression or changed declared behaviour | Reproduce the focused test, inspect the diff, do not relax the criterion |
| `real_noaa` test fails on file count | Cache altered or incomplete | Restore the 1,826-file archive; do not synthesize files |
| RSI differs from `0.5995581764290283` | Computation drift or input change | Report the difference; the reproducible mean `0.5995581764290283` is the current reported provisional RSI (SDR-010). `0.5959143907173985` is withdrawn. |
| Frontend unit failure | API contract drift | Check the TypeScript client and the backend schema; do not mock away the assertion |
| E2E failure | Backend not running / port conflict | Follow `MVP_DEMONSTRATION_RUNBOOK.md` §8 |

## 12. What reproducibility cannot prove

Passing benchmarks prove declared implementation behaviour. They do **not**
prove the oceanographic hypothesis, accept the seasonal calibration gate, or
make `SCIENTIFICALLY_VALIDATED` non-zero. The governance status remains
`INCONCLUSIVE`.
