# PROT Margin — Source Audit

**Source files:** `oceanx/oceanx_engine/analysis/stability.py` (line 35), `oceanx/oceanx_engine/analysis/rsi.py` (line 27), `oceanx/api/schemas.py` (line 157)  
**Audit date:** 2026-12-19

---

## Definition location

`stability.py` line 35:
```python
DEFAULT_PROT_THRESHOLD: float = 0.010  # °C/year
```

Docstring: "Frozen Pilot Practical Regional Ocean Tolerance"

`rsi.py` line 27:
```python
DEFAULT_PROT_THRESHOLD: float = 0.010  # °C/year
```

API schema (schemas.py line 157):
```python
prot_threshold: float = Field(default=0.010, ge=0.001, le=0.100, description="PROT margin in °C/year")
```

---

## Derivation status

**SDR-011:** Referenced in CLAUDE.md ("PROT = ±0.010 °C/yr: exploratory margin (SDR-011, no derivation)"), in `docs/DEMONSTRATION_GUIDE.md` ("The threshold is exploratory: no source justifies it (SDR-011)"), and in the oceanx-statistical-review skill file.

The SDR-011 designator is an internal project decision record. No external scientific publication or validated measurement uncertainty supports the specific choice of ±0.010 °C/year as a physically grounded threshold.

**What it is NOT:**
- It is not derived from GCOS ±0.010 K/decade climate data record stability requirements (note: GCOS threshold is per decade, not per year).
- It is not derived from OISST v2.1 formal uncertainty estimates.
- It is not a validated practical equivalence threshold from prior oceanographic literature.

---

## Sensitivity analysis (from docs/evidence/margin_sensitivity/results.json)

STABLE classifications at different PROT margins (Model A, 22 experiments):

| PROT margin (°C/yr) | STABLE | INCONCLUSIVE | UNSTABLE | STABLE experiments |
|---|---|---|---|---|
| 0.001 | 3 | 18 | 0 | EXP_S01, EXP_S02, EXP_S03 |
| 0.002 | 3 | 18 | 0 | EXP_S01, EXP_S02, EXP_S03 |
| 0.005 | 3 | 18 | 0 | EXP_S01, EXP_S02, EXP_S03 |
| 0.010 | 3 | 18 | 0 | EXP_S01, EXP_S02, EXP_S03 |

**Key finding:** The three STABLE experiments (spatial coarsenings at 0.5°, 1.0°, 2.0°) are STABLE at ALL tested margins from ±0.001 to ±0.010 °C/yr. Their CIs are so narrow (~10⁻⁴ °C/yr) that the STABLE classification is robust to any reasonable margin.

The 18 INCONCLUSIVE experiments remain INCONCLUSIVE at all tested margins because their SE (~0.08 °C/yr for cross-cadence) overwhelmingly exceeds any plausible PROT value.

**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

---

## Approved manuscript language

Permitted: "The exploratory equivalence margin PROT = ±0.010 °C/yr was selected as a pilot working threshold (SDR-011) without formal empirical derivation."

Not permitted: "PROT corresponds to the GCOS climate data record stability requirement" or any claim of validated scientific basis.
