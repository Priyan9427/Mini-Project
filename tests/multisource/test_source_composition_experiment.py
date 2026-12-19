"""Sampling, averaging and effect-split logic of the source experiment, on constructed data."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_source_composition_experiment.py"
_spec = importlib.util.spec_from_file_location("run_source_composition_experiment", _SCRIPT)
exp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exp)

MONTHS = pd.period_range("2021-01", "2021-02", freq="M")


def _profiles(rows):
    frame = pd.DataFrame(rows, columns=["float", "time", "lat", "lon", "argo"])
    return frame.assign(time=pd.to_datetime(frame.time, format="ISO8601"), profile=[f"p{i}" for i in range(len(frame))])


def test_level_nearest_5_m_inside_window_and_ties_take_the_shallower():
    levels = pd.DataFrame(
        {
            "profile": ["a", "a", "a", "b", "b", "c", "c"],
            "depth_m": [1.0, 4.6, 6.0, 6.0, 4.0, 2.9, 7.1],
            "argo": [30.0, 29.0, 28.0, 26.0, 27.0, 25.0, 24.0],
        }
    )
    picked = exp.select_near_surface_level(levels)
    # c has no level between 3 and 7 m, so it is left out, not substituted.
    assert dict(zip(picked.profile, picked.argo)) == {"a": 29.0, "b": 27.0}


def test_collocation_uses_same_day_nearest_cell_and_never_fills():
    days = pd.date_range("2021-01-01", periods=2)
    values = np.arange(8, dtype=float).reshape(2, 2, 2)
    values[1, 1, 1] = np.nan  # land
    cube = xr.DataArray(
        values, dims=("time", "lat", "lon"), coords={"time": days, "lat": [5.125, 5.375], "lon": [80.125, 80.375]}
    )
    profiles = _profiles(
        [
            ("f", "2021-01-01T23:59:00", 5.10, 80.36, 0.0),
            ("f", "2021-01-02T00:01:00", 5.36, 80.13, 0.0),
            ("f", "2021-01-02T12:00:00", 5.37, 80.37, 0.0),  # land
            ("f", "2021-01-03T00:00:00", 5.10, 80.10, 0.0),  # no such day
        ]
    )
    got = exp.collocate_oisst(profiles, cube).oisst.to_numpy()
    assert got[:2].tolist() == [1.0, 6.0]
    assert np.isnan(got[2:]).all()


def test_busy_float_does_not_dominate_the_month():
    rows = [("busy", f"2021-01-{d:02d}", 7.0, 82.0, 30.0) for d in range(1, 10)] + [("quiet", "2021-01-15", 7.0, 82.0, 20.0)]
    profiles = _profiles(rows)
    assert exp.monthly_means(profiles, "argo", MONTHS, "float").iloc[0] == pytest.approx(25.0)
    assert exp.monthly_means(profiles, "argo", MONTHS, "profile").iloc[0] == pytest.approx(29.0)


def test_quadrants_count_equally_and_empty_months_stay_missing():
    profiles = _profiles(
        [
            ("a", "2021-01-01", 7.0, 82.0, 30.0),
            ("b", "2021-01-02", 7.0, 82.0, 28.0),
            ("c", "2021-01-03", 12.0, 87.0, 20.0),
        ]
    )
    out = exp.monthly_means(profiles, "argo", MONTHS, "quadrant")
    assert out.iloc[0] == pytest.approx((29.0 + 20.0) / 2)
    assert np.isnan(out.iloc[1])


def test_night_is_local_solar_time():
    # 90E is UTC+6: 12:00 UTC is 18:00 local (night), 00:00 UTC is 06:00 local (day).
    profiles = _profiles([("a", "2021-01-01T12:00", 7.0, 90.0, 0.0), ("a", "2021-01-01T00:00", 7.0, 90.0, 0.0)])
    assert exp.is_night(profiles).tolist() == [True, False]


def test_known_effects_are_recovered_and_add_up():
    months = pd.period_range("2021-01", "2025-12", freq="M")
    t = exp.mid_month(months)
    years = ((t - t[0]).total_seconds() / (365.2425 * 86400.0)).to_numpy()
    rng = np.random.default_rng(0)
    s1 = 28.0 + 0.05 * years + 1.5 * np.cos(2 * np.pi * years) + rng.normal(0, 0.05, len(t))
    s2 = s1 + 0.10 * years + rng.normal(0, 0.05, len(t))
    s3 = s2 - 0.04 * years + 0.3 + rng.normal(0, 0.05, len(t))
    series = {"S1": s1, "S2": s2, "S3": s3}
    effects = {k: exp.analyse_contrast(series[a], series[b], t, 200) for k, (a, b) in exp.CONTRASTS.items()}
    sampling, source, total = (effects[k]["delta_c_per_yr"] for k in exp.CONTRASTS)
    assert sampling == pytest.approx(0.10, abs=0.02)
    assert source == pytest.approx(-0.04, abs=0.02)
    assert sampling + source == pytest.approx(total, abs=1e-9)
    models = effects["sampling_S2_minus_S1"]["error_models"]
    widths = {k: m["ci95"][1] - m["ci95"][0] for k, m in models.items()}
    assert len(widths) == 5
    assert effects["sampling_S2_minus_S1"]["headline"]["error_model"] == max(widths, key=widths.get)
    by_month = exp.month_effects_trend(s2 - s1, t)
    assert by_month["trend_c_per_yr"] == pytest.approx(0.10, abs=0.02)
    assert by_month["widest_hac"]["excludes_zero"]
    # Sensitivity checks are judged by the same five intervals as the main result.
    check = exp.contrast_trends(series, t, 200)
    assert check["sampling_S2_minus_S1"]["error_models"] == models


def test_json_output_is_plain_and_has_no_nan():
    out = exp.to_json({"a": np.array([1.0, np.nan]), "b": np.bool_(True), "c": np.int64(3), "d": -0.0})
    assert out == {"a": [1.0, None], "b": True, "c": 3, "d": 0.0}
    assert str(out["d"]) == "0.0"
