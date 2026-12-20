# Harmonic Regression — Source Audit

**Source file:** `oceanx/oceanx_engine/regression/harmonic.py`  
**Audit date:** 2026-12-19

---

## Model specifications

### Model A (production default)
Design matrix X (N × 4):
```
X = [1,  t,  cos(2π·t),  sin(2π·t)]
```
where t is continuous time in **solar years** (365.25 days/year) relative to the first observation timestamp.

- β₀: baseline SST intercept (°C)
- β₁: linear trend rate (°C/year) ← this is the primary scientific output
- β₂: annual cosine coefficient (°C)
- β₃: annual sine coefficient (°C)

**Code quote (line 315-332):**
```python
cols = [
    np.ones(N, dtype=np.float64),
    t,
    np.cos(omega * t),
    np.sin(omega * t),
]
```
where `omega = 2.0 * np.pi`.

### Model B (experimental, NOT production default)
Design matrix X (N × 6):
```
X = [1,  t,  cos(2πt),  sin(2πt),  cos(4πt),  sin(4πt)]
```
Adds annual + semiannual harmonics. Marked as `EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION` in code.

**Code quote (line 327-331):**
```python
if spec == "model_b":
    cols.extend([
        np.cos(2.0 * omega * t),
        np.sin(2.0 * omega * t),
    ])
```

---

## OLS solver

QR decomposition primary, with lstsq fallback:
```python
Q, R = np.linalg.qr(X_v, mode="reduced")
beta = np.linalg.solve(R, Q.T @ y_v)
```
Never forms normal equations X'X. Condition number checked against MAX_CONDITION_NUMBER = 1e12.

---

## Amplitude and phase

```
A = sqrt(β₂² + β₃²)
θ = arctan2(β₃, β₂)   [radians, defined only when A ≥ 0.05°C operational cutoff]
```

---

## Baseline results (from docs/evidence/sensitivity_results.json and trend_robustness/results.json)

| Parameter | Value | Status |
|---|---|---|
| Baseline trend β₁ | 0.08073837867954167 °C/year | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| HAC SE (8-lag) | 0.025396492828889436 °C/year | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p-value (8-lag) | 0.0015020642962593701 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Annual amplitude | 0.7207642169376748 °C | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| R² | 0.44060131500621413 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| N (daily obs) | 1826 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |

### Model B baseline (from trend_robustness/results.json)
| Parameter | Value | Status |
|---|---|---|
| Trend β₁ | 0.05746710086692037 °C/year | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Annual amplitude | 0.7187301944974135 °C | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Semiannual amplitude | 0.6788815788546072 °C | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| R² | 0.8178014215305132 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |

**Note on Model B:** The ~0.023 °C/year downward correction (0.0807 → 0.0575) arises because the annual-only model (A) absorbs part of the semiannual cycle into the linear trend. The seasonal diagnostic is INCONCLUSIVE_HIGH_AUTOCORRELATION, so Model A remains the production default.

---

## Diagnostic notes

- Seasonal diagnostic uses null-imposed autoregressive sieve bootstrap (B=4999, seed=42).
- The diagnostic is INCONCLUSIVE_HIGH_AUTOCORRELATION for the Bay of Bengal series (lag-1 residual autocorrelation = 0.9934 for Model A, 0.9810 for Model B).
- enforce_scientific_validity = False in production runs (does not abort on failed diagnostics).
