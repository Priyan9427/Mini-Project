# Sprint Baseline

This file records the state at the **start** of the sprint. Current status is in `SEVEN_DIMENSION_STATUS.md`
and `FINAL_SPRINT_REPORT.md`.

- **Sprint:** 2026-12-17 22:52 to 2026-12-18 04:52 (+0530)
- **Background:** `docs/audit/INITIAL_PROJECT_STATE.md` (architecture, data on disk, code locations)

## Repository

| Item | Value |
|---|---|
| Branch / HEAD at start | `reconcile/local-improvements` at `a7328db`, one commit ahead of `origin/main` |
| `origin/main` | `4bf9d3e`, committed 2026-12-16 03:12 +0530 (handover says December 15) |
| Uncommitted at start | 45 modified and 9 new files, not mentioned in the handover |
| Local snapshot of that work | `refs/backup/wip-20261217` (`a5e0775`) |

## Handover values compared with this tree

| Handover value | Finding |
|---|---|
| 4 of 7 dimensions fully executable | True of the committed code. The uncommitted work claims 5 of 7 by adding `temporal_window`. Under audit |
| Frontend 200 passed | **Rerun 2026-12-17: 200 passed**, 18 files. Typecheck and lint also pass |
| Backend 1,384 passed, 6 skipped | This tree collects 1,415 tests. Rerun in progress, see below |
| Synthetic E2E 39/39 | Not rerun yet |
| `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` | Unchanged |

## Backend rerun

The first run shared the machine with seven audit agents. Two tests failed in
`tests/api/test_phase2_progress_and_replay.py`:

- `test_async_replay_job_poll_reconnect_mismatch_and_tamper`
- `test_async_replay_cancellation_cleanup_pending_and_startup_recovery`

Run alone, that file passes (4 passed, 138 s). The tests use fixed 40 to 45 second
limits, so the likely cause is CPU contention. That is an inference: the failure output
was not yet available when this was written. The result that counts is the final
regression, which will run with no agents active.

## Blockers and risks, by impact

1. **In-situ coverage.** ARGO covers January 2024 only. The cached RAMA/BOBOA files are
   recorded as having almost no usable observations inside the study area. This limits
   every depth and source-composition experiment.
2. **Unreviewed uncommitted work.** It changes the registered-experiment path and the
   capability claims. It must pass review before anything is built on it.
3. **NetCDF regression.** A shared lock is present at the I/O sites found by search.
   Whether any gap remains is under test.
4. **Three RSI values in circulation:** `0.59591`, `0.59956`, `0.58026`. Choosing the
   canonical one is the project owner's decision.
5. **Disk:** 16 GB free.

## Workers

| Worker | Built from | Owns |
|---|---|---|
| Lead | Orchestrator | Shared contracts, integration, commits, final regression and report |
| A, reliability | Dimension and NetCDF audits | Ingestion and the selected backend change |
| B, ocean data | ARGO/RAMA and depth audits | Real-data and depth experiments |
| C, validation | Methodology audit | Synthetic benchmark. Does not change the production method |
| D, quality and documents | E2E and paper audits | E2E report and claim matrix. Does not change code |
