"""
Synthetic dependence / scenario power simulation for the OceanX TOST audit.

Drives the **actual** production inference path for every realization:
``simulate -> compute_paired_trend_inference -> classify_finding_stability``.

Writes ``docs/remediation/POWER_ANALYSIS_SYNTHETIC_RESULTS.json``.
All output is ``SYNTHETIC_POWER_ESTIMATE`` and is never oceanographic evidence.
This script never reads or writes ``data/``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from oceanx.oceanx_engine.analysis import power as P

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "docs" / "remediation" / "POWER_ANALYSIS_SYNTHETIC_RESULTS.json"

PROT = P.DEFAULT_PROT_THRESHOLD
ALPHA = P.DEFAULT_ALPHA
POWER_TARGET = P.DEFAULT_POWER_TARGET


def _base(phi: float, sigma: float, trend: float = 0.08073837867954167,
          amplitude: float = 0.7207642169376748, missing_mode: str = "none",
          missing_fraction: float = 0.0) -> P.HarmonicSeriesSpec:
    return P.HarmonicSeriesSpec(
        n_days=1826,
        start="2021-01-01",
        intercept_c=28.0,
        trend_c_per_year=trend,
        seasonal_amplitude_c=amplitude,
        seasonal_phase_rad=2.8356121154859815,
        ar1_phi=phi,
        innovation_sigma_c=sigma,
        missing_mode=missing_mode,  # type: ignore[arg-type]
        missing_fraction=missing_fraction,
    )


SCENARIOS: List[Dict[str, Any]] = [
    {
        "name": "S1_TRUE_EQUIVALENCE_LOW_AR",
        "scenario_class": "true_equivalence",
        "description": "True delta=0, weak dependence AR(1) phi=0.20, no missingness.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.20, 0.35),
        "deltas": (0.0, 0.002, 0.005, 0.008, 0.015),
        "n_reps": 60,
        "boot": 40,
    },
    {
        "name": "S2_NEAR_BOUNDARY_EQUIVALENCE",
        "scenario_class": "near_boundary_equivalence",
        "description": "True delta near the corridor edge (0.008), weak dependence.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.20, 0.35),
        "deltas": (0.005, 0.008, 0.010, 0.012),
        "n_reps": 60,
        "boot": 40,
    },
    {
        "name": "S3_TRUE_NON_EQUIVALENCE",
        "scenario_class": "true_non_equivalence",
        "description": "True delta outside the corridor (0.015, 0.020), weak dependence.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.20, 0.35),
        "deltas": (0.012, 0.015, 0.020, 0.050),
        "n_reps": 60,
        "boot": 40,
    },
    {
        "name": "S4_TREND_REVERSAL",
        "scenario_class": "trend_reversal",
        "description": "Baseline +0.08 C/yr, alternative -0.08 C/yr (daily, same cadence).",
        "cadence": "daily",
        "comparison_kind": "same_cadence",
        "representation_id": "REP_3",
        "base": _base(0.20, 0.35),
        "deltas": (-0.16,),
        "n_reps": 60,
        "boot": 40,
        "representation_noise_sigma_c": 0.004,
    },
    {
        "name": "S5_LOW_SIGNAL_HIGH_NOISE",
        "scenario_class": "low_signal_high_noise",
        "description": "True delta=0 but strong dependence phi=0.85 and sigma=1.20.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.85, 1.20),
        "deltas": (0.0, 0.005, 0.010),
        "n_reps": 60,
        "boot": 40,
    },
    {
        "name": "S6_DEPENDENCE_SENSITIVE",
        "scenario_class": "dependence_sensitive",
        "description": "True delta=0, strong red noise phi=0.85, sigma=0.55.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.85, 0.55),
        "deltas": (0.0, 0.005, 0.010, 0.015),
        "n_reps": 60,
        "boot": 40,
    },
    {
        "name": "S7_SAME_CADENCE_PAIRED",
        "scenario_class": "true_equivalence",
        "description": "Daily spatial coarsening (same cadence) with joint paired resampling.",
        "cadence": "daily",
        "comparison_kind": "same_cadence",
        "representation_id": "REP_3",
        "base": _base(0.20, 0.35),
        "deltas": (0.0, 0.005, 0.008, 0.012),
        "n_reps": 60,
        "boot": 40,
        "representation_noise_sigma_c": 0.004,
    },
    {
        "name": "S8_MONSOON_MISSINGNESS",
        "scenario_class": "dependence_sensitive",
        "description": "Strong red noise with 30% monsoon-season dropout.",
        "cadence": "weekly",
        "comparison_kind": "cross_cadence",
        "representation_id": "REP_1",
        "base": _base(0.85, 0.55, missing_mode="monsoon", missing_fraction=0.30),
        "deltas": (0.0, 0.010),
        "n_reps": 60,
        "boot": 40,
    },
]


def main() -> int:
    output: Dict[str, Any] = {
        "method_id": P.POWER_ANALYSIS_METHOD_ID,
        "method_version": P.POWER_ANALYSIS_VERSION,
        "evidence_class": P.EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
        "prot_threshold": PROT,
        "alpha": ALPHA,
        "power_target": POWER_TARGET,
        "warning": "SYNTHETIC. These are not oceanographic observations.",
        "scenarios": [],
    }

    for scenario in SCENARIOS:
        spec = P.ProductionPowerSpec(
            cadence=scenario["cadence"],
            comparison_kind=scenario["comparison_kind"],
            representation_id=scenario["representation_id"],
            base_spec=scenario["base"],
            representation_noise_sigma_c=float(scenario.get("representation_noise_sigma_c", 0.0)),
            pairing=scenario.get("pairing", "shared_source"),
            n_reps=int(scenario["n_reps"]),
            bootstrap_replications=int(scenario["boot"]),
            seed=20260102,
        )
        simulation = P.run_production_power_simulation(spec, deltas=scenario["deltas"])
        output["scenarios"].append(
            {
                "name": scenario["name"],
                "scenario_class": scenario["scenario_class"],
                "description": scenario["description"],
                "evidence_class": P.EVIDENCE_SYNTHETIC_POWER_ESTIMATE,
                "dgp": simulation["dgp"],
                "seed": simulation["seed"],
                "n_reps": simulation["n_reps"],
                "bootstrap_replications": simulation["bootstrap_replications"],
                "results": simulation["results"],
            }
        )
        print(f"completed {scenario['name']}")

    output["summary"] = {
        "n_scenarios": len(output["scenarios"]),
        "scenario_classes": sorted({s["scenario_class"] for s in output["scenarios"]}),
        "interpretation": (
            "Cross-cadence scenarios use the production independent-SE route and are "
            "expected to be dominated by INCONCLUSIVE. Same-cadence scenarios use the "
            "production paired PMBB route and can reach STABLE. Reversal scenarios test "
            "the DIRECTIONAL_REVERSAL precedence."
        ),
    }

    OUTPUT.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
