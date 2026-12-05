# Release Readiness Checklist

Status legend: `[x]` implemented and verified · `[/]` implemented, not verified in
this environment · `[ ]` blocked / outstanding · `n/a` not applicable.

**Version:** `0.5.0` (see `VERSION_RECONCILIATION.md`).
**Last engineering pass:** 2026-12-04 (Task 11 remediation).

---

## 1. Database and data safety

- [x] Startup never auto-migrates an existing database under `manual` policy.
- [x] Explicit `oceanx-migrate` entry point reports versions, validates, backs up,
      migrates transactionally, re-validates.
- [x] Failed backup aborts before any schema change.
- [x] Pre/post `PRAGMA integrity_check` and `foreign_key_check`.
- [x] Durable backup directory inside the persistent `/app/data` volume.
- [x] Backup metadata includes schema versions, UTC timestamp, size, SHA-256.
- [x] Backup filenames never overwrite existing snapshots.
- [x] Migration ordering and atomicity preserved (v3→v6 tests).
- [/] Container-recreation backup survival proven end-to-end in a container
      (Docker unavailable here; path resolution and volume mount verified
      statically).

## 2. Packaging

- [x] Wheel builds without network isolation bypass.
- [x] NOAA land-sea mask ships as `share/oceanx/data/ancillary`.
- [x] Compiled SPA ships as `share/oceanx/frontend/dist` when built first.
- [x] Resource discovery independent of the working directory.
- [x] Missing mask raises a clear `FileNotFoundError`.
- [x] `oceanx-migrate` console script installed.
- [x] Packaging regression tests pass against a built wheel.
- [x] Release bundle assembler with SHA-256 manifest.

## 3. Dependencies

- [x] All direct runtime dependencies exact-pinned.
- [x] All transitive runtime dependencies exact-pinned.
- [x] Dev/test toolchain separated and pinned.
- [x] Docker and CI consume the same `requirements*.txt`.
- [ ] Hash-pinned lock (`pip-compile --generate-hashes`) — requires network and
      approval.

## 4. Production configuration

- [x] `/docs`, `/redoc`, `/openapi.json` disabled unless dev or explicit opt-in.
- [x] Development credentials rejected when dev mode is off.
- [x] Startup rejects `OCEANX_DEV_MODE=1` with `OCEANX_ENV=production`.
- [x] Missing `OCEANX_API_KEYS` in production fails closed.
- [x] Recovery failures are CRITICAL and abort startup.
- [x] Database integrity uncertainty aborts startup.
- [x] Rate-limit limitation documented (per-process, in-memory).
- [x] TLS termination requirement documented.

## 5. CI

- [x] Full backend suite.
- [x] Migration and backup suite.
- [x] Security suite.
- [x] Packaging verification with built wheel.
- [x] Frontend lint, typecheck, unit tests, production build.
- [x] Initial-bundle budget check.
- [/] Workflow file validated by inspection only (no Actions run performed here).
- [ ] Docker image build in CI (no Docker on the verification host).
- [ ] Playwright E2E in the default gate (opt-in only).

## 6. Frontend

- [x] Plotly code-split behind a lazy boundary with a stable fallback height.
- [x] All views lazy-loaded per tab with a Suspense fallback.
- [x] Vite `manualChunks` isolates Plotly and vendor code.
- [x] Measured: entry 5,469.21 kB → 166.96 kB.
- [x] Lint, typecheck, 67 unit tests, production build pass.

## 7. Documentation

- [x] `.env.example` with development-only credentials labelled.
- [x] Database migration runbook.
- [x] Backup and rollback runbook.
- [x] Packaging and release bundle instructions.
- [x] Dependency reproducibility instructions.
- [x] Production deployment configuration guide.
- [x] CI verification guide.
- [x] Version reconciliation note.

## 8. Scientific integrity (unchanged by this task)

- [x] Model A, Method A, PMBB, TOST, RSI numerics untouched.
- [x] `PROT = ±0.010 °C/year`, `α = 0.05`, bootstrap counts untouched.
- [x] No test assertions weakened or deleted.
- [ ] `DEFECT-ISSUE-1.3` calibration gate remains
      `NOT ACCEPTED — REMAINING STATISTICAL DEFECTS` (conditional type-I error
      1.51% > 1.5% ceiling). **Blocks scientific release, not technical
      deployment.**

---

## 9. Verdict

**Technical deployment readiness:** conditionally yes — migration safety,
packaging, dependency pinning, production hardening, CI coverage, and bundle
size are implemented. Docker-based build/launch remains unverified in this
environment, and hash-pinned dependencies are outstanding.

**Scientific release readiness:** **no** — the seasonal calibration gate
(`DEFECT-ISSUE-1.3`) is still not accepted. Do not present results as
release-grade until that gate is resolved with governance approval.
