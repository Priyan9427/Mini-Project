---
name: oceanx-statistical-review
description: Reviews statistical methodology in the OceanX paper. Checks HAC implementation, bootstrap validity, TOST correctness, RSI formula, and independence assumptions. Reports any methodological issues.
---

# OceanX Statistical Review Skill

## Trigger conditions
Use when:
- Writing or reviewing Section 7 (Statistical Methodology)
- A claim about statistical validity needs checking
- Preparing responses to reviewer comments about methodology

## Review checklist

### HAC (Newey-West)
- [ ] Bandwidth formula: m = min(max(round(4·(N/100)^(2/9)), 7), ⌊N/4⌋) — verify produces 8 at N=1826
- [ ] Floor of 7 is NOT from Newey & West (1987) — it is an OceanX implementation choice; must be disclosed
- [ ] Bartlett kernel Γ-weighting formula is correct
- [ ] Finite-sample correction q = N/(N-K) is applied
- [ ] The p-value 0.0015 is ONLY at 8 lags; at 30 lags p=0.0637 — always report bandwidth

### Bootstrap (MBB)
- [ ] Politis-White block length selection is correctly attributed (Patton, Politis & White 2009)
- [ ] Circular MBB is noted (wraps at boundary)
- [ ] B=200 is the actual experiment value (from API schema default)
- [ ] B=500 is the function default (different from experiment B)
- [ ] B=4999 is the sieve bootstrap for seasonal diagnostic (separate procedure)
- [ ] PCG64 deterministic seed derivation is documented

### TOST
- [ ] Two one-sided t-tests: t₁=(Δ+PROT)/SE, t₂=(PROT-Δ)/SE, p=max(p₁,p₂)
- [ ] α=0.05, 90% CI formulation is equivalent
- [ ] PROT=0.010 °C/yr is EXPLORATORY — no derivation (SDR-011)
- [ ] GCOS ±0.010 K/yr is for data-record drift, NOT analysis-agreement

### Independent SE assumption
- [ ] Cross-cadence: SE_indep = √(SE₀² + SEₖ²) assumes zero covariance
- [ ] This assumption must be explicitly disclosed as a limitation
- [ ] Sign of actual covariance unknown; zero-covariance may be conservative or anti-conservative

### RSI score function
- [ ] STABLE: S_k = 1 - 0.4·r_k (r_k = |Δ_k|/PROT, so S_k ∈ (0.6, 1.0])
- [ ] INCONCLUSIVE: S_k = 0.5·max(0.4, min(1, PROT/W₉₀_k))
- [ ] UNSTABLE: S_k = 0.2/max(r_k, 1)
- [ ] REVERSAL: S_k = 0 (RSI capped at 0.30)
- [ ] Coverage factor: RSI = mean(S_k) · (k_valid/k_expected)
- [ ] DISCONTINUITY at STABLE/UNSTABLE boundary (jump from 0.60 to 0.20) — must disclose

## Output
Return a checklist with PASS/FAIL/CAVEAT for each item, plus any methodological corrections needed.
