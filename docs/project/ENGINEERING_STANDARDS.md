# OceanX V2 — Engineering & Code Quality Standards

**Document ID:** `DOC-PROJ-STANDARDS`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **MANDATORY ENGINEERING RULES**  
**Applies to:** Human Contributors, Reviewers, and AI Coding Agents  

---

## 1. General Principles

1. **Defensive Rigor Over Shortcuts:** Never write placeholder code, stub implementations, mock responses in production, or synthetic data bypasses.
2. **Single Mathematical Authority:** All mathematical and statistical computations must reside in `oceanx/oceanx_engine/`. Frontend TypeScript is strictly presentational.
3. **Explicit Data Semantics:** Distinguish missing observations (`NaN`) from zeros. Never silently impute missing satellite data.
4. **Verifiable Assertions:** Tests must assert against true physical, econometric, or mathematical boundaries—never write tests that trivially assert existence or re-implement production code in fixtures.

---

## 2. Python Backend Standards (`oceanx/`)

### 2.1 Python Version & Type Annotations
- **Target Runtime:** Python 3.12+ (validated on 3.13; dependency locks verified on 3.12 and 3.13).
- **Type Hints:** 100% of function signatures, class attributes, and return values must be explicitly typed using standard library `typing` or modern Python 3.10+ union syntax (`X | None`).
- **No `Any` in Core Engine:** The use of `Any` is strictly prohibited in `oceanx/oceanx_engine/`. Use specific types, generic type variables, or Pydantic models.

### 2.2 Numerical & Floating-Point Standards
- **Precision:** Use `np.float64` for all mathematical regressions, covariance matrices, and geodetic areas. `np.float32` is permitted only for raw NetCDF storage arrays.
- **Condition Number Monitoring:** Every matrix inversion or linear solve must check matrix conditioning. QR decomposition is mandatory for OLS to preserve condition number $\kappa(X)$.
- **IEEE 754 Conformance:** Trap and handle `NaN`, `Inf`, and `-0.0` explicitly.

### 2.3 API Schemas & Data Validation
- **Pydantic v2 Models:** All REST API inputs and outputs must be validated using Pydantic v2 `BaseModel`.
- **Validation Rules:** Use `@field_validator` and `@model_validator` to enforce physical invariants (e.g. `lat_min < lat_max`, `start_date < end_date`, `PROT > 0`).
- **Error Responses:** Return RFC 7807 compliant problem details with appropriate HTTP status codes (400 for bad input, 404 for missing entities, 422 for unprocessable entities, 500 for unhandled exceptions).

---

## 3. Frontend Standards (`frontend/`)

### 3.1 TypeScript & Compiler Strictness
- **Strict Mode:** `tsconfig.json` must enforce `"strict": true`, `"noImplicitAny": true`, `"strictNullChecks": true`, and `"noUnusedLocals": true`.
- **Zero Build Warnings:** `npx tsc -b` must exit with code 0.
- **Linting:** Must pass `oxlint` with 0 errors.

### 3.2 API Integration & Runtime Schemas
- **Zod Validation:** All data fetched from backend REST endpoints must be parsed through Zod schemas (`src/api/client.ts`).
- **Data Safety:** Never assume API fields exist without schema verification.

### 3.3 Visual & User Experience Integrity
- **Honest Metrics:** Never round down or obscure data limitations. Partial archives must display prominent warning banners.
- **Accessible Design:** Maintain high contrast, legible monospace data typography, and responsive layouts.

---

## 4. Security & Boundary Standards

### 4.1 SQL & Injection Prevention
- **100% Parameterized SQL:** Dynamic SQL string formatting (`f"SELECT ... {var}"`) is strictly prohibited. All queries must use SQLite `?` placeholders.
- **ORM Independence:** Persistence logic in `persistence.py` uses explicit parameterized statements, preserving full auditability.

### 4.2 Deserialization & File Security
- **No `pickle`:** Python's `pickle` module is strictly banned across the entire repository. Use JSON (RFC 8785) or NetCDF4/HDF5.
- **Path Traversal Defense:** All file and cache operations must sanitize keys using `Path(key).name` and assert that resolved target paths reside within authorized directories:
  ```python
  if not target_path.resolve().is_relative_to(authorized_dir.resolve()):
      raise ValueError("Path traversal detected")
  ```

---

## 5. Persistence & Concurrency Standards

### 5.1 SQLite Configuration
- **WAL Mode:** Write-Ahead Logging (`PRAGMA journal_mode=WAL`) is mandatory for high-concurrency read/write operations.
- **Foreign Keys:** Must execute `PRAGMA foreign_keys=ON` on every database connection.
- **Transaction Discipline:** All multi-table updates must execute inside explicit `BEGIN IMMEDIATE` transaction blocks.

### 5.2 Multiprocessing & Concurrency
- **ProcessPoolExecutor:** Used for CPU-bound spatial pixel regressions.
- **Deterministic Seeds:** Every parallel worker must receive an independently derived, reproducible seed:
  $$\text{worker\_seed} = (\text{base\_seed} \times 1,000,003 + \text{worker\_idx}) \pmod{2^{31} - 1}$$

---

## 6. Testing & Quality Assurance Standards

### 6.1 Test Hierarchy
1. **Unit Tests:** Verify individual functions and contracts in complete isolation.
2. **Numerical Verification Tests:** Assert mathematical algorithms against hand-calculated proofs and analytic integrals to machine precision ($< 10^{-12}$).
3. **Integration Tests:** Verify multi-module pipelines using synthetic fixtures or real NOAA NetCDF files.
4. **Reproducibility Tests:** Assert that identical manifests yield bit-for-bit identical hashes across process runs.

### 6.2 Test Discipline
- **Zero Mocks in Scientific Core:** The scientific inference engine (`regression/`, `analysis/`, `representation/`) must run on real numerical arrays without mocking mathematical operations.
- **Explicit Failure Assertions:** Use `pytest.raises(CustomException, match="...")` with specific regex pattern matching.
- **Fast vs Full Suite:** The standard test suite (`pytest tests/`) must execute reliably within 6 minutes on standard developer hardware.

---

## 7. Git & Configuration Management Standards

### 7.1 Branch & Working Tree Rules
- **No Direct Push to `main`:** Feature work and remediations must be developed on task branches or isolated Git worktrees.
- **Atomic Commits:** Every commit must represent a single logical change with an explicit explanation of *what* and *why*.
- **No Secrets in Repo:** Environment files (`.env`), credentials, and private tokens must be ignored via `.gitignore`.
- **Preserve Clean Baselines:** Never execute destructive Git commands (`git reset --hard`, `git clean -fd`) without explicit user sign-off and verified backups.
