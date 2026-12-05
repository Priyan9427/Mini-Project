"""
Prospective TOST power audit over the actual stored Phase 7.3 production results.

Reads ``docs/remediation/PHASE_7_3_EXPERIMENT_RESULTS.json`` (read-only) and
writes ``docs/remediation/POWER_ANALYSIS_RESULTS.json``.

Every standard error used here is a ``REAL_DATA_ESTIMATE``: it is the exact
``se_delta`` that the production TOST consumed when the Phase 7.3 experiment ran.
The Monte-Carlo power columns are ``SYNTHETIC_POWER_ESTIMATE`` values conditional
on that real standard error. The closed-form columns are
``THEORETICAL_APPROXIMATION``.

This script never writes to ``data/`` and never modifies an existing result file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from scipy import stats

from oceanx.oceanx_engine.analysis import power as P
from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE = REPO_ROOT / "docs" / "remediation" / "PHASE_7_3_EXPERIMENT_RESULTS.json"
OUTPUT = REPO_ROOT / "docs" / "remediation" / "POWER_ANALYSIS_RESULTS.json"

PRIMARY_EXPERIMENTS = ("EXP_T01", "EXP_T02", "EXP_S01", "EXP_S02")
MC_REPS = {"primary": 4000, "extended": 2000}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _se_for_power_at_zero(target: float) -> float:
    """Bisect the standard error at which TOST equivalence power (delta=0) equals ``target``.

    Solved numerically against the module's own closed form so the reported
    threshold can never drift from :func:`power.tost_equivalence_power`.
    """
    if not (0.0 < target < 1.0):
        raise ValueError("target power must lie strictly between 0 and 1")
    lo, hi = 1e-12, DEFAULT_PROT_THRESHOLD  # power(0, ~0)=1 ; power(0, PROT)=0
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if P.tost_equivalence_power(0.0, mid) >= target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _profile_from_experiment(exp: Dict[str, Any], mc_reps: int) -> P.CadencePowerProfile:
    method = str(exp.get("uncertainty_method", ""))
    comparison_kind = "same_cadence" if method == "paired" else "cross_cadence"
    se = float(exp["se_delta"])
    return P.build_cadence_profile(
        cadence_id=exp["experiment_id"],
        representation_id=exp["factor_alternative"],
        standard_error=se,
        comparison_kind=comparison_kind,  # type: ignore[arg-type]
        standard_error_method=method,
        uncertainty_source_class=P.EVIDENCE_REAL_DATA_ESTIMATE,
        observed_delta=float(exp["delta_trend"]),
        n_baseline=int(exp["n_baseline"]),
        n_alternative=int(exp["n_alternative"]),
        representation_configuration=f"{exp['factor_baseline']} vs {exp['factor_alternative']}",
        statistical_method=(
            "Schuirmann TOST, production se_choice='independent' "
            "(sqrt of multi-scale MBB trend variances)"
            if comparison_kind == "cross_cadence"
            else "Schuirmann TOST, production se_choice='auto' -> paired PMBB SE"
        ),
        prot_threshold=DEFAULT_PROT_THRESHOLD,
        alpha=P.DEFAULT_ALPHA,
        power_target=P.DEFAULT_POWER_TARGET,
        mc_reps=mc_reps,
        seed=20260101,
        assumptions=[
            f"Observed production delta = {exp['delta_trend']:+.6f} C/yr.",
            f"Observed production TOST p-value = {exp['tost_p_value']:.6f}.",
            f"Observed production classification = {exp['stability_status']}.",
        ],
        limitations=[
            "The stored se_delta is a single realized uncertainty; it is treated as the known SE.",
            "Power is conditional on this design and does not re-estimate the covariance.",
        ],
    )


def _pairing_evidence(exp: Dict[str, Any]) -> Dict[str, Any]:
    se1 = float(exp["hac_se_baseline"])
    se2 = float(exp["hac_se_alternative"])
    independent_hac = (se1 * se1 + se2 * se2) ** 0.5
    method = str(exp.get("uncertainty_method", ""))
    record: Dict[str, Any] = {
        "experiment_id": exp["experiment_id"],
        "uncertainty_method": method,
        "hac_se_baseline": se1,
        "hac_se_alternative": se2,
        "independent_hac_se": independent_hac,
        "production_tost_se": float(exp["se_delta"]),
    }
    if method == "paired":
        record["pairing_benefit_factor"] = (
            independent_hac / float(exp["se_delta"]) if exp["se_delta"] > 0 else None
        )
        record["interpretation"] = (
            "Empirical demonstration that joint paired resampling removes the "
            "representation covariance: the paired SE is far below the "
            "covariance-free independent SE."
        )
    else:
        record["pairing_benefit_factor"] = None
        record["interpretation"] = (
            "Cross-cadence design has no contemporaneous 1-to-1 pairing; production "
            "therefore routes to the covariance-free independent SE. A pairing benefit "
            "is not estimable and must not be assumed."
        )
    return record


def main() -> int:
    source_hash_before = _sha256(SOURCE)
    data = json.loads(SOURCE.read_text(encoding="utf-8"))

    primary: List[P.CadencePowerProfile] = []
    extended: List[P.CadencePowerProfile] = []
    pairing: List[Dict[str, Any]] = []

    for exp in data["experiments"]:
        if exp.get("stability_status") == "PHYSICALLY_UNSUPPORTED":
            continue
        se = exp.get("se_delta")
        if se is None or not isinstance(se, (int, float)) or se != se or se <= 0:
            continue
        pairing.append(_pairing_evidence(exp))
        if exp["experiment_id"] in PRIMARY_EXPERIMENTS:
            primary.append(_profile_from_experiment(exp, MC_REPS["primary"]))
        else:
            extended.append(_profile_from_experiment(exp, MC_REPS["extended"]))

    threshold_se_50 = _se_for_power_at_zero(0.50)
    threshold_se_80 = _se_for_power_at_zero(P.DEFAULT_POWER_TARGET)
    single_fit_se = float(data["baseline_finding"]["hac_se_c_per_year"])
    independent_floor = (2.0 ** 0.5) * single_fit_se

    result = P.PowerAnalysisResult(
        dataset_identity=data["metadata"]["dataset"],
        analysis_period=data["metadata"]["study_period"],
        prot_threshold=float(data["metadata"]["prot_threshold"]),
        alpha=P.DEFAULT_ALPHA,
        power_target=P.DEFAULT_POWER_TARGET,
        profiles=primary + extended,
        notes=[
            "Primary profiles: REP_1 (weekly), REP_2 (monthly), REP_3 (0.50 deg), REP_4 (1.00 deg).",
            "Extended profiles: windows, reduced sampling, missingness and spatial subsets.",
            "PROT, alpha, Model A, se_choice routing, PMBB and classification are unchanged.",
            "This file is diagnostic evidence only; it does not alter any stability verdict.",
        ],
    )

    payload = result.to_dict()
    payload["provenance"] = {
        "source_evidence": str(SOURCE.relative_to(REPO_ROOT)).replace("\\", "/"),
        "source_evidence_sha256": source_hash_before,
        "source_evidence_sha256_after": _sha256(SOURCE),
        "source_unchanged": source_hash_before == _sha256(SOURCE),
        "phase_7_3_git_commit": data["metadata"].get("git_commit"),
    }
    payload["decision_boundary"] = {
        "tost_normal_z_one_sided": float(stats.norm.ppf(1.0 - P.DEFAULT_ALPHA)),
        "se_at_which_equivalence_power_reaches_zero": DEFAULT_PROT_THRESHOLD
        / float(stats.norm.ppf(1.0 - P.DEFAULT_ALPHA)),
        "se_for_50pct_equivalence_power_at_delta_zero": threshold_se_50,
        "se_for_80pct_equivalence_power_at_delta_zero": threshold_se_80,
        "baseline_single_fit_hac_se": single_fit_se,
        "independent_se_floor_for_two_fits": independent_floor,
        "ratio_independent_floor_to_80pct_requirement": independent_floor / threshold_se_80,
        "interpretation": (
            "At delta=0 TOST equivalence power is 2*Phi(PROT/SE - z) - 1. It is exactly "
            "zero when the 90% half-width z*SE equals PROT, and rises as SE falls. A "
            "cross-cadence comparison using the covariance-free independent SE (floor "
            "sqrt(2)*SE_single for two equal single-fit SEs) cannot approach the stated "
            "power requirement on this 5-year record; the ratio above is how far the "
            "floor sits above the SE needed for 80% power."
        ),
    }
    payload["pairing_evidence"] = pairing

    OUTPUT.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")
    print(f"Profiles: {len(primary)} primary + {len(extended)} extended")
    print(f"Equivalence power is 0 below SE = {DEFAULT_PROT_THRESHOLD / float(stats.norm.ppf(1.0 - P.DEFAULT_ALPHA)):.6f} C/yr")
    print(f"  SE for 50% power at delta=0 = {threshold_se_50:.6f} C/yr")
    print(f"  SE for 80% power at delta=0 = {threshold_se_80:.6f} C/yr")
    print(f"Independent floor = {independent_floor:.6f} C/yr "
          f"({independent_floor/threshold_se_80:.2f}x the 80% requirement)")
    for profile in primary:
        print(
            f"  {profile.cadence_id:10} {profile.comparison_kind:13} "
            f"SE={profile.observed_standard_error:.6f} "
            f"equiv@0={profile.equivalence_power_at_zero:.4f} "
            f"mde_eq={profile.minimum_detectable_equivalence_delta} "
            f"mde_det={profile.minimum_detectable_difference:.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
