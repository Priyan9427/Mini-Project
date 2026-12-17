"""Check how often the production stability labels are wrong under each seasonal model.

Follows the plan in docs/FINAL_SPRINT/LABEL_CALIBRATION_MODEL_B.md, Part 1, committed with this script
before it was run. Synthetic data only; no production setting is changed.

Usage:
    python scripts/calibrate_labels_by_seasonal_model.py --output docs/evidence/label_calibration_model_b/results.json
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

TIMES = pd.date_range("2021-01-01", "2025-12-31", freq="D")
YEARS = np.arange(len(TIMES)) / 365.25
TREND, ANNUAL_COS, ANNUAL_SIN = 0.05, -0.62, 0.21
SEMI_AMPLITUDE, SEMI_PEAK_DAY = 0.68, 122.0
NOISE_SD, MEMORY_DAYS = 0.33, 20
DIFFERENCES = (0.0, 0.005, 0.020)
FORMS = ("grid", "subdomain", "monthly")
MODELS = ("model_a", "model_b")
SEEDS = 100
REPLICATIONS = 200
MARGIN = 0.010


def ar1(rng: np.random.Generator, sd: float, memory: float) -> np.ndarray:
    phi = np.exp(-1 / memory)
    shocks = rng.standard_normal(len(TIMES)) * sd * np.sqrt(1 - phi**2)
    shocks[0] = rng.standard_normal() * sd
    return signal.lfilter([1.0], [1.0, -phi], shocks)


def make_pair(form: str, difference: float, seed: int):
    rng = np.random.default_rng([seed, int(difference * 1e4), FORMS.index(form)])
    semi = SEMI_AMPLITUDE * np.cos(4 * np.pi * (YEARS - SEMI_PEAK_DAY / 365.25))
    base = 28 + TREND * YEARS + ANNUAL_COS * np.cos(2 * np.pi * YEARS) + ANNUAL_SIN * np.sin(2 * np.pi * YEARS)
    base = base + semi + ar1(rng, NOISE_SD, MEMORY_DAYS)
    shifted = base + difference * YEARS
    if form == "grid":
        return base, TIMES, shifted + rng.normal(0, 0.01, len(TIMES)), TIMES
    if form == "subdomain":
        return base, TIMES, shifted + ar1(rng, 0.15, MEMORY_DAYS), TIMES
    monthly = pd.Series(shifted, index=TIMES).resample("MS").mean()
    return base, TIMES, monthly.to_numpy(), pd.DatetimeIndex(monthly.index)


def run_cell(task: tuple) -> dict:
    from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
    from oceanx.oceanx_engine.analysis.stability import classify_finding_stability

    form, difference, model, seed = task
    base, t_base, alt, t_alt = make_pair(form, difference, seed)
    paired = compute_paired_trend_inference(
        base, t_base, alt, t_alt, n_replications=REPLICATIONS, random_seed=seed, model_specification=model
    )
    result = classify_finding_stability(
        paired, prot_threshold=MARGIN, se_choice="independent" if form == "monthly" else "auto"
    )
    return {"form": form, "difference": difference, "model": model, "seed": seed,
            "label": result.status.value, "delta": float(paired.delta_trend)}


def summarise(rows: list[dict]) -> list[dict]:
    cells = []
    for form in FORMS:
        for difference in DIFFERENCES:
            for model in MODELS:
                labels = [r["label"] for r in rows if (r["form"], r["difference"], r["model"]) == (form, difference, model)]
                deltas = [r["delta"] for r in rows if (r["form"], r["difference"], r["model"]) == (form, difference, model)]
                rate = lambda *names: sum(label in names for label in labels) / len(labels)
                inside = abs(difference) < MARGIN
                cells.append({
                    "form": form, "true_difference": difference, "model": model, "runs": len(labels),
                    "rates": {name: rate(name) for name in ("STABLE", "INCONCLUSIVE", "UNSTABLE", "DIRECTIONAL_REVERSAL")},
                    "error_kind": "false_instability" if inside else "false_equivalence",
                    "error_rate": rate("UNSTABLE", "DIRECTIONAL_REVERSAL") if inside else rate("STABLE"),
                    "mean_estimated_difference": float(np.mean(deltas)),
                })
    return cells


def decide(cells: list[dict]) -> dict:
    index = {(c["form"], c["true_difference"], c["model"]): c for c in cells}
    b_cells = [c for c in cells if c["model"] == "model_b"]
    c1 = all(c["error_rate"] <= 0.05 for c in b_cells if c["error_kind"] == "false_instability")
    c2 = all(c["error_rate"] <= 0.05 for c in b_cells if c["error_kind"] == "false_equivalence")
    c3 = all(c["error_rate"] <= index[c["form"], c["true_difference"], "model_a"]["error_rate"] + 0.05 for c in b_cells)
    return {"C1_false_instability_at_most_5pct": c1, "C2_false_equivalence_at_most_5pct": c2,
            "C3_no_worse_than_model_a_by_5_points": c3,
            "default_model": "model_b" if (c1 and c2 and c3) else "model_a"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    tasks = [(f, d, m, s) for f in FORMS for d in DIFFERENCES for m in MODELS for s in range(SEEDS)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run_cell, tasks, chunksize=10))
    cells = summarise(rows)
    report = {"plan": "docs/FINAL_SPRINT/LABEL_CALIBRATION_MODEL_B.md, Part 1", "margin": MARGIN,
              "seeds_per_cell": SEEDS, "bootstrap_replications": REPLICATIONS, "cells": cells, "decision": decide(cells)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    for c in cells:
        print(f"{c['form']:9s} {c['true_difference']:.3f} {c['model']} error={c['error_rate']:.2f} {c['rates']}")
    print(json.dumps(report["decision"], indent=2))


if __name__ == "__main__":
    main()
