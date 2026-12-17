"""The trend robustness check must match production inference and detect an omitted semiannual cycle."""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from scripts.run_trend_robustness_check import build_report


@pytest.fixture(scope="module")
def series():
    times = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    years = np.arange(len(times)) / 365.25
    rng = np.random.default_rng(3)
    y = 28 + 0.06 * years + 0.7 * np.cos(2 * np.pi * years) + 0.5 * np.sin(4 * np.pi * years)
    return y + rng.normal(0, 0.1, len(times)), times


def test_model_a_at_default_bandwidth_equals_production_inference(series):
    y, times = series
    report = build_report(y, times)
    production = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")
    model_a = report["models"]["model_a"]
    default = model_a["inference"][0]
    assert default["bandwidth_lags"] == production.bandwidth_lags
    assert model_a["trend_c_per_year"] == pytest.approx(production.trend, abs=1e-12)
    assert default["hac_se"] == pytest.approx(production.hac_se, rel=1e-9)
    assert default["p_value"] == pytest.approx(production.p_value, rel=1e-6)


def test_model_b_recovers_the_known_trend_and_semiannual_amplitude(series):
    model_b = build_report(*series)["models"]["model_b"]
    assert model_b["trend_c_per_year"] == pytest.approx(0.06, abs=0.005)
    assert model_b["semiannual_amplitude_c"] == pytest.approx(0.5, abs=0.02)
