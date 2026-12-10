"""Declared, reproducible OceanX scientific regression scenarios.

Every scenario here is a *benchmark declaration* plus a callable that executes
production OceanX code. The declarations live in :data:`SPECS`; callables live
in :data:`IMPLEMENTATIONS`. Nothing in this module writes committed evidence,
production databases, or source data.

Tiering
-------
* Tier 1: fast, deterministic component/decision-logic scenarios. These run in
  normal development.
* Tier 2: seeded scientific regression through the production inference pipeline
  (paired moving block bootstrap, representation generation, HAC) and
  component regeneration of the committed Phase 7.3/7.4 inference decisions.
* Tier 3: extended Monte Carlo calibration, opt-in only.

Labelling
---------
Scenarios that consume committed effect sizes but re-execute the production
decision stage are declared ``REGENERATED_COMPONENT``. They never claim to have
regenerated the upstream real-data series. Synthetic ARGO/buoy series are
labelled ``SYNTHETIC``; they are never described as observed multisource data.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Tuple

import numpy as np
import pandas as pd

from oceanx.benchmarks.reproducibility import (
    BenchmarkBlocked,
    BenchmarkSpec,
    Criterion,
    DataKind,
    ReproducibilityClass,
    Tier,
    ToleranceKind,
)
from oceanx.oceanx_engine.analysis.attribution import attribute_representation_effect
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.power import wilson_score_interval
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.rsi import (
    REVERSAL_MAX_CAP,
    compute_representation_score,
    compute_rsi,
)
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.stability import (
    classify_finding_stability,
    compute_tost_equivalence,
    resolve_comparison_uncertainty,
)
from oceanx.oceanx_engine.evidence.schemas import (
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
)
from oceanx.oceanx_engine.representation.generators import (
    DepthRepresentationGenerator,
    SamplingRepresentationGenerator,
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
    compute_gridded_data_sha256,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = REPO_ROOT / "docs" / "evidence"

Z_90 = 1.6448536269514722
Z_95 = 1.959963984540054


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _finite_or_none(value: Any) -> Any:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if math.isfinite(float(value)) else None
    return value


def _paired_result(
    trend_baseline: float,
    trend_alternative: float,
    delta: float,
    se: float,
    *,
    alternative_id: str = "REP_X",
    method: str = "Synchronous Paired Moving Block Bootstrap (PMBB)",
    se_baseline: float | None = None,
    se_alternative: float | None = None,
) -> PairedInferenceResult:
    """Build a typed paired-inference result for decision-stage scenarios."""
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alternative_id,
        trend_baseline=trend_baseline,
        trend_alternative=trend_alternative,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=se,
        se_baseline=se_baseline,
        se_alternative=se_alternative,
        paired_ci_90_lower=delta - Z_90 * se,
        paired_ci_90_upper=delta + Z_90 * se,
        paired_ci_95_lower=delta - Z_95 * se,
        paired_ci_95_upper=delta + Z_95 * se,
        method=method,
        n_replications=0,
        random_seed=42,
    )


def _classification(
    status: StabilityStatus,
    delta: float,
    *,
    alternative_id: str = "REP_1",
    reversal: bool = False,
) -> StabilityClassificationResult:
    """Build a typed classification result for RSI/attribution scenarios."""
    ci90 = (delta - Z_90 * 0.01, delta + Z_90 * 0.01)
    ci95 = (delta - Z_95 * 0.01, delta + Z_95 * 0.01)
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alternative_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=ci90,
        paired_ci_95=ci95,
        tost_p_value=0.001 if status == StabilityStatus.STABLE else 0.9,
        is_directional_reversal=reversal,
        justification="Benchmark-constructed decision input.",
    )


def _base_evidence_config() -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        name="BoB Baseline 0.25 deg Daily",
        research_question="Does BoB warming persist across representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2022-12-31",
                aggregation="daily",
                sampling_frequency="daily",
            ),
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SATELLITE_SURFACE,
                surface_only=True,
                min_depth_m=0.2,
                max_depth_m=0.2,
                vertical_layers=["SURFACE_0_2M"],
            ),
            sampling=SamplingRepresentationSpec(
                mode="full", sampling_density=1.0, sampling_strategy="full"
            ),
        ),
        composition=SourceCompositionSpec(),
    )


def _ar1(n: int, rho: float, sigma: float, rng: np.random.Generator) -> np.ndarray:
    """Stationary AR(1) process with innovation variance scaled to target variance."""
    innov_std = sigma * np.sqrt(1.0 - rho ** 2)
    innovations = rng.normal(0.0, innov_std, size=n)
    out = np.zeros(n, dtype=np.float64)
    out[0] = innovations[0]
    for i in range(1, n):
        out[i] = rho * out[i - 1] + innovations[i]
    return out


def _synthetic_grid_dataset(num_days: int = 730, seed: int = 20260101) -> Any:
    """Deterministic synthetic 40x40 SST grid with a known warming trend.

    This is benchmark data: synthetic, seeded, and never presented as NOAA OISST
    observations. It exists to drive the production representation generators and
    the production HAC/regional aggregation path.
    """
    import xarray as xr

    rng = np.random.default_rng(seed)
    times = pd.date_range("2021-01-01", periods=num_days, freq="D")
    lats = np.round(np.arange(5.125, 15.0, 0.25), 3)  # 40 cells
    lons = np.round(np.arange(80.125, 90.0, 0.25), 3)  # 40 cells
    t = np.arange(num_days, dtype=np.float64) / 365.25

    base_series = 28.0 + 0.08 * t + 0.7 * np.cos(2.0 * np.pi * t + 0.3)
    lat_gradient = -0.05 * (lats[:, None] - 10.0) * np.ones((1, lons.size))

    sst = np.empty((num_days, 1, lats.size, lons.size), dtype=np.float64)
    for j in range(lats.size):
        for k in range(lons.size):
            sst[:, 0, j, k] = (
                base_series + lat_gradient[j, k] + _ar1(num_days, 0.55, 0.25, rng)
            )

    # Land patch identical to the demo generator so mask handling is exercised.
    lat_mesh, lon_mesh = np.meshgrid(lats, lons, indexing="ij")
    land = (lat_mesh >= 7.0) & (lat_mesh <= 9.0) & (lon_mesh >= 80.0) & (lon_mesh <= 81.5)
    sst[:, :, land] = np.nan

    shape = sst.shape
    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "zlev", "lat", "lon"), sst.astype(np.float32)),
            "anom": (("time", "zlev", "lat", "lon"), np.zeros(shape, dtype=np.float32)),
            "err": (("time", "zlev", "lat", "lon"), np.full(shape, 0.25, dtype=np.float32)),
            "ice": (("time", "zlev", "lat", "lon"), np.zeros(shape, dtype=np.float32)),
        },
        coords={
            "time": times,
            "zlev": np.array([0.0], dtype=np.float32),
            "lat": lats.astype(np.float32),
            "lon": lons.astype(np.float32),
        },
        attrs={
            "title": "OceanX reproducible benchmark synthetic SST grid",
            "is_synthetic": 1,
            "data_source": "Synthetic Benchmark (Deterministic Model)",
        },
    )
    return ds


def _weekly_mean(y: np.ndarray, times: pd.DatetimeIndex) -> Tuple[np.ndarray, pd.DatetimeIndex]:
    series = pd.Series(y, index=times)
    weekly = series.resample("7D", origin="start").mean().dropna()
    return weekly.to_numpy(dtype=np.float64), pd.DatetimeIndex(weekly.index)


# ---------------------------------------------------------------------------
# Tier 1 scenarios
# ---------------------------------------------------------------------------


def run_tost_boundary_matrix() -> Mapping[str, Any]:
    """Execute Schuirmann TOST at the declared corridor boundaries."""
    cases = [
        ("inside_zero", 0.0, 0.002),
        ("near_positive_boundary", 0.009, 0.004),
        ("near_negative_boundary", -0.009, 0.004),
        ("outside_positive", 0.020, 0.002),
        ("outside_negative", -0.020, 0.002),
    ]
    records = []
    duality_consistent = True
    for case_id, delta, se in cases:
        result = compute_tost_equivalence(delta=delta, se=se, prot_threshold=0.010, alpha=0.05)
        inside_ci = result.ci_90_lower > -0.010 and result.ci_90_upper < 0.010
        duality_consistent = duality_consistent and (bool(result.is_equivalent) == bool(inside_ci))
        records.append(
            {
                "case_id": case_id,
                "delta": delta,
                "se": se,
                "is_equivalent": bool(result.is_equivalent),
                "tost_p_value": float(result.tost_p_value),
                "ci90_lower": float(result.ci_90_lower),
                "ci90_upper": float(result.ci_90_upper),
            }
        )
    return {
        "prot_threshold": 0.010,
        "alpha": 0.05,
        "cases": records,
        "tost_ci_duality_consistent": duality_consistent,
    }


def run_stability_precedence() -> Mapping[str, Any]:
    """Exercise the four-tier classification precedence plus INVALID input."""
    inputs = [
        ("stable", 0.080, 0.083, 0.003, 0.002),
        ("unstable", 0.080, 0.060, -0.020, 0.004),
        ("inconclusive", 0.080, 0.075, -0.005, 0.005),
        ("directional_reversal", 0.020, -0.020, -0.040, 0.005),
        ("invalid_non_finite_se", 0.080, 0.083, 0.003, float("nan")),
    ]
    records = []
    for case_id, base, alt, delta, se in inputs:
        paired = _paired_result(
            base,
            alt,
            delta,
            se,
            se_baseline=0.003 if case_id == "directional_reversal" else None,
            se_alternative=0.003 if case_id == "directional_reversal" else None,
        )
        classified = classify_finding_stability(
            paired, prot_threshold=0.010, alpha=0.05, se_choice="paired", df=None
        )
        records.append(
            {
                "case_id": case_id,
                "status": classified.status.value,
                "delta": _finite_or_none(classified.delta_trend),
                "tost_p_value": _finite_or_none(classified.tost_p_value),
                "ci90_lower": _finite_or_none(classified.paired_ci_90[0]),
                "ci90_upper": _finite_or_none(classified.paired_ci_90[1]),
                "is_directional_reversal": bool(classified.is_directional_reversal),
                "uncertainty_method_selected": classified.uncertainty_method_selected,
            }
        )
    return {"prot_threshold": 0.010, "cases": records}


def run_rsi_option_a_arithmetic() -> Mapping[str, Any]:
    """Verify RSI Option A arithmetic, coverage scaling, reversal cap, and gaps."""
    all_stable = {
        f"REP_{i}": _classification(StabilityStatus.STABLE, 0.0)
        for i in range(1, 5)
    }
    rsi_all = compute_rsi(all_stable, prot_threshold=0.010, total_expected_reps=4)

    two_of_four = {
        "REP_1": _classification(StabilityStatus.STABLE, 0.0),
        "REP_2": _classification(StabilityStatus.STABLE, 0.0),
    }
    rsi_partial = compute_rsi(two_of_four, prot_threshold=0.010, total_expected_reps=4)

    with_reversal = {
        "REP_1": _classification(StabilityStatus.STABLE, 0.0),
        "REP_2": _classification(StabilityStatus.STABLE, 0.0),
        "REP_3": _classification(StabilityStatus.STABLE, 0.0),
        "REP_4": _classification(
            StabilityStatus.DIRECTIONAL_REVERSAL, 0.05, reversal=True
        ),
    }
    rsi_reversal = compute_rsi(with_reversal, prot_threshold=0.010, total_expected_reps=4)

    rsi_empty = compute_rsi({}, prot_threshold=0.010, total_expected_reps=4)

    single = compute_representation_score(
        _classification(StabilityStatus.STABLE, 0.005), prot_threshold=0.010
    )

    dims = compute_rsi(
        {
            "REP_1": _classification(StabilityStatus.STABLE, 0.0),
            "REP_3": _classification(StabilityStatus.STABLE, 0.0),
            "REP_SAMP_50": _classification(StabilityStatus.STABLE, 0.0),
        },
        prot_threshold=0.010,
        total_expected_reps=4,
        dimension_by_rep={
            "REP_1": "temporal_resolution",
            "REP_3": "spatial_resolution",
            "REP_SAMP_50": "sampling_density",
        },
    )

    return {
        "reversal_cap": REVERSAL_MAX_CAP,
        "all_stable": {
            "rsi_final": float(rsi_all.rsi_final),
            "rsi_raw": float(rsi_all.rsi_raw),
            "coverage_ratio": float(rsi_all.coverage_ratio),
            "category": rsi_all.qualitative_category,
            "reversal_penalty_applied": bool(rsi_all.reversal_penalty_applied),
        },
        "two_of_four": {
            "rsi_final": float(rsi_partial.rsi_final),
            "rsi_raw": float(rsi_partial.rsi_raw),
            "coverage_ratio": float(rsi_partial.coverage_ratio),
        },
        "reversal": {
            "rsi_final": float(rsi_reversal.rsi_final),
            "rsi_raw": float(rsi_reversal.rsi_raw),
            "coverage_ratio": float(rsi_reversal.coverage_ratio),
            "reversal_penalty_applied": bool(rsi_reversal.reversal_penalty_applied),
            "category": rsi_reversal.qualitative_category,
        },
        "empty": {
            "rsi_final": float(rsi_empty.rsi_final),
            "valid_representations_count": int(rsi_empty.valid_representations_count),
            "category": rsi_empty.qualitative_category,
        },
        "single_stable_delta_0p005_score": float(single),
        "dimension_attribution": {
            "temporal": _finite_or_none(dims.rsi_temporal),
            "spatial": _finite_or_none(dims.rsi_spatial),
            "sampling": _finite_or_none(dims.rsi_sampling),
            "dimension_weights": dict(dims.dimension_weights_in_rsi),
        },
    }


def run_attribution_dimensions() -> Mapping[str, Any]:
    """Verify dimension attribution across the declared representation axes."""
    stable = _classification(StabilityStatus.STABLE, 0.004)
    records = []
    for alt_id in ("REP_1", "REP_2", "REP_3", "REP_4"):
        result = attribute_representation_effect(
            stable.model_copy(update={"alternative_id": alt_id})
        )
        records.append({"alternative_id": alt_id, "dimension": result.dimension})

    for alt_id, dimension in (
        ("REP_DEPTH_50_100", "depth_regime"),
        ("REP_SAMP_50", "sampling_density"),
        ("REP_WINDOW_JJAS", "temporal_window"),
        ("REP_SUBDOMAIN", "spatial_subdomain"),
        ("REP_SOURCE_LOO", "source_composition"),
    ):
        result = attribute_representation_effect(
            stable.model_copy(update={"alternative_id": alt_id}),
            changed_dimension=dimension,
        )
        records.append({"alternative_id": alt_id, "dimension": result.dimension})

    return {"records": records}


def run_cadence_routing() -> Mapping[str, Any]:
    """Exercise se_choice='auto' uncertainty routing for same/cross cadence."""
    cross = _paired_result(
        0.08,
        0.079,
        -0.001,
        0.08,
        alternative_id="REP_1",
        method="Multi-scale Paired Moving Block Bootstrap",
    )
    same = _paired_result(
        0.08,
        0.081,
        0.001,
        0.003,
        alternative_id="REP_3",
        method="Synchronous Paired Moving Block Bootstrap (PMBB)",
    )
    # Documented Phase 7.2 limitation: a PMBB-labelled REP_1 comparison is routed
    # to the paired SE because the heuristic keys on the method string.
    pmbb_labelled_temporal = _paired_result(
        0.08,
        0.079,
        -0.001,
        0.004,
        alternative_id="REP_1",
        method="Synchronous Paired Moving Block Bootstrap (PMBB)",
    )

    routing = {}
    for label, result in (
        ("cross_cadence_repl1", cross),
        ("same_cadence_repl3", same),
        ("pmbb_labelled_temporal_repl1", pmbb_labelled_temporal),
    ):
        se, method, _ = resolve_comparison_uncertainty(result, se_choice="auto")
        routing[label] = {"se": float(se), "method": method}

    return {"routing": routing}


def run_depth_dimension_refusal() -> Mapping[str, Any]:
    """Unsupported depth synthesis must fail explicitly, never silently succeed."""
    base_cfg = _base_evidence_config()
    noaa = describe_noaa_oisst_source_record(
        start_date="2021-01-01", end_date="2022-12-31", total_valid_dates=730
    )
    generator = DepthRepresentationGenerator()
    refused = False
    message = ""
    try:
        generator.apply([], noaa, base_cfg, bin_id="BIN_50_100")
    except ValueError as exc:
        refused = True
        message = str(exc)
    return {
        "refused": refused,
        "message": message,
        "source_system": noaa.source_system.value,
        "surface_only": noaa.depth_range.depth_scope.value,
    }


def run_replay_canonicalization() -> Mapping[str, Any]:
    """Canonical replay identity must be deterministic and reject non-finite data."""
    payload_a = {
        "representation": {"spatial": 0.25, "temporal": "daily", "depth": "surface"},
        "parameters": {"prot": 0.010, "alpha": 0.05},
    }
    payload_b = {
        "parameters": {"alpha": 0.05, "prot": 0.010},
        "representation": {"depth": "surface", "temporal": "daily", "spatial": 0.25},
    }
    hash_a = compute_canonical_sha256(payload_a)
    hash_b = compute_canonical_sha256(payload_b)
    neg_zero = compute_canonical_sha256({"x": -0.0})
    pos_zero = compute_canonical_sha256({"x": 0.0})
    non_finite_rejected = False
    try:
        compute_canonical_sha256({"x": float("nan")})
    except (ValueError, TypeError):
        non_finite_rejected = True
    return {
        "key_order_invariant": hash_a == hash_b,
        "hash_a": hash_a,
        "hash_b": hash_b,
        "negative_zero_normalised": neg_zero == pos_zero,
        "non_finite_rejected": non_finite_rejected,
    }


def run_pmbb_seed_determinism() -> Mapping[str, Any]:
    """Same seed must reproduce PMBB estimates exactly; a seed change must alter draws."""
    rng = np.random.default_rng(7)
    times = pd.date_range("2021-01-01", periods=540, freq="D")
    t = np.arange(times.size) / 365.25
    baseline = 28.0 + 0.08 * t + 0.7 * np.cos(2 * np.pi * t) + _ar1(times.size, 0.4, 0.3, rng)
    alternative = baseline + rng.normal(0.0, 0.02, size=times.size)

    kwargs = dict(
        series_baseline=baseline,
        timestamps_baseline=times,
        series_alternative=alternative,
        timestamps_alternative=times,
        baseline_id="REP_0",
        alternative_id="REP_3",
        n_replications=32,
        block_length=14,
    )
    first = compute_paired_trend_inference(random_seed=42, **kwargs)
    second = compute_paired_trend_inference(random_seed=42, **kwargs)
    other = compute_paired_trend_inference(random_seed=4242, **kwargs)

    return {
        "same_seed_delta_equal": bool(first.delta_trend == second.delta_trend),
        "same_seed_paired_se_equal": bool(first.paired_se == second.paired_se),
        "same_seed_method_equal": first.method == second.method,
        "different_seed_changes_bootstrap_draws": bool(first.paired_se != other.paired_se),
        "paired_se_positive": bool(first.paired_se > 0.0),
        "delta_trend": float(first.delta_trend),
        "paired_se": float(first.paired_se),
        "method": first.method,
        "n_replications": int(first.n_replications or 0),
    }


# ---------------------------------------------------------------------------
# Tier 2 scenarios
# ---------------------------------------------------------------------------


def run_cross_cadence_inference() -> Mapping[str, Any]:
    """Regenerate the cross-cadence decision through the production pipeline.

    Daily synthetic 5-year series with a known trend, weekly aggregation, then the
    production multi-scale paired moving block bootstrap and TOST classification.
    The scientific point is that cross-cadence comparisons must route to the
    independent SE and remain INCONCLUSIVE when evidence is insufficient.
    """
    rng = np.random.default_rng(42)
    n = 1826
    times = pd.date_range("2021-01-01", periods=n, freq="D")
    t = np.arange(n, dtype=np.float64) / 365.25
    baseline = 28.0 + 0.08 * t + 0.7 * np.cos(2 * np.pi * t + 0.3) + _ar1(n, 0.5, 0.35, rng)
    alt, alt_times = _weekly_mean(baseline, times)

    paired = compute_paired_trend_inference(
        series_baseline=baseline,
        timestamps_baseline=times,
        series_alternative=alt,
        timestamps_alternative=alt_times,
        baseline_id="REP_0",
        alternative_id="REP_1",
        n_replications=64,
        random_seed=42,
    )
    classified = classify_finding_stability(
        paired, prot_threshold=0.010, alpha=0.05, se_choice="auto", df=None
    )
    return {
        "n_baseline": int(n),
        "n_alternative": int(alt.size),
        "trend_baseline": float(paired.trend_baseline),
        "trend_alternative": float(paired.trend_alternative),
        "delta_trend": float(paired.delta_trend),
        "paired_se": float(paired.paired_se),
        "independent_se_diff": float(paired.independent_se_diff),
        "selected_uncertainty_method": classified.uncertainty_method_selected,
        "status": classified.status.value,
        "tost_p_value": _finite_or_none(classified.tost_p_value),
        "ci90_lower": float(classified.paired_ci_90[0]),
        "ci90_upper": float(classified.paired_ci_90[1]),
        "method": paired.method,
        "random_seed": int(paired.random_seed or 0),
    }


def run_representation_matrix() -> Mapping[str, Any]:
    """Drive the production representation generators and regional/HAC pipeline.

    Covers spatial coarsening, temporal cadence, sampling density, temporal window,
    and spatial subdomain. Source composition is covered by the Phase 7.4 component
    benchmark. The baseline dataset hash is checked for immutability.
    """
    ds = _synthetic_grid_dataset(num_days=730, seed=20260101)
    base_cfg = _base_evidence_config()
    input_hash = compute_gridded_data_sha256(ds)

    times = pd.DatetimeIndex(ds["time"].values)
    baseline_series, _, _ = compute_regional_sst_series(ds)
    baseline_hac = fit_harmonic_regression_with_hac(
        baseline_series, timestamps=times, cadence="daily"
    )

    spatial = SpatialRepresentationGenerator()
    temporal = TemporalRepresentationGenerator()
    sampling = SamplingRepresentationGenerator()

    coarse = spatial.apply(ds, base_cfg, grid_resolution_deg=0.50)
    weekly = temporal.apply(ds, base_cfg, aggregation="weekly")
    jjas = temporal.apply(ds, base_cfg, aggregation="daily", seasonal_selections=["JJAS"])
    subdomain = spatial.apply(
        ds,
        base_cfg,
        grid_resolution_deg=0.25,
        bounding_box={"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0},
        allow_subdomain_change=True,
    )
    sampled = sampling.apply_gridded(
        ds,
        base_cfg,
        sampling_density=0.50,
        sampling_strategy="stratified_observation",
        sampling_seed=99,
    )

    records: Dict[str, Any] = {}
    for label, result in (
        ("spatial_coarsening", coarse),
        ("temporal_weekly", weekly),
        ("temporal_window_jjas", jjas),
        ("spatial_subdomain", subdomain),
        ("sampling_density_50", sampled),
    ):
        alt_ds = result.dataset
        alt_series, _, _ = compute_regional_sst_series(alt_ds)
        alt_times = pd.DatetimeIndex(alt_ds["time"].values)
        cadence = "weekly" if label == "temporal_weekly" else "daily"
        alt_hac = fit_harmonic_regression_with_hac(
            alt_series, timestamps=alt_times, cadence=cadence
        )
        records[label] = {
            "n_time": int(alt_ds.sizes["time"]),
            "lat": int(alt_ds.sizes["lat"]),
            "lon": int(alt_ds.sizes["lon"]),
            "trend": float(alt_hac.trend),
            "hac_se": float(alt_hac.hac_se),
            "trend_difference_from_baseline": float(alt_hac.trend - baseline_hac.trend),
            "retention_fraction": _finite_or_none(
                (result.summary or {}).get("realized_retention_fraction")
            ),
        }

    return {
        "baseline": {
            "n_time": int(ds.sizes["time"]),
            "trend": float(baseline_hac.trend),
            "hac_se": float(baseline_hac.hac_se),
        },
        "representations": records,
        "input_hash_before": input_hash,
        "input_hash_after": compute_gridded_data_sha256(ds),
        "input_immutable": input_hash == compute_gridded_data_sha256(ds),
    }


def _regenerate_inference_decisions(
    experiments: List[Mapping[str, Any]],
    method_field: str,
) -> Mapping[str, Any]:
    """Recompute TOST/classification from committed effect sizes.

    Executes the production decision stage on the stored ``delta_trend`` and the
    resolved ``se_delta``. Directional reversal uses the stored baseline and
    alternative trends. Upstream series are not regenerated by this function, so
    the result is declared ``REGENERATED_COMPONENT``.
    """
    mismatches: List[Dict[str, Any]] = []
    max_ci_deviation = 0.0
    max_p_deviation = 0.0
    recomputed = 0
    skipped_non_finite = 0

    for exp in experiments:
        delta = float(exp["delta_trend"])
        se = float(exp["se_delta"])
        method = str(exp.get(method_field) or exp.get("uncertainty_method") or "independent")
        alternate_id = str(exp.get("experiment_id") or exp.get("test_id"))
        if not math.isfinite(delta) or not math.isfinite(se) or se <= 0.0:
            skipped_non_finite += 1
            continue

        paired = _paired_result(
            float(exp["trend_baseline"]),
            float(exp["trend_alternative"]),
            delta,
            se,
            alternative_id=alternate_id,
            method="Synchronous Paired Moving Block Bootstrap (PMBB)",
            se_baseline=exp.get("se_baseline"),
            se_alternative=exp.get("se_alternative"),
        )
        se_choice = "paired" if method == "paired" else "independent"
        classified = classify_finding_stability(
            paired, prot_threshold=0.010, alpha=0.05, se_choice=se_choice, df=None
        )
        recomputed += 1

        committed_status = str(exp["stability_status"])
        status_match = classified.status.value == committed_status
        max_ci_deviation = max(
            max_ci_deviation,
            abs(classified.paired_ci_90[0] - float(exp["ci_90_lower"])),
            abs(classified.paired_ci_90[1] - float(exp["ci_90_upper"])),
            abs(classified.paired_ci_95[0] - float(exp["ci_95_lower"])),
            abs(classified.paired_ci_95[1] - float(exp["ci_95_upper"])),
        )
        max_p_deviation = max(
            max_p_deviation, abs(float(classified.tost_p_value) - float(exp["tost_p_value"]))
        )
        if not status_match:
            mismatches.append(
                {
                    "record_id": alternate_id,
                    "committed": committed_status,
                    "regenerated": classified.status.value,
                    "delta_trend": delta,
                    "se_delta": se,
                }
            )

    return {
        "experiments_available": len(experiments),
        "experiments_recomputed": recomputed,
        "experiments_skipped_non_finite": skipped_non_finite,
        "status_mismatch_count": len(mismatches),
        "status_mismatches": mismatches,
        "max_ci90_95_abs_deviation": max_ci_deviation,
        "max_tost_p_abs_deviation": max_p_deviation,
    }


def run_phase7_3_component_regeneration() -> Mapping[str, Any]:
    """Regenerate the Phase 7.3 inference decisions from committed effect sizes."""
    path = EVIDENCE_DIR / "sensitivity_results.json"
    if not path.exists():
        raise BenchmarkBlocked(f"Committed Phase 7.3 evidence missing at {path}.")
    data = json.loads(path.read_text(encoding="utf-8"))
    regenerated = _regenerate_inference_decisions(
        list(data.get("experiments", [])), "uncertainty_method"
    )
    return {
        "source_evidence": str(path.relative_to(REPO_ROOT)),
        "committed_summary_counts": data.get("summary_counts", {}),
        "regenerated": regenerated,
    }


def run_phase7_4_component_regeneration() -> Mapping[str, Any]:
    """Regenerate the Phase 7.4 inference decisions from committed effect sizes.

    The Phase 7.4 in-situ series are *simulated* from seed 20261122 and are not
    archived in the committed JSON. This benchmark therefore regenerates only the
    decision stage and explicitly does not claim multisource observational
    reproduction. The synthetic labelling of the committed evidence is reported.
    """
    path = EVIDENCE_DIR / "multisource_results.json"
    if not path.exists():
        raise BenchmarkBlocked(f"Committed Phase 7.4 evidence missing at {path}.")
    data = json.loads(path.read_text(encoding="utf-8"))
    experiments = list(data.get("evaluation_results", []))
    regenerated = _regenerate_inference_decisions(
        experiments, "uncertainty_method_selected"
    )
    provenance_labels = sorted(
        {str(e.get("source_provenance", "")) for e in experiments if e.get("source_provenance")}
    )
    return {
        "source_evidence": str(path.relative_to(REPO_ROOT)),
        "committed_summary_counts": data.get("summary_counts", {}),
        "regenerated": regenerated,
        "source_provenance_labels_in_committed_output": provenance_labels,
        "simulation_note": (
            "Committed Phase 7.4 in-situ series were synthesized from seed 20261122; "
            "they are not observed ARGO, RAMA, or buoy records."
        ),
    }


def run_calibration_gate_reproduction() -> Mapping[str, Any]:
    """Recompute the MA(1) theta=+0.40 Type I error gate from stored trial records.

    The 88,000 per-trial records are the archived output of the frozen generating
    process (seed 20261125, B=4999). Recomputing the statistic from the trials is
    an independent arithmetic regeneration of the gate; it does not re-run the
    generator. The gate must reproduce as FAIL; this benchmark checks that the
    harness reports the documented failure rather than accepting it.
    """
    path = EVIDENCE_DIR / "calibration_holdout_raw_records.json"
    if not path.exists():
        raise BenchmarkBlocked(f"Calibration raw records missing at {path}.")
    records = json.loads(path.read_text(encoding="utf-8"))
    scenario = "MA(1) theta=+0.40"
    selected = [
        r
        for r in records
        if r.get("scenario_id") == scenario and bool(r.get("is_evaluated"))
    ]
    n_evaluated = len(selected)
    n_rejected = sum(1 for r in selected if bool(r.get("p_rejected")))
    if n_evaluated == 0:
        raise BenchmarkBlocked("No evaluated MA(1) theta=+0.40 trial records found.")

    rate = n_rejected / n_evaluated
    low, high = wilson_score_interval(n_rejected, n_evaluated)
    gate_low, gate_high = 0.005, 0.015
    gate_status = "PASS" if gate_low <= rate <= gate_high else "FAIL"
    trial_seeds = [
        int(r["random_seed"]) for r in selected if r.get("random_seed") is not None
    ]

    master_seed = None
    holdout_path = EVIDENCE_DIR / "calibration_holdout_results.json"
    if holdout_path.exists():
        holdout = json.loads(holdout_path.read_text(encoding="utf-8"))
        master_seed = holdout.get("simulation_seed")

    return {
        "scenario": scenario,
        "n_evaluated": n_evaluated,
        "n_rejected": n_rejected,
        "observed_type_i_error": rate,
        "wilson_ci_95": [float(low), float(high)],
        "gate": [gate_low, gate_high],
        "gate_status": gate_status,
        "gate_upper_bound_exceeded": bool(rate > gate_high),
        "rate_minus_gate_upper": float(rate - gate_high),
        "master_seed_from_holdout_results": master_seed,
        "trial_seed_min": min(trial_seeds) if trial_seeds else None,
        "trial_seed_max": max(trial_seeds) if trial_seeds else None,
        "trial_seed_count": len(trial_seeds),
        "trial_record_count": len(records),
        "inconclusive_count": sum(
            1 for r in records if r.get("scenario_id") == scenario and r.get("is_inconclusive")
        ),
        "source_evidence": str(path.relative_to(REPO_ROOT)),
    }


def run_calibration_full_regeneration() -> Mapping[str, Any]:
    """Tier 3 placeholder: full B=4999 generator re-execution is opt-in only."""
    raise BenchmarkBlocked(
        "Full Type I calibration regeneration re-executes 4,000 trials at B=4999 "
        "(~47 minutes measured) and requires an explicit opt-in run; it is not "
        "executed by the Tier 1/Tier 2 harness."
    )


# ---------------------------------------------------------------------------
# Declarations
# ---------------------------------------------------------------------------


def _spec(**kwargs: Any) -> BenchmarkSpec:
    return BenchmarkSpec(**kwargs)


T1_BUDGET = 30.0
T2_BUDGET = 240.0

SPECS: List[BenchmarkSpec] = [
    _spec(
        benchmark_id="T1-TOST-BOUNDARY-MATRIX",
        title="Schuirmann TOST corridor boundary behavior",
        purpose="Verify equivalence decisions and the TOST/CI duality at the PROT boundary.",
        hypothesis="TOST declares equivalence exactly when the 90% interval lies inside [-PROT, +PROT].",
        data_generating_process="Deterministic analytic (delta, SE) pairs; no randomness.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="5 analytic cases",
        representation_config="Not applicable (decision stage only).",
        statistical_method="Schuirmann two one-sided tests via compute_tost_equivalence",
        scientific_parameters={"prot_threshold": 0.010, "alpha": 0.05, "distribution": "normal"},
        expected_behavior="Inside case equivalent; boundary and outside cases not equivalent.",
        criteria=[
            Criterion(
                criterion_id="inside_is_equivalent",
                description="A zero discrepancy with small SE is declared equivalent.",
                metric_path="cases.0.is_equivalent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=True,
                rationale="Deterministic decision at delta=0, SE=0.002: 90% CI lies inside PROT.",
            ),
            Criterion(
                criterion_id="inside_ci_inside_corridor_upper",
                description="90% upper bound stays inside +PROT.",
                metric_path="cases.0.ci90_upper",
                tolerance_kind=ToleranceKind.INTERVAL,
                upper=0.010,
                rationale="TOST equivalence requires the 90% interval strictly inside the corridor.",
            ),
            Criterion(
                criterion_id="inside_ci_inside_corridor_lower",
                description="90% lower bound stays inside -PROT.",
                metric_path="cases.0.ci90_lower",
                tolerance_kind=ToleranceKind.INTERVAL,
                lower=-0.010,
                rationale="TOST equivalence requires the 90% interval strictly inside the corridor.",
            ),
            Criterion(
                criterion_id="near_positive_not_equivalent",
                description="delta=0.009, SE=0.004 is not equivalent.",
                metric_path="cases.1.is_equivalent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=False,
                rationale="t2 = (0.010-0.009)/0.004 = 0.25, so p2 ~ 0.40 > alpha.",
            ),
            Criterion(
                criterion_id="near_positive_ci_breaches_upper",
                description="90% upper bound exceeds +PROT.",
                metric_path="cases.1.ci90_upper",
                tolerance_kind=ToleranceKind.INTERVAL,
                lower=0.010,
                rationale="delta + 1.6449*SE = 0.01558 exceeds the corridor.",
            ),
            Criterion(
                criterion_id="near_negative_not_equivalent",
                description="delta=-0.009, SE=0.004 is not equivalent.",
                metric_path="cases.2.is_equivalent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=False,
                rationale="Symmetric boundary case.",
            ),
            Criterion(
                criterion_id="near_negative_ci_breaches_lower",
                description="90% lower bound is below -PROT.",
                metric_path="cases.2.ci90_lower",
                tolerance_kind=ToleranceKind.INTERVAL,
                upper=-0.010,
                rationale="delta - 1.6449*SE = -0.01558 is below the corridor.",
            ),
            Criterion(
                criterion_id="outside_positive_not_equivalent",
                description="A large positive discrepancy is not equivalent.",
                metric_path="cases.3.is_equivalent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=False,
                rationale="delta=0.020 lies outside PROT regardless of SE.",
            ),
            Criterion(
                criterion_id="outside_positive_ci_outside",
                description="90% lower bound exceeds +PROT.",
                metric_path="cases.3.ci90_lower",
                tolerance_kind=ToleranceKind.INTERVAL,
                lower=0.010,
                rationale="The whole 90% interval lies above the corridor.",
            ),
            Criterion(
                criterion_id="outside_negative_not_equivalent",
                description="A large negative discrepancy is not equivalent.",
                metric_path="cases.4.is_equivalent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=False,
                rationale="Symmetric outside case.",
            ),
            Criterion(
                criterion_id="outside_negative_ci_outside",
                description="90% upper bound is below -PROT.",
                metric_path="cases.4.ci90_upper",
                tolerance_kind=ToleranceKind.INTERVAL,
                upper=-0.010,
                rationale="The whole 90% interval lies below the corridor.",
            ),
            Criterion(
                criterion_id="tost_ci_duality_consistent",
                description="Every case satisfies the TOST/90% CI duality.",
                metric_path="tost_ci_duality_consistent",
                tolerance_kind=ToleranceKind.EXACT,
                expected=True,
                rationale="Schuirmann's theorem; a discrete invariant, not a float comparison.",
            ),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-STABILITY-PRECEDENCE",
        title="Finding stability four-tier precedence and INVALID handling",
        purpose="Verify DIRECTIONAL_REVERSAL > STABLE > UNSTABLE > INCONCLUSIVE precedence.",
        hypothesis="The classifier returns the correct tier for controlled effect sizes and SEs.",
        data_generating_process="Deterministic (delta, SE, trends) analytic cases.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="5 decision cases",
        representation_config="Alternative IDs chosen to exercise same-cadence paired routing.",
        statistical_method="classify_finding_stability with se_choice='paired'",
        scientific_parameters={"prot_threshold": 0.010, "alpha": 0.05, "noise_floor": 0.002},
        expected_behavior="One case per status, plus INVALID for a non-finite SE.",
        criteria=[
            Criterion(criterion_id="stable_case", description="Equivalence case is STABLE.",
                      metric_path="cases.0.status", tolerance_kind=ToleranceKind.EXACT,
                      expected="STABLE", rationale="90% CI inside PROT."),
            Criterion(criterion_id="unstable_case", description="Significant breach is UNSTABLE.",
                      metric_path="cases.1.status", tolerance_kind=ToleranceKind.EXACT,
                      expected="UNSTABLE", rationale="|delta|>=PROT and 95% CI excludes zero."),
            Criterion(criterion_id="inconclusive_case", description="Imprecise case is INCONCLUSIVE.",
                      metric_path="cases.2.status", tolerance_kind=ToleranceKind.EXACT,
                      expected="INCONCLUSIVE", rationale="90% CI extends beyond PROT and 95% CI spans zero."),
            Criterion(criterion_id="inconclusive_ci_breaches_corridor",
                      description="The inconclusive case genuinely breaches the corridor.",
                      metric_path="cases.2.ci90_lower", tolerance_kind=ToleranceKind.INTERVAL,
                      upper=-0.010, rationale="Demonstrates why the evidence is insufficient."),
            Criterion(criterion_id="reversal_case", description="Opposite significant trends are DIRECTIONAL_REVERSAL.",
                      metric_path="cases.3.status", tolerance_kind=ToleranceKind.EXACT,
                      expected="DIRECTIONAL_REVERSAL", rationale="Opposing signs, |b|>floor, 95% CI excludes zero."),
            Criterion(criterion_id="invalid_non_finite", description="NaN SE yields INVALID, not a silent verdict.",
                      metric_path="cases.4.status", tolerance_kind=ToleranceKind.EXACT,
                      expected="INVALID", rationale="Invalid input must never be classified STABLE/UNSTABLE."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-RSI-OPTION-A",
        title="RSI Option A arithmetic, coverage scaling, reversal cap, gaps",
        purpose="Verify RSI arithmetic and degradation semantics without altering them.",
        hypothesis="RSI = coverage-adjusted mean S_k, capped at 0.30 on directional reversal.",
        data_generating_process="Deterministic constructed classifications.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="4 coverage scenarios + 1 single-rep score + 1 dimension mix",
        representation_config="REP_1/REP_2 temporal, REP_3/REP_4 spatial, REP_SAMP_50 sampling.",
        statistical_method="compute_rsi / compute_representation_score",
        scientific_parameters={"prot_threshold": 0.010, "reversal_cap": 0.30, "total_expected_reps": 4},
        expected_behavior="Perfect stability 1.0; half coverage 0.5; reversal capped at 0.30; gaps unavailable.",
        criteria=[
            Criterion(criterion_id="all_stable_final", description="Four stable reps give RSI 1.0.",
                      metric_path="all_stable.rsi_final", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=1.0, tolerance=1e-12, rationale="Mean of four S_k=1.0 with full coverage."),
            Criterion(criterion_id="all_stable_category", description="Category is Robustly Stable.",
                      metric_path="all_stable.category", tolerance_kind=ToleranceKind.EXACT,
                      expected="Robustly Stable", rationale="Threshold is >=0.80."),
            Criterion(criterion_id="coverage_raw", description="Two-of-four raw mean stays 1.0.",
                      metric_path="two_of_four.rsi_raw", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=1.0, tolerance=1e-12, rationale="Raw mean ignores coverage."),
            Criterion(criterion_id="coverage_ratio", description="Coverage ratio is 0.5.",
                      metric_path="two_of_four.coverage_ratio", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.5, tolerance=1e-12, rationale="2 valid of 4 expected."),
            Criterion(criterion_id="coverage_final", description="Coverage discount halves RSI.",
                      metric_path="two_of_four.rsi_final", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.5, tolerance=1e-12, rationale="1.0 * 0.5."),
            Criterion(criterion_id="reversal_cap_value", description="Reversal caps RSI at 0.30.",
                      metric_path="reversal.rsi_final", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.30, tolerance=1e-12, rationale="REVERSAL_MAX_CAP is a fixed invariant."),
            Criterion(criterion_id="reversal_penalty_flag", description="Cap application is reported.",
                      metric_path="reversal.reversal_penalty_applied", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Penalty must not be silent."),
            Criterion(criterion_id="empty_unavailable", description="No valid reps yields Unavailable.",
                      metric_path="empty.category", tolerance_kind=ToleranceKind.EXACT,
                      expected="Unavailable", rationale="Missing coverage must not be scored as stable."),
            Criterion(criterion_id="single_score_arithmetic", description="S_k = 1 - 0.4*(0.005/0.010) = 0.8.",
                      metric_path="single_stable_delta_0p005_score", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.8, tolerance=1e-12, rationale="Closed-form Option A STABLE branch."),
            Criterion(criterion_id="dimension_temporal_present", description="Temporal sub-index computed.",
                      metric_path="dimension_attribution.temporal", tolerance_kind=ToleranceKind.PRESENT,
                      rationale="REP_1 is mapped to temporal_resolution."),
            Criterion(criterion_id="dimension_spatial_present", description="Spatial sub-index computed.",
                      metric_path="dimension_attribution.spatial", tolerance_kind=ToleranceKind.PRESENT,
                      rationale="REP_3 is mapped to spatial_resolution."),
            Criterion(criterion_id="dimension_sampling_present", description="Sampling sub-index computed.",
                      metric_path="dimension_attribution.sampling", tolerance_kind=ToleranceKind.PRESENT,
                      rationale="REP_SAMP_50 is mapped to sampling_density."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-ATTRIBUTION-DIMENSIONS",
        title="Representation dimension attribution mapping",
        purpose="Verify every declared representation axis is attributed explicitly.",
        hypothesis="Attribution maps each representation to its true changed dimension.",
        data_generating_process="Deterministic constructed classifications.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="9 attribution cases",
        representation_config="REP_1..REP_4 plus depth/sampling/window/subdomain/source IDs.",
        statistical_method="attribute_representation_effect",
        scientific_parameters={"prot_threshold": 0.010},
        expected_behavior="No dimension is silently reclassified as sampling density.",
        criteria=[
            Criterion(criterion_id="repl1_temporal", description="REP_1 -> temporal_resolution.",
                      metric_path="records.0.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="temporal_resolution", rationale="ISO weekly aggregation."),
            Criterion(criterion_id="repl2_temporal", description="REP_2 -> temporal_resolution.",
                      metric_path="records.1.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="temporal_resolution", rationale="Monthly aggregation."),
            Criterion(criterion_id="repl3_spatial", description="REP_3 -> spatial_resolution.",
                      metric_path="records.2.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="spatial_resolution", rationale="0.50 degree coarsening."),
            Criterion(criterion_id="repl4_spatial", description="REP_4 -> spatial_resolution.",
                      metric_path="records.3.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="spatial_resolution", rationale="1.00 degree coarsening."),
            Criterion(criterion_id="depth_regime", description="Depth is not misattributed.",
                      metric_path="records.4.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="depth_regime", rationale="Explicit canonical dimension wins."),
            Criterion(criterion_id="sampling_density", description="Sampling density is explicit.",
                      metric_path="records.5.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="sampling_density", rationale="Sampling intervention."),
            Criterion(criterion_id="temporal_window", description="Window restriction is explicit.",
                      metric_path="records.6.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="temporal_window", rationale="JJAS seasonal window."),
            Criterion(criterion_id="spatial_subdomain", description="Subdomain is explicit.",
                      metric_path="records.7.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="spatial_subdomain", rationale="Bounding-box restriction."),
            Criterion(criterion_id="source_composition", description="Source composition is explicit.",
                      metric_path="records.8.dimension", tolerance_kind=ToleranceKind.EXACT,
                      expected="source_composition", rationale="Leave-one-source-out design."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-CADENCE-ROUTING",
        title="se_choice='auto' uncertainty routing",
        purpose="Verify cross-cadence comparisons select the independent SE.",
        hypothesis="Multi-scale comparisons use independent_se_diff; same-cadence use paired SE.",
        data_generating_process="Deterministic constructed paired results.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="3 routing cases",
        representation_config="REP_1 (weekly) and REP_3 (0.50 degree) alternatives.",
        statistical_method="resolve_comparison_uncertainty with se_choice='auto'",
        scientific_parameters={"se_choice": "auto"},
        expected_behavior="Cross-cadence -> independent; same-cadence -> paired.",
        criteria=[
            Criterion(criterion_id="cross_cadence_independent",
                      description="Multi-scale REP_1 selects independent SE.",
                      metric_path="routing.cross_cadence_repl1.method", tolerance_kind=ToleranceKind.EXACT,
                      expected="independent", rationale="No contemporaneous 1-to-1 support across cadences."),
            Criterion(criterion_id="same_cadence_paired",
                      description="PMBB REP_3 selects paired SE.",
                      metric_path="routing.same_cadence_repl3.method", tolerance_kind=ToleranceKind.EXACT,
                      expected="paired", rationale="Synchronized same-cadence support preserves covariance."),
            Criterion(criterion_id="documented_phase72_gap",
                      description="PMBB-labelled REP_1 routes to paired (documented limitation).",
                      metric_path="routing.pmbb_labelled_temporal_repl1.method",
                      tolerance_kind=ToleranceKind.EXACT, expected="paired",
                      rationale="Documents why Phase 7.2 'cadence' scenarios do not exercise the cross-cadence route."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-DEPTH-UNSUPPORTED",
        title="Explicit refusal of depth synthesis from surface-only OISST",
        purpose="Verify unsupported dimensions fail explicitly instead of fabricating data.",
        hypothesis="DepthRepresentationGenerator refuses to manufacture depth from satellite skin SST.",
        data_generating_process="Real NOAA OISST source contract; empty observation list.",
        data_kind=DataKind.REAL,
        seed=None,
        sample_size="0 observations (refusal path)",
        representation_config="BIN_50_100 from a SATELLITE_SURFACE source.",
        statistical_method="DepthRepresentationGenerator.apply",
        scientific_parameters={"source": "NOAA OISST v2.1", "depth_scope": "SATELLITE_SURFACE"},
        expected_behavior="ValueError with a clear scientific refusal message.",
        criteria=[
            Criterion(criterion_id="refused", description="Depth synthesis is refused.",
                      metric_path="refused", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Surface-only data cannot support depth strata."),
            Criterion(criterion_id="message_names_fabrication",
                      description="Refusal explains that depth would be manufactured.",
                      metric_path="message", tolerance_kind=ToleranceKind.CONTAINS,
                      expected="Cannot manufacture depth-resolved observations",
                      rationale="Stable production message; guards against silent fallback."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-REPLAY-CANONICAL",
        title="Canonical replay determinism and non-finite rejection",
        purpose="Verify representation identity serialization is deterministic.",
        hypothesis="RFC 8785 canonicalization is key-order invariant and rejects NaN.",
        data_generating_process="Deterministic dictionaries.",
        data_kind=DataKind.SYNTHETIC,
        seed=None,
        sample_size="4 canonicalization checks",
        representation_config="Identical representation described in different key order.",
        statistical_method="compute_canonical_sha256 (RFC 8785 JCS)",
        scientific_parameters={"hash": "sha256", "canonicalization": "RFC 8785"},
        expected_behavior="Equal hashes for reordered keys; -0.0 normalized; NaN rejected.",
        criteria=[
            Criterion(criterion_id="key_order_invariant", description="Reordered keys hash equally.",
                      metric_path="key_order_invariant", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="JCS requires deterministic key ordering."),
            Criterion(criterion_id="negative_zero_normalized", description="-0.0 and 0.0 hash equally.",
                      metric_path="negative_zero_normalised", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="IEEE 754 -0.0 is normalized to 0.0."),
            Criterion(criterion_id="nan_rejected", description="Non-finite floats are rejected.",
                      metric_path="non_finite_rejected", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Silent NaN serialization would corrupt replay identity."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T1-PMBB-SEED-DETERMINISM",
        title="Paired moving block bootstrap seed determinism",
        purpose="Verify identical seeds reproduce PMBB estimates exactly.",
        hypothesis="With a fixed seed and block length, PMBB output is bit-reproducible.",
        data_generating_process="AR(1) synthetic series (rho=0.4, sigma=0.3), 540 daily points, seed 7.",
        data_kind=DataKind.SYNTHETIC,
        seed=42,
        sample_size="540 paired daily observations",
        representation_config="REP_0 vs REP_3 same-cadence daily.",
        statistical_method="compute_paired_trend_inference (PMBB, 32 replications, block=14)",
        scientific_parameters={"n_replications": 32, "block_length": 14, "seed": 42},
        expected_behavior="Same seed -> identical delta and SE; different seed -> different draws.",
        criteria=[
            Criterion(criterion_id="delta_exact_repeat", description="Delta is bit-identical across runs.",
                      metric_path="same_seed_delta_equal", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Deterministic algorithm at fixed seed; exact equality is defensible."),
            Criterion(criterion_id="se_exact_repeat", description="Paired SE is bit-identical across runs.",
                      metric_path="same_seed_paired_se_equal", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Same seeded bootstrap indices and fits."),
            Criterion(criterion_id="method_identity", description="Method label is preserved.",
                      metric_path="same_seed_method_equal", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Provenance must not drift between replays."),
            Criterion(criterion_id="seed_changes_draws", description="A different seed changes the bootstrap draws.",
                      metric_path="different_seed_changes_bootstrap_draws", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Guards against a hard-coded or ignored seed."),
            Criterion(criterion_id="se_positive", description="Paired SE is strictly positive.",
                      metric_path="paired_se_positive", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Zero/negative SE would make TOST undefined."),
        ],
        runtime_budget_seconds=T1_BUDGET,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_END_TO_END,
    ),
    _spec(
        benchmark_id="T2-CROSS-CADENCE-INCONCLUSIVE",
        title="Cross-cadence inference stays INCONCLUSIVE",
        purpose="Regenerate the Phase 7.3 core behavior through the production pipeline.",
        hypothesis="Daily-vs-weekly comparisons route to the independent SE and remain INCONCLUSIVE.",
        data_generating_process="5-year daily synthetic SST: 0.08 C/yr trend + annual harmonic + AR(1) noise, seed 42.",
        data_kind=DataKind.SYNTHETIC,
        seed=42,
        sample_size="1826 daily baseline; ~261 weekly alternatives",
        representation_config="REP_0 daily vs REP_1 7-day mean aggregation.",
        statistical_method="Multi-scale PMBB + classify_finding_stability(se_choice='auto')",
        scientific_parameters={"prot_threshold": 0.010, "alpha": 0.05, "n_replications": 64},
        expected_behavior="independent SE selected; INCONCLUSIVE status; 90% CI exceeds PROT.",
        criteria=[
            Criterion(criterion_id="independent_se_selected", description="Cross-cadence routes to independent SE.",
                      metric_path="selected_uncertainty_method", tolerance_kind=ToleranceKind.EXACT,
                      expected="independent", rationale="No contemporaneous pairing across cadences."),
            Criterion(criterion_id="status_inconclusive", description="Decision is INCONCLUSIVE.",
                      metric_path="status", tolerance_kind=ToleranceKind.EXACT,
                      expected="INCONCLUSIVE", rationale="Evidence is insufficient, not unstable."),
            Criterion(criterion_id="ci_breaches_upper", description="90% upper bound exceeds +PROT.",
                      metric_path="ci90_upper", tolerance_kind=ToleranceKind.INTERVAL,
                      lower=0.010, rationale="Demonstrates the precision limitation directly."),
            Criterion(criterion_id="ci_breaches_lower", description="90% lower bound is below -PROT.",
                      metric_path="ci90_lower", tolerance_kind=ToleranceKind.INTERVAL,
                      upper=-0.010, rationale="Symmetric imprecision."),
            Criterion(criterion_id="independent_se_positive", description="Independent SE is positive and finite.",
                      metric_path="independent_se_diff", tolerance_kind=ToleranceKind.INTERVAL,
                      lower=1e-9, rationale="A degenerate SE would invalidate the inference."),
        ],
        runtime_budget_seconds=T2_BUDGET,
        tier=Tier.TIER_2,
        reproducibility_class=ReproducibilityClass.REGENERATED_END_TO_END,
    ),
    _spec(
        benchmark_id="T2-REPRESENTATION-MATRIX",
        title="Representation generation and regional/HAC pipeline",
        purpose="Exercise spatial, temporal, sampling, window, and subdomain transformations.",
        hypothesis="Representations preserve the regional trend within PROT where the estimand is unchanged.",
        data_generating_process="Synthetic 40x40 SST grid, 730 days, 0.08 C/yr trend, AR(1) noise, seed 20260101.",
        data_kind=DataKind.SYNTHETIC,
        seed=20260101,
        sample_size="40x40x730 grid",
        representation_config="0.50 deg coarsening; weekly; JJAS window; 6-12N/82-88E subdomain; 50% sampling.",
        statistical_method="Production generators + compute_regional_sst_series + HAC harmonic fit",
        scientific_parameters={"prot_threshold": 0.010, "sampling_seed": 99},
        expected_behavior="Baseline immutable; trends finite; coarsening/sampling within PROT.",
        criteria=[
            Criterion(criterion_id="input_immutable", description="The source dataset is not mutated.",
                      metric_path="input_immutable", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Representation generation must preserve the baseline object."),
            Criterion(criterion_id="coarsened_trend_within_prot", description="0.50 deg trend shift within PROT.",
                      metric_path="representations.spatial_coarsening.trend_difference_from_baseline",
                      tolerance_kind=ToleranceKind.INTERVAL, lower=-0.010, upper=0.010,
                      rationale="Coarsening preserves the full temporal window; the estimand is unchanged."),
            Criterion(criterion_id="sampling_trend_within_prot", description="50% sampling trend shift within PROT.",
                      metric_path="representations.sampling_density_50.trend_difference_from_baseline",
                      tolerance_kind=ToleranceKind.INTERVAL, lower=-0.010, upper=0.010,
                      rationale="Random sampling adds noise but should not shift the trend beyond PROT."),
            Criterion(criterion_id="coarsened_dims", description="Coarsening halves grid dimensions.",
                      metric_path="representations.spatial_coarsening.lat", tolerance_kind=ToleranceKind.EXACT,
                      expected=20, rationale="40 cells at 0.25 deg -> 20 cells at 0.50 deg."),
            Criterion(criterion_id="sampling_retention", description="Realized sampling retention is 50% +/- 2%.",
                      metric_path="representations.sampling_density_50.retention_fraction",
                      tolerance_kind=ToleranceKind.ABSOLUTE, expected=0.50, tolerance=0.02,
                      rationale="Stratified sampling tolerance declared by the production generator."),
            Criterion(criterion_id="weekly_finite", description="Weekly HAC trend is finite.",
                      metric_path="representations.temporal_weekly.trend", tolerance_kind=ToleranceKind.PRESENT,
                      rationale="Cadence change must not break estimation."),
            Criterion(criterion_id="weekly_se_positive", description="Weekly HAC SE is positive.",
                      metric_path="representations.temporal_weekly.hac_se", tolerance_kind=ToleranceKind.INTERVAL,
                      lower=1e-12, rationale="Degenerate SE would indicate a pipeline defect."),
            Criterion(criterion_id="jjas_finite", description="Restricted-window trend is finite (invariance not expected).",
                      metric_path="representations.temporal_window_jjas.trend", tolerance_kind=ToleranceKind.PRESENT,
                      rationale="JJAS changes the estimand, so PROT invariance is not asserted."),
            Criterion(criterion_id="subdomain_dims", description="Subdomain yields 24 lat cells.",
                      metric_path="representations.spatial_subdomain.lat", tolerance_kind=ToleranceKind.EXACT,
                      expected=24, rationale="Grid centres 6.125-11.875 at 0.25 deg = 24 cells."),
        ],
        runtime_budget_seconds=T2_BUDGET,
        tier=Tier.TIER_2,
        reproducibility_class=ReproducibilityClass.REGENERATED_END_TO_END,
    ),
    _spec(
        benchmark_id="T2-PHASE7.3-DECISION-REGEN",
        title="Phase 7.3 inference decision regeneration",
        purpose="Recompute TOST and stability classification for all Phase 7.3 experiments.",
        hypothesis="Committed Phase 7.3 decisions are exactly reproducible from stored effect sizes.",
        data_generating_process="Committed per-experiment trend/SE estimates (real NOAA OISST upstream).",
        data_kind=DataKind.REAL,
        seed=None,
        sample_size="22 committed experiments",
        representation_config="Temporal, spatial, sampling, window, subdomain, depth, source composition.",
        statistical_method="classify_finding_stability on committed delta/se_delta",
        scientific_parameters={"prot_threshold": 0.010, "alpha": 0.05},
        expected_behavior="Zero status mismatches and negligible CI/p-value deviation.",
        criteria=[
            Criterion(criterion_id="all_experiments_available", description="All 22 experiments are present.",
                      metric_path="regenerated.experiments_available", tolerance_kind=ToleranceKind.EXACT,
                      expected=22, rationale="Committed experiment count is fixed."),
            Criterion(criterion_id="all_finite_experiments_recomputed",
                      description="21 finite experiments are recomputed.",
                      metric_path="regenerated.experiments_recomputed", tolerance_kind=ToleranceKind.EXACT,
                      expected=21, rationale="One committed experiment has non-finite delta/se and is excluded."),
            Criterion(criterion_id="non_finite_excluded_honestly",
                      description="The excluded experiment is counted, not silently dropped.",
                      metric_path="regenerated.experiments_skipped_non_finite",
                      tolerance_kind=ToleranceKind.EXACT, expected=1,
                      rationale="Transparency about the non-finite committed record."),
            Criterion(criterion_id="zero_status_mismatch", description="No classification differs.",
                      metric_path="regenerated.status_mismatch_count", tolerance_kind=ToleranceKind.EXACT,
                      expected=0, rationale="Same production decision function on the same inputs."),
            Criterion(criterion_id="ci_deviation_bounded", description="CIs agree to 1e-9.",
                      metric_path="regenerated.max_ci90_95_abs_deviation", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.0, tolerance=1e-9, rationale="Closed-form CI; only association-order float noise."),
            Criterion(criterion_id="p_deviation_bounded", description="TOST p-values agree to 1e-9.",
                      metric_path="regenerated.max_tost_p_abs_deviation", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.0, tolerance=1e-9, rationale="Same closed-form statistic."),
        ],
        runtime_budget_seconds=T2_BUDGET,
        tier=Tier.TIER_2,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    ),
    _spec(
        benchmark_id="T2-PHASE7.4-DECISION-REGEN",
        title="Phase 7.4 inference decision regeneration",
        purpose="Recompute TOST and stability classification for all Phase 7.4 stress tests.",
        hypothesis="Committed Phase 7.4 decisions are exactly reproducible from stored effect sizes.",
        data_generating_process="Committed stress-test trend/SE estimates; in-situ series were simulated (seed 20261122).",
        data_kind=DataKind.HYBRID,
        seed=None,
        sample_size="10 committed stress tests",
        representation_config="Source removal and vertical depth decoupling.",
        statistical_method="classify_finding_stability on committed delta/se_delta",
        scientific_parameters={"prot_threshold": 0.010, "alpha": 0.05},
        expected_behavior="Zero status mismatches; synthetic provenance is surfaced, not hidden.",
        criteria=[
            Criterion(criterion_id="all_stress_tests_recomputed", description="Every stress test is recomputed.",
                      metric_path="regenerated.experiments_recomputed", tolerance_kind=ToleranceKind.EXACT,
                      expected=10, rationale="Committed stress-test count is fixed."),
            Criterion(criterion_id="zero_status_mismatch", description="No classification differs.",
                      metric_path="regenerated.status_mismatch_count", tolerance_kind=ToleranceKind.EXACT,
                      expected=0, rationale="Same production decision function on the same inputs."),
            Criterion(criterion_id="ci_deviation_bounded", description="CIs agree to 1e-9.",
                      metric_path="regenerated.max_ci90_95_abs_deviation", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.0, tolerance=1e-9, rationale="Closed-form CI."),
            Criterion(criterion_id="p_deviation_bounded", description="TOST p-values agree to 1e-9.",
                      metric_path="regenerated.max_tost_p_abs_deviation", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=0.0, tolerance=1e-9, rationale="Same closed-form statistic."),
        ],
        runtime_budget_seconds=T2_BUDGET,
        tier=Tier.TIER_2,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
        notes=(
            "Phase 7.4 in-situ evidence is simulated. Only the inference decision stage is "
            "regenerated; real ARGO/RAMA observations are not available in this repository."
        ),
    ),
    _spec(
        benchmark_id="T2-CALIBRATION-GATE-REPRODUCTION",
        title="Type I calibration gate reproduction (MA(1) theta=+0.40)",
        purpose="Recompute the predeclared Type I error gate from archived per-trial records.",
        hypothesis="The documented 60/3982 = 1.5068% result reproduces and exceeds the 1.5% ceiling.",
        data_generating_process="Frozen null-imposed sieve bootstrap; seed 20261125, B=4999, 4000 replications.",
        data_kind=DataKind.SYNTHETIC,
        seed=20261125,
        sample_size="3,982 evaluated trials of 4,000",
        representation_config="Annual harmonic Model A, 365-day seasonal cycle.",
        statistical_method="Wilson score interval on per-trial p_rejected indicators",
        scientific_parameters={"alpha": 0.01, "gate": [0.005, 0.015], "B": 4999},
        expected_behavior="Gate reproduces as FAIL; the harness must not accept it.",
        criteria=[
            Criterion(criterion_id="evaluated_count", description="3,982 trials are evaluated.",
                      metric_path="n_evaluated", tolerance_kind=ToleranceKind.EXACT,
                      expected=3982, rationale="Committed evaluated count."),
            Criterion(criterion_id="rejected_count", description="60 trials reject the null.",
                      metric_path="n_rejected", tolerance_kind=ToleranceKind.EXACT,
                      expected=60, rationale="Committed failure count."),
            Criterion(criterion_id="observed_rate", description="Rate is 60/3982 = 0.015067805122.",
                      metric_path="observed_type_i_error", tolerance_kind=ToleranceKind.ABSOLUTE,
                      expected=60 / 3982, tolerance=1e-12,
                      rationale="Exact rational recomputed from trial indicators."),
            Criterion(criterion_id="wilson_ci_reproduced", description="Committed 1.51% lies in the regenerated CI.",
                      metric_path="observed_type_i_error", tolerance_kind=ToleranceKind.MONTE_CARLO_CI,
                      expected=0.0151, interval_low_path="wilson_ci_95.0",
                      interval_high_path="wilson_ci_95.1",
                      rationale="Monte Carlo interval must cover the archived point estimate."),
            Criterion(criterion_id="gate_decision_fail", description="Gate evaluates to FAIL.",
                      metric_path="gate_status", tolerance_kind=ToleranceKind.EXACT,
                      expected="FAIL", rationale="0.015068 > 0.015; must not be accepted."),
            Criterion(criterion_id="ceiling_exceeded", description="The ceiling is exceeded.",
                      metric_path="gate_upper_bound_exceeded", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Explicit borderline-break statement."),
            Criterion(criterion_id="frozen_master_seed", description="The frozen master seed is unchanged.",
                      metric_path="master_seed_from_holdout_results", tolerance_kind=ToleranceKind.EXACT,
                      expected=20261125, rationale="Seed must not be changed to obtain a pass."),
            Criterion(criterion_id="trial_seed_sequence_start",
                      description="Per-trial derived seeds start at master+800000.",
                      metric_path="trial_seed_min", tolerance_kind=ToleranceKind.EXACT,
                      expected=21061125,
                      rationale="Archived trial seeds are deterministic derived seeds, documented as such."),
        ],
        runtime_budget_seconds=60.0,
        tier=Tier.TIER_2,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
        notes="The gate verdict is FAIL by design; PASSED means the harness reproduced the documented failure.",
    ),
    _spec(
        benchmark_id="T3-CALIBRATION-FULL-REGEN",
        title="Full Type I calibration regeneration (B=4999)",
        purpose="Re-execute the frozen generator for the MA(1) theta=+0.40 null scenario.",
        hypothesis="Re-running the generator reproduces the archived 60/3982 result.",
        data_generating_process="Null-imposed sieve bootstrap, B=4999, 4000 replications, seed 20261125.",
        data_kind=DataKind.SYNTHETIC,
        seed=20261125,
        sample_size="4,000 replications",
        representation_config="Annual harmonic Model A.",
        statistical_method="run_null_imposed_sieve_bootstrap",
        scientific_parameters={"B": 4999, "replications": 4000, "alpha": 0.01},
        expected_behavior="Opt-in only; ~47 minutes measured runtime.",
        criteria=[
            Criterion(criterion_id="completed", description="Full regeneration completes.",
                      metric_path="completed", tolerance_kind=ToleranceKind.EXACT,
                      expected=True, rationale="Opt-in execution gate."),
        ],
        runtime_budget_seconds=3600.0,
        tier=Tier.TIER_3,
        reproducibility_class=ReproducibilityClass.REGENERATED_END_TO_END,
        notes="Blocked unless OCEANX_ENABLE_TIER3=1; never runs in CI.",
    ),
]

IMPLEMENTATIONS: Dict[str, Callable[[], Mapping[str, Any]]] = {
    "T1-TOST-BOUNDARY-MATRIX": run_tost_boundary_matrix,
    "T1-STABILITY-PRECEDENCE": run_stability_precedence,
    "T1-RSI-OPTION-A": run_rsi_option_a_arithmetic,
    "T1-ATTRIBUTION-DIMENSIONS": run_attribution_dimensions,
    "T1-CADENCE-ROUTING": run_cadence_routing,
    "T1-DEPTH-UNSUPPORTED": run_depth_dimension_refusal,
    "T1-REPLAY-CANONICAL": run_replay_canonicalization,
    "T1-PMBB-SEED-DETERMINISM": run_pmbb_seed_determinism,
    "T2-CROSS-CADENCE-INCONCLUSIVE": run_cross_cadence_inference,
    "T2-REPRESENTATION-MATRIX": run_representation_matrix,
    "T2-PHASE7.3-DECISION-REGEN": run_phase7_3_component_regeneration,
    "T2-PHASE7.4-DECISION-REGEN": run_phase7_4_component_regeneration,
    "T2-CALIBRATION-GATE-REPRODUCTION": run_calibration_gate_reproduction,
    "T3-CALIBRATION-FULL-REGEN": run_calibration_full_regeneration,
}

SPEC_BY_ID: Dict[str, BenchmarkSpec] = {s.benchmark_id: s for s in SPECS}


def specs_for_tier(tier: Tier) -> List[BenchmarkSpec]:
    return [s for s in SPECS if s.tier == tier]
