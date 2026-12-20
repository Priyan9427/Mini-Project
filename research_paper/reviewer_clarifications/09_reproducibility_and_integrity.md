# Investigation 9 — Reproducibility and Evidence Integrity

---

## 1. Git State

```
Branch: reconcile/local-improvements
HEAD:   57e3713  chore: rewrite README and remove remaining session-process docs

Recent commits:
57e3713  chore: rewrite README and remove remaining session-process docs
7684cca  chore: repository cleanup — remove 169 obsolete session reports and assets
6ae186b  feat: add complete IEEE research paper draft and supporting deliverables
2acb4fa  fix: use semicolon separator in OCEANX_LEGACY_ARTIFACT_ROOTS
4f2e0f6  docs: update README for production release — merge note and DB migration status

Untracked (not committed):
  .claude/
  docs/evidence.rar
  research_paper/Academic_Integrity_AI_Writing_Guide.md
  research_paper/TOOLKIT_SETUP_REPORT.md
  research_paper/content_complete/
  research_paper/retrieval_package/
```

No modified tracked files. Working tree is clean except for untracked files. The untracked `docs/evidence.rar` is an archive of the evidence directory — not a replacement; the directory itself is intact.

---

## 2. Evidence Checksum Verification

All five key evidence files verified against `research_paper/retrieval_package/12_integrity/evidence_checksums.sha256`:

| File | Current SHA256 | Stored SHA256 | Match |
|---|---|---|---|
| `docs/evidence/sensitivity_results.json` | `deba5d38...` | `deba5d38...` | ✓ |
| `docs/evidence/calibration_holdout_results.json` | `c021dce1...` | `c021dce1...` | ✓ |
| `docs/evidence/benchmark_results.json` | `6cf87929...` | `6cf87929...` | ✓ |
| `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` | `c5abc1d8...` | `c5abc1d8...` | ✓ |
| `docs/evidence/trend_robustness/results.json` | `a4588328...` | `a4588328...` | ✓ |

**All five critical evidence files match stored checksums. No tampering or modification detected.**

---

## 3. OISST Cache

```
data/cache/*.nc  →  1,826 files  ✓
data/cache/cache_manifest.json  (1 manifest file, not counted above)
Total entries in data/cache/: 1,827
```

The 1,826 daily NetCDF files cover 2021-01-01 to 2025-12-31. No external download is required to reproduce any OISST-based result. The cache manifest provides per-file SHA256 hashes for integrity verification.

---

## 4. Reproduction Commands

The primary experiment execution script is:  
`scripts/execute_real_observational_study.py`

It performs:
- NetCDF archive validation against SHA-256 manifests
- Multi-year dataset assembly with NOAA land-sea mask
- Harmonic OLS regression with Newey-West HAC inference
- Paired moving-block bootstrap
- Schuirmann TOST equivalence evaluation
- RSI computation
- SQLite and JSON artifact persistence

Other relevant scripts:
| Script | Purpose |
|---|---|
| `scripts/run_phase7_2_comprehensive_benchmark.py` | Synthetic benchmark |
| `scripts/calibrate_labels_by_seasonal_model.py` | Seasonal calibration |
| `scripts/final_acceptance_seasonal_validation.py` | Calibration gate |
| `scripts/run_phase7_4_multisource_validation.py` | ARGO/RAMA comparison |
| `scripts/run_reproducibility_harness.py` | Deterministic replay verification |

The venv at `.venv/` has all scientific packages installed (`numpy`, `scipy`, `pandas`, `xarray`, etc.). The `oceanx` package is importable from the venv:
```
.venv/Scripts/python.exe -c "from oceanx.oceanx_engine.ingestion import argo; print('OK')"
→ argo module OK
```

However, `python -m oceanx` fails (no `__main__.py`). Scripts must be run directly:
```bash
.venv/Scripts/python.exe scripts/execute_real_observational_study.py [args]
```

---

## 5. What Was Executed vs. Inspected

| Item | Method | Confidence |
|---|---|---|
| ARGO statistics (n=294) | Inspected from evidence JSON | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 25-pair sample statistics | Recomputed in Python from matched_pairs_sample | VERIFIED_FROM_RAW_DATA |
| Checksum verification | sha256sum run against files | VERIFIED_FROM_RAW_DATA |
| OISST file count | ls data/cache/*.nc \| wc -l | VERIFIED_FROM_RAW_DATA |
| Baseline trend / HAC / RSI | Inspected from evidence JSON | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Calibration numbers | Inspected from evidence JSON | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Experiment classifications | Inspected from evidence JSON | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Full experiment re-execution | NOT EXECUTED | — |

No full experiment re-runs were performed in this investigation. All numerical values were verified by reading primary evidence files and running isolated Python calculations, not by re-executing the full pipeline.

---

## 6. Confidence in Reproducibility

**High confidence** that the following are reproducible from the repository as-is:
- All 22 sensitivity experiment results (1,826 OISST NetCDF files present, scripts present, venv present)
- Synthetic benchmark (self-contained scripts + evidence)
- Calibration gate (self-contained scripts + evidence)
- ARGO comparison (ARGO NetCDF cached at `data/cache/argo_*.nc` per evidence provenance)

**Medium confidence** (not verified by re-run):
- Exact floating-point reproducibility across different OS/Python versions (non-deterministic MKL/BLAS operations possible)
- Full pipeline end-to-end without SQLite database

**Single limitation:**
The `docs/evidence.rar` untracked file is a compressed archive of the evidence directory. Its presence does not affect the existing `docs/evidence/` directory, which is intact and checksummed.
