"""Execute the OceanX reproducible scientific validation harness.

Usage
-----
    .\\.venv\\Scripts\\python.exe scripts/run_reproducibility_harness.py --tier tier_1
    .\\.venv\\Scripts\\python.exe scripts/run_reproducibility_harness.py --tier tier_2
    .\\.venv\\Scripts\\python.exe scripts/run_reproducibility_harness.py --benchmark T1-TOST-BOUNDARY-MATRIX

Outputs
-------
For every executed benchmark:
    <out>/<BENCHMARK_ID>.result.json   machine-readable result + declaration
    <out>/<BENCHMARK_ID>.summary.md   human-readable summary
Plus ``<out>/RUN_MANIFEST.json``.

Exit codes
----------
0  all executed benchmarks PASSED
1  at least one benchmark FAILED
2  at least one benchmark BLOCKED (or invalid invocation)

Tier 3 requires ``OCEANX_ENABLE_TIER3=1`` and is never run implicitly.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.benchmarks import scenarios as sc  # noqa: E402
from oceanx.benchmarks.reproducibility import (  # noqa: E402
    BenchmarkResult,
    Tier,
    ValidationStatus,
    run_benchmark,
    write_result,
    write_run_manifest,
)

DEFAULT_OUT = REPO_ROOT / "docs" / "remediation" / "reproducibility"

TIER_ALIASES = {
    "tier_1": Tier.TIER_1,
    "tier_2": Tier.TIER_2,
    "tier_3": Tier.TIER_3,
    "tier1": Tier.TIER_1,
    "tier2": Tier.TIER_2,
    "tier3": Tier.TIER_3,
}


def _guard_output_dir(out_dir: Path) -> Path:
    resolved = out_dir.resolve()
    committed = (REPO_ROOT / "docs" / "remediation").resolve()
    if resolved == committed:
        raise SystemExit(
            "Refusing to write harness output directly into docs/remediation; "
            "use a dedicated subdirectory so committed evidence is never overwritten."
        )
    return resolved


def _select_specs(args: argparse.Namespace) -> tuple[list, Tier | None]:
    if args.benchmark:
        selected = []
        for benchmark_id in args.benchmark:
            if benchmark_id not in sc.SPEC_BY_ID:
                raise SystemExit(
                    f"Unknown benchmark {benchmark_id!r}. Available: "
                    f"{', '.join(sorted(sc.SPEC_BY_ID))}"
                )
            selected.append(sc.SPEC_BY_ID[benchmark_id])
        return selected, None

    if args.tier == "all":
        return list(sc.SPECS), None
    tier = TIER_ALIASES[args.tier]
    return sc.specs_for_tier(tier), tier


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tier",
        default="tier_1",
        choices=["tier_1", "tier_2", "tier_3", "tier1", "tier2", "tier3", "all"],
        help="Tier to execute (default: tier_1).",
    )
    parser.add_argument(
        "--benchmark",
        action="append",
        default=None,
        help="Execute a single benchmark ID (repeatable; overrides --tier).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output directory (default: {DEFAULT_OUT.relative_to(REPO_ROOT)}).",
    )
    parser.add_argument("--list", action="store_true", help="List declared benchmarks and exit.")
    args = parser.parse_args(argv)

    if args.list:
        for spec in sc.SPECS:
            print(f"{spec.benchmark_id:40s} {spec.tier.value:32s} {spec.reproducibility_class.value}")
        return 0

    specs, tier = _select_specs(args)
    out_dir = _guard_output_dir(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    tier3_enabled = os.environ.get("OCEANX_ENABLE_TIER3") == "1"
    results: list[BenchmarkResult] = []

    for spec in specs:
        if spec.tier == Tier.TIER_3 and not tier3_enabled:
            print(
                f"SKIP {spec.benchmark_id}: Tier 3 requires OCEANX_ENABLE_TIER3=1.",
                flush=True,
            )
            continue
        print(f"RUN  {spec.benchmark_id} ...", end=" ", flush=True)
        result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
        results.append(result)
        write_result(result, out_dir)
        print(
            f"{result.validation_status.value} "
            f"({result.execution_metadata.duration_seconds:.2f}s, "
            f"{result.reproducibility_fingerprint[:12]})",
            flush=True,
        )
        for outcome in result.failed_criteria:
            print(f"     FAIL {outcome.criterion_id}: {outcome.detail}", flush=True)

    if not results:
        print("No benchmarks executed.", file=sys.stderr)
        return 2

    manifest_path = write_run_manifest(results, out_dir, tier=tier)
    passed = sum(1 for r in results if r.validation_status == ValidationStatus.PASSED)
    failed = sum(1 for r in results if r.validation_status == ValidationStatus.FAILED)
    blocked = sum(1 for r in results if r.validation_status == ValidationStatus.BLOCKED)

    print("")
    print(f"Executed {len(results)} benchmark(s): {passed} passed, {failed} failed, {blocked} blocked.")
    print(f"Output: {out_dir}")
    print(f"Manifest: {manifest_path}")

    tier3_unmet = any(
        s.tier == Tier.TIER_3 and not tier3_enabled for s in specs
    )
    if failed:
        return 1
    if blocked or tier3_unmet:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
