"""Decide whether the semiannual cycle belongs in the primary trend model.

Follows the plan and decision rule in docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md, Part 1,
which was committed before this script was written. It reads the local OISST cache only and
changes no production setting, threshold or governance value.

Usage:
    python scripts/evaluate_seasonal_model.py --output docs/evidence/seasonal_model_evaluation/results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal, stats

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.hac import compute_hac_covariance
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS

START, END = "2021-01-01", "2025-12-31"
MODELS = {"M1": 1, "M2": 2, "M3": 3}  # number of harmonics of the annual cycle
BANDWIDTHS = (8, 30, 60, 90, 180)
BLOCKS = (30, 79, 180)
BOOTSTRAP_REPLICATIONS = 2000
SIMULATIONS = 2000
TRUE_TREND = 0.05
MEMORY_DAYS = (15, 30, 60)
SEED = 42


def design(years: np.ndarray, harmonics: int) -> np.ndarray:
    """Intercept, trend, then a cosine and sine for each harmonic of the annual cycle."""
    columns = [np.ones_like(years), years]
    for k in range(1, harmonics + 1):
        columns += [np.cos(2 * np.pi * k * years), np.sin(2 * np.pi * k * years)]
    return np.column_stack(columns)


def fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def leakage_factor(years: np.ndarray) -> np.ndarray:
    """Trend error in M1 per unit of each semiannual coefficient that M1 leaves out."""
    X2 = design(years, 2)
    return fit(X2[:, :4], X2[:, 4:])[1]


def first_maximum_day(cos_coef: float, sin_coef: float) -> float:
    """Days after the time origin at which the semiannual cycle first peaks."""
    half_year = SOLAR_YEAR_DAYS / 2
    return float((np.arctan2(sin_coef, cos_coef) / (2 * np.pi) * half_year) % half_year)


def recurrence(years: np.ndarray, y: np.ndarray, labels: np.ndarray) -> dict:
    overall = fit(design(years, 2), y)
    reference = first_maximum_day(*overall[4:6])
    half_year = SOLAR_YEAR_DAYS / 2
    by_year = {}
    for label in np.unique(labels):
        use = labels == label
        beta = fit(design(years[use], 2), y[use])
        day = first_maximum_day(*beta[4:6])
        shift = (day - reference + half_year / 2) % half_year - half_year / 2
        by_year[str(label)] = {
            "amplitude_c": float(np.hypot(*beta[4:6])),
            "first_maximum_day": day,
            "days_from_five_year_date": float(shift),
        }
    return {"five_year_amplitude_c": float(np.hypot(*overall[4:6])), "five_year_first_maximum_day": reference, "by_year": by_year}


def held_out(years: np.ndarray, y: np.ndarray, labels: np.ndarray) -> dict:
    """Root-mean-square error when each year is predicted from the other four, year mean removed."""
    result = {}
    for label in np.unique(labels):
        test = labels == label
        errors = {}
        for name, k in MODELS.items():
            predicted = design(years[test], k) @ fit(design(years[~test], k), y[~test])
            gap = (y[test] - y[test].mean()) - (predicted - predicted.mean())
            errors[name] = float(np.sqrt(np.mean(gap**2)))
        result[str(label)] = errors
    return result


def slope_errors(X: np.ndarray, residuals: np.ndarray, bandwidths: tuple[int, ...]) -> np.ndarray:
    """Newey-West standard error of the trend for many residual series (rows) at each bandwidth."""
    n, k = X.shape
    weights = np.linalg.pinv(X)[1]
    score = residuals * weights
    total = np.sum(score**2, axis=1)
    autocov = [2 * np.sum(score[:, j:] * score[:, :-j], axis=1) for j in range(1, max(bandwidths) + 1)]
    out = []
    for m in bandwidths:
        variance = total + sum((1 - j / (m + 1)) * autocov[j - 1] for j in range(1, m + 1))
        out.append(np.sqrt(variance * n / (n - k)))
    return np.array(out)


def block_bootstrap(X: np.ndarray, y: np.ndarray, block: int) -> dict:
    beta = fit(X, y)
    residuals = y - X @ beta
    weights = np.linalg.pinv(X)[1]
    n = len(y)
    rng = np.random.default_rng(SEED)
    starts = rng.integers(0, n - block + 1, size=(BOOTSTRAP_REPLICATIONS, int(np.ceil(n / block))))
    index = (starts[:, :, None] + np.arange(block)).reshape(BOOTSTRAP_REPLICATIONS, -1)[:, :n]
    sample = residuals[index]
    trends = beta[1] + (sample - sample.mean(axis=1, keepdims=True)) @ weights
    return {"block_days": block, "se": float(trends.std(ddof=1)), "ci_95": [float(v) for v in np.percentile(trends, [2.5, 97.5])]}


def real_series(years: np.ndarray, y: np.ndarray) -> dict:
    result = {}
    for name, k in MODELS.items():
        X = design(years, k)
        beta = fit(X, y)
        residuals = y - X @ beta
        dof = len(y) - X.shape[1]
        t_crit = stats.t.ppf(0.975, dof)
        hac = []
        for m in BANDWIDTHS:
            se = float(np.sqrt(compute_hac_covariance(X, residuals, m)[1, 1]))
            hac.append({"bandwidth_days": m, "se": se, "p_value": float(2 * stats.t.sf(abs(beta[1] / se), dof)),
                        "ci_95": [float(beta[1] - t_crit * se), float(beta[1] + t_crit * se)]})
        result[name] = {
            "trend_c_per_year": float(beta[1]),
            "r_squared": float(1 - residuals @ residuals / np.sum((y - y.mean()) ** 2)),
            "residual_sd_c": float(residuals.std()),
            "residual_autocorrelation": {str(j): float(np.corrcoef(residuals[:-j], residuals[j:])[0, 1]) for j in (1, 15, 30, 60, 90)},
            "hac": hac,
            "block_bootstrap": [block_bootstrap(X, y, b) for b in BLOCKS],
        }
    return result


def seasonal_truth(kind: str, beta: np.ndarray, years: np.ndarray, rng: np.random.Generator, count: int) -> np.ndarray:
    """Semiannual part of the simulated series, one row per simulation."""
    if kind == "none":
        return np.zeros((count, len(years)))
    amplitude, phase = np.hypot(*beta[4:6]), np.arctan2(beta[5], beta[4])
    if kind == "fitted":
        return np.tile(amplitude * np.cos(4 * np.pi * years - phase), (count, 1))
    if kind == "random_phase":
        return amplitude * np.cos(4 * np.pi * years - rng.uniform(0, 2 * np.pi, (count, 1)))
    year = np.minimum(np.floor(years).astype(int), 4)
    scale = 1 + 0.30 * rng.standard_normal((count, 5))[:, year]
    shift = 15 / SOLAR_YEAR_DAYS * rng.standard_normal((count, 5))[:, year]
    return amplitude * scale * np.cos(4 * np.pi * (years - shift) - phase)


def simulate(years: np.ndarray, beta: np.ndarray, noise_sd: float) -> list[dict]:
    n = len(years)
    annual = design(years, 1)[:, 2:] @ beta[2:4]
    rows = []
    for kind in ("none", "fitted", "random_phase", "varying"):
        for memory in MEMORY_DAYS:
            rng = np.random.default_rng([SEED, memory])
            phi = float(np.exp(-1 / memory))
            shocks = rng.standard_normal((SIMULATIONS, n)) * noise_sd * np.sqrt(1 - phi**2)
            shocks[:, 0] = rng.standard_normal(SIMULATIONS) * noise_sd
            noise = signal.lfilter([1.0], [1.0, -phi], shocks, axis=1)
            y = TRUE_TREND * years + annual + seasonal_truth(kind, beta, years, rng, SIMULATIONS) + noise
            cell = {"semiannual_truth": kind, "noise_memory_days": memory, "models": {}}
            for name in ("M1", "M2"):
                X = design(years, MODELS[name])
                estimates = y @ np.linalg.pinv(X).T
                error = estimates[:, 1] - TRUE_TREND
                se = slope_errors(X, y - estimates @ X.T, BANDWIDTHS)
                t_crit = stats.t.ppf(0.975, n - X.shape[1])
                cell["models"][name] = {
                    "bias": float(error.mean()),
                    "bias_mc_se": float(error.std(ddof=1) / np.sqrt(SIMULATIONS)),
                    "sd": float(error.std(ddof=1)),
                    "rmse": float(np.sqrt(np.mean(error**2))),
                    "coverage_95": {str(m): float(np.mean(np.abs(error) <= t_crit * se[i])) for i, m in enumerate(BANDWIDTHS)},
                }
            rows.append(cell)
    return rows


def decide(report: dict) -> dict:
    """Apply the decision rule of plan section 1.5."""
    years = report["recurrence"]["by_year"].values()
    r1 = all(v["amplitude_c"] >= 0.2 and abs(v["days_from_five_year_date"]) <= 30 for v in years)
    r2 = sum(v["M2"] < v["M1"] for v in report["held_out_rmse_c"].values()) >= 4
    cells = {(c["semiannual_truth"], c["noise_memory_days"]): c["models"] for c in report["simulation"]}
    r3 = all(
        abs(cells["fitted", m]["M1"]["bias"]) > 3 * cells["fitted", m]["M1"]["bias_mc_se"]
        and abs(cells["fitted", m]["M2"]["bias"]) < abs(cells["fitted", m]["M1"]["bias"])
        for m in MEMORY_DAYS
    )
    r4 = all(cells["none", m]["M2"]["rmse"] <= 1.05 * cells["none", m]["M1"]["rmse"] for m in MEMORY_DAYS)
    reliable = {
        name: [m for m in BANDWIDTHS if all(cells[kind, mem][name]["coverage_95"][str(m)] >= 0.93
                                           for kind in ("fitted",) for mem in MEMORY_DAYS)]
        for name in ("M1", "M2")
    }
    return {"R1_recurs_every_year": r1, "R2_better_on_held_out_years": r2, "R3_omission_biases_trend": r3,
            "R4_inclusion_is_cheap": r4, "primary_model": "M2" if all((r1, r2, r3, r4)) else "M1",
            "bandwidths_with_reliable_intervals": reliable}


def build_report(y: np.ndarray, times: pd.DatetimeIndex) -> dict:
    years = (times - times[0]).days.to_numpy(dtype=float) / SOLAR_YEAR_DAYS
    labels = times.year.to_numpy()
    beta1, beta2 = fit(design(years, 1), y), fit(design(years, 2), y)
    factor = leakage_factor(years)
    worst = {}
    for span in (3, 5, 10, 20, 40):
        t = np.arange(round(span * SOLAR_YEAR_DAYS)) / SOLAR_YEAR_DAYS
        worst[str(span)] = float(np.hypot(*leakage_factor(t)))
    noise_sd = float((y - design(years, 2) @ beta2).std())
    report = {
        "plan": "docs/FINAL_SPRINT/SEASONAL_MODEL_EVALUATION.md, Part 1",
        "dataset": f"NOAA OISST v2.1, 5-15N 80-90E, {START} to {END}, regional daily mean",
        "observations": len(y),
        "series_sha256": hashlib.sha256(np.asarray(y, dtype="<f8").tobytes()).hexdigest(),
        "leakage": {
            "trend_m1_minus_m2": float(beta1[1] - beta2[1]),
            "explained_by_semiannual_terms": float(factor @ beta2[4:6]),
            "largest_trend_error_per_degree_of_semiannual_amplitude_by_record_years": worst,
        },
        "recurrence": recurrence(years, y, labels),
        "held_out_rmse_c": held_out(years, y, labels),
        "real_series": real_series(years, y),
        "simulation": simulate(years, beta2, noise_sd),
    }
    report["decision"] = decide(report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    regional, _, _ = compute_regional_sst_series(assemble_multi_year_dataset(START, END, allow_download=False))
    report = build_report(np.asarray(regional.values, dtype=float), pd.DatetimeIndex(regional.time.values))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps(report["decision"], indent=2))


if __name__ == "__main__":
    main()
