# OceanX Reproducibility Instructions
*Commands and environment requirements to reproduce all paper results.*

## Prerequisites

- Python ≥3.12 with virtual environment (see `requirements.txt`)
- Node.js 24.x (frontend only)
- NOAA OISST v2.1 cache: 1,826 files in `data/cache/` (104.5 MB)
  - Fingerprint: `2c5a22ea272ab173d379146c3d6b072f4f60d75bd873ef8ebb6bf85db4a3fa51`
  - Download: `python scripts/ingest_oisst_multiyear.py --start-date 2021-01-01 --end-date 2025-12-31`
- Land-sea mask: `data/ancillary/lsmask.oisst.nc` (tracked in git)

## Setup

```bash
cd C:\Users\admin\Desktop\Mini-Project-reconciliation
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install --require-hashes -r requirements.txt
pip install --no-deps -e .
```

## Reproduce baseline trend and HAC bandwidth sensitivity

```bash
# From repo root with OISST cache in data/cache/
OCEANX_DEV_MODE=1 python scripts/run_phase7_3_multidimensional_evaluation.py
# Output: docs/evidence/sensitivity_results.json
# Expected: trend=+0.08074, 3 STABLE, 18 INCONCLUSIVE, RSI=0.5996
```

```bash
# HAC bandwidth sensitivity (trend_robustness results)
OCEANX_DEV_MODE=1 python scripts/evaluate_seasonal_model.py
# Output: docs/evidence/trend_robustness/results.json
# Expected: p=0.0015 at m=8, p=0.0637 at m=30
```

## Reproduce margin sensitivity

```bash
OCEANX_DEV_MODE=1 python scripts/sweep_equivalence_margin.py
# Output: docs/evidence/margin_sensitivity/results.json
# Expected: labels unchanged at PROT=0.001 through 0.020
```

## Reproduce synthetic benchmark

```bash
OCEANX_DEV_MODE=1 python scripts/run_phase7_2_comprehensive_benchmark.py
# Output: docs/evidence/benchmark_results.json
# Expected: 1,400 evaluations, TP=652, TN=520, FP=29, FN=3, INC=196
# Note: B=200, seed-controlled, deterministic
```

## Reproduce calibration holdout

```bash
# Note: This takes ~3 hours (B=4,999 × 88,000 total trials)
OCEANX_DEV_MODE=1 python scripts/final_acceptance_seasonal_validation.py
# Output: docs/evidence/calibration_holdout_results.json
# Expected: MA(1) theta=+0.40: 60/3982 = 1.507%, CALIBRATION_NOT_ACCEPTED
```

## Reproduce figures

```bash
# Requires matplotlib in system Python (pip install matplotlib)
cd research_paper/final/figures
python fig1_architecture.py
python fig2_sensitivity_results.py
python fig3_hac_bandwidth.py
python fig4_calibration.py
python fig5_benchmark.py
```

## Compile PDF

```bash
# LaTeX (if available):
cd research_paper/final
pdflatex OceanX_IEEE_Paper.tex
bibtex OceanX_IEEE_Paper
pdflatex OceanX_IEEE_Paper.tex
pdflatex OceanX_IEEE_Paper.tex

# ReportLab fallback (always available):
python generate_pdf.py
```

## Verify evidence checksums

```bash
# Confirm sensitivity_results.json archive fingerprint
OCEANX_DEV_MODE=1 python -c "
import json, hashlib, pathlib
sr = json.loads(pathlib.Path('docs/evidence/sensitivity_results.json').read_text())
fp = sr['metadata']['archive_audit']['archive_fingerprint']
print('Archive fingerprint:', fp)
# Expected: 2c5a22ea272ab173d379146c3d6b072f4f60d75bd873ef8ebb6bf85db4a3fa51
"
```

## Key random seeds

- Global experiment seed: `42` (PCG64)
- Per-representation seed: `SHA256(f"{global_seed}:{rep_id}")` truncated to int64
- Calibration holdout seed: `20261125`
- Benchmark seed: controlled per scenario

## Software versions (key dependencies)

| Package | Version |
|---------|---------|
| numpy | 2.5.5 |
| scipy | 1.18.1 |
| pandas | 3.1.1 |
| xarray | 2026.9.0 |
| fastapi | 0.163.1 |
| netCDF4 | 1.7.5.1.post1 |

Full locked versions with hashes: `requirements.txt`
