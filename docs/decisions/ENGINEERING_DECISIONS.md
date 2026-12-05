# OceanX V2 — Engineering Decision Records (EDRs)

**Document ID:** `DOC-DEC-ENG`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE ENGINEERING LOG**  

---

## EDR-001: Pydantic v2 for Backend API Contracts

### Context
API request/response payloads must be strictly validated at runtime to prevent malformed dates, invalid bounding coordinates, or unhandled null values from reaching the scientific engine.

### Decision
Adopt **Pydantic v2** across all FastAPI routers in `oceanx/api/schemas.py`. Enforce custom `@field_validator` checks on geographic coordinates (e.g. `lat_min < lat_max`) and date sequences (e.g. `start_date < end_date`).

### Status: APPROVED & VERIFIED (Tested in `tests/api/test_api_endpoints.py`).

---

## EDR-002: Zod Runtime Schemas on Frontend Ingress

### Context
TypeScript static types are erased at runtime. If a backend response format changes unexpectedly, the React frontend can crash with `TypeError: Cannot read properties of undefined` during Plotly chart rendering.

### Decision
Implement **Zod** schemas in `frontend/src/api/client.ts` matching backend Pydantic models. All Axios responses are parsed via `.parse()` before updating TanStack Query cache.

### Status: APPROVED & VERIFIED (Tested in frontend build and runtime).

---

## EDR-003: Strict TypeScript Compilation (`tsc -b`)

### Context
Allowing `any` or loose typing in frontend code leads to subtle regressions, unhandled null states in Plotly data arrays, and unmaintainable UI views.

### Decision
Enforce `"strict": true`, `"noImplicitAny": true`, and `"strictNullChecks": true` in `frontend/tsconfig.json`. Every pull request and remediation turn must pass `npx tsc -b` with exit code 0.

### Status: APPROVED & VERIFIED (Clean compilation verified in Phase 1 audit).

---

## EDR-004: Complete Prohibition of `pickle` & Adoption of RFC 8785

### Context
Python `pickle` serialization introduces arbitrary remote code execution vulnerabilities (CWE-502) and is non-portable across operating systems and Python versions.

### Decision
Strictly ban `pickle` across the entire codebase. Use standard JSON and NetCDF4/HDF5 for artifact persistence. Manifest and configuration hashing must use the tested `rfc8785` package to generate deterministic UTF-8 byte sequences for SHA-256 digests.

### Status: APPROVED & VERIFIED (Tested in `tests/representation/test_canonicalization.py`).

---

## EDR-005: Zero Mocks in Scientific Engine Tests

### Context
Unit tests that mock numerical calculations or numpy arrays give a false sense of security, passing even when the underlying mathematical formulas are broken.

### Decision
Mocks are strictly prohibited in `tests/analysis/`, `tests/regression/`, and `tests/representation/`. Statistical tests must execute on real NumPy arrays or synthetic NetCDF fixtures, asserting numerical results against hand-calculated proofs and analytic integrals to machine precision ($< 10^{-12}$).

### Status: APPROVED & VERIFIED (Confirmed in forensic test audit).

---

## EDR-006: Separation of Coverage Semantics (`DEFECT-P1-COV-01`)

### Context
The original dataset coverage API averaged daily spatial ocean validity ($100\%$) across available cached files and reported $100\%$ coverage, omitting the 5-year study-period denominator (1,826 days) and misrepresenting an 11-day cache sample as a complete archive.

### Decision
Decouple spatial validity ($f_{\text{valid}}(t)$) from temporal completeness ($C_{\text{temporal}}$). Expose separate fields for `total_expected_days` ($1,826$), `unique_available_valid_dates` ($11$), `missing_date_count` ($1,815$), `duplicate_file_count` ($1$), and `invalid_file_count` ($3$). Display an amber alert banner on the frontend whenever `is_complete_archive == False`.

### Status: APPROVED & VERIFIED (Tested in `tests/api/test_coverage_semantics.py`).
