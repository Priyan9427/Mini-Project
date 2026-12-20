# OceanX — Scientific Problem Definition

**Source:** Traced from OceanX_Research_Paper.tex Introduction + source code

---

## What OceanX addresses

OceanX tests *representation sensitivity*: whether an SST trend estimate is robust to equally defensible choices in how the observational data are represented (spatial resolution, temporal aggregation, observation window, sampling density, geographic domain).

A published trend estimated from one set of analytical choices (e.g., daily 0.25° resolution) may not hold under alternatives (e.g., weekly, monthly, 0.5°, 1.0°). OceanX systematically constructs alternatives and tests them under formal statistical criteria.

**Gap addressed:** Oceanographic studies rarely implement more than a handful of sensitivity checks. No standard framework exists for systematically comparing representation choices using formal equivalence tests.

---

## Operational definitions (from code and evidence)

### Representation
A complete specification of: spatial resolution + temporal cadence + geographic domain + observation window + sampling density. Defined in `oceanx/oceanx_engine/representation/`.

### Baseline representation
REP_0: Daily NOAA OISST v2.1 at 0.25° resolution, full Bay of Bengal domain (5–15°N, 80–90°E), 2021-01-01 to 2025-12-31, N=1826 observations.

### Alternative representation
Any of the seven designed dimensions applied to the baseline. Produces a new time series. Compared to REP_0 via TOST.

### STABLE
`p_TOST < 0.05`, equivalent to 90% CI for Δ_k lying entirely within [−PROT, +PROT] = [−0.010, +0.010] °C/yr.
In code: `stability_status = "STABLE"` when TOST passes before reversal and unstable checks.

### UNSTABLE
|Δ_k| ≥ PROT AND the 95% CI for Δ_k excludes zero (statistically significant difference exceeding the margin).

### INCONCLUSIVE
Neither STABLE nor UNSTABLE nor DIRECTIONAL_REVERSAL. The confidence interval is wide relative to the PROT margin.

### DIRECTIONAL_REVERSAL
Both baseline and alternative trends establish statistically significant opposite signs. Highest precedence classification.

### Classification precedence order (from code)
1. DIRECTIONAL_REVERSAL (checked first)
2. STABLE
3. UNSTABLE
4. INCONCLUSIVE (default if none above)

---

## What stability does and does not mean

| Statement | Correct? |
|---|---|
| STABLE means the two trends are identical | NO — it means the difference is within the exploratory PROT margin |
| INCONCLUSIVE means stable | NO — it means the evidence is insufficient to decide |
| INCONCLUSIVE means unstable | NO |
| RSI = 0.5996 is a probability | NO — it is a descriptive composite index |
| SCIENTIFICALLY_VALIDATED = 0 | CONFIRMED from governance_status in evidence |
| Five-year study establishes long-term climate attribution | NO — explicitly stated in paper and evidence |

---

## Governance status (from docs/evidence/seven_dimension_representation_evidence/results.json)

```json
{
  "operational_governance_status": "INCONCLUSIVE",
  "calibration_gate_status": "CALIBRATION_NOT_ACCEPTED",
  "scientifically_validated_count": 0,
  "prot_threshold_degc_per_year": 0.01
}
```
