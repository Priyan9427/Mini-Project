# SDR-010: Seasonally-Standardized Moving Block Bootstrap (SS-MBB)

**Document ID:** `SDR-010`  
**Date:** 2026-11-21  
**Category:** Statistical Inference / Cross-Cadence Uncertainty Quantification  
**Status:** **PROPOSED / EXPERIMENTAL RESEARCH ONLY — NOT APPROVED FOR PRODUCTION**  
**Precedence:** Subordinate to SDR-006 (PROT Margin), SDR-008 (RSI Option A), and Phase 2.1 Audit Rule 9 (Method A Fallback).

---

## 1. Context & Motivation

In cross-cadence temporal comparisons between daily observations (`REP_0`) and aggregated representations (`REP_1` weekly, `REP_2` monthly), standard Moving Block Bootstrap (Method B) assumes that drawing contiguous blocks of length $b$ uniformly at random from the 5-year record preserves the variance of trend differences $\Delta\hat{\beta} = \hat{\beta}_{\text{alt}} - \hat{\beta}_0$.

However, when ocean surface temperatures exhibit seasonal heteroscedasticity ($\sigma(t) = \sigma_0 + A_{\text{var}} \cos(2\pi t)$), the difference operator weights $d_w(t) = w_w(t) - w_0(t)$ are not uniformly distributed throughout the year. Because calendar weeks do not align evenly with calendar years (1826 days across 5 years with partial boundary weeks), $d_w(t)^2$ is concentrated at record boundaries (January 1 and December 31), where variance is over 500 times higher than in mid-summer.

Standard MBB scrambles blocks uniformly from all seasons into boundary positions, replacing the true boundary variance $\sigma_{\text{winter}}^2$ with the annual average variance $\bar{\sigma}^2$. This attenuates the estimated difference standard error by:
$$\text{Attenuation Factor} \approx \sqrt{\frac{\sigma^2(\text{boundary})}{\bar{\sigma}^2}}$$
Under sinusoidal heteroscedasticity with $\sigma \in [0.20, 0.60]$ ($\bar{\sigma}^2 = 0.18$, $\sigma_{\text{winter}}^2 = 0.36$), standard MBB underestimates standard error by $\approx 31\%$, dropping 90% confidence interval coverage to $74.6\%$.

---

## 2. Mathematical Specification of Seasonally-Standardized MBB

Seasonally-Standardized Moving Block Bootstrap (SS-MBB) corrects boundary variance attenuation by decomposing residuals into a stationary standardized component and a deterministic seasonal scale:

### Step 1: Seasonal Variance Model Estimation
Given daily OLS residuals $\hat{e}(t) = y(t) - X_d \hat{\beta}$, fit a low-order harmonic regression model to squared residuals:
$$\hat{\sigma}^2(t) = \max\left(\epsilon_{\text{floor}}, \, \hat{\gamma}_0 + \sum_{j=1}^H \left[\hat{\gamma}_{1,j} \cos\left(2\pi j \frac{t}{365.25}\right) + \hat{\gamma}_{2,j} \sin\left(2\pi j \frac{t}{365.25}\right)\right]\right)$$
where $H \in \{1, 2\}$ is the harmonic order and $\epsilon_{\text{floor}} = 0.01^\circ\text{C}^2$ ensures strict positive definiteness.

### Step 2: Residual Standardization
Standardize daily residuals to unit variance:
$$\tilde{e}(t) = \frac{\hat{e}(t)}{\hat{\sigma}(t)}$$
Because deterministic scale modulation is removed, $\tilde{e}(t)$ forms an approximately second-order stationary time series whose autocorrelation structure is invariant to calendar season.

### Step 3: Block Resampling on Standardized Residuals
Construct contiguous moving blocks from standardized residuals $\tilde{e}(t)$ of length $b$ (e.g., $b = 79$ days). For each bootstrap replication $b \in \{1, \dots, B\}$, draw $K = \lceil N/b \rceil$ blocks uniformly from the standardized pool:
$$\tilde{e}^{*(b)} = [\tilde{B}_{i_1}, \tilde{B}_{i_2}, \dots, \tilde{B}_{i_K}]_{1:N}$$

### Step 4: Calendar-Aligned Variance Rescaling
Rescale resampled standardized residuals back to the calendar date's expected variance:
$$e^{*(b)}(t) = \tilde{e}^{*(b)}(t) \cdot \hat{\sigma}(t)$$
Multiply by the difference operator to compute bootstrap trend differences:
$$\Delta\beta^{*(b)} = e^{*(b)} \cdot d_{\text{op}}$$
Compute the bootstrap standard error as $\widehat{\text{SE}}_{\text{SS-MBB}} = \text{std}(\Delta\beta^{*(1:B)}, \text{ddof}=1)$.

---

## 3. Empirical Validation Across 12 Regimes

Validation across 12 synthetic profiles ($M = 500$ realizations, $B = 300$ replications) demonstrates:

| Profile ID | Profile Name / Regimes | Std MBB SE Bias | Std MBB 90% Cover(t) | SS-MBB SE Bias | SS-MBB 90% Cover(t) | SS-MBB Clip Freq |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **P01** | Baseline Sinusoid $[0.20, 0.60]$, $\phi=0.5$ | $-31.0\%$ | $74.6\%$ | $+1.2\%$ | **92.4%** | $10.0\%$ |
| **P02** | Phase Shift $90^\circ$ (Spring Peak) | $+1.3\%$ | $91.8\%$ | $+10.9\%$ | **93.4%** | $10.6\%$ |
| **P03** | Extreme Amplitude $[0.10, 0.80]$ (64x Var) | $-36.9\%$ | $71.2\%$ | $-0.4\%$ | **92.0%** | $100.0\%$ |
| **P04** | Mild Heteroscedasticity $[0.27, 0.43]$ | $-20.5\%$ | $82.2\%$ | $-4.5\%$ | **89.2%** | $0.0\%$ |
| **P05** | Semi-Annual Bimodal ($4\pi t$, $H=2$) | $-26.7\%$ | $79.8\%$ | $-4.1\%$ | **90.6%** | $0.0\%$ |
| **P06** | Asymmetric Step Function | $-32.7\%$ | $74.0\%$ | $+21.2\%$ | **96.2%** | $100.0\%$ |
| **P07** | White Noise Errors ($\phi=0.0$) | $-25.7\%$ | $81.0\%$ | $+7.8\%$ | **92.8%** | $5.6\%$ |
| **P08** | Strong Autocorrelation ($\phi=0.85$) | $-32.5\%$ | $75.8\%$ | $+1.0\%$ | **93.6%** | $28.2\%$ |
| **P09** | Short Block Length ($b=30\text{ d}$) | $-31.6\%$ | $74.0\%$ | $-0.6\%$ | **90.0%** | $8.8\%$ |
| **P10** | Long Block Length ($b=150\text{ d}$) | $-28.7\%$ | $78.6\%$ | $+5.1\%$ | **93.8%** | $10.8\%$ |
| **P11** | 15% Clustered Missing Observations | $+11.5\%$ | **92.6%** | $+12.1\%$ | **93.0%** | $14.4\%$ |
| **P12** | 15% Fragmented Bernoulli Gaps | N/A | **0.0% (Fail-Closed)** | N/A | **0.0% (Fail-Closed)** | N/A |

---

## 4. Scientifically Established Limitations & Applicability Boundaries

1. **Non-Smooth / Step-Function Geometry (P06):**
   When seasonal variance is sharp or asymmetric (e.g. abrupt onset of winter monsoon storms), low-order Fourier models exhibit Gibbs phenomenon oscillations that undershoot zero, triggering $100\%$ clipping and inflating variance by $+21.2\%$ (excessively conservative).
2. **Extreme Variance Ratios (P03):**
   When minimum variance approaches zero ($\sigma_{\min} = 0.10$), Fourier fitting on noisy squared residuals frequently predicts negative variance, causing $100\%$ clipping on the lower variance boundary.
3. **High Autocorrelation ($\phi \ge 0.85$, P08):**
   Strong serial correlation distorts OLS residual variance estimation, causing increased clipping frequency ($28.2\%$).
4. **Severe Observation Fragmentation (P12):**
   Under high-frequency unclustered data dropouts, contiguous observation segments shrink below the required block length $b$. In accordance with Clause 7, block pooling fails closed.

---

## 5. Governance Ruling & Production Status

- **Status:** **PROPOSED / EXPERIMENTAL RESEARCH ONLY — NOT APPROVED FOR PRODUCTION.**
- **Production Routing:** Production default `se_choice="auto"` in `oceanx/oceanx_engine/analysis/paired.py` MUST CONTINUE utilizing **Method A** (`independent_se_diff`) under Phase 2.1 Audit Rule 9.
- **Contract Boundary:** SS-MBB is strictly quarantined to research scripts (`scripts/validate_seasonal_standardized_mbb.py`). It is NOT integrated into the production default path.
- **Ratification Gate:** Requires formal empirical validation against real 43-year NOAA AVHRR OISST physical archives and peer review before consideration for operational deployment.
