# OceanX V2 — Technical & Scientific Glossary

**Document ID:** `DOC-PROJ-GLOSSARY`  
**Version:** 2.0.0  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE REFERENCE**  

---

## 1. Physical Oceanography & Satellite Data Terms

### Authalic Sphere
A reference sphere that possesses the same surface area as the reference oblate ellipsoid (WGS84). OceanX adopts the official WGS84 authalic radius:
$$R_E = 6,371.0072\text{ km}$$
Using the authalic sphere avoids latitude-dependent area distortions in mid-to-high latitude grid cells.

### NOAA OISST v2.1 (AVHRR-only)
National Oceanic and Atmospheric Administration Optimum Interpolation Sea Surface Temperature version 2.1. A global daily $0.25^\circ$ gridded product produced by interpolating satellite infrared observations (Advanced Very High Resolution Radiometer, AVHRR) with in-situ ship and buoy measurements. OceanX analyzes bulk sea surface temperature at approximately $0.2\text{ m}$ depth.

### Land-Sea Mask ($M$)
A fractional or binary grid defining continental and island landmasses. OceanX uses NOAA's official `lsmask.oisst.nc` over the Bay of Bengal domain ($5^\circ\text{N}–15^\circ\text{N}, 80^\circ\text{E}–90^\circ\text{E}$), admitting cells with $M \ge 0.50$, resulting in exactly **1,517 admitted ocean cells** and **83 excluded land cells**.

### Effective Ocean Area ($A_{\text{eff}}$)
The total physical ocean surface area admitted by the land-sea mask within the study domain, integrated via exact spherical quadrangles:
$$A_{\text{eff}} = 1,152,651.66\text{ km}^2$$

### Time-Dependent Valid Ocean Support ($f_{\text{valid}}(t)$)
The fraction of the effective ocean area where satellite sea surface temperature measurements are physically valid and non-missing at day $t$:
$$f_{\text{valid}}(t) = \frac{\sum_{i \in \text{Ocean}} A_i \cdot \mathbf{1}_{\{\text{SST}_i(t) \in \mathbb{R}\}}}{A_{\text{eff}}} \times 100$$

### Non-Imputation Principle
The scientific rule that missing observational grid cells (e.g. cloud-covered pixels) must never be filled with arbitrary values, spatial interpolations, or zeros. They remain `NaN` and are accounted for by area-weighting only over observed cells.

---

## 2. Statistical & Econometric Terms

### Harmonic Regression
An ordinary least squares (OLS) regression model fitted with continuous solar time $t$ and annual harmonic basis functions ($\cos(2\pi t)$, $\sin(2\pi t)$) to separate secular decadal warming trends ($\beta_1$, in °C/year) from the dominant annual solar cycle.

### Reduced QR Decomposition
A numerically stable factorization of an $N \times P$ design matrix $X = Q R$, where $Q$ has orthonormal columns ($Q^T Q = I$) and $R$ is upper triangular. Solving $R \hat{\beta} = Q^T y$ preserves the design matrix condition number $\kappa(R) = \kappa(X)$, preventing precision loss that occurs in standard normal equations ($X^T X$).

### Newey-West Heteroskedasticity & Autocorrelation Consistent (HAC) Covariance
An asymptotic covariance matrix estimator for regression coefficients that is robust against both arbitrary heteroskedasticity and temporal serial correlation. It applies a triangular Bartlett kernel to autocovariance lags up to truncation bandwidth $m$, guaranteeing positive semi-definiteness.

### Moving Block Bootstrap (MBB)
A non-parametric time-series resampling technique that draws overlapping blocks of contiguous residuals of length $b$ to preserve the underlying serial dependence structure of the error process without assuming a specific parametric noise model.

### Politis & White (2004) Automated Block Length Selection
An algorithm that estimates the optimal block size $b_{\text{opt}}$ for the Circular Block Bootstrap by evaluating the sample autocovariance function of regression residuals using flat-top spectral windowing.

### Paired Covariance Gain
The reduction in variance achieved when comparing two estimators ($\beta_0, \beta_k$) derived from the same underlying observations:
$$\text{Var}(\Delta\beta) = \text{Var}(\beta_0) + \text{Var}(\beta_k) - 2\text{Cov}(\beta_0, \beta_k)$$
Because both representations share identical climate signals, $\text{Cov}(\beta_0, \beta_k) > 0$, typically reducing the standard error of the difference by $40\%\dots 75\%$.

### Two One-Sided Tests (TOST)
A statistical testing framework for equivalence (Schuirmann 1987). Instead of testing the standard null hypothesis of zero difference ($H_0: \Delta\beta = 0$), TOST tests whether the difference falls outside an operational equivalence corridor:
$$H_{01}: \Delta\beta \le -\text{PROT} \quad \text{vs} \quad H_{02}: \Delta\beta \ge +\text{PROT}$$
If both null hypotheses are rejected ($p_{\text{TOST}} < 0.05$), the findings are declared scientifically equivalent.

### Operational Equivalence Margin ($\pm\text{PROT}$)
The practical scientific tolerance threshold beyond which a trend difference is considered oceanographically meaningful. OceanX defines:
$$\text{PROT} = \pm 0.010^\circ\text{C/year}$$

### Directional Reversal
A condition where alternative representations report warming trends with opposing signs ($\text{sign}(\beta_k) \ne \text{sign}(\beta_0)$) and the absolute magnitude of the difference exceeds the oceanographic noise floor ($|\Delta\beta_k| > 0.005^\circ\text{C/year}$).

### Representation Dimension Attribution
An econometric decomposition attributing observed instability to specific transformation axes:
- **Temporal Dimension:** ISO weekly (REP_1) or calendar monthly (REP_2) aggregation.
- **Spatial Dimension:** $0.50^\circ$ (REP_3) or $1.00^\circ$ (REP_4) block coarsening.

---

## 3. Software Engineering & Architecture Terms

### Single Mathematical Authority (SMA)
An architectural design pattern where all mathematical, statistical, and physical computations are executed exclusively in one authoritative backend layer (Python). The presentation layer (React) is purely presentational and never recomputes scientific parameters.

### RFC 8785 JSON Canonicalization Scheme (JCS)
A cryptographic standard defining unambiguous, deterministic serialization of JSON data into UTF-8 bytes (lexicographical key sorting, IEEE 754 float formatting, prohibition of non-finite numbers). Used by OceanX to generate immutable SHA-256 digests of experiment manifests.

### SQLite Write-Ahead Logging (WAL)
A database concurrency mode (`PRAGMA journal_mode=WAL`) where changes are appended to a separate write-ahead log file, allowing simultaneous reads and writes without database locking.

### Finite State Machine (FSM)
A mathematical model of computation governing the experiment lifecycle in OceanX, enforcing strict, validated transitions between `SUBMITTED`, `VALIDATING`, `RUNNING`, `COMPLETED`, `FAILED`, and `CANCELLED`.
