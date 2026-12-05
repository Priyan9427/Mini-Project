"""Regenerate Phase 7.2-7.4 scientific evidence into a dedicated output directory.

This script never overwrites committed evidence. Phase 7.2 is re-executed from the
original generator with the declared seed and replication count, writing to the
``--out`` directory, then compared field-by-field against the committed result.
Phase 7.3 and 7.4 are regenerated at the *inference decision* stage from the
committed effect sizes (declared ``REGENERATED_COMPONENT``); their upstream
real-data series are not re-executed.

Usage
-----
    .\\.venv\\Scripts\\python.exe scripts/regenerate_phase7_evidence.py --phase all
    .\\.venv\\Scripts\\python.exe scripts/regenerate_phase7_evidence.py --phase 7.2 --replications 100

Exit codes
----------
0  all requested regenerations matched their declared acceptance criteria
1  a comparison failed
2  a phase could not be regenerated (blocked)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.benchmarks import scenarios as sc  # noqa: E402
from oceanx.benchmarks.reproducibility import (  # noqa: E402
    ValidationStatus,
    evaluate_criteria,
    run_benchmark,
)

DEFAULT_OUT = REPO_ROOT / "docs" / "remediation" / "reproducibility" / "phase7"
PHASE72_COMMITTED = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json"


def _load_phase72_module():
    path = REPO_ROOT / "scripts" / "run_phase7_2_comprehensive_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase72_benchmark", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load Phase 7.2 generator from {path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check(
    checks: List[Dict[str, Any]],
    check_id: str,
    actual: Any,
    expected: Any,
    *,
    tolerance: float = 0.0,
) -> None:
    if isinstance(expected, float) or isinstance(actual, float):
        try:
            passed = abs(float(actual) - float(expected)) <= tolerance
        except (TypeError, ValueError):
            passed = False
        detail = f"actual={actual!r} expected={expected!r} abs_tol={tolerance:g}"
    else:
        passed = actual == expected
        detail = f"actual={actual!r} expected={expected!r} exact"
    checks.append(
        {"check_id": check_id, "passed": bool(passed), "detail": detail}
    )


def regenerate_phase72(out_dir: Path, replications: int) -> Tuple[Dict[str, Any], bool]:
    if not PHASE72_COMMITTED.exists():
        raise RuntimeError(f"Committed Phase 7.2 evidence missing at {PHASE72_COMMITTED}.")
    committed = json.loads(PHASE72_COMMITTED.read_text(encoding="utf-8"))

    out_dir.mkdir(parents=True, exist_ok=True)
    regenerated_path = out_dir / "PHASE_7_2_REGENERATED.json"
    module = _load_phase72_module()
    regenerated = module.run_comprehensive_benchmark(
        seed=42, replications=replications, output_path=regenerated_path
    )

    checks: List[Dict[str, Any]] = []
    cm_c = committed["confusion_matrix"]
    cm_r = regenerated["confusion_matrix"]
    for key in (
        "true_unstable_tp",
        "false_unstable_fp",
        "true_stable_tn",
        "false_stable_fn",
        "inconclusive",
        "decided_total",
    ):
        _check(checks, f"confusion.{key}", cm_r[key], cm_c[key])
    for key in (
        "accuracy_decided",
        "sensitivity_unstable_recall",
        "specificity_stable_recall",
        "precision_unstable",
        "precision_stable",
        "critical_false_stable_rate",
    ):
        _check(checks, f"confusion.{key}", cm_r[key], cm_c[key], tolerance=1e-10)

    attr_c = committed["attribution_performance"]
    attr_r = regenerated["attribution_performance"]
    _check(checks, "attribution.total_evaluations", attr_r["total_evaluations"], attr_c["total_evaluations"])
    _check(checks, "attribution.correct_attributions", attr_r["correct_attributions"], attr_c["correct_attributions"])
    _check(checks, "attribution.overall_accuracy", attr_r["overall_accuracy"], attr_c["overall_accuracy"], tolerance=1e-12)

    scen_c = {s["scenario_id"]: s for s in committed["scenarios"]}
    scen_r = {s["scenario_id"]: s for s in regenerated["scenarios"]}
    _check(checks, "scenario_ids", sorted(scen_r), sorted(scen_c))
    for scenario_id in sorted(scen_c):
        c = scen_c[scenario_id]
        r = scen_r[scenario_id]
        for field in (
            "replications",
            "stable_count",
            "unstable_count",
            "reversal_count",
            "inconclusive_count",
        ):
            _check(checks, f"{scenario_id}.{field}", r[field], c[field])
        for field in (
            "mean_delta_estimated",
            "std_delta_estimated",
            "mean_tost_p_value",
            "mean_rsi",
            "stable_rate",
            "unstable_rate",
            "reversal_rate",
            "inconclusive_rate",
            "attribution_accuracy",
        ):
            _check(checks, f"{scenario_id}.{field}", r[field], c[field], tolerance=1e-10)
        _check(
            checks,
            f"{scenario_id}.threshold_sensitivity",
            r["threshold_sensitivity"],
            c["threshold_sensitivity"],
        )

    failed = [c for c in checks if not c["passed"]]
    report = {
        "schema_version": "oceanx.phase7.regeneration.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "7.2",
        "reproducibility_class": "REGENERATED_END_TO_END",
        "seed": 42,
        "replications": replications,
        "committed_evidence": str(PHASE72_COMMITTED.relative_to(REPO_ROOT)),
        "regenerated_evidence": str(regenerated_path.relative_to(REPO_ROOT)),
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "checks": checks,
        "provenance_limitations": [
            "The original generator hard-codes benchmark_metadata.execution_date='2026-11-22' "
            "and git_commit='cb12426'; regenerated metadata therefore does not record the actual "
            "regeneration time or commit.",
            "The 'temporal cadence' scenarios pass same-cadence daily series labelled with PMBB, "
            "so they exercise the paired route rather than the cross-cadence independent route.",
        ],
    }
    comparison_path = out_dir / "PHASE_7_2_COMPARISON.json"
    comparison_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Phase 7.2: {len(checks) - len(failed)}/{len(checks)} checks passed "
        f"({regenerated['benchmark_metadata']['duration_seconds']:.1f}s generation)."
    )
    for item in failed[:10]:
        print(f"  FAIL {item['check_id']}: {item['detail']}")
    return report, not failed


def regenerate_component_phase(phase: str, out_dir: Path) -> Tuple[Dict[str, Any], bool]:
    benchmark_id = {
        "7.3": "T2-PHASE7.3-DECISION-REGEN",
        "7.4": "T2-PHASE7.4-DECISION-REGEN",
    }[phase]
    spec = sc.SPEC_BY_ID[benchmark_id]
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[benchmark_id])
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"PHASE_{phase.replace('.', '_')}_REGENERATED.json"
    path.write_text(
        json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    ok = result.validation_status == ValidationStatus.PASSED
    print(f"Phase {phase}: {result.validation_status.value} ({path.name})")
    for outcome in result.failed_criteria:
        print(f"  FAIL {outcome.criterion_id}: {outcome.detail}")
    return {"benchmark_id": benchmark_id, "status": result.validation_status.value}, ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["7.2", "7.3", "7.4", "all"], default="all")
    parser.add_argument("--replications", type=int, default=100)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    out_dir = args.out.resolve()
    if out_dir == (REPO_ROOT / "docs" / "remediation").resolve():
        raise SystemExit(
            "Refusing to write into docs/remediation directly; committed evidence must not be overwritten."
        )
    out_dir.mkdir(parents=True, exist_ok=True)

    phases = ["7.2", "7.3", "7.4"] if args.phase == "all" else [args.phase]
    all_ok = True
    summary: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phases": {},
    }

    for phase in phases:
        try:
            if phase == "7.2":
                report, ok = regenerate_phase72(out_dir, args.replications)
                summary["phases"][phase] = {
                    "checks_total": report["checks_total"],
                    "checks_failed": report["checks_failed"],
                    "passed": ok,
                }
            else:
                report, ok = regenerate_component_phase(phase, out_dir)
                summary["phases"][phase] = {**report, "passed": ok}
        except Exception as exc:  # noqa: BLE001 - reported as blocked
            all_ok = False
            summary["phases"][phase] = {
                "blocked": True,
                "reason": f"{type(exc).__name__}: {exc}",
                "passed": False,
            }
            print(f"Phase {phase}: BLOCKED ({type(exc).__name__}: {exc})")
            continue
        all_ok = all_ok and ok

    summary_path = out_dir / "PHASE7_REGENERATION_SUMMARY.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Summary: {summary_path}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
