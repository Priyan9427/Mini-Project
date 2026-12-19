"""Depth sensitivity at one mooring: how the 2016-2020 temperature trend depends on measured depth.

RAMA 8S 67E, southwest Indian Ocean, OUTSIDE the Bay of Bengal study box. The result supports no
claim about the study region. Different depths are different quantities, so this is not a
representation-stability result: no stability label, no RSI, no attribution share.

Depths, pairs, error methods, checks and readings are fixed in
docs/FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md, "Pre-specified plan" (commit 1bdacb6).

Path: RamaIngestor -> DepthRepresentationGenerator -> production trend and paired functions.
Production blocks trend inference on in-situ sources (evidence/validator.py). This research
script leaves that gate in place and records the outcome it gives each depth slice.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parents[1]
for _path in (REPO_ROOT, REPO_ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from oceanx.oceanx_engine.analysis.hac import compute_hac_covariance, fit_harmonic_regression_with_hac  # noqa: E402
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference  # noqa: E402
from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec  # noqa: E402
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache  # noqa: E402
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor  # noqa: E402
from oceanx.oceanx_engine.ingestion.sources_contracts import PointProfileObservation, SourceDatasetRecord  # noqa: E402
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS, HarmonicRegression  # noqa: E402
from oceanx.oceanx_engine.representation.generators.depth import DepthRepresentationGenerator  # noqa: E402

# The plan requires the source experiment's error methods and headline rule, so its code is reused.
from run_source_composition_experiment import (  # noqa: E402
    LONG_BLOCK_MONTHS,
    LONG_LAGS,
    N_BOOTSTRAP,
    SEED,
    _hac_models,
    _headline,
    _interval,
    analyse_series,
    mid_month,
    sha256_file,
    to_json,
)

DATA_FILE = REPO_ROOT / "data/sources/real_data_experiment/rama_8s67e_dailymean_2016_2020.nc"
DATA_SHA256 = "1f487296f8304a74af5cecb30d0a8a885436ed39fbae20d5c73008b7d49e1bf6"
OUTPUT = REPO_ROOT / "docs/evidence/depth_sensitivity_rama_8s67e/results.json"
COMMAND = "python scripts/run_depth_sensitivity_experiment.py --output docs/evidence/depth_sensitivity_rama_8s67e/results.json"

SITE_BOX = {"lat_min": -8.5, "lat_max": -7.5, "lon_min": 66.5, "lon_max": 67.5}
ALL_DAYS = pd.date_range("2016-01-01", "2020-12-31", freq="D")
DEPTHS_M = (20.0, 40.0, 60.0, 80.0, 120.0, 140.0, 500.0)
PAIRS_M = ((20.0, 80.0), (20.0, 140.0), (20.0, 500.0))  # (reference, deeper); difference = deeper - reference
HALF_WINDOW_M = 0.5
EXTRA_LAGS = (18, 24)  # months
DAILY_LAGS = (90, 180, 365)  # days, beside the production default
RESIDUAL_LAGS = (1, 3, 6, 12)  # months

COVERAGE_PERSISTENCE = (0.5, 0.7, 0.9)
COVERAGE_SERIES = 200
COVERAGE_BOOTSTRAP = 500
COVERAGE_FLOOR = 0.90

#: One check is a list of (trend, 95% interval); the interval is None where only the sign counts.
Check = List[Tuple[float, Optional[Sequence[float]]]]


# --- Data ------------------------------------------------------------------------------


def load_observations(path: Path) -> Tuple[List[PointProfileObservation], SourceDatasetRecord]:
    """Ingest the registered file through the production adapter, using a throw-away cache."""
    digest = sha256_file(path)
    if digest != DATA_SHA256:
        raise ValueError(f"{path.name}: SHA-256 {digest} is not the registered {DATA_SHA256}.")
    with tempfile.TemporaryDirectory() as tmp:
        ingestor = RamaIngestor(cache=MultisourceCache("rama", cache_dir=Path(tmp)))
        record, obs = ingestor.ingest_netcdf_files(
            [path],
            requested_bbox=SITE_BOX,
            allowed_roots=[path.parent],
            dataset_label="RAMA 8S 67E daily means 2016-2020 (southwest Indian Ocean, outside the study box)",
        )
    return obs, record


def daily_table(
    obs: Sequence[PointProfileObservation],
    record: SourceDatasetRecord,
    depths: Sequence[float] = DEPTHS_M,
    days: pd.DatetimeIndex = ALL_DAYS,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """One column of daily values per sensor depth. Raises if any day is missing or repeated."""
    generator, baseline = DepthRepresentationGenerator(), EvidenceConfigSpec()
    columns, slices = {}, {}
    for depth in depths:
        result = generator.apply(
            obs, record, baseline, min_depth_m=depth - HALF_WINDOW_M, max_depth_m=depth + HALF_WINDOW_M
        )
        kept = result.observations
        series = pd.Series(
            [o.value for o in kept], index=pd.to_datetime([o.timestamp_utc.rstrip("Z") for o in kept]), dtype=float
        ).sort_index()
        sensor_depths = sorted({o.depth_m for o in kept})
        if sensor_depths != [depth] or not series.index.equals(days):
            raise ValueError(
                f"{depth:g} m: {series.index.intersection(days).nunique()} of {len(days)} days present, "
                f"{len(series)} values, sensor depths {sensor_depths}. The plan requires a complete record."
            )
        columns[depth] = series
        slices[f"{depth:g}_m"] = {
            "config_id": result.output_config.config_id,
            "days": len(series),
            "validation_outcome": result.provenance.validation_outcome.value,
        }
    return pd.DataFrame(columns), slices


# --- Checks and readings ---------------------------------------------------------------


def _hac_interval(y: np.ndarray, t: pd.DatetimeIndex, cadence: str, lag: Optional[int]) -> Dict[str, Any]:
    fit = fit_harmonic_regression_with_hac(y, t, cadence=cadence, user_bandwidth=lag)
    interval = _interval(fit.ci_95_lower, fit.ci_95_upper, fit.hac_se, lags=fit.bandwidth_lags)
    return {"trend_c_per_yr": float(fit.trend), **interval}


def _design(t: pd.DatetimeIndex, model: str) -> np.ndarray:
    years = ((t - t[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)).to_numpy()
    return HarmonicRegression(model_specification=model).construct_design_matrix(years)


def _residuals(y: np.ndarray, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    return beta, y - x @ beta


def semiannual_check(y: np.ndarray, t: pd.DatetimeIndex, default_lag: int) -> List[Dict[str, Any]]:
    """Trend with a twice-yearly cycle added (Model B design matrix)."""
    x = _design(t, "model_b")
    beta, resid = _residuals(y, x)
    t_crit = float(stats.t.ppf(0.975, len(y) - x.shape[1]))
    rows = []
    for lag in (default_lag, *LONG_LAGS):
        se = float(np.sqrt(compute_hac_covariance(x, resid, lag)[1, 1]))
        trend = float(beta[1])
        rows.append({"trend_c_per_yr": trend, **_interval(trend - t_crit * se, trend + t_crit * se, se, lags=lag)})
    return rows


def leave_one_year_out(y: np.ndarray, t: pd.DatetimeIndex) -> List[Dict[str, Any]]:
    """Trend without each calendar year. No error is given: a removed middle year leaves a gap."""
    rows = []
    for year in sorted(set(t.year)):
        reduced = np.where(t.year == year, np.nan, y)
        rows.append({"year_removed": int(year), "trend_c_per_yr": float(fit_harmonic_regression_with_hac(reduced, t, cadence="monthly").trend)})
    return rows


def reading(trend: float, excludes_zero: bool, checks: Dict[str, Check]) -> str:
    """Apply the plan's wording. A check agrees if no sign changes and no interval includes zero."""
    if not excludes_zero:
        return "not resolved"
    disagree = [
        name
        for name, variants in checks.items()
        if any(np.sign(v) != np.sign(trend) or (ci is not None and ci[0] <= 0.0 <= ci[1]) for v, ci in variants)
    ]
    if disagree:
        return "resolved, but depends on: " + ", ".join(disagree)
    return "resolved, and not sensitive to the choices tested"


def interval_too_narrow(measured: float, coverage: Dict[float, float]) -> bool:
    """True if the headline rule covered less than 90% at a persistence at or below ``measured``."""
    return any(share < COVERAGE_FLOOR for phi, share in coverage.items() if phi <= measured)


def add_checks(result: Dict[str, Any], trend: float, monthly: pd.Series, daily: pd.Series) -> Dict[str, Any]:
    """Attach checks 1 to 4, residual persistence and the planned reading to one headline result."""
    y, t = monthly.to_numpy(), mid_month(monthly.index)
    found = {
        "1_semiannual_cycle": semiannual_check(y, t, result["error_models"]["hac_default"]["lags"]),
        "2_longer_hac": [_hac_interval(y, t, "monthly", lag) for lag in EXTRA_LAGS],
        "3_leave_one_year_out": leave_one_year_out(y, t),
        "4_daily_values": [_hac_interval(daily.to_numpy(), daily.index, "daily", lag) for lag in (None, *DAILY_LAGS)],
    }
    pairs = {name: [(row["trend_c_per_yr"], row.get("ci95")) for row in rows] for name, rows in found.items()}
    _, resid = _residuals(y, _design(t, "model_a"))
    return {
        **result,
        "checks": found,
        "residual_sd_c": float(np.std(resid, ddof=4)),
        "residual_autocorrelation_by_month_lag": {
            str(k): float(np.corrcoef(resid[:-k], resid[k:])[0, 1]) for k in RESIDUAL_LAGS
        },
        "reading": reading(trend, result["headline"]["excludes_zero"], pairs),
    }


# --- Estimation ------------------------------------------------------------------------


def analyse_pair(base: np.ndarray, deeper: np.ndarray, t: pd.DatetimeIndex, n_boot: int) -> Dict[str, Any]:
    """Five error methods for the deeper-minus-reference trend difference."""
    delta, models, _ = _hac_models(deeper - base, t)
    for name, block in (("bootstrap_auto_block", None), ("bootstrap_12_month_block", LONG_BLOCK_MONTHS)):
        p = compute_paired_trend_inference(base, t, deeper, t, n_replications=n_boot, block_length=block, random_seed=SEED)
        if abs(p.delta_trend - delta) > 1e-9:
            raise RuntimeError("Paired and difference-series trends disagree; the two series do not share support.")
        models[name] = _interval(p.paired_ci_95_lower, p.paired_ci_95_upper, p.paired_se)
    return {"difference_c_per_yr": delta, "error_models": models, "headline": _headline(models)}


def analyse(daily: pd.DataFrame, pairs: Sequence[Tuple[float, float]] = PAIRS_M, n_boot: int = N_BOOTSTRAP) -> Dict[str, Any]:
    """Trends at every depth and for every pair, with checks 1 to 4."""
    monthly = daily.groupby(daily.index.to_period("M")).mean()
    t = mid_month(monthly.index)
    trends = {}
    for depth in daily.columns:
        result = analyse_series(monthly[depth].to_numpy(), t, n_boot)
        trends[f"{depth:g}_m"] = {
            "time_mean_c": float(daily[depth].mean()),
            **add_checks(result, result["trend_c_per_yr"], monthly[depth], daily[depth]),
        }
    differences = {}
    for ref, deeper in pairs:
        result = analyse_pair(monthly[ref].to_numpy(), monthly[deeper].to_numpy(), t, n_boot)
        differences[f"{deeper:g}_m_minus_{ref:g}_m"] = add_checks(
            result, result["difference_c_per_yr"], monthly[deeper] - monthly[ref], daily[deeper] - daily[ref]
        )
    return {
        "trends": trends,
        "pairs": differences,
        "monthly_series_c": {"month": [str(m) for m in monthly.index], **{f"{d:g}_m": monthly[d].to_numpy() for d in monthly}},
    }


def coverage_check(n_series: int = COVERAGE_SERIES, n_boot: int = COVERAGE_BOOTSTRAP) -> Dict[str, Any]:
    """Check 5, synthetic only: how often each interval contains the true trend, which is zero."""
    t = mid_month(pd.period_range(ALL_DAYS[0], ALL_DAYS[-1], freq="M"))
    out: Dict[str, Any] = {}
    for phi in COVERAGE_PERSISTENCE:
        rng = np.random.default_rng([SEED, round(phi * 100)])
        hits: Dict[str, int] = {}
        for _ in range(n_series):
            shocks = rng.standard_normal(len(t))
            y = np.empty(len(t))
            y[0] = shocks[0]  # unit variance throughout
            for i in range(1, len(t)):
                y[i] = phi * y[i - 1] + np.sqrt(1.0 - phi**2) * shocks[i]
            result = analyse_series(y, t, n_boot)
            for name, model in {**result["error_models"], "headline": result["headline"]}.items():
                hits[name] = hits.get(name, 0) + int(model["ci95"][0] <= 0.0 <= model["ci95"][1])
        out[str(phi)] = {name: count / n_series for name, count in hits.items()}
    return out


def run(path: Path, n_boot: int, coverage_series: int) -> Dict[str, Any]:
    obs, record = load_observations(path)
    daily, slices = daily_table(obs, record)
    result = analyse(daily, n_boot=n_boot)
    coverage = coverage_check(coverage_series)
    headline_coverage = {float(phi): row["headline"] for phi, row in coverage.items()}
    for group in ("trends", "pairs"):
        for item in result[group].values():
            lag1 = item["residual_autocorrelation_by_month_lag"]["1"]
            item["interval_too_narrow_warning"] = interval_too_narrow(lag1, headline_coverage)
    qa = record.qc_accounting
    return {
        "schema": "depth-sensitivity-rama-8s67e-v1",
        "command": COMMAND,
        "plan": "docs/FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md, 'Pre-specified plan', commit 1bdacb6",
        "question": "At one fixed mooring, how does the fitted 2016-2020 linear temperature change depend on the depth measured?",
        "location": "RAMA 8S 67E, southwest Indian Ocean, outside the Bay of Bengal study box (5-15N, 80-90E)",
        "interpretation_limits": [
            "Depth sensitivity, not representation stability. Depths are different quantities. No stability label, RSI or attribution share.",
            "Supports no claim about the Bay of Bengal study region.",
            "Describes 2016-2020 only. Five years cannot separate a long-term trend from year-to-year variability.",
            "An unresolved difference does not show that two depths changed alike.",
            "Script-level research calculation. The production gate on in-situ trend inference is unchanged.",
        ],
        "settings": {
            "depths_m": list(DEPTHS_M), "pairs_m_reference_then_deeper": [list(p) for p in PAIRS_M],
            "series": "calendar-month means of daily means, dated the 15th", "model": "Production Model A",
            "hac_lags_months": ["default", *LONG_LAGS], "bootstrap_replications": n_boot,
            "bootstrap_long_block_months": LONG_BLOCK_MONTHS, "seed": SEED,
            "headline_rule": "Widest 95% interval of the five methods; resolved only if it excludes zero",
            "comparisons": len(DEPTHS_M) + len(PAIRS_M),
        },
        "input": {
            "file": path.name, "sha256": DATA_SHA256, "source_dataset_id": record.source_dataset_id,
            "values_read": qa.total_raw_measurements, "values_accepted": qa.accepted_measurements,
        },
        "depth_slices": slices,
        **result,
        "check_5_synthetic_coverage": {
            "series_per_persistence": coverage_series, "bootstrap_replications": COVERAGE_BOOTSTRAP,
            "note": "Share of 95% intervals containing the true trend of zero. Synthetic AR(1) noise, not ocean data.",
            "coverage_by_persistence": coverage,
        },
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=DATA_FILE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--bootstrap", type=int, default=N_BOOTSTRAP, help="bootstrap replications")
    parser.add_argument("--coverage-series", type=int, default=COVERAGE_SERIES, help="synthetic series per persistence")
    args = parser.parse_args(argv)
    logging.getLogger("oceanx").setLevel(logging.WARNING)
    result = to_json(run(args.input, args.bootstrap, args.coverage_series))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
