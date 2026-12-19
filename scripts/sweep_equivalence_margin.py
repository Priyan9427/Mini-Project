"""Show how the stability labels of the 22 committed comparisons depend on the equivalence margin.

The margin (PROT, 0.010 C/yr) is exploratory: no published requirement for trend agreement
supports it. This script re-applies the labelling rule of analysis/stability.py to the committed
intervals at other margins. It changes no production setting and computes no new interval.

The reversal rule does not use the margin, and no committed comparison is a reversal, so only
STABLE, UNSTABLE and INCONCLUSIVE are re-labelled.

Usage:
    python scripts/sweep_equivalence_margin.py --output docs/evidence/margin_sensitivity/results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "model_a": REPO_ROOT / "docs/evidence/sensitivity_results.json",
    "model_b": REPO_ROOT / "docs/evidence/seasonal_model_evaluation/comparisons_model_b.json",
}
MARGINS = (0.001, 0.002, 0.005, 0.010, 0.020, 0.030, 0.050, 0.100, 0.150, 0.200)


def label(experiment: dict, margin: float) -> str:
    if experiment["stability_status"] == "PHYSICALLY_UNSUPPORTED":
        return "PHYSICALLY_UNSUPPORTED"
    if experiment["is_directional_reversal"]:
        return "DIRECTIONAL_REVERSAL"
    if -margin < experiment["ci_90_lower"] and experiment["ci_90_upper"] < margin:
        return "STABLE"
    if abs(experiment["delta_trend"]) >= margin and experiment["ci_95_lower"] * experiment["ci_95_upper"] > 0:
        return "UNSTABLE"
    return "INCONCLUSIVE"


def sweep(experiments: list[dict]) -> list[dict]:
    rows = []
    for margin in MARGINS:
        labels = {e["experiment_id"]: label(e, margin) for e in experiments}
        counts = {name: sum(v == name for v in labels.values()) for name in sorted(set(labels.values()))}
        rows.append({"margin_c_per_year": margin, "counts": counts,
                     "stable": sorted(k for k, v in labels.items() if v == "STABLE"),
                     "unstable": sorted(k for k, v in labels.items() if v == "UNSTABLE")})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"purpose": "Label sensitivity to the exploratory equivalence margin. No production value is changed.",
              "rule": "oceanx/oceanx_engine/analysis/stability.py, applied to the committed 90% and 95% intervals"}
    for model, path in SOURCES.items():
        experiments = json.loads(path.read_text(encoding="utf-8"))["experiments"]
        for row in experiments:
            if row["stability_status"] != "PHYSICALLY_UNSUPPORTED":
                assert label(row, 0.010) == row["stability_status"], row["experiment_id"]
        report[model] = {"source": path.relative_to(REPO_ROOT).as_posix(), "sweep": sweep(experiments)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    for model in SOURCES:
        for row in report[model]["sweep"]:
            print(model, f"{row['margin_c_per_year']:.3f}", row["counts"])


if __name__ == "__main__":
    main()
