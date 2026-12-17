"""Source experiment on stored data: how the 2021-2025 near-surface trend changes from OISST to ARGO.

Three monthly series share one estimand as far as the evidence allows:

  S1  OISST, whole study box, area-weighted.
  S2  OISST sampled only at the ARGO profile dates and positions.
  S3  ARGO near 5 m at those same profiles.

S2 - S1 is the sampling effect (evidence selection). S3 - S2 is the source effect (evidence
composition). The rules are fixed in docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md,
"Pre-specified plan" (commit 3b3e60c).

Reads local files only, is seeded, and writes one JSON file. It assigns no stability label and
no RSI: production blocks trend inference on in-situ sources (evidence/validator.py).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import netCDF4
import numpy as np
import pandas as pd
import xarray as xr
from scipy.stats import t as student_t

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap  # noqa: E402
from oceanx.oceanx_engine.analysis.hac import compute_hac_covariance, fit_harmonic_regression_with_hac  # noqa: E402
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference  # noqa: E402
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series  # noqa: E402
from oceanx.oceanx_engine.analysis.stability import compute_tost_equivalence  # noqa: E402
from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor  # noqa: E402
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache  # noqa: E402
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK  # noqa: E402

ARGO_FILE = REPO_ROOT / "data/sources/real_data_experiment/argo_bob_2021_2025_0_215dbar.nc"
OISST_DIR = REPO_ROOT / "data/cache"
OUTPUT = REPO_ROOT / "docs/evidence/source_experiment_2021_2025/results.json"
COMMAND = "python scripts/run_source_composition_experiment.py --output docs/evidence/source_experiment_2021_2025/results.json"

BOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
START, END = "2021-01-01", "2025-12-31"
TARGET_DEPTH_M = 5.0
DEPTH_WINDOW_M = (3.0, 7.0)
LONG_LAGS = (6, 12)
LONG_BLOCK_MONTHS = 12
N_BOOTSTRAP = 5000
SEED = 42
PRACTICAL_MARGIN = 0.010
CONTRASTS = {"sampling_S2_minus_S1": ("S1", "S2"), "source_S3_minus_S2": ("S2", "S3"), "total_S3_minus_S1": ("S1", "S3")}


# --- Sampling and averaging ------------------------------------------------------------


def select_near_surface_level(
    levels: pd.DataFrame, window: Tuple[float, float] = DEPTH_WINDOW_M, target: float = TARGET_DEPTH_M
) -> pd.DataFrame:
    """One row per profile: the level nearest ``target`` inside ``window``; ties take the shallower."""
    inside = levels[(levels.depth_m >= window[0]) & (levels.depth_m <= window[1])]
    ranked = inside.assign(_gap=(inside.depth_m - target).abs()).sort_values(["profile", "_gap", "depth_m"], kind="stable")
    return ranked.drop_duplicates("profile").drop(columns="_gap").reset_index(drop=True)


def collocate_oisst(profiles: pd.DataFrame, oisst: xr.DataArray) -> pd.DataFrame:
    """Add ``oisst``: same UTC day, nearest cell. Missing days and land stay NaN; nothing is filled."""
    day_index = pd.Index(pd.DatetimeIndex(oisst.time.values).normalize())
    rows = day_index.get_indexer(pd.DatetimeIndex(profiles.time).normalize())
    i = np.abs(oisst.lat.values[None, :] - profiles.lat.to_numpy()[:, None]).argmin(axis=1)
    j = np.abs(oisst.lon.values[None, :] - profiles.lon.to_numpy()[:, None]).argmin(axis=1)
    values = oisst.values[rows, i, j].astype(float)
    values[rows < 0] = np.nan
    return profiles.assign(oisst=values)


def monthly_means(profiles: pd.DataFrame, column: str, months: pd.PeriodIndex, weighting: str = "float") -> pd.Series:
    """Average profiles to months without letting frequently profiling floats dominate.

    ``float``: mean within each float-month, then an equal mean over floats.
    ``profile``: every profile counts equally.
    ``quadrant``: the ``float`` rule inside each 5-degree quadrant, then an equal mean over
    the quadrants present that month.
    """
    month = pd.PeriodIndex(profiles.time, freq="M")
    value = profiles[column]
    if weighting == "profile":
        out = value.groupby(month).mean()
    elif weighting == "float":
        out = value.groupby([month, profiles["float"]]).mean().groupby(level=0).mean()
    elif weighting == "quadrant":
        quadrant = (profiles.lat >= 10.0).astype(int) * 2 + (profiles.lon >= 85.0).astype(int)
        per_float = value.groupby([month, quadrant.rename("quadrant"), profiles["float"]]).mean()
        out = per_float.groupby(level=[0, 1]).mean().groupby(level=0).mean()
    else:
        raise ValueError(f"Unknown weighting {weighting!r}.")
    return out.reindex(months)


def is_night(profiles: pd.DataFrame) -> pd.Series:
    """True from 18:00 to 06:00 local solar time."""
    t = pd.DatetimeIndex(profiles.time)
    local = (t.hour + t.minute / 60.0 + profiles.lon.to_numpy() / 15.0) % 24.0
    return pd.Series((local >= 18.0) | (local < 6.0), index=profiles.index)


# --- Estimation ------------------------------------------------------------------------


def mid_month(months: pd.PeriodIndex) -> pd.DatetimeIndex:
    return months.to_timestamp() + pd.Timedelta(days=14)


def _interval(lower: float, upper: float, se: float, **extra: Any) -> Dict[str, Any]:
    return {"se": float(se), "ci95": [float(lower), float(upper)], **extra}


def _headline(models: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The widest 95% interval; an effect is 'resolved' only if this one excludes zero."""
    name = max(models, key=lambda k: models[k]["ci95"][1] - models[k]["ci95"][0])
    lo, hi = models[name]["ci95"]
    return {"error_model": name, "ci95": [lo, hi], "excludes_zero": bool(lo > 0.0 or hi < 0.0)}


def _hac_models(y: np.ndarray, t: pd.DatetimeIndex) -> Tuple[float, Dict[str, Dict[str, Any]], int]:
    fits = {"hac_default": fit_harmonic_regression_with_hac(y, t, cadence="monthly")}
    for lag in LONG_LAGS:
        fits[f"hac_{lag}_months"] = fit_harmonic_regression_with_hac(y, t, cadence="monthly", user_bandwidth=lag)
    models = {k: _interval(f.ci_95_lower, f.ci_95_upper, f.hac_se, lags=f.bandwidth_lags) for k, f in fits.items()}
    return float(fits["hac_default"].trend), models, int(fits["hac_default"].degrees_of_freedom)


def analyse_series(y: np.ndarray, t: pd.DatetimeIndex, n_boot: int) -> Dict[str, Any]:
    trend, models, _ = _hac_models(y, t)
    for name, block in (("bootstrap_auto_block", None), ("bootstrap_12_month_block", LONG_BLOCK_MONTHS)):
        b = run_moving_block_bootstrap(
            y, t, n_replications=n_boot, block_length=block, random_seed=SEED, evaluate_seasonal_diagnostic=False
        )
        models[name] = _interval(b.trend_ci_95_lower, b.trend_boot_ci_95_upper, b.trend_boot_se, block_months=b.block_length)
    return {"trend_c_per_yr": trend, "n_months": int(np.isfinite(y).sum()), "error_models": models, "headline": _headline(models)}


def analyse_contrast(base: np.ndarray, alt: np.ndarray, t: pd.DatetimeIndex, n_boot: int) -> Dict[str, Any]:
    delta, models, df = _hac_models(alt - base, t)
    for name, block in (("bootstrap_auto_block", None), ("bootstrap_12_month_block", LONG_BLOCK_MONTHS)):
        p = compute_paired_trend_inference(base, t, alt, t, n_replications=n_boot, block_length=block, random_seed=SEED)
        if abs(p.delta_trend - delta) > 1e-9:
            raise RuntimeError("Paired and difference-series trends disagree; the two series do not share support.")
        models[name] = _interval(p.paired_ci_95_lower, p.paired_ci_95_upper, p.paired_se)
    widest_se = max(m["se"] for m in models.values())
    return {
        "delta_c_per_yr": delta,
        "error_models": models,
        "headline": _headline(models),
        "tost_p_value_margin_0p010": {
            "default_hac": compute_tost_equivalence(delta, models["hac_default"]["se"], PRACTICAL_MARGIN, df=df).tost_p_value,
            "largest_se": compute_tost_equivalence(delta, widest_se, PRACTICAL_MARGIN, df=df).tost_p_value,
            "note": "Number only. No equivalence, stability or RSI label is assigned.",
        },
    }


def month_effects_trend(y: np.ndarray, t: pd.DatetimeIndex) -> Dict[str, Any]:
    """Trend with a separate mean for each calendar month, replacing the single annual cycle."""
    ok = np.isfinite(y)
    years = ((t - t[0]).total_seconds() / (365.2425 * 86400.0)).to_numpy()[ok]
    x = np.column_stack([years] + [(t.month[ok] == m).astype(float) for m in range(1, 13)])
    beta, *_ = np.linalg.lstsq(x, y[ok], rcond=None)
    resid = y[ok] - x @ beta
    df = int(ok.sum() - x.shape[1])
    half = float(student_t.ppf(0.975, df))
    models = {}
    for lag in (2, *LONG_LAGS):
        se = float(np.sqrt(compute_hac_covariance(x, resid, bandwidth=lag)[0, 0]))
        models[f"hac_{lag}_months"] = _interval(beta[0] - half * se, beta[0] + half * se, se, lags=lag)
    return {"trend_c_per_yr": float(beta[0]), "error_models": models, "widest_hac": _headline(models), "degrees_of_freedom": df}


def contrast_trends(series: Dict[str, np.ndarray], t: pd.DatetimeIndex, n_boot: int) -> Dict[str, Any]:
    """All effects for a sensitivity check, judged by the same five intervals as the main result."""
    out: Dict[str, Any] = {"n_months": int(np.isfinite(series["S3"]).sum())}
    for name, (a, b) in CONTRASTS.items():
        full = analyse_contrast(series[a], series[b], t, n_boot)
        out[name] = {k: full[k] for k in ("delta_c_per_yr", "error_models", "headline")}
    return out


# --- Data ------------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_oisst(directory: Path) -> Tuple[xr.DataArray, Dict[str, Any]]:
    days = pd.date_range(START, END, freq="D")
    files = [directory / f"oisst_bob_{d:%Y%m%d}.nc" for d in days]
    missing = [f.name for f in files if not f.exists()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} OISST files missing, first {missing[0]}")
    digest, fields, grid = hashlib.sha256(), [], None
    for path in files:
        digest.update(f"{path.name}:{sha256_file(path)}\n".encode("ascii"))
        # Read directly: xarray queries every variable's compression filters, about 3 s per file here.
        with NETCDF_IO_LOCK, netCDF4.Dataset(path) as nc:
            lat, lon = (np.asarray(nc[name][:]) for name in ("lat", "lon"))
            sst = np.ma.filled(nc["sst"][:], np.nan)
            when = netCDF4.num2date(nc["time"][0], nc["time"].units)
        if f"{when.year:04d}{when.month:02d}{when.day:02d}" not in path.name:
            raise ValueError(f"{path.name}: the date inside the file is {when}.")
        if grid is None:
            grid = (lat, lon)
        elif not (np.array_equal(grid[0], lat) and np.array_equal(grid[1], lon)):
            raise ValueError(f"{path.name}: grid differs from the first file.")
        fields.append(sst.reshape(len(lat), len(lon)))
    cube = xr.DataArray(np.stack(fields), dims=("time", "lat", "lon"), coords={"time": days, "lat": grid[0], "lon": grid[1]}, name="sst")
    cube.attrs["units"] = "Celsius"
    return cube, {
        "files": len(files),
        "combined_sha256": digest.hexdigest(),
        "combined_sha256_rule": "SHA-256 over 'name:sha256\\n' for every daily file in date order",
    }


def load_argo(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Ingest through the production adapter, using a throw-away cache folder."""
    with tempfile.TemporaryDirectory() as tmp:
        ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=Path(tmp)))
        record, obs = ingestor.ingest_netcdf_files([path], requested_bbox=BOX, depth_max_m=20.0)
    levels = pd.DataFrame(
        {
            "profile": [f"{o.platform_or_station_id}:{o.cycle_number}:{o.timestamp_utc}" for o in obs],
            "float": [o.platform_or_station_id for o in obs],
            "time": pd.to_datetime([o.timestamp_utc.rstrip("Z") for o in obs]),
            "lat": [o.latitude for o in obs],
            "lon": [o.longitude for o in obs],
            "depth_m": [o.depth_m for o in obs],
            "argo": [o.value for o in obs],
            "adjusted": [o.is_adjusted for o in obs],
            "data_mode": [o.data_mode for o in obs],
        }
    )
    qa = record.qc_accounting
    return levels, {
        "file": path.name,
        "sha256": sha256_file(path),
        "levels_read": qa.total_raw_measurements,
        "levels_rejected_by_qc": qa.rejected_qc_measurements,
        "levels_without_qc": qa.rejected_qc_unavailable,
        "levels_kept_to_20_m": len(levels),
        "accepted_qc_flags": list(qa.accepted_qc_flags),
    }


# --- Experiment ------------------------------------------------------------------------


def build_series(s1: pd.Series, profiles: pd.DataFrame, months: pd.PeriodIndex, weighting: str = "float") -> Dict[str, np.ndarray]:
    return {
        "S1": s1.reindex(months).to_numpy(dtype=float),
        "S2": monthly_means(profiles, "oisst", months, weighting).to_numpy(dtype=float),
        "S3": monthly_means(profiles, "argo", months, weighting).to_numpy(dtype=float),
    }


def leave_one_float_out(s1: pd.Series, profiles: pd.DataFrame, months: pd.PeriodIndex, t: pd.DatetimeIndex) -> Dict[str, Any]:
    keys = ("sampling_S2_minus_S1", "source_S3_minus_S2")
    found: Dict[str, List[Tuple[float, str]]] = {k: [] for k in keys}
    for name in sorted(profiles["float"].unique()):
        reduced = build_series(s1, profiles[profiles["float"] != name], months)
        for key in keys:
            a, b = CONTRASTS[key]
            fit = fit_harmonic_regression_with_hac(reduced[b] - reduced[a], t, cadence="monthly")
            found[key].append((float(fit.trend), name))
    return {
        k: {
            "floats": len(v),
            "min": {"delta_c_per_yr": min(v)[0], "float_removed": min(v)[1]},
            "max": {"delta_c_per_yr": max(v)[0], "float_removed": max(v)[1]},
        }
        for k, v in found.items()
    }


def run(argo_file: Path, oisst_dir: Path, n_boot: int) -> Dict[str, Any]:
    months = pd.period_range(START, END, freq="M")
    t = mid_month(months)
    cube, oisst_info = load_oisst(oisst_dir)
    daily, _, _ = compute_regional_sst_series(cube.to_dataset())
    daily_s = pd.Series(daily.values.astype(float), index=pd.DatetimeIndex(daily.time.values))
    s1 = daily_s.groupby(daily_s.index.to_period("M")).mean()
    levels, argo_info = load_argo(argo_file)

    def prepare(window: Tuple[float, float]) -> Tuple[pd.DataFrame, int]:
        near = collocate_oisst(select_near_surface_level(levels, window), cube)
        return near[near.oisst.notna()].reset_index(drop=True), int(near.oisst.isna().sum())

    def subset(p: pd.DataFrame) -> Dict[str, Any]:
        return {"profiles": len(p), "floats": int(p["float"].nunique()), **contrast_trends(build_series(s1, p, months), t, n_boot)}

    profiles, dropped = prepare(DEPTH_WINDOW_M)
    series = build_series(s1, profiles, months)
    trends = {k: analyse_series(v, t, n_boot) for k, v in series.items()}
    effects = {k: analyse_contrast(series[a], series[b], t, n_boot) for k, (a, b) in CONTRASTS.items()}
    deltas = [effects[k]["delta_c_per_yr"] for k in CONTRASTS]

    sensitivity: Dict[str, Any] = {
        "1_equal_weight_per_profile": contrast_trends(build_series(s1, profiles, months, "profile"), t, n_boot),
        "2_equal_weight_per_quadrant": contrast_trends(build_series(s1, profiles, months, "quadrant"), t, n_boot),
        "3_night_profiles_only": subset(profiles[is_night(profiles)]),
        "4_adjusted_values_only": subset(profiles[profiles.adjusted]),
        "5_depth_4_to_6_m": subset(prepare((4.0, 6.0))[0]),
        "6_month_of_year_effects": {
            **{k: month_effects_trend(v, t) for k, v in series.items()},
            **{k: month_effects_trend(series[b] - series[a], t) for k, (a, b) in CONTRASTS.items()},
        },
        "7_leave_one_float_out": leave_one_float_out(s1, profiles, months, t),
    }

    month = pd.PeriodIndex(profiles.time, freq="M")
    year = profiles.time.dt.year
    gap = series["S3"] - series["S2"]
    return {
        "schema": "source-experiment-2021-2025-v1",
        "command": COMMAND,
        "question": "How does the 2021-2025 near-surface trend in 5-15N 80-90E change from OISST to ARGO, and how much is sampling?",
        "plan": "docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md, 'Pre-specified plan: source experiment', commit 3b3e60c",
        "interpretation_limits": [
            "Descriptive trend comparison. No STABLE or UNSTABLE label and no RSI; the production in-situ inference gate is unchanged.",
            "OISST v2.1 uses Argo observations in its satellite bias correction, so S2-S3 agreement is not independent validation.",
            "OISST represents bulk temperature near 0.2 m and ARGO here is near 5 m; these are physically different temperatures.",
            "Five years cannot separate a long-term trend from year-to-year variability.",
        ],
        "settings": {
            "box": BOX, "period": [START, END], "target_depth_m": TARGET_DEPTH_M, "depth_window_m": list(DEPTH_WINDOW_M),
            "hac_lags_months": ["default", *LONG_LAGS], "bootstrap_replications": n_boot, "bootstrap_long_block_months": LONG_BLOCK_MONTHS,
            "seed": SEED, "practical_margin_c_per_yr": PRACTICAL_MARGIN,
        },
        "inputs": {"argo": argo_info, "oisst": oisst_info},
        "sampling": {
            "profiles_used": len(profiles), "floats_used": int(profiles["float"].nunique()),
            "profiles_dropped_no_oisst": dropped, "months_with_data": int(np.isfinite(series["S3"]).sum()),
            "min_profiles_per_month": int(profiles.groupby(month).size().min()),
            "min_floats_per_month": int(profiles.groupby(month)["float"].nunique().min()),
            "mean_depth_m_by_year": {str(k): float(v) for k, v in profiles.groupby(year).depth_m.mean().items()},
            "night_fraction_by_year": {str(k): float(v) for k, v in is_night(profiles).groupby(year).mean().items()},
            "profiles_by_data_mode": {str(k): int(v) for k, v in profiles.data_mode.value_counts().sort_index().items()},
        },
        "mean_difference_c": {
            "S2_minus_S1": float(np.nanmean(series["S2"] - series["S1"])),
            "S3_minus_S2": float(np.nanmean(gap)),
            "S3_minus_S2_monthly_sd": float(np.nanstd(gap, ddof=1)),
        },
        "trends": trends,
        "effects": effects,
        "additivity_error_c_per_yr": deltas[0] + deltas[1] - deltas[2],
        "sensitivity": sensitivity,
        "monthly_series": {"month": [str(m) for m in months], **series},
    }


def to_json(value: Any) -> Any:
    """Plain, rounded JSON so that repeat runs are byte-identical."""
    if isinstance(value, dict):
        return {str(k): to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [to_json(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return round(float(value), 8) + 0.0 if np.isfinite(value) else None
    return value


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--argo-file", type=Path, default=ARGO_FILE)
    parser.add_argument("--oisst-dir", type=Path, default=OISST_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--bootstrap", type=int, default=N_BOOTSTRAP, help="bootstrap replications")
    args = parser.parse_args(argv)
    logging.getLogger("oceanx").setLevel(logging.WARNING)
    result = to_json(run(args.argo_file, args.oisst_dir, args.bootstrap))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
