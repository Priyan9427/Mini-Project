# OceanX V2 — Scientific & Statistical Methodology Specification

**Document ID:** `DOC-PROJ-SCIENTIFIC`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE SCIENTIFIC SPECIFICATION**  
**Governing Standard:** Physical Oceanography Standards (TEOS-10 / WGS84) & Econometric Time-Series Inference  

---

## 1. Domain Specification & Ancillary Geometry

### 1.1 Observational Dataset & Physical Conventions
- **Data Product:** NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) v2.1 AVHRR-only.
- **Physical Parameter:** Bulk Sea Surface Temperature ($T$, in °C) at approximately $0.2\text{ m}$ depth.
- **Target Spatial Domain (Bay of Bengal):**
  - Latitude: $5.0^\circ\text{N} \le \phi \le 15.0^\circ\text{N}$
  - Longitude: $80.0^\circ\text{E} \le \lambda \le 90.0^\circ\text{E}$
- **Coordinate Registration:**
  - Latitude cell centers: $\phi_j = 5.125^\circ\text{N}, 5.375^\circ\text{N}, \dots, 14.875^\circ\text{N}$ ($40$ cells, $\Delta\phi = 0.25^\circ$).
  - Longitude cell centers: $\lambda_i = 80.125^\circ\text{E}, 80.375^\circ\text{E}, \dots, 89.875^\circ\text{E}$ ($40$ cells, $\Delta\lambda = 0.25^\circ$).
  - Grid dimension: $40 \times 40 = 1,600$ total grid cells.
- **Official Land-Sea Mask:** NOAA `lsmask.oisst.nc` ($0.25^\circ$ global grid). A cell is admitted as ocean if and only if:
  $$M(\phi_j, \lambda_i) \ge 0.50$$
  In the Bay of Bengal domain, this yields exactly **1,517 admitted ocean cells** and **83 excluded land cells**.

---

### 1.2 Exact Spherical Quadrangle Area Integration
To prevent high-latitude distortion caused by flat Cartesian midpoints, grid cell areas are calculated using exact spherical quadrangle integration on the WGS84 authalic sphere:

#### Mathematical Formulation
$$A_i = \int_{\lambda_{w}}^{\lambda_{e}} \int_{\phi_{s}}^{\phi_{n}} R_E^2 \cos\phi \, d\phi \, d\lambda = R_E^2 \cdot \Delta\lambda_{\text{rad}} \cdot [\sin(\phi_{n}) - \sin(\phi_{s})]$$
where:
- $R_E = 6,371.0072\text{ km}$ (WGS84 authalic earth radius).
- $\phi_{s} = \phi_i - \frac{\Delta\phi}{2}$, $\phi_{n} = \phi_i + \frac{\Delta\phi}{2}$ (cell parallel boundaries in radians).
- $\Delta\lambda_{\text{rad}} = \Delta\lambda \times \frac{\pi}{180}$ (cell zonal width in radians).

#### Effective Ocean Area
$$A_{\text{eff}} = \sum_{i \in \text{Ocean}} A_i \cdot M_i = 1,152,651.66\text{ km}^2$$

---

## 2. Five Canonical Oceanographic Representations

OceanX tests five frozen representations derived strictly from the same underlying baseline observations:

| Representation ID | Time Res | Spatial Res | Aggregation / Coarsening Operator | Minimum Validity Criterion |
|---|---|---|---|---|
| **REP_0** (Baseline) | Daily | 0.25° (~27.8 km) | Native NOAA OISST observation | $M_i \ge 0.50$, valid SST observed |
| **REP_1** | Weekly | 0.25° | ISO calendar 7-day mean | $\ge 4$ valid days in 7-day window |
| **REP_2** | Monthly | 0.25° | Calendar month mean | $\ge 15$ valid days in calendar month |
| **REP_3** | Daily | 0.50° (~55.5 km) | $2 \times 2$ fine-cell block average | $\ge 50\%$ valid ocean area in block |
| **REP_4** | Daily | 1.00° (~111.0 km) | $4 \times 4$ fine-cell block average | $\ge 50\%$ valid ocean area in block |

### 2.1 Spatial Coarsening Operators (REP_3 & REP_4)
For a coarse cell $K$ comprising fine cells $\{c \in K\}$:
$$\bar{T}_K(t) = \frac{\sum_{c \in K} T_c(t) \cdot A_c \cdot M_c \cdot \mathbf{1}_{\{T_c(t) \in \mathbb{R}\}}}{\sum_{c \in K} A_c \cdot M_c \cdot \mathbf{1}_{\{T_c(t) \in \mathbb{R}\}}}$$
The coarse cell is retained if and only if the valid ocean area fraction exceeds $50\%$:
$$\frac{\sum_{c \in K} A_c \cdot M_c \cdot \mathbf{1}_{\{T_c(t) \in \mathbb{R}\}}}{\sum_{c \in K} A_c \cdot M_c} \ge 0.50$$
If this threshold is not met, $\bar{T}_K(t)$ is marked `NaN` (no artificial zero-filling).

---

## 3. Dynamic Valid Ocean Support Regional Aggregation

When aggregating over the entire Bay of Bengal regional domain, cells with missing observations (e.g. cloud obscuration during the summer monsoon) must not bias the regional average:

$$A_{\text{valid}}(t) = \sum_{i=1}^{1517} A_i \cdot \mathbf{1}_{\{T_i(t) \in \mathbb{R}\}}$$
$$f_{\text{valid}}(t) = \frac{A_{\text{valid}}(t)}{A_{\text{eff}}} \times 100$$
$$\bar{T}_{\text{regional}}(t) = \frac{1}{A_{\text{valid}}(t)} \sum_{i=1}^{1517} T_i(t) \cdot A_i \cdot \mathbf{1}_{\{T_i(t) \in \mathbb{R}\}}$$

---

## 4. Multi-Variate Harmonic Regression Model

### 4.1 Model Specification
To disentangle long-term secular warming from the dominant annual solar cycle, each representation's regional time series is modeled as:
$$y(t) = \beta_0 + \beta_1 t + \beta_2 \cos(\omega t) + \beta_3 \sin(\omega t) + \epsilon(t)$$
where:
- $t$: Continuous solar time in fractional calendar years:
  $$t = \frac{\Delta\text{seconds from } T_{\text{start}}}{365.25 \times 86,400\text{ seconds/year}}$$
- $\omega = 2\pi\text{ radians/year}$.
- $\beta_0$: Intercept baseline SST (°C).
- $\beta_1$: Linear trend rate (**°C/year**).
- $\beta_2$: Annual cosine harmonic coefficient (°C).
- $\beta_3$: Annual sine harmonic coefficient (°C).
- $A = \sqrt{\beta_2^2 + \beta_3^2}$: Annual cycle amplitude (°C).
- $\theta = \text{atan2}(\beta_3, \beta_2)$: Annual cycle phase (radians in $[-\pi, \pi]$).
- $\epsilon(t)$: Autocorrelated disturbance process.

### 4.2 Numerical Solution via Reduced QR Decomposition
The OLS estimator is computed via thin QR factorization of the centered design matrix $X = Q R$:
$$\hat{\beta} = R^{-1} Q^T y$$
- **Preservation of Condition Number:** $\kappa(R) = \kappa(X)$, avoiding the squared condition number $\kappa(X^T X) = \kappa(X)^2$ of standard normal equations.
- **Multicollinearity Safeguard:** Matrices with $\kappa(X) > 10^{12}$ or $\text{rank}(X) < 4$ are strictly rejected.

---

## 5. Autocorrelation & Uncertainty Quantification

### 5.1 Heteroskedasticity and Autocorrelation Consistent (HAC) Covariance
Standard OLS standard errors underestimate uncertainty in oceanographic time series due to red-noise serial correlation. OceanX implements the Newey-West estimator with a Bartlett triangular kernel:

$$V_{\text{HAC}} = (X^T X)^{-1} \hat{\Omega} (X^T X)^{-1}$$
$$\hat{\Omega} = \hat{\Gamma}_0 + \sum_{j=1}^{m} \left(1 - \frac{j}{m+1}\right) (\hat{\Gamma}_j + \hat{\Gamma}_j^T)$$
$$\hat{\Gamma}_j = \sum_{t=j+1}^{N} s_t s_{t-j}^T, \quad s_t = X_t e_t$$
#### Truncation Bandwidth Rules ($m$):
- Daily series ($N \approx 1,826$): $m = \min\left(\max\left(7, \mathrm{round}\left(4 (N/100)^{2/9}\right)\right), \max(1, \lfloor N/4 \rfloor)\right)$ (synoptic floor of 7 lags; for $N = 1{,}826$ this yields 8 lags).
- Weekly series ($N \approx 261$): $m = \min\left(\max\left(3, \mathrm{round}\left(3 (N/100)^{2/9}\right)\right), \max(1, \lfloor N/4 \rfloor)\right)$.
- Monthly series ($N \approx 60$): $m = \min\left(\max\left(2, \mathrm{round}\left(2 (N/100)^{2/9}\right)\right), \max(1, \lfloor N/4 \rfloor)\right)$.

### 5.2 Delta Method Standard Errors for Amplitude and Phase
- **Amplitude SE:**
  $$\nabla A = \left[0, 0, \frac{\beta_2}{A}, \frac{\beta_3}{A}\right]^T \implies \text{SE}(A) = \sqrt{(\nabla A)^T V_{\text{HAC}} (\nabla A)}$$
- **Phase SE:**
  $$\nabla \theta = \left[0, 0, -\frac{\beta_3}{A^2}, \frac{\beta_2}{A^2}\right]^T \implies \text{SE}(\theta) = \sqrt{(\nabla \theta)^T V_{\text{HAC}} (\nabla \theta)}$$
- **Phase Identifiability Bound:** When $A < 0.05^\circ\text{C}$, $\nabla\theta \to \infty$. The system suppresses $\text{SE}(\theta)$ and returns `None` to prevent spurious peak timing claims.

---

### 5.3 Stationary Moving Block Bootstrap (MBB)
To validate asymptotic HAC inference empirically without assuming Gaussianity, OceanX employs the Circular Moving Block Bootstrap:
1. **Automated Block Length ($b_{\text{opt}}$):** Evaluated via the Politis & White (2004) spectral flat-top window algorithm on residual autocorrelations $\hat{\rho}(k)$.
2. **Fixed-Regressor Residual Resampling:**
   $$y_{\text{boot}}^{(b)} = X \hat{\beta} + e_{\text{boot}}^{(b)}$$
   Preserves deterministic solar time $t$, harmonic basis functions, and empirical missing-observation masks.

---

## 6. Paired Comparison & TOST Equivalence Testing

The scientific question is not whether representations have different sample means, but whether the estimated warming trend changes materially:
$$\Delta\beta_k = \hat{\beta}_k - \hat{\beta}_0$$

### 6.1 Same-Cadence Paired Covariance Accounting (PMBB)
For representations sharing the identical daily observation cadence (REP_3 and REP_4 vs REP_0), both representations possess 1-to-1 contemporaneous calendar timestamps. Because both series derive from the identical underlying physical ocean, their trend estimators are strongly positively correlated. The variance of the difference strictly accounts for this mutual covariance:
$$\text{Var}(\Delta\beta_k) = \text{Var}(\hat{\beta}_0) + \text{Var}(\hat{\beta}_k) - 2\text{Cov}(\hat{\beta}_0, \hat{\beta}_k)$$
$$\text{SE}_{\text{paired}}(\Delta\beta_k) = \sqrt{\text{Var}(\Delta\beta_k)}$$
Synchronous block resampling across contemporaneous calendar intervals using the Synchronized Paired Moving Block Bootstrap (PMBB) typically yields a **40% to 75% standard error reduction** compared to independent variance summation.

---

### 6.2 Cross-Cadence Uncertainty Quantification & Covariance Assumptions (REP_1, REP_2 vs REP_0)
*Status: proposed / pending scientific approval. The independent standard error remains the operational fallback; common-calendar resampling is under follow-up evaluation.*

#### 6.2.1 Physical Cadence Asymmetry and Heuristic Quantile Resampling
When comparing the daily baseline (REP_0) against weekly (REP_1, 7-day mean) or monthly (REP_2, calendar month mean) series, contemporaneous 1-to-1 daily timestamp pairing is physically absent. 

The implementation includes Multi-Scale Cadence MBB with Quantile-Synchronized Approximation. However, this is an exploratory heuristic: drawing blocks via common pseudo-time quantile fractions ($q \in [0, 1]$) aligns relative index positions in separate block pools, but:
1. It does **not** establish contemporaneous calendar alignment (missing data gaps create unequal temporal coverage per block).
2. It does **not** guarantee non-negative estimator covariance ($\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) \ge 0$).
3. Cauchy–Schwarz bounds covariance magnitude ($|\text{Cov}| \le \text{SE}_0 \text{SE}_k$) but does **not** prove non-negativity.

Consequently, multi-scale bootstrap `paired_se` is not treated as a rigorous paired estimate. Under the current operational rule, cross-cadence comparisons pass the independent standard error to TOST:
$$\text{SE}_{\text{indep}}(\Delta\beta_k) = \sqrt{\text{Var}(\hat{\beta}_0) + \text{Var}(\hat{\beta}_k)} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$$

#### 6.2.2 Precise Conditions for Conservativeness
For the general variance of the estimator difference:
$$\text{Var}(\hat{\beta}_0 - \hat{\beta}_k) = \text{SE}_0^2 + \text{SE}_k^2 - 2\text{Cov}(\hat{\beta}_0, \hat{\beta}_k)$$

The independent-SE approximation $\text{SE}_{\text{indep}} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$ exhibits three distinct regimes:
1. **Positive Covariance ($\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) > 0$):**
   $$-2\text{Cov} < 0 \implies \text{Var}_{\text{true}} < \text{SE}_0^2 + \text{SE}_k^2 \implies \text{SE}_{\text{true}} < \text{SE}_{\text{indep}}$$
   The independent SE is **CONSERVATIVE**: it overstates uncertainty, widens confidence intervals, inflates TOST $p$-values, and protects against false claims of equivalence (`STABLE`).
2. **Zero Covariance ($\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) = 0$):**
   $$\text{Var}_{\text{true}} = \text{SE}_0^2 + \text{SE}_k^2 \implies \text{SE}_{\text{true}} = \text{SE}_{\text{indep}}$$
   The independent SE is **EXACT**.
3. **Negative Covariance ($\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) < 0$):**
   $$-2\text{Cov} > 0 \implies \text{Var}_{\text{true}} > \text{SE}_0^2 + \text{SE}_k^2 \implies \text{SE}_{\text{true}} > \text{SE}_{\text{indep}}$$
   The independent SE is **ANTI-CONSERVATIVE**: it understates uncertainty, narrows confidence intervals, deflates TOST $p$-values, and risks falsely declaring an unstable finding as `STABLE`.

**Oceanographic Physical Rationale vs Mathematical Proof:** In sea surface temperature time series, weekly and monthly representations are linear temporal smoothings of the same underlying daily OISST field. They share common basin-scale heat content variations, monsoon seasonality, and interannual climate forcing (ENSO, IOD). While this provides strong domain motivation to expect positive correlation ($\text{Cov} > 0$), sharing source data does NOT mathematically prove non-negative estimator covariance under all potential filtering, sub-sampling, or noise interactions. Therefore, non-negative covariance is treated as an explicit working hypothesis with documented conditional validity, not a proven property of shared source data.

#### 6.2.3 Evaluation of Potential Safeguards
- **Approach A (Retain Independent SE with Explicit Assumption — Current Operational Fallback):** Retain $\text{SE}_{\text{indep}} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$ under the current operational fallback rule with explicit documentation and provenance labeling that it is conditionally conservative under $\text{Cov}(\hat{\beta}_0, \hat{\beta}_k) \ge 0$.
- **Approach B (Common-Calendar Block Resampling — Software Verified & Statistical Evidence Documented for Tested Deterministic Aggregation Setting):** Resampling common-calendar daily observations in moving blocks, reconstructing weekly and monthly representations from the same resampled series, and estimating replicate differences. Bound by the 7-clause Production Applicability Contract; software correctness accepted and statistical evidence documented by `tests/analysis/test_method_b*.py`, strictly within the tested deterministic linear temporal aggregation setting (daily to weekly/monthly SST series over 5-year records under stationary errors); it does not constitute general approval for arbitrary datasets satisfying broad labels such as shared source or stationary errors. Scientific ratification remains pending, and the production default continues to use Method A.
- **Approach C (Covariance-Independent Upper Bound — Evaluated Diagnostic):** Under worst-case negative correlation ($\rho = -1$), Cauchy–Schwarz gives the absolute upper bound:
  $$\text{SE}_{\text{upper}} = \text{SE}_0 + \text{SE}_k$$
  While universally conservative across all possible covariances, $\text{SE}_{\text{upper}}$ inflates uncertainty by $\approx 41.4\%$ over independent SE and up to $300\%$ over paired SE. For $\text{PROT} = \pm 0.010^\circ\text{C/yr}$, $\text{SE}_{\text{upper}}$ is excessively conservative, driving virtually all comparisons into `INCONCLUSIVE`. It is provided as an optional diagnostic tool via `se_choice="upper_bound"`.

---

### 6.3 Two One-Sided Tests (TOST) vs Operational Margin
OceanX tests equivalence against a declared tolerance:
$$\text{PROT} = \pm 0.010^\circ\text{C/year}$$

**The tolerance is exploratory (SDR-011).** It was declared without a derivation. It equals the GCOS threshold for the
stability of a sea surface temperature record (0.1 K per decade), which concerns the drift of a data record, not agreement
between two analyses, so it does not justify the tolerance. The 22 committed comparisons get the same labels for any
tolerance from 0.001 to 0.020 °C/year (`docs/evidence/margin_sensitivity/results.json`).

```
                -PROT                         +PROT
                  |                             |
  Reject H01      |      Equivalence Zone       |      Reject H02
──────────────────[═════════════════════════════]──────────────────► Δβ
                  |                             |
```

#### Hypotheses:
$$H_{01}: \Delta\beta \le -\text{PROT} \quad \text{vs} \quad H_{A1}: \Delta\beta > -\text{PROT}$$
$$H_{02}: \Delta\beta \ge +\text{PROT} \quad \text{vs} \quad H_{A2}: \Delta\beta < +\text{PROT}$$

$$t_1 = \frac{\Delta\beta - (-\text{PROT})}{\text{SE}_{\text{comp}}}, \quad t_2 = \frac{\text{PROT} - \Delta\beta}{\text{SE}_{\text{comp}}}$$
$$p_1 = 1 - \Phi(t_1), \quad p_2 = 1 - \Phi(t_2)$$
$$p_{\text{TOST}} = \max(p_1, p_2)$$
where $\text{SE}_{\text{comp}} = \text{SE}_{\text{paired}}$ for same-cadence comparisons (REP_3, REP_4) and $\text{SE}_{\text{comp}} = \text{SE}_{\text{indep}}$ for cross-cadence comparisons (REP_1, REP_2). When degrees of freedom are available, the survival probabilities are evaluated against Student's $t$ distribution; otherwise the standard normal is used.

#### Authoritative Decision Rules & Evaluation Precedence:
States are evaluated mutually exclusively in strict precedence order: **`INVALID`** $\rightarrow$ **`DIRECTIONAL_REVERSAL`** $\rightarrow$ **`STABLE`** $\rightarrow$ **`UNSTABLE`** $\rightarrow$ **`INCONCLUSIVE`**:
1. **`DIRECTIONAL_REVERSAL`:** Highest-precedence valid state (criteria defined below); triggers $S_k = 0.00$ and caps overall $\text{RSI}_{\text{final}} \le 0.30$.
2. **`STABLE`:** Both null hypotheses rejected at $\alpha = 0.05$ ($p_{\text{TOST}} < 0.05$), meaning the 90% confidence interval for $\Delta\beta$ is entirely contained within $[-\text{PROT}, +\text{PROT}]$.
3. **`UNSTABLE`:** $|\Delta\beta| \ge \text{PROT}$ and the 95% confidence interval excludes zero.
4. **`INCONCLUSIVE`:** The 90% confidence interval extends beyond $[-\text{PROT}, +\text{PROT}]$, and $|\Delta\beta|$ does not establish both practical breach and 95% significance ($p_{\text{TOST}} \ge 0.05$).

#### Directional Reversal Criterion:
A comparison exhibits a `DIRECTIONAL_REVERSAL` if and only if **all five** conditions hold simultaneously (`stability.py:check_directional_reversal`):
1. **Opposing non-zero signs:** $\text{sign}(\hat{\beta}_k) \ne \text{sign}(\hat{\beta}_0)$ with $\hat{\beta}_0 \ne 0$ and $\hat{\beta}_k \ne 0$.
2. **Baseline directionality noise floor:** $|\hat{\beta}_0| \ge 0.002^\circ\text{C/year}$ (or $|\hat{\beta}_0| \ge 1.96 \cdot \text{SE}_0$ when explicit `se_base` is supplied).
3. **Alternative directionality noise floor:** $|\hat{\beta}_k| \ge 0.002^\circ\text{C/year}$ (or $|\hat{\beta}_k| \ge 1.96 \cdot \text{SE}_k$ when explicit `se_alt` is supplied).
4. **Practical discrepancy magnitude:** $|\Delta\beta_k| \ge 0.005^\circ\text{C/year}$ (inclusive threshold).
5. **Statistical significance of difference:** The 95% confidence interval for $\Delta\beta_k$ strictly excludes zero ($\text{CI}_{95,\text{low}} > 0$ or $\text{CI}_{95,\text{high}} < 0$).

**Precedence & RSI Implications:** Any comparison satisfying all five criteria is classified as `DIRECTIONAL_REVERSAL` ahead of `STABLE`/`UNSTABLE`/`INCONCLUSIVE`, receives individual representation score $S_k = 0.00$, and caps the overall experiment score at $\text{RSI}_{\text{final}} = \min(0.30, \text{RSI}_{\text{adjusted}})$. Near-zero sign flips failing the $0.002^\circ\text{C/year}$ noise floor or failing 95% CI exclusion fall through to TOST evaluation (`STABLE` / `UNSTABLE` / `INCONCLUSIVE`).

---

## 7. Single-Dimension Representation Attribution

OceanX reports the share of observed trend differences by dimension, changing one dimension at a time. The shares are descriptive: they do not identify a cause, and they are not meaningful when the differences are below the $\pm 0.010^\circ\text{C/year}$ margin.

- **Temporal Impact ($I_{\text{temporal}}$):** Mean absolute trend deviation across temporal aggregations (REP_1, REP_2):
  $$I_{\text{temporal}} = \frac{1}{2} \left( |\Delta\beta_{\text{REP\_1}}| + |\Delta\beta_{\text{REP\_2}}| \right)$$
- **Spatial Impact ($I_{\text{spatial}}$):** Mean absolute trend deviation across spatial coarsenings (REP_3, REP_4):
  $$I_{\text{spatial}} = \frac{1}{2} \left( |\Delta\beta_{\text{REP\_3}}| + |\Delta\beta_{\text{REP\_4}}| \right)$$
- **Share of Observed Differences:**
  $$W_{\text{temporal}} = \frac{I_{\text{temporal}}}{I_{\text{temporal}} + I_{\text{spatial}}}, \quad W_{\text{spatial}} = \frac{I_{\text{spatial}}}{I_{\text{temporal}} + I_{\text{spatial}}}$$

### 7.1 Canonical Representation-Dimension Taxonomy

All consumers resolve dimension identity through
`oceanx/oceanx_engine/representation/dimensions.py`. Distinct interventions are
never merged: a grid-resolution change and a bounding-box change are different
dimensions, as are a cadence change and a study-window change.

| Canonical dimension | Meaning | Execution capability |
|---|---|---|
| `spatial_resolution` | Spatial grid resolution / aggregation | `IMPLEMENTED_AND_EXECUTABLE` |
| `temporal_resolution` | Temporal sampling cadence / aggregation | `IMPLEMENTED_AND_EXECUTABLE` |
| `sampling_density` | Observation/sample density | `IMPLEMENTED_AND_EXECUTABLE` |
| `temporal_window` | Selected time interval or analysis window | `IMPLEMENTED_AND_EXECUTABLE` (daily cadence only, more than one calendar month, and a span of at least 365.25 days) |
| `spatial_subdomain` | Geographic area or spatial subset | `IMPLEMENTED_AND_EXECUTABLE` |
| `depth_regime` | Depth or vertical representation | `PARTIALLY_IMPLEMENTED` (genuine ARGO/RAMA ingestion, QC, pressure→depth conversion, explicit vertical bins and descriptive depth slices; cross-depth inference `UNSUPPORTED` because OISST is surface-only ~0.2 m) |
| `source_composition` | Included/excluded/combined data sources | `PARTIALLY_IMPLEMENTED` (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs — archive sources are insufficient or non-independent; cross-sensor trend/TOST/stability/RSI inference `UNSUPPORTED`) |

Five dimensions are `IMPLEMENTED_AND_EXECUTABLE`, `depth_regime` is partial
(descriptive slices only) and `source_composition` is partially implemented
(pipeline and feasibility API operational; no comparison executes). Statistical
inference is blocked for both. OISST subsurface temperatures are never fabricated, and blocked
statistical experiments are retained with reasons rather than hidden or
relabelled as `INCONCLUSIVE`. The capability map is authoritative in
`representation/dimensions.py`.

RSI Option A defines sub-indices only for `temporal_resolution`,
`spatial_resolution`, and `sampling_density`. The remaining dimensions
contribute to the overall mean and are **not** folded into a resolution
sub-index; this limitation is reported rather than hidden. The ambiguous legacy
buckets `spatial` and `temporal` are never silently mapped to a resolution axis:
they must be resolved explicitly.

---

## 8. Open Methodological Questions

The following methodological questions remain open:
1. **Handling Gaps in Politis–White Autocovariance:** Ensure that spectral density estimates at lag zero ($G, D$) do not treat non-contiguous days as adjacent.
2. **Synchronous Mapping Across Different Sample Rates:** Re-verify proportional temporal index mapping ($s_B = \lfloor(s_A/N_A) \cdot N_B\rfloor$) when comparing daily (1,826 days) with monthly (60 months) series under irregular missingness.
3. **Exact Equivalence CI Boundary:** Reconfirm whether the 90% CI vs 95% CI rule strictly matches Schuirmann's two one-sided test theorem under all degrees-of-freedom corrections.

---

## 9. Multisource Validation Status

The cross-source comparison shown in the application is the descriptive ARGO surface
(0-5 m) versus NOAA OISST comparison for January 2024 documented in
[SCIENTIFIC_VALIDATION.md](SCIENTIFIC_VALIDATION.md) §7. It is descriptive only:
no TOST, RSI, stability classification, or attribution is reported from it. A second
comparison, the 2021-2025 source experiment, was run by a research script outside the
application and its inference gate; see
[SCIENTIFIC_VALIDATION.md](SCIENTIFIC_VALIDATION.md) §7.1.

**Source-independence disclosure:** NOAA OISST v2.1 bias correction incorporates
in-situ observations including ARGO profiles; ARGO–OISST agreement is therefore
not independent source validation.

Genuine in-situ ingestion, QC accounting, pressure→depth conversion, explicit
vertical bins and descriptive depth slices execute for `depth_regime`, and
ARGO and OISST can be colocated descriptively. For `source_composition`,
configurations are validated but none is run. Statistical inference
from these sources is blocked: ARGO Jan 2024 spans 30.418 days over 23 unique
dates (`8.328%` of an annual cycle; 8,152 accepted observations), RAMA 2021
retains zero QC-accepted observations (735 rows, 1 finite value, QC unavailable/missing), and
RAMA 2024 covers three days at 8.0°S, 65.0°E outside the Bay of Bengal domain.
Compatibility reports classify ARGO as `COMPATIBLE_WITH_LIMITATIONS` (inference
unsupported) and RAMA 2021/2024 as `NOT_COMPATIBLE`; trend feasibility is
`UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE` or
`UNSUPPORTED_INSUFFICIENT_OBSERVATIONS`. No cross-depth/cross-sensor trend,
TOST, stability, RSI or attribution result is produced. The deterministic
evidence package is in
`docs/evidence/seven_dimension_representation_evidence/`.

---

## 10. Semiannual Seasonal Misspecification Diagnostic

OceanX V2 keeps Model A (annual harmonic only) as the application default, so that stored experiments replay unchanged. A planned evaluation (SDR-012, `docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md`) found that omitting the semiannual cycle biases the five-year Bay of Bengal trend by about +0.023 °C/yr, so the primary reported estimate uses Model B. A run can request Model B through `analysis_spec.model_specification`, and every fit then uses it. The default run uses Model A (`se_choice="auto"` with Method A, TOST at $\pm\text{PROT} = \pm 0.010^\circ\text{C/yr}$, and RSI Option A remaining bit-for-bit invariant). To guard against undetected semiannual periodicity ($4\pi t$), the production pipeline executes the **Null-Imposed Autoregressive Sieve Bootstrap** (`method_version="2.1.0-issue1.3-final"`, `diagnostic_method="sieve_bootstrap"`, `n_bootstraps=4999`, `random_seed=42`, `burn_in=200`):

1. **Common-Mask Sieve Estimation on Augmented Residuals:** Selects an $\text{AR}(p)$ process ($0 \le p \le 6$, capped at $4$ when valid consecutive pair ratio `< 0.90`) via common-mask normalized AICc on augmented Model B residuals $e_1 = y - X_1 \hat{\beta}_1$, refits selected $p$ on all valid consecutive pairs, and applies exact analytical $Q_1$-projection regression-residual bias correction.
2. **Null-Imposed Bootstrap Generation:** Resamples centered innovations from $e_1$ under the null conditional mean $y_t^* = X_{0,t} \hat{\beta}_0 + \epsilon_t^*$ after a 200-step burn-in using `scipy.signal.lfilter` and chunked QR projection, masking onto original missingness patterns (with clean fast-pass on exact zero-residual deterministic Model A series).
3. **Spectral-Gain Studentized Test & Non-Gating Exploratory Reference:** Computes `studentized_nested_partial_F` ($T = F / \hat{G}_{\text{AR}}(\omega_{\text{semi}})$) and exact Monte Carlo $p$-value $\hat{p} = \frac{1 + \sum_{b=1}^{B} \mathbb{I}(T^*_b \ge T_{\text{obs}})}{B + 1}$ (resolution `0.0002`, MC SE `0.00141` at $p=0.01$). `POTENTIAL_MISSPECIFICATION_DETECTED` is triggered **strictly** by $\hat{p} < 0.01$; `exploratory_amplitude_threshold` ($0.05^\circ\text{C}$, `EXPLORATORY_UNAPPROVED_NON_GATING`) is strictly informational and never suppresses statistical rejection.
4. **Fail-Closed Operating Domain:** Series outside consecutive daily support (`< 35%`), temporal span ($\ge 365.25\text{ d}$, $n \ge 30$), short-memory stationarity ($\rho(\boldsymbol{C}) < 0.80$, $N_{\text{eff}} \ge 60$), or unmodeled long-memory/seasonal-AR structure return explicit granular `INCONCLUSIVE_*` statuses rather than silent HAC/MBB fallbacks. `PASSED` indicates absence of strong evidence of semiannual misspecification rather than proof that Model A is exact (note: final calibration verdict remains `NOT ACCEPTED — REMAINING STATISTICAL DEFECTS` with machine status `CALIBRATION_NOT_ACCEPTED`, pending resolution of the `1.51%` finite-sieve exceedance on `MA(1) theta=+0.40`).
---

## 11. TOST Equivalence Power Analysis

The statistical power of the TOST stability test determines whether a comparison can produce a meaningful STABLE or UNSTABLE decision. Power is implemented in .

### 11.1 Power Formula

For a true trend difference delta and standard error SE, the TOST equivalence power (probability of correctly declaring STABLE when the truth is within PROT) is:

    Power_STABLE(delta, SE) = Phi((PROT - delta)/SE - z_alpha) - Phi((-PROT - delta)/SE + z_alpha)

where z_alpha = 1.645 at alpha = 0.05 and PROT = 0.010 degrees C/yr.

### 11.2 Power by Comparison Type

| Comparison type | Typical SE_delta | Power_STABLE(delta=0) |
|---|---|---|
| Paired same-cadence spatial (EXP_S01-S03, PMBB) | ~5e-5 deg C/yr | ~100% |
| Cross-cadence temporal (EXP_T01-T03, independent SE) | ~0.082 deg C/yr | ~0% |

The ~0% power for temporal comparisons is a structural property: SE_delta (~0.082) is approximately 20x the threshold needed for 50% STABLE power (~0.004 deg C/yr). This power gap explains the INCONCLUSIVE dominance in temporal experiments without implying the representations are non-equivalent.

### 11.3 Implications

- INCONCLUSIVE results from cross-cadence temporal comparisons reflect insufficient statistical power, not ambiguous evidence about representation equivalence.
- STABLE results from same-cadence spatial comparisons carry near-100% power and represent defensible equivalence evidence within the Bay of Bengal spatial-homogeneity context.
- The power API endpoint GET /api/v1/experiments/power-summary returns computed power values for all stored experiments.
