# OceanX V2 — Engineering Contribution & Code Review Guide

**Document ID:** `DOC-PROJ-CONTRIBUTION`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE**  
**Audience:** Human Contributors, Teammates, and AI Collaborators  

---

## 1. Introduction

This guide outlines the practical, step-by-step workflow for contributing to the OceanX repository. Whether implementing a bug fix, adding an analytical capability, or conducting an independent audit, all contributors must follow these disciplined procedures.

---

## 2. Development Setup & Environment Bootstrap

### 2.1 Backend Environment Setup (Python)
1. Ensure Python 3.12+ is installed (3.13 recommended).
2. Activate the virtual environment:
   ```powershell
   .venv\Scripts\Activate.ps1
   ```
3. Install dependencies in editable mode:
   ```powershell
   python -m pip install -e .
   ```
4. Verify backend test execution:
   ```powershell
   python -m pytest tests/ -q
   ```

### 2.2 Frontend Environment Setup (Node.js & React)
1. Ensure Node.js 20+ is installed (Node v24.13.0 recommended).
2. Install frontend dependencies:
   ```powershell
   cd frontend
   npm install
   cd ..
   ```
3. Verify frontend linting and typechecking:
   ```powershell
   npm --prefix frontend run lint
   powershell -Command "Set-Location frontend; npx tsc -b; Set-Location .."
   ```

---

## 3. Branching & Isolation Strategy

1. **Feature Branches:** Create a dedicated branch for each authorized task from `main`:
   - `fix/<task-id>-<short-description>` (e.g. `fix/task-p2-01-bootstrap-nans`)
   - `feature/<task-id>-<short-description>` (e.g. `feature/task-p6-01-noaa-ingestion`)
   - `docs/<task-id>-<short-description>` (e.g. `docs/task-gov-01-project-governance`)
2. **Git Worktrees for Parallel Work:** When working in parallel, use Git worktrees to maintain independent working copies without file collision:
   ```powershell
   git worktree add ../oceanx-worktree-p2 -b fix/task-p2-01-bootstrap-nans
   ```

---

## 4. The 6-Step Implementation Cycle

```mermaid
flowchart LR
    S1["1. Branch & Test Baseline"] --> S2["2. TDD: Write Failing Test"]
    S2 --> S3["3. Implement Minimal Fix"]
    S3 --> S4["4. Run Local Quality Gates"]
    S4 --> S5["5. Document & Update Handoff"]
    S5 --> S6["6. Request Review / Sign-off"]
```

### Step 1: Establish Local Test Baseline
Run the target test suite before making any code modifications to confirm clean baseline behavior.

### Step 2: Test-Driven Development (TDD)
Write a failing test in the appropriate `tests/` directory capturing the bug or feature requirement before modifying production code.

### Step 3: Implement Minimal, Robust Code
Implement the authorized change in production code. Respect type safety, condition numbers, non-imputation, and parameter invariants.

### Step 4: Run Complete Quality Gates
Every contribution must execute and pass the following commands cleanly:
```powershell
# 1. Target test suite
.venv\Scripts\python -m pytest <path_to_specific_test> -v

# 2. Full backend regression test suite
.venv\Scripts\python -m pytest tests/

# 3. Frontend linting
npm --prefix frontend run lint

# 4. Frontend typecheck
powershell -Command "Set-Location frontend; npx tsc -b; Set-Location .."

# 5. Frontend production build
npm --prefix frontend run build
```

### Step 5: Update Documentation
If your change affects documented behavior, update the relevant document (`README.md`, `docs/project/`, or `docs/operations/`). Do not create separate handoff or status files.

### Step 6: Request Independent Review
Submit your changes for peer review or AI independent audit. Never self-approve phase gates.

---

## 5. Code Review & Verification Checklist

Reviewers must inspect submissions against this checklist before granting approval:

- [ ] **Scientific Integrity:** Does the code avoid zero-filling or synthetic data bypasses?
- [ ] **Mathematical Defensibility:** Are regressions solved via QR decomposition? Are condition numbers checked?
- [ ] **Single Mathematical Authority:** Are statistical computations strictly confined to Python?
- [ ] **Type Annotations:** Are 100% of Python functions and TypeScript interfaces strictly typed?
- [ ] **Security:** Are SQL queries parameterized? Are file paths sanitized against directory traversal?
- [ ] **Test Authenticity:** Do tests exercise production modules directly without mocking the math?
- [ ] **Documentation Alignment:** Do schema and API changes match documentation in `docs/`?
- [ ] **No Regression:** Did all 259 backend tests and frontend production builds pass cleanly?
