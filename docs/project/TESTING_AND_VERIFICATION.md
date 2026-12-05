# OceanX V2 — Testing, Verification & Quality Assurance Protocol

**Document ID:** `DOC-PROJ-TESTING`  
**Version:** 2.1.0  
**Date:** 2026-12-01  
**Status:** **AUTHORITATIVE QUALITY PROTOCOL**  
**Audience:** Developers, QA Engineers, Scientific Reviewers, and Auditors  

---

## 1. Testing Philosophy & Verification Levels

Testing in OceanX is not merely software verification; it is **scientific and econometric validation**. A test that passes because it mocks out the mathematics or checks trivial variable existence provides zero scientific assurance.

### 1.1 The Seven-Level Verification Hierarchy
OceanX enforces a strict 7-level hierarchy of verification evidence. A claim of correctness at one level cannot substitute for evidence at a higher level:

```
Level 7: Independent Scientific Peer Review (Analytic and physical replication)
   ▲
Level 6: Full End-to-End Real-Data Execution (Complete 5-year NOAA archive)
   ▲
Level 5: Real-Data Integration Tests (Genuine NetCDF cache subsets & lsmask)
   ▲
Level 4: Mocked Integration Tests (Network stubs, fast synthetic pipelines)
   ▲
Level 3: Fixture-Based Tests (Static NetCDF / JSON synthetic scenarios)
   ▲
Level 2: Unit & Numerical Verification Tests (Analytic integrals, QR conditioning)
   ▲
Level 1: Static Source Inspection & Typechecking (mypy, tsc, oxlint, AST scans)
```

> [!WARNING]
> **Prohibition Against Conflation:**
> - Passing Level 4 (mocked NOAA assembly) is **NOT** proof of Level 6 (real NOAA execution).
> - Passing Level 1 (clean TypeScript build) is **NOT** proof of Level 2 (mathematical correctness).
> - Every verification report must explicitly specify which level of evidence was achieved.

---

## 2. Test Suite Directory Map & Responsibilities

The backend test suite has grown from the initial `259` tests across `37` modules to **`94` pytest modules (~`812` collected items)** across `10` subdirectories plus root remediation suites in `tests/`, paired with `4` Vitest component suites (`36` tests) and Playwright E2E specs in `frontend/`:

```
tests/
├── analysis/                                   # Statistical, econometric, attribution & Phase 7 benchmark tests
├── api/                                        # FastAPI REST endpoint, coverage semantics, DEF-008/028 & workspace tests
├── benchmarks/                                 # Phase 3 synthetic benchmark suite
├── fixtures/                                   # Synthetic dataset & mask generators
├── ingestion/                                  # NOAA OISST, ARGO, RAMA, cache security & temp lifecycle tests
├── integration/                                # Authenticated E2E, Impl 05 end-to-end platform, & real NOAA integration
├── orchestration/                              # Runner, persistence, provenance, isolation, DEF-042, & Impl 1–3 engines
├── preprocessing/                              # Geometry, masks, missingness, spatial & temporal aggregation tests
├── regression/                                 # Harmonic QR solver, scientific validity & seasonal sieve bootstrap tests
├── representation/                             # Canonicalization, coarsening, spherical areas & generator invariants
├── security/                                   # Authentication matrix, tenant isolation & adversarial quality gate
└── test_*.py                                   # Root P0/P1 remediation, audit regression & stability report suites
```

---

## 3. Mandatory Verification Commands

Before completing any task or opening a pull request, the full verification battery must be executed:

```powershell
# 1. Run backend pytest suite (~812 items across 94 modules; external basetemp keeps workspace clean)
.\.venv\Scripts\python.exe -m pytest tests/ --basetemp="$env:TEMP\oceanx_pytest"

# 2. Run isolated coverage semantics suite
.\.venv\Scripts\python.exe -m pytest tests/api/test_coverage_semantics.py -v --basetemp="$env:TEMP\oceanx_pytest"

# 3. Run frontend linter (oxlint)
npm --prefix frontend run lint

# 4. Run frontend TypeScript compiler check
powershell -Command "Set-Location frontend; npx tsc -b; Set-Location .."

# 5. Run frontend production build (vite)
npm --prefix frontend run build
```

---

## 4. Guidelines for Writing New Regression Tests

1. **Test Production Modules Directly:** Always import the actual production class or function (e.g. `DatasetService`, `HarmonicRegression`, `MovingBlockBootstrap`). Never recreate the business logic inside the test.
2. **Deterministic Inputs & Seeds:** Use fixed random seeds (`np.random.default_rng(seed=42)`) or static fixtures so tests run deterministically across all environments.
3. **Assert Physical / Mathematical Invariants:**
   - Assert standard error positivity: $\text{SE} > 0$.
   - Assert $R^2$ bounds: $0.0 \le R^2 \le 1.0$.
   - Assert area conservation: Total coarsened ocean area must equal fine-grid ocean area within $0.01\%$.
   - Assert condition numbers: $\kappa(X) < 10^{12}$.
4. **Test Edge Cases & Boundary Values:** Every statistical or data service test must include cases for:
   - Zero observations / empty arrays.
   - All observations missing (`NaN`).
   - Observations right on the threshold (e.g. $\Delta\beta = \pm 0.010^\circ\text{C/yr}$).
   - Boundary dates (e.g. leap day `2024-02-29`).
