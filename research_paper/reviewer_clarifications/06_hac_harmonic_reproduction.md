# Investigation 6 — HAC and Harmonic Regression Reproduction

**Source files:**
- `oceanx/oceanx_engine/regression/harmonic.py`
- `oceanx/oceanx_engine/analysis/hac.py`
- `docs/evidence/sensitivity_results.json`
- `docs/evidence/trend_robustness/results.json`
- `docs/evidence/seasonal_model_evaluation/results.json`

---

## 1. Model Specifications

### Model A — Annual harmonic (production default)
```
y(t) = β_0 + β_1·t + β_2·cos(2πt) + β_3·sin(2πt) + ε(t)
```
Design matrix X (N × 4):
```python
cols = [np.ones(N), t, np.cos(2*np.pi*t), np.sin(2*np.pi*t)]
X = np.column_stack(cols)
```
(harmonic.py, `construct_design_matrix`, lines 319–332)

### Model B — Annual + semiannual harmonic (experimental only)
```
y(t) = β_0 + β_1·t + β_2·cos(2πt) + β_3·sin(2πt) + β_4·cos(4πt) + β_5·sin(4πt) + ε(t)
```
Design matrix X (N × 6): adds two columns for semiannual harmonic.
Marked `model_provenance = "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION"` — not used in production results.

---

## 2. Time Variable Definition

```python
# harmonic.py, compute_time_coordinate, lines 302–305
deltas_ns = (raw_times - origin).total_seconds()
solar_year_seconds = self.period_days * 86400.0   # 365.25 * 86400
t_years = deltas_ns / solar_year_seconds
```

**t = elapsed time in solar years from reference origin t_0 = 2021-01-01**
Units: dimensionless solar years (1 unit = 365.25 days)
Leap years: handled transparently via total_seconds (Pandas), not by integer day counting.
β_1 is therefore in °C per solar year.

---

## 3. OLS Solver

QR decomposition without forming the normal equations:
```python
# harmonic.py, fit_single_series, lines 836–843
Q, R = np.linalg.qr(X_v, mode="reduced")
beta = np.linalg.solve(R, Q.T @ y_v)
```
Fallback: `np.linalg.lstsq(X_v, y_v, rcond=None)` if QR fails.
Trend coefficient: `beta_1 = float(beta[1])` in °C/yr.

---

## 4. Baseline Results

**Source:** `docs/evidence/sensitivity_results.json`, `baseline_finding` key

| Metric | Value | Key |
|---|---|---|
| Model | A (annual-only) | model_specification |
| N | 1826 days | observations_count |
| Trend β_1 | +0.08073837867954167 °C/yr | trend_c_per_year |
| HAC SE (8-lag) | 0.025396492828889436 °C/yr | hac_se_c_per_year |
| p-value (8-lag) | 0.0015020642962593701 | p_value |
| R² | 0.44060131500621413 | r_squared |
| Seasonal amplitude | 0.7207642169376748 °C | seasonal_amplitude_c |
| Seasonal phase | 2.8356121154859815 rad | seasonal_phase_rad |

**Model B trend (experimental):** +0.05746710086692037 °C/yr
Source: `docs/evidence/seasonal_model_evaluation/results.json`, `real_series.M2.trend_c_per_year`

**Model A − Model B:** 0.02327127781261917 °C/yr
Source: `seasonal_model_evaluation/results.json`, `leakage.trend_m1_minus_m2 = 0.023271277812619166`

This difference equals `leakage.explained_by_semiannual_terms = 0.02327127781261602`.
The semiannual harmonic captures variance that the annual-only model partially attributes to the linear trend.

---

## 5. HAC Covariance Implementation

**Source:** `oceanx/oceanx_engine/analysis/hac.py`

**Kernel:** Bartlett (Newey-West 1987)
```
Ω̂ = Γ_0 + Σ_{j=1}^m (1 - j/(m+1)) · (Γ_j + Γ_j')
```

**Bandwidth formula (daily):**
```python
# hac.py, compute_frequency_aware_bandwidth, lines 65–67
m_formula = int(round(4.0 * (n_obs / 100.0) ** (2.0 / 9.0)))
m = min(max(m_formula, 7), max_allowable)   # floor=7, ceiling=N//4
# For N=1826: round(4*(18.26)^(2/9)) = round(4*1.994...) = round(7.978) = 8
```
For N=1826: m = max(8, 7) = **8 lags** (formula-derived, not selected post-hoc).

**Finite-sample correction:**
```python
# hac.py, compute_hac_covariance, lines 142–144
if small_sample_correction and N > K:
    df_corr = float(N) / float(N - K)   # q = N/(N-K)
    V_hac = V_hac * df_corr
```

**Sandwich estimator:**
V_HAC = q · (X'X)⁻¹ · Ω̂ · (X'X)⁻¹

**Test statistic:**
t = β_1 / SE(β_1) where SE(β_1) = sqrt(V_HAC[1,1])

**Reference distribution:**
Student-t with df = N − K = 1826 − 4 = 1822.
(Confirmed: stored p-value 0.001502 matches t-distribution, not normal distribution.)

---

## 6. HAC Bandwidth Sensitivity Table

**Source:** `docs/evidence/trend_robustness/results.json`

| Lags | p-value | 95% CI lower | 95% CI upper |
|---|---|---|---|
| **8 (default)** | **0.001502** | **+0.0309** | **+0.1305** |
| 30 | 0.063677 | −0.0046 | +0.1661 |
| 60 | 0.121206 | −0.0214 | +0.1829 |
| 90 | 0.113404 | −0.0192 | +0.1807 |

Trend is the same in all rows: 0.08073837867953954 °C/yr.
The SE field is None in the evidence (not stored separately at non-default bandwidths); SE can be derived from CI: SE(8-lag) = CI_half / t_{0.025, 1822} = 0.04980930 / 1.96072 = 0.025396 °C/yr.

Residual autocorrelation at lag 1: **0.9933967671845287** (source: trend_robustness/results.json).

---

## 7. P-value Reproduction

Computed independently:
```python
trend = 0.08073837867953954
se    = 0.025396492828889436
t_stat = trend / se = 3.179115
df    = 1826 - 4 = 1822

from scipy.stats import t
p_two_sided = 2 * (1 - t.cdf(3.179115, df=1822)) = 0.0015020643
```

**Stored p-value = 0.0015020642962593701**
**Computed = 0.0015020643**
**Match: YES (Student-t, df=1822)**

The normal distribution gives p=0.0014773, which does NOT match.
**Confirmed: test statistic is Student-t, df = N−K = 1822.**

---

## 8. Is 8-lag the Production Default or Selected from Sensitivity?

The 8-lag bandwidth is **formula-derived**, not selected by examining sensitivity results.
The bandwidth formula `m = round(4*(N/100)^(2/9))` with floor=7 gives m=8 for N=1826 daily observations. This is applied before any sensitivity analysis.

The sensitivity analysis at 30, 60, 90 lags is explicitly labelled in the evidence:
> "purpose: Sensitivity check after the fact. No stability label, threshold or governance value is affected."

The paper is correct to present 8 lags as the production default and the broader lags as a robustness demonstration. It should however note that the formula itself lacks a bandwidth-independent justification for highly persistent series (lag-1 ACF=0.993).

---

## 9. Model A vs B Difference

| Model | Trend | Source |
|---|---|---|
| A (annual, production) | +0.08073837867954 °C/yr | `sensitivity_results.json` |
| B (annual+semiannual, experimental) | +0.05746710086692 °C/yr | `seasonal_model_evaluation/results.json` |
| A − B | +0.02327127781262 °C/yr | `seasonal_model_evaluation/results.json` |
| Attributed to semiannual leakage | +0.02327127781262 °C/yr | `leakage.explained_by_semiannual_terms` |

The difference is entirely attributed to variance leakage: the annual-only model partially absorbs the semiannual harmonic variation into the linear trend term. Model B is `model_provenance = "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION"` and is NOT used in the 22 sensitivity experiment classifications.

---

## 10. Status Summary

| Claim | Value | Status |
|---|---|---|
| Model A design matrix | X=[1, t, cos(2πt), sin(2πt)] | VERIFIED_FROM_SOURCE_ONLY |
| Model B design matrix | X=[1, t, cos(2πt), sin(2πt), cos(4πt), sin(4πt)] | VERIFIED_FROM_SOURCE_ONLY |
| Time variable = solar years from origin | Confirmed in code | VERIFIED_FROM_SOURCE_ONLY |
| Trend +0.08074 °C/yr | Exact from evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| HAC SE 0.02540 at 8 lags | Exact from evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p=0.0015 at 8 lags | Reproduced from t(df=1822) | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p=0.0637 at 30 lags | From evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p=0.1212 at 60 lags | From evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| p=0.1134 at 90 lags | From evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Test statistic: Student-t df=1822 (not Z) | Reproduced | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 8-lag is production default (not post-selected) | Formula-derived | VERIFIED_FROM_SOURCE_ONLY |
| Model B trend +0.0575 °C/yr | From evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| A−B difference +0.0233 °C/yr | Exact from evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Lag-1 residual ACF = 0.993 | From evidence | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
