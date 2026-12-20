# HAC Inference — Source Audit

**Source file:** `oceanx/oceanx_engine/analysis/hac.py`  
**Audit date:** 2026-12-19

---

## Kernel

Bartlett (Newey-West) kernel. Weight for lag j at bandwidth m:
```
w(j, m) = 1 - j / (m + 1)
```
Guarantees positive semi-definiteness.

**Code quote (lines 122-127):**
```python
Omega = scores.T @ scores
for j in range(1, bandwidth + 1):
    weight = 1.0 - (float(j) / (float(bandwidth) + 1.0))
    Gamma_j = scores[j:].T @ scores[:-j]
    Omega += weight * (Gamma_j + Gamma_j.T)
```

---

## Bandwidth selection rule (daily cadence)

```
m = min(max(round(4 × (N/100)^(2/9)), 7), floor(N/4))
```

For N=1826:
- base_factor = (1826/100)^(2/9) = 1826^(0.2222) ≈ 2.044
- m_formula = round(4 × 2.044) = round(8.176) = 8
- floor: max(8, 7) = 8
- ceiling: floor(1826/4) = 456
- **m = 8**  ✓ matches evidence

**Code quote (lines 63-68):**
```python
if "daily" in cadence_lower or "day" in cadence_lower:
    m_formula = int(round(4.0 * base_factor))
    m = min(max(m_formula, 7), max_allowable)
```

Floor of 7 is documented as "ocean decorrelation floor" for synoptic timescales. No external citation for this specific value.

---

## Finite-sample correction

```
q = N / (N - K)
```
Applied by default (`small_sample_correction=True`). Reference: MacKinnon & White (1985).

For N=1826, K=4 (Model A): q = 1826/1822 = 1.00220 (negligible at this sample size).

---

## Standard error and test statistic

Sandwich estimator:
```
V_HAC = (X'X)^{-1} Ω̂ (X'X)^{-1} × q
```
Computed via QR inversion for numerical stability (never forms X'X directly).

SE for trend = sqrt(V_HAC[1,1])

**Test statistic:** Student-t, NOT normal (Z):
```python
t_stat = trend_val / trend_se
p_val = float(2.0 * stats.t.sf(abs(t_stat), df=df_eff))
```
where df_eff = N - K.

For N=1826, K=4: df = 1822.

**Critical values** also use t-distribution:
```python
t_crit_90 = float(stats.t.ppf(0.95, df=df_eff))   # 90% CI (alpha=0.05 one-sided)
t_crit_95 = float(stats.t.ppf(0.975, df=df_eff))  # 95% CI
```

At df=1822, t-critical values are virtually identical to z-critical values (t₀.₉₅ ≈ 1.6459, z₀.₉₅ = 1.6449).

---

## HAC bandwidth sensitivity results (from docs/evidence/trend_robustness/results.json)

**Model A** (annual cycle, baseline):

| Bandwidth (lags) | HAC SE (°C/yr) | 95% CI lower | 95% CI upper | p-value |
|---|---|---|---|---|
| 8 (default) | 0.025396 | 0.030929 | 0.130548 | 0.001502 |
| 30 | 0.043511 | -0.004599 | 0.166076 | 0.063677 |
| 60 | 0.052074 | -0.021393 | 0.182869 | 0.121206 |
| 90 | 0.050976 | -0.019240 | 0.180717 | 0.113404 |

Trend = 0.08073837867953954 °C/year at all bandwidths (trend estimate does not change with bandwidth; only SE changes).

**Model B** (annual + semiannual, experimental):

| Bandwidth (lags) | HAC SE (°C/yr) | p-value |
|---|---|---|
| 8 | 0.013142 | 0.000013 |
| 30 | 0.020360 | 0.004816 |
| 60 | 0.023537 | 0.014718 |
| 90 | 0.025561 | 0.024679 |

Model B trend (0.0575 °C/yr) is statistically significant at all tested bandwidths — unlike Model A.

---

## Residual autocorrelation (from docs/evidence/trend_robustness/results.json)

**Model A residuals:**

| Lag | Autocorrelation |
|---|---|
| 1 | 0.9934 |
| 8 | 0.8731 |
| 30 | 0.3920 |
| 60 | -0.2743 |
| 90 | -0.5580 |

Lag-1 autocorrelation of 0.993 is exceptionally high for de-trended daily SST. This is the primary reason broader bandwidths (30, 60, 90 lags) produce larger SE and push p > 0.05.

**Model B residuals:** lag-1 = 0.981, substantially reduced but still high.

---

## Reviewer issue: "Z vs t" in Equation 2

The paper refers to Z in some places and t in others. The actual code uses `stats.t.sf(abs(t_stat), df=df_eff)` — a Student-t distribution with df = N-K = 1822. At this sample size, t and Z are numerically identical to 3 decimal places. The paper should specify Student-t with df = N-K = 1822 (or note that this is indistinguishable from Z at this sample size).

**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE
