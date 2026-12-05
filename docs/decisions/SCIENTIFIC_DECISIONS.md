# OceanX V2 — Scientific Decision Records (SDRs)

**Document ID:** `DOC-DEC-SCIENTIFIC`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE SCIENTIFIC SPECIFICATION**  

---

## SDR-001: WGS84 Authalic Sphere ($R_E = 6,371.0072\text{ km}$) for Geodetic Integration

### Context
Grid cell surface area varies as a function of latitude ($\cos\phi$). Planar approximations or spherical models with arbitrary radii cause systematic biases in regional area integration and coarsening weights.

### Decision
OceanX adopts the official WGS84 authalic earth radius:
$$R_E = 6,371.0072\text{ km}$$
All grid cell areas are computed using exact spherical quadrangle definite integration:
$$A_i = R_E^2 \cdot \Delta\lambda_{\text{rad}} \cdot [\sin(\phi_{n}) - \sin(\phi_{s})]$$

### Status: APPROVED & VERIFIED (Tested in `tests/representation/test_spherical_areas.py`).

---

## SDR-002: Official NOAA Land-Sea Mask Ingestion & Threshold ($M \ge 0.50$)

### Context
Earlier prototypes hardcoded an artificial rectangular land patch and approximate ocean cell counts ($1,532$ cells, $1,184,720.0\text{ km}^2$). Genuine satellite oceanography requires adhering to the official NOAA land-sea mask.

### Decision
OceanX strictly ingests NOAA's official `lsmask.oisst.nc` over the Bay of Bengal domain ($5^\circ\text{N}–15^\circ\text{N}, 80^\circ\text{E}–90^\circ\text{E}$). A grid cell is classified as ocean if and only if $M(\phi, \lambda) \ge 0.50$. In the $40 \times 40$ study domain, this establishes the immutable physical constants:
- Total cells: **1,600**
- Admitted ocean cells: **1,517**
- Excluded land cells: **83**
- Effective physical ocean area ($A_{\text{eff}}$): **1,152,651.66 km²**

### Status: APPROVED & VERIFIED (Tested in `tests/preprocessing/test_masks.py` and `tests/api/test_coverage_semantics.py`).

---

## SDR-003: Five Canonical Representations (REP_0–REP_4)

### Context
To evaluate representation stability, alternative representations must be scientifically defensible in physical oceanography and derived strictly from the same underlying observations without introducing external data sources.

### Decision
OceanX freezes five representations:
1. `REP_0`: Baseline native daily $0.25^\circ$ resolution.
2. `REP_1`: Weekly aggregation ($0.25^\circ$, ISO 7-day calendar mean, $\ge 4$ valid days).
3. `REP_2`: Monthly aggregation ($0.25^\circ$, calendar month mean, $\ge 15$ valid days).
4. `REP_3`: Spatial coarsening ($0.50^\circ$, $2 \times 2$ fine-cell block average, $\ge 50\%$ valid ocean area).
5. `REP_4`: Spatial coarsening ($1.00^\circ$, $4 \times 4$ fine-cell block average, $\ge 50\%$ valid ocean area).

### Status: APPROVED & VERIFIED (Tested in `tests/representation/test_builder_and_manifest.py`).

---

## SDR-004: Non-Imputation Principle for Missing Satellite Observations

### Context
Satellite sea surface temperature retrievals suffer from cloud obscuration, particularly during the Indian summer monsoon (June–August). Filling missing pixels with zeros, seasonal averages, or spatial interpolations introduces artificial signals and violates physical conservation.

### Decision
OceanX strictly enforces non-imputation:
- Missing observational pixels remain `NaN`.
- Regional aggregation computes dynamic valid ocean support $A_{\text{valid}}(t) = \sum_{i} A_i \cdot \mathbf{1}_{\{T_i(t) \in \mathbb{R}\}}$.
- Coarse cells in REP_3 and REP_4 are marked `NaN` if the valid ocean area fraction is $< 50\%$.

### Status: APPROVED & VERIFIED (Tested in `tests/preprocessing/test_missing.py`).

---

## SDR-005: Reduced QR Decomposition for Harmonic Regression

### Context
Estimating harmonic parameters via standard OLS normal equations ($(X^T X)^{-1} X^T y$) squares the condition number ($\kappa(X^T X) = \kappa(X)^2$), risking severe precision degradation when sample sizes are large or collinearities occur.

### Decision
Solve OLS directly using reduced QR factorization ($X = Q R$, $R \hat{\beta} = Q^T y$). Strictly monitor the design matrix condition number $\kappa(X)$, rejecting matrices with $\kappa(X) > 10^{12}$ or $\text{rank}(X) < 4$.

### Status: APPROVED & VERIFIED (Tested in `tests/regression/test_harmonic.py` to $< 10^{-12}$ precision).

---

## SDR-006: Operational Equivalence Margin ($\pm\text{PROT} = \pm 0.010^\circ\text{C/year}$)

### Context
Standard null-hypothesis significance testing ($H_0: \Delta\beta = 0$) penalizes high-powered experiments: with large sample sizes, trivial differences ($0.0001^\circ\text{C/yr}$) become statistically significant, falsely implying scientific instability.

### Decision
Adopt the Two One-Sided Tests (TOST) framework against a predefined oceanographic practical equivalence corridor:
$$\text{PROT} = \pm 0.010^\circ\text{C/year}$$
A finding is classified as `STABLE` if and only if both one-sided null hypotheses are rejected ($p_{\text{TOST}} < 0.05$), confirming that the 90% confidence interval for $\Delta\beta$ lies entirely within $[-\text{PROT}, +\text{PROT}]$.

### Status: APPROVED & PENDING PHASE 3 RE-VERIFICATION (Tested in `tests/analysis/test_stability_and_attribution.py`).

---

## SDR-007: Phase Standard Error Suppression at Small Amplitudes ($A < 0.05^\circ\text{C}$)

### Context
The gradient of harmonic phase $\theta = \text{atan2}(\beta_3, \beta_2)$ is $\nabla\theta = [0, 0, -\beta_3/A^2, \beta_2/A^2]^T$. As amplitude $A \to 0$, $\|\nabla\theta\| \to \infty$, causing delta-method standard errors to explode numerically and yielding meaningless peak timing confidence intervals.

### Decision
When estimated annual amplitude $A < 0.05^\circ\text{C}$, phase standard error is mathematically unidentifiable. The system suppresses $\text{SE}(\theta)$ and returns `None`, raising a descriptive warning rather than reporting an astronomical standard error.

### Status: APPROVED & VERIFIED (Tested in `tests/regression/test_harmonic.py`).

---

## SDR-008: Representation Stability Index (RSI) Mathematical Formulation

### Context
Phase 3 requires quantifying the overall representation stability of an oceanographic finding across the four canonical alternative representations (REP_1 to REP_4) relative to the daily 0.25° baseline (REP_0). Earlier documentation lacked a formal mathematical definition, and narrative audit notes historically referenced an unvalidated smooth cosine decay. Following the comprehensive pre-Phase-4 integrity audit and blocker resolution, the project owner formally reviewed the options and explicitly ratified Option A (Piecewise Linear Bracketed Model).

### Decision
OceanX formally and authoritatively adopts the **Piecewise Linear Bracketed Representation Stability Index** defined in `docs/project/RSI_SPECIFICATION.md` (Option A):
1. Individual representation scores $S_k \in [0.0, 1.0]$ map to non-overlapping brackets that align with the four-tier stability states:
   - `STABLE`: $S_k = 1.0 - 0.40 \cdot \frac{|\Delta_k|}{\text{PROT}} \in (0.60, 1.00]$ (since $r_k < 1.0$ under TOST equivalence; $S_k \to 0.60$ as $r_k \to 1^-$)
   - `INCONCLUSIVE`: $S_k = 0.50 \cdot \max(0.40, \min(1.0, \frac{\text{PROT}}{W_{90, k}})) \in [0.20, 0.50]$ (fallback $0.35$ if CI non-finite)
   - `UNSTABLE`: $S_k = \frac{0.20 \cdot \text{PROT}}{|\Delta_k|} \in (0.00, 0.20]$ ($S_k = 0.20$ at $r_k = 1.0$; intentional $0.40$ jump at boundary)
   - `DIRECTIONAL_REVERSAL`: $S_k = 0.00$
2. Dimensional sub-indices:
   $$\text{RSI}_{\text{temporal}} = \frac{1}{|K_{\text{temporal}}|} \sum_{k \in \text{temporal}} S_k, \quad \text{RSI}_{\text{spatial}} = \frac{1}{|K_{\text{spatial}}|} \sum_{k \in \text{spatial}} S_k$$
3. Coverage penalty: $\text{RSI}_{\text{adjusted}} = \text{RSI}_{\text{raw}} \times (K_{\text{valid}} / 4)$.
4. Directional reversal cap: $\text{RSI}_{\text{final}} = \min(0.30, \text{RSI}_{\text{adjusted}})$ if any reversal is confirmed.

### Status: AUTHORITATIVELY RATIFIED & APPROVED BY PROJECT OWNER (Option A Ratification, Governed by `DOC-SPEC-RSI`). Verified in `tests/analysis/test_rsi.py` (15 tests passing, including exhaustive $K_{\text{valid}} \in \{0, 1, 2, 3, 4\}$ coverage scaling and reversal cap interaction testing).

---

## SDR-009: Cross-Cadence Uncertainty Estimation and Covariance Qualification

### Context
In evaluating representation stability across temporal scales (daily baseline REP_0 vs weekly REP_1 and monthly REP_2), contemporaneous 1-to-1 daily timestamp pairing is physically absent. The variance of the trend difference is governed by:
$$\operatorname{Var}(\hat{\beta}_0 - \hat{\beta}_k) = \operatorname{Var}(\hat{\beta}_0) + \operatorname{Var}(\hat{\beta}_k) - 2\operatorname{Cov}(\hat{\beta}_0, \hat{\beta}_k) = \text{SE}_0^2 + \text{SE}_k^2 - 2\operatorname{Cov}(\hat{\beta}_0, \hat{\beta}_k)$$
Earlier iterations used multi-scale quantile-synchronized block resampling to approximate paired uncertainty, or cited independent standard error $\text{SE}_{\text{indep}} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$ as unconditionally conservative. However, statistical rigor requires establishing precisely when $\text{SE}_{\text{indep}}$ is conservative, exact, or anti-conservative, and verifying the physical and methodological assumptions.

### Statistical Analysis
1. **Estimator Covariance Regimes:**
   - $\operatorname{Cov}(\hat{\beta}_0, \hat{\beta}_k) > 0 \implies \text{SE}_{\text{true}} < \text{SE}_{\text{indep}}$ (**Conservative for Independent SE**: overstates uncertainty, widens CIs, inflates TOST $p$-values, protects against false `STABLE` classifications).
   - $\operatorname{Cov}(\hat{\beta}_0, \hat{\beta}_k) = 0 \implies \text{SE}_{\text{true}} = \text{SE}_{\text{indep}}$ (**Exact for Independent SE**).
   - $\operatorname{Cov}(\hat{\beta}_0, \hat{\beta}_k) < 0 \implies \text{SE}_{\text{true}} > \text{SE}_{\text{indep}}$ (**Anti-conservative for Independent SE**: understates difference uncertainty because $\operatorname{Var}(\hat{\beta}_0 - \hat{\beta}_k) = \text{Var}_0 + \text{Var}_k - 2\operatorname{Cov} > \text{Var}_0 + \text{Var}_k$).
   - *Note on Paired Estimators:* Negative covariance increases the true variance of an estimator difference relative to the sum of individual variances. It does not automatically prove that every paired TOST implementation is anti-conservative; anti-conservatism depends on how covariance and the resulting standard error are estimated. For Method B, rejecting negative covariance is an explicit conservative applicability restriction preventing execution on series that violate the expected positive-association structure of shared-source aggregation.
2. **Quantile Synchronization:** Quantile-fraction draws ($q \in [0, 1]$) merely match relative pool indices in separate 1D residual pools; they do NOT establish contemporaneous calendar pairing, nor do they guarantee non-negative covariance.
3. **Cauchy–Schwarz Bound:** $|\operatorname{Cov}| \le \text{SE}_0 \text{SE}_k$ bounds magnitude, but does NOT establish that covariance is non-negative.
4. **Physical Domain Hypothesis vs Mathematical Proof:** Weekly (7-day mean) and monthly (calendar month mean) representations are linear low-pass temporal smoothings of underlying daily observations. While shared physical forcing (ENSO, seasonal warming, basin-scale thermal inertia) provides strong empirical grounds to expect positive correlation ($\operatorname{Cov} > 0$), sharing source data does NOT mathematically prove non-negative estimator covariance under all potential filtering, sub-sampling, or noise structures. Therefore, non-negative covariance is treated as an explicit working hypothesis with documented conditional validity, not a proven mathematical certainty.

### Evaluation of Candidate Safeguards
- **Approach A (Retain Independent SE with Qualified Assumption — Current Operational Fallback):** Retain $\text{SE}_{\text{indep}} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$ for cross-cadence comparisons in TOST under Phase 2.1 Audit Rule 9, explicitly documenting that it is conditionally conservative under $\operatorname{Cov} \ge 0$.
- **Approach B (Common-Calendar Moving Block Resampling — Software Verified & Statistical Evidence Documented for Tested Deterministic Aggregation Setting):** Resampling common-calendar daily observations in moving blocks, reconstructing weekly and monthly representations from the same resampled series, and estimating replicate differences. Fully calibrated across $M = 10,000$ Monte Carlo trials (Type I error $\hat{\alpha} \in [0.047, 0.051]$ at boundary); runtime latency median $170\text{ ms}$; formally bound by the 7-clause Production Applicability Contract and verified across 38 dedicated tests in `tests/analysis/test_method_b*.py`. Software correctness accepted and statistical evidence documented by those tests, strictly within the tested deterministic temporal aggregation setting (daily to weekly/monthly SST series over 5-year records under stationary errors); it does not constitute general approval for every dataset satisfying broad labels such as shared source or stationary errors. Scientific ratification remains pending committee approval under SDR-009, and production default `se_choice="auto"` strictly preserves Method A under Phase 2.1 Audit Rule 9.
- **Approach C (Universal Upper Bound $\text{SE}_{\text{upper}} = \text{SE}_0 + \text{SE}_k$ — Supported as Diagnostic):** Evaluates worst-case negative correlation ($\rho = -1$). While universally conservative across all covariance regimes, it inflates SE by $\approx 41.4\%$ over independent SE ($\sim 300\%$ over paired SE), rendering TOST equivalence practically unattainable against $\text{PROT} = \pm 0.010^\circ\text{C/yr}$ and causing excessive `INCONCLUSIVE` classifications. Supported as an optional diagnostic via `se_choice="upper_bound"`.

### Decision Proposal
1. OceanX proposes **Approach A** as the current operational fallback for cross-cadence uncertainty estimation under Phase 2.1 Audit Rule 9: cross-cadence TOST equivalence uses $\text{SE}_{\text{indep}} = \sqrt{\text{SE}_0^2 + \text{SE}_k^2}$ with explicit conditional covariance documentation.
2. Unconditional claims that independent SE is universally conservative are formally retracted and replaced by precise conditional statements.
3. `PairedInferenceResult` is extended with `se_baseline`, `se_alternative`, and `se_upper_bound` fields to provide full transparency and support Approach C diagnostic evaluation.
4. `resolve_comparison_uncertainty` and `classify_finding_stability` support `se_choice="upper_bound"` as an optional diagnostic mode.
5. All approved scientific decisions (SDR-008, RSI Option A, $\text{PROT} = 0.010^\circ\text{C/yr}$, 4-tier stability taxonomy, PMBB for same-cadence) remain strictly preserved without alteration.

### Status: PROPOSED / PENDING SCIENTIFIC APPROVAL (Independent SE preserved as operational default under Phase 2.1 Audit Rule 9; Method B applicability contract and fail-closed fallback software verified, but scientific ratification remains pending committee approval; se_choice="auto" strictly selects Method A).

---

## SDR-010: Seasonally-Standardized Moving Block Bootstrap (SS-MBB)

### Context
Under seasonal heteroscedasticity ($\sigma(t) = \sigma_0 + A_{\text{var}}\cos(2\pi t)$), difference operator weights $d_w(t) = w_w(t) - w_0(t)$ are concentrated at calendar record boundaries (January 1 / December 31). Uniform block resampling across seasons attenuates bootstrap standard error by up to $31\%$ and reduces 90% confidence interval coverage to $74.6\%$.

### Experimental Methodology
Decomposes residuals into a stationary standardized component $\tilde{e}(t) = \hat{e}(t) / \hat{\sigma}(t)$ via low-order harmonic regression on squared residuals, resamples contiguous blocks from the standardized pool, and rescales by $\hat{\sigma}(t)$.

### Validation & Known Boundaries
Validated across 12 distinct regimes ($M = 500$ each). Achieves nominal coverage ($92.4\%$) under smooth sinusoidal variance, but exhibits Gibbs oscillations, negative variance predictions, and $100\%$ clipping under non-smooth step functions (inflating variance by $+20.9\%$). Under fragmented Bernoulli missingness, contiguous block pooling fails closed.

### Status: PROPOSED / EXPERIMENTAL RESEARCH ONLY — NOT APPROVED FOR PRODUCTION (Documented in `docs/decisions/SDR-010_SEASONALLY_STANDARDIZED_MBB.md`; strictly quarantined outside production defaults; `se_choice="auto"` continues using Method A under Phase 2.1 Audit Rule 9).

---

## SDR-011: Null-Imposed Autoregressive Sieve Bootstrap Seasonal Misspecification Diagnostic (Issue 1.3)

### Context
Production Model A (`y(t) = \beta_0 + \beta_1 t + \beta_2\cos(2\pi t) + \beta_3\sin(2\pi t) + \epsilon(t)`) omits the semiannual harmonic ($4\pi t$). Prior asymptotic Newey–West HAC Wald diagnostics (`DEFECT-ISSUE-1.1`) suffered finite-sample size distortion under strong autocorrelation and required ad-hoc threshold calibration. Issues 1.2 and 1.3 established, refined, and evaluated the **Null-Imposed Autoregressive Sieve Bootstrap** (`run_null_imposed_sieve_bootstrap`, upgraded to `v2.1.0-issue1.3-final`), most recently across 176,000 development and fresh independent holdout trials (`seed=12345` and `seed=20261125`).

### Decision
1. **Authoritative Production Diagnostic (`v2.1.0-issue1.3-final`):** `diagnostic_method="sieve_bootstrap"` (`n_bootstraps=4999`, `random_seed=42`, `burn_in=200`, common valid lag-mask normalized AICc with `max_p=4` under gaps `< 90%` contiguous else `max_p=6`, exact analytical $Q_1$-projection regression-residual bias correction, and spectral-gain studentized nested partial F `studentized_nested_partial_F`) is the sole seasonal diagnostic method used in production. Experimental `hac_wald` is non-default, tagged `EXPERIMENTAL_UNAPPROVED`, and never used as a silent fallback.
2. **Exact Monte Carlo p-Value & Precision (`B = 4,999`):** $\hat{p} = \frac{1 + \sum_{b=1}^{B} \mathbb{I}(T^*_b \ge T_{\text{obs}})}{B + 1}$ with resolution `0.0002` ($1/(B+1)$) and binomial MC SE $\approx 0.00141$ at $p=0.01$ for $B=4,999$. Statistical rejection (`POTENTIAL_MISSPECIFICATION_DETECTED`) is governed **solely** by `p < 0.01`.
3. **Exploratory Amplitude Annotation (`0.05°C` Non-Gating):** Any amplitude cutoff (`min_semiannual_amplitude=0.05°C`) is explicitly tagged `EXPLORATORY_UNAPPROVED_NON_GATING` for informational context only (`exceeds_exploratory_amplitude_threshold`) and **never** suppresses statistically significant detections (`p < alpha`). Annual phase identifiability cutoff `DEFAULT_MIN_AMPLITUDE = 0.05°C` (`SDR-007`) remains unchanged.
4. **Explicit Inconclusive Taxonomy & Supported Operating Domain:**
   - **Evaluated Supported Domain:** Near-daily uniform series ($\ge 365.25\text{ days}$, $\ge 30$ valid obs, $\ge 35\%$ consecutive daily spacing), stationary short-memory $\text{AR}(p \le 6)$ / $\text{MA}(1)$ / $\text{ARMA}(1,1)$ disturbances with companion spectral radius $\rho(\boldsymbol{C}) < 0.80$ and $N_{\text{eff}} \ge 60$, missing gaps $\le 20\%$ (`14/15` fresh holdout scenarios calibrated in `0.75%–1.25%` at $\alpha = 0.01$, while `MA(1) theta=+0.40` reached `1.51%` = `60/3982` due to finite-sieve MA truncation). *The sieve bootstrap is an asymptotic autoregressive sieve approximation rather than an exact finite-sample pivotal test.*
   - **Unsupported (Fail-Closed Inconclusive):** `INCONCLUSIVE_INSUFFICIENT_SUPPORT` (irregular/coarse spacing `< 35%`, span `< 365.25 d`, $n<30$), `INCONCLUSIVE_HIGH_AUTOCORRELATION` ($\rho(\boldsymbol{C}) \ge 0.80$ or $N_{\text{eff}} < 60$), `INCONCLUSIVE_DEPENDENCE_MODEL` (near-unit-root $\ge 0.98$, stochastic seasonal lags `182/365d`, long-memory $Z_{\text{LR}} > 1.65$), `INCONCLUSIVE_NUMERICAL_FAILURE`, `INCONCLUSIVE_INSUFFICIENT_DATA`, `NOT_EVALUATED`. Exact deterministic zero-residual Model A series short-circuit cleanly to `PASSED`.
5. **Scientific Interpretation & Invariance:** `PASSED` means absence of strong evidence against Model A at $\alpha = 0.01$, NOT proof that Model A is exact. Model A trend estimates, HAC inference, MBB/PMBB/Method A (`se_choice="auto"`), TOST ($\pm\text{PROT}=\pm 0.010^\circ\text{C/yr}$), and RSI Option A (`SDR-008`) remain 100% invariant (bit-for-bit identical whether the diagnostic is enabled, disabled, or given any exploratory amplitude threshold). Noise-floor-adjusted amplitude is an operational diagnostic quantity rather than an unbiased estimator across all SNR regimes.

### Status: REMEDIATED IN CODE (`B=4,999`, `0.05°C` NON-GATING) — `NOT ACCEPTED — REMAINING STATISTICAL DEFECTS` (strict Gate #1 exceedance `1.51%` on holdout `MA(1) theta=+0.40` / dev `ARMA(1,1) Student-t(4)`)
