"""
Unit tests for the DepthComparison engine (DEC-03).

Verifies:
1. UNSUPPORTED_INSUFFICIENT_DATA when layers have < 365.25 days span.
2. UNSUPPORTED when layers are from different sources.
3. DepthLayerSummary span_days computation.
4. assess_depth_comparison_feasibility returns correct verdicts.
5. compute_depth_comparison returns UNSUPPORTED (not error) for short series.
"""

from datetime import date, timedelta

import pytest

from oceanx.oceanx_engine.analysis.depth_comparison import (
    TREND_ESTIMAND_MIN_DAYS,
    DepthLayerSummary,
    assess_depth_comparison_feasibility,
    compute_depth_comparison,
)


def _make_layer(
    source_id: str,
    n_days: int,
    bin_id: str = "BIN_0_5",
    label: str = "0–5 m",
    min_d: float = 0.0,
    max_d: float = 5.0,
    seed: int = 0,
) -> DepthLayerSummary:
    import numpy as np
    rng = np.random.default_rng(seed)
    start = date(2021, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    means = [28.0 + rng.normal(0, 0.3) for _ in range(n_days)]
    counts = [3] * n_days
    return DepthLayerSummary(
        source_id=source_id,
        depth_bin_id=bin_id,
        depth_bin_label=label,
        min_depth_m=min_d,
        max_depth_m=max_d,
        dates=dates,
        daily_means=means,
        n_observations_per_day=counts,
    )


def test_span_days_computed_correctly():
    layer = _make_layer("argo", 100)
    assert layer.span_days == pytest.approx(100.0, abs=1.0)


def test_insufficient_span_returns_unsupported():
    """ARGO 30-day layer must return UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE."""
    layer_a = _make_layer("argo", 30, "BIN_0_5")
    layer_b = _make_layer("argo", 30, "BIN_50_100", min_d=50.0, max_d=100.0)

    is_ok, reason = assess_depth_comparison_feasibility(layer_a, layer_b)

    assert not is_ok
    assert reason is not None
    assert "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE" in reason
    assert "365" in reason


def test_cross_source_returns_unsupported():
    """Layers from different sources must be rejected."""
    layer_a = _make_layer("argo", 400, "BIN_0_5")
    layer_b = _make_layer("rama", 400, "BIN_50_100", min_d=50.0, max_d=100.0)

    is_ok, reason = assess_depth_comparison_feasibility(layer_a, layer_b)

    assert not is_ok
    assert reason is not None
    assert "same instrument" in reason.lower() or "same" in reason.lower()


def test_compute_depth_comparison_unsupported_short_data():
    """compute_depth_comparison must return is_estimand_supported=False for 30-day layers."""
    layer_a = _make_layer("argo", 30, "BIN_0_5")
    layer_b = _make_layer("argo", 30, "BIN_50_100", min_d=50.0, max_d=100.0)

    result = compute_depth_comparison(layer_a, layer_b)

    assert not result.is_estimand_supported
    assert result.unsupported_reason is not None
    assert result.stability_status is None
    assert result.delta_trend is None
    assert result.source_id == "argo"
    assert result.baseline_depth_bin == "BIN_0_5"
    assert result.alternative_depth_bin == "BIN_50_100"


def test_depth_comparison_result_scientific_note():
    """Result always includes the scientific note about different estimands."""
    layer_a = _make_layer("argo", 30, "BIN_0_5")
    layer_b = _make_layer("argo", 30, "BIN_50_100", min_d=50.0, max_d=100.0)

    result = compute_depth_comparison(layer_a, layer_b)

    assert "different depths are different estimands" in result.scientific_note
    assert "not same-estimand" in result.scientific_note.lower() or "not" in result.scientific_note


def test_sufficient_data_computes_statistics():
    """When both layers have >= 365.25 days, statistics must be computed."""
    import numpy as np

    n = 400  # > 365.25 days
    rng = np.random.default_rng(42)
    start = date(2021, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n)]
    t_yr = [i / 365.25 for i in range(n)]
    means_a = [28.0 + 0.08 * t + 0.72 * np.cos(2 * np.pi * t) + rng.normal(0, 0.3) for t in t_yr]
    means_b = [26.0 + 0.06 * t + 0.50 * np.cos(2 * np.pi * t) + rng.normal(0, 0.4) for t in t_yr]

    layer_a = DepthLayerSummary(
        source_id="argo_test", depth_bin_id="BIN_0_5", depth_bin_label="0-5m",
        min_depth_m=0.0, max_depth_m=5.0,
        dates=dates, daily_means=means_a, n_observations_per_day=[3] * n,
    )
    layer_b = DepthLayerSummary(
        source_id="argo_test", depth_bin_id="BIN_50_100", depth_bin_label="50-100m",
        min_depth_m=50.0, max_depth_m=100.0,
        dates=dates, daily_means=means_b, n_observations_per_day=[2] * n,
    )

    result = compute_depth_comparison(layer_a, layer_b, n_bootstrap_replications=50)

    assert result.is_estimand_supported
    assert result.delta_trend is not None
    assert result.stability_status is not None
    assert result.independent_se_diff is not None
    assert result.independent_se_diff > 0.0
