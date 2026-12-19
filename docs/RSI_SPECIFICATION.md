# OceanX V2 — Representation Stability Index (RSI) Specification

**Document ID:** `DOC-SPEC-RSI`  
**Version:** 1.1.0  
**Date:** 2026-11-20  
**Status:** **AUTHORITATIVE SCIENTIFIC SPECIFICATION (RATIFIED OPTION A)**  
**Governing Standard:** Metrological Stability & Representation Invariance

---

## 1. Scope, Purpose & Epistemological Boundaries

The **Representation Stability Index (RSI)** is a normalized metric $\in [0.0, 1.0]$ quantifying the degree to which an oceanographic trend finding remains invariant when the underlying empirical evidence is aggregated or coarsened across alternative temporal and spatial representations.

### What RSI Measures:
1. **Representation Invariance:** Proximity of alternative representation trend estimates ($\hat\beta_k$) to the baseline daily 0.25° finding ($\hat\beta_0$) relative to the predefined equivalence corridor $\text{PROT} = \pm 0.010^\circ\text{C/yr}$.
2. **Statistical Confidence in Equivalence:** Schuirmann TOST rejection criteria and confidence interval tightness.
3. **Qualitative Directional Robustness:** Penalization of directional sign flips.
4. **Evidence Completeness:** Explicit coverage discount when representations are missing or fail to converge.

### What RSI Does NOT Measure:
- RSI is **NOT** a probability of scientific truth or physical correctness.
- RSI is **NOT** a measure of sensor accuracy or instrumental error.
- RSI does **NOT** assert causality; it quantifies multiscale sensitivity within a single-factor comparison design.

---

## 2. Mathematical Definition

### 2.1 Inputs
For an experiment with baseline $\text{REP\_0}$ and alternative set $\mathcal{K} = \{\text{REP\_1}, \text{REP\_2}, \text{REP\_3}, \text{REP\_4}\}$:
- $\hat\beta_0$: Baseline trend estimate (°C/year).
- $\hat\beta_k$: Alternative representation trend estimate (°C/year).
- $\Delta_k = \hat\beta_k - \hat\beta_0$: Trend difference (°C/year).
- $\text{SE}_k$: Approved standard error (paired for same-cadence $\text{REP\_3}, \text{REP\_4}$; independent for cross-cadence $\text{REP\_1}, \text{REP\_2}$).
- $\text{PROT} = 0.010^\circ\text{C/year}$: equivalence tolerance. It is exploratory: no derivation supports it (SDR-011 in `docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`).
- $\text{status}_k \in \{\text{STABLE}, \text{UNSTABLE}, \text{INCONCLUSIVE}, \text{DIRECTIONAL\_REVERSAL}, \text{INVALID}\}$.

### 2.2 Per-Representation Stability Score ($S_k$)
Let $r_k = \frac{|\Delta_k|}{\text{PROT}}$ be the normalized discrepancy ratio.

The individual score $S_k \in [0.0, 1.0]$ maps to strictly non-overlapping, monotonically decreasing brackets based on the four-tier classification:

$$S_k = \begin{cases}
1.0 - 0.40 \cdot r_k & \text{if } \text{status}_k = \text{STABLE} \quad (r_k < 1.0, \, p_{\text{TOST}} < 0.05) \implies S_k \in (0.60, 1.00] \\
0.50 \cdot \max\left(0.40, \, \min\left(1.0, \, \frac{\text{PROT}}{W_{90, k}}\right)\right) & \text{if } \text{status}_k = \text{INCONCLUSIVE} \implies S_k \in [0.20, 0.50] \\
\frac{0.20}{r_k} & \text{if } \text{status}_k = \text{UNSTABLE} \quad (r_k \ge 1.0) \implies S_k \in (0.00, 0.20] \\
0.00 & \text{if } \text{status}_k = \text{DIRECTIONAL\_REVERSAL} \\
\text{NaN} & \text{if } \text{status}_k = \text{INVALID}
\end{cases}$$

where $W_{90, k} = \max(|\text{ci\_90\_lower}|, |\text{ci\_90\_upper}|)$ represents the maximum extent of the 90% confidence interval (fallback $S_k = 0.35$ if CI bounds are non-finite or unavailable).

> [!NOTE] Positive Numerical Guard for `UNSTABLE` ($S_k \ge 0.001$)
> The reference implementation (`rsi.py:74`) applies a positive numerical floor guard $\max(0.001, 0.20 / r_k)$ when clipping `UNSTABLE` scores into $[0.001, 0.20]$. This preserves the strict open lower bound $S_k > 0.00$ across arbitrary finite discrepancies ($r_k > 200$) and keeps `UNSTABLE` scores numerically distinct from `DIRECTIONAL_REVERSAL` ($S_k = 0.00$).

> [!NOTE] Intentional Discontinuity at the Equivalence Boundary ($r_k = 1.0$)
> As $r_k \to 1.0^-$ from below under `STABLE`, $S_k \to 0.60^+$. At $r_k = 1.0$ under `UNSTABLE`, $S_k = 0.20$. This $0.40$ jump is mathematically intentional: in Schuirmann's two one-sided tests (TOST), rejecting the null hypothesis ($p_{\text{TOST}} < 0.05$) represents a rigorous demonstration of equivalence. Once the point estimate breaches $\text{PROT}$ ($r_k \ge 1.0$) with statistical significance, the finding transitions discretely from equivalence to non-equivalence. If the breach lacks statistical significance, the finding transitions to `INCONCLUSIVE` ($S_k \in [0.20, 0.50]$).

### 2.3 Dimensional Decomposition
- **Temporal Stability Sub-Index ($\text{RSI}_{\text{temporal}}$):**
  $$\text{RSI}_{\text{temporal}} = \frac{1}{|K_{\text{temporal, valid}}|} \sum_{k \in \{\text{REP\_1}, \text{REP\_2}\} \cap \text{Valid}} S_k$$
- **Spatial Stability Sub-Index ($\text{RSI}_{\text{spatial}}$):**
  $$\text{RSI}_{\text{spatial}} = \frac{1}{|K_{\text{spatial, valid}}|} \sum_{k \in \{\text{REP\_3}, \text{REP\_4}\} \cap \text{Valid}} S_k$$

### 2.4 Overall Experiment RSI & Coverage Discount
Let $K_{\text{valid}}$ be the count of successfully evaluated alternative representations ($K_{\text{valid}} \le 4$).
The unadjusted mean is:
$$\text{RSI}_{\text{raw}} = \frac{1}{K_{\text{valid}}} \sum_{k \in \text{Valid}} S_k$$

The coverage ratio is bounded in $[0.0, 1.0]$:
$$C = \min\left(1.0, \, \frac{K_{\text{valid}}}{N_{\text{expected}}}\right) \quad (C = 0.0 \text{ if } N_{\text{expected}} \le 0)$$
with canonical baseline $N_{\text{expected}} = 4$.

The coverage-adjusted RSI is:
$$\text{RSI}_{\text{adjusted}} = \text{RSI}_{\text{raw}} \times C$$

### 2.5 Reversal Dominance Cap
If any representation exhibits a confirmed `DIRECTIONAL_REVERSAL`, the overall experiment score is capped at $0.30$:
$$\text{RSI}_{\text{final}} = \begin{cases}
\min(0.30, \, \text{RSI}_{\text{adjusted}}) & \text{if } \exists k: \text{status}_k = \text{DIRECTIONAL\_REVERSAL} \\
\text{RSI}_{\text{adjusted}} & \text{otherwise}
\end{cases}$$

If $K_{\text{valid}} = 0$, $\text{RSI}_{\text{final}} = 0.0$ (with status `UNAVAILABLE`).

---

## 3. Qualitative Scale & Interpretation Guide

> **Important design-ceiling note:** With the canonical four representations (weekly,
> monthly, 0.5°, 1.0°), the maximum achievable RSI is approximately 0.75 when all
> four are STABLE, and approximately 0.60 when only the two spatial comparisons are
> STABLE and the two temporal comparisons are INCONCLUSIVE (the structural outcome
> at five years). An RSI near 0.60 therefore reflects the **data-imposed ceiling**
> for a 5-year pilot, not "moderate stability." Read the RSI alongside the
> per-experiment TOST power values.

| RSI Range | Classification Category | Oceanographic Interpretation |
|---|---|---|
| **0.80 – 1.00** | **Robustly Stable** | Findings are quantitatively invariant across both temporal aggregation and spatial coarsening. High confidence that results do not depend on chosen representation scale. Requires STABLE results on temporal comparisons — which demands records of many decades at typical SST autocorrelation levels. |
| **0.60 – 0.79** | **Spatially Stable / Temporally Power-Limited** | Spatial representations are equivalent; temporal comparisons have insufficient power to decide (not evidence of instability). RSI near 0.60 is the structural ceiling for a 5-year pilot with INCONCLUSIVE temporal tests. Do not interpret as "moderately stable." |
| **0.40 – 0.59** | **Representation-Sensitive** | Substantial scale sensitivity or high observational uncertainty; findings should be reported with scale caveats. |
| **0.20 – 0.39** | **Unstable** | Statistically significant divergence exceeding practical tolerance. Finding cannot be generalized across scales. |
| **0.00 – 0.19** | **Severe Instability / Reversal** | Critical scale sensitivity, including directional reversal of warming/cooling. Finding is scale-dependent. |

---

## 4. Boundary & Edge Case Behavior

1. **Perfect Invariance:** All 4 alternatives identical to baseline ($\Delta_k = 0, \text{SE}_k \to 0$):
   $S_k = 1.0 \implies \text{RSI}_{\text{temporal}} = 1.0, \text{RSI}_{\text{spatial}} = 1.0, \text{RSI}_{\text{final}} = 1.0$.
2. **All Unstable:** All alternatives have $|\Delta_k| = 2 \times \text{PROT} = 0.020^\circ\text{C/yr}$:
   $r_k = 2.0 \implies S_k = 0.20 / 2.0 = 0.10 \implies \text{RSI}_{\text{final}} = 0.10$.
3. **Directional Sign Flip:** One alternative flips warming to cooling ($S_{\text{rev}} = 0.0$), others stable ($S_k = 0.90$):
   $\text{RSI}_{\text{raw}} = (0.90 \times 3 + 0.0) / 4 = 0.675$.
   Reversal dominance applies: $\text{RSI}_{\text{final}} = \min(0.30, 0.675) = 0.30$.
4. **Missing Representation:** 3 representations stable ($S_k = 1.0$), 1 failed ($K_{\text{valid}} = 3$):
   $\text{RSI}_{\text{raw}} = 1.0$, $C = 3/4 = 0.75 \implies \text{RSI}_{\text{final}} = 0.75$.
   Honest penalization: an incomplete experiment cannot claim 100% stability.
