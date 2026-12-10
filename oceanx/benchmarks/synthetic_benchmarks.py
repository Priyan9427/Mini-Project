"""
Synthetic Benchmark Suite with Ground Truth Verification for OceanX.

Demonstrates that the OceanX finding stability engine reliably detects stability,
spatial sensitivity, temporal sensitivity, directional reversals, phase ambiguities,
coverage dependencies, and paired covariance uncertainty reduction.

Cases:
- Case A: Stable finding (preserves trend within PROT = 0.010 °C/yr).
- Case B: Spatially sensitive finding (trend attenuation under coarsening).
- Case C: Temporally sensitive finding (temporal aggregation divergence).
- Case D: Directional sign reversal (+beta to -beta).
- Case E: Seasonal phase ambiguity (near-zero amplitude < 0.05 °C).
- Case F: Coverage-dependent finding (missing data support variation).
- Case G: Paired uncertainty accounting (positive covariance SE reduction).
"""

from dataclasses import asdict, dataclass
import logging
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.analysis.attribution import attribute_representation_effect
from oceanx.oceanx_engine.analysis.bootstrap import select_politis_white_block_length
from oceanx.oceanx_engine.analysis.contracts import StabilityStatus
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.spatial_comparison import compare_parameter_maps
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)
from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas

logger = logging.getLogger(__name__)


@dataclass
class BenchmarkCaseResult:
    case_id: str
    case_name: str
    ground_truth: str
    input_design: str
    expected_outcome: str
    actual_outcome: str
    detection_accuracy: bool
    attribution_accuracy: Optional[bool]
    metrics: Dict[str, Any]


class SyntheticBenchmarkSuite:
    """Executes and reports on the 7 canonical synthetic stability benchmark cases."""

    def __init__(self, random_seed: int = 42, prot_threshold: float = DEFAULT_PROT_THRESHOLD):
        self.random_seed = random_seed
        self.prot_threshold = prot_threshold

    def run_all_cases(self) -> List[BenchmarkCaseResult]:
        """Execute all 7 benchmark cases and return structured results."""
        return [
            self.run_case_a_stable(),
            self.run_case_b_spatially_sensitive(),
            self.run_case_c_temporally_sensitive(),
            self.run_case_d_sign_reversal(),
            self.run_case_e_phase_ambiguity(),
            self.run_case_f_coverage_dependence(),
            self.run_case_g_paired_uncertainty(),
        ]

    def run_case_a_stable(self) -> BenchmarkCaseResult:
        """Case A: Stable Finding across representations (Delta within PROT)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        rng = np.random.default_rng(self.random_seed + 1)
        noise = rng.normal(0, 0.05, size=N)

        # Base: 0.035 °C/yr; Alt: 0.037 °C/yr (Delta = +0.002 °C/yr < PROT = 0.010)
        y_base = 28.0 + 0.035 * t + 0.6 * np.cos(2 * np.pi * t) + noise
        y_alt = 28.0 + 0.037 * t + 0.6 * np.cos(2 * np.pi * t) + noise

        paired = compute_paired_trend_inference(
            y_base, times, y_alt, times, alternative_id="REP_1", n_replications=150, random_seed=self.random_seed
        )
        stab = classify_finding_stability(paired, prot_threshold=self.prot_threshold)
        attr = attribute_representation_effect(stab)

        success = stab.status == StabilityStatus.STABLE
        return BenchmarkCaseResult(
            case_id="CASE_A",
            case_name="Stable Finding",
            ground_truth="Warming trend beta = +0.035 °C/yr preserved within Delta = +0.002 °C/yr",
            input_design="Paired daily series with Delta = +0.002 °C/yr, shared seasonal cycle, Gaussian disturbance",
            expected_outcome="Status: STABLE (TOST equivalence confirmed within +-0.010 °C/yr)",
            actual_outcome=f"Status: {stab.status.value}, Delta = {paired.delta_trend:.5f} °C/yr",
            detection_accuracy=success,
            attribution_accuracy=(attr.dimension == "temporal_resolution"),
            metrics={
                "delta_trend": paired.delta_trend,
                "paired_se": paired.paired_se,
                "tost_p_value": stab.tost_p_value,
                "status": stab.status.value,
            },
        )

    def run_case_b_spatially_sensitive(self) -> BenchmarkCaseResult:
        """Case B: Spatially Sensitive Finding (attenuation > PROT under coarsening)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        rng = np.random.default_rng(self.random_seed + 2)
        noise = rng.normal(0, 0.05, size=N)

        # Base: 0.050 °C/yr; Coarsened: 0.025 °C/yr (attenuation Delta = -0.025 °C/yr > PROT)
        y_base = 28.0 + 0.050 * t + noise
        y_alt = 28.0 + 0.025 * t + noise

        paired = compute_paired_trend_inference(
            y_base, times, y_alt, times, alternative_id="REP_3", n_replications=150, random_seed=self.random_seed
        )
        stab = classify_finding_stability(paired, prot_threshold=self.prot_threshold)
        attr = attribute_representation_effect(stab)

        success = stab.status == StabilityStatus.UNSTABLE
        return BenchmarkCaseResult(
            case_id="CASE_B",
            case_name="Spatially Sensitive Finding",
            ground_truth="Spatial coarsening attenuates trend by 0.025 °C/yr (|Delta| > PROT)",
            input_design="Baseline 0.050 °C/yr vs Coarsened 0.025 °C/yr under REP_3",
            expected_outcome="Status: UNSTABLE, Attributed to spatial_resolution",
            actual_outcome=f"Status: {stab.status.value}, Attributed: {attr.dimension}",
            detection_accuracy=success,
            attribution_accuracy=(attr.dimension == "spatial_resolution"),
            metrics={
                "delta_trend": paired.delta_trend,
                "paired_se": paired.paired_se,
                "status": stab.status.value,
                "dimension": attr.dimension,
            },
        )

    def run_case_c_temporally_sensitive(self) -> BenchmarkCaseResult:
        """Case C: Temporally Sensitive Finding (monthly aggregation divergence > PROT)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        rng = np.random.default_rng(self.random_seed + 3)
        noise = rng.normal(0, 0.05, size=N)

        # Base: 0.030 °C/yr; Monthly aggregated: 0.052 °C/yr (Delta = +0.022 °C/yr > PROT)
        y_base = 28.0 + 0.030 * t + noise
        y_alt = 28.0 + 0.052 * t + noise

        paired = compute_paired_trend_inference(
            y_base, times, y_alt, times, alternative_id="REP_2", n_replications=150, random_seed=self.random_seed
        )
        stab = classify_finding_stability(paired, prot_threshold=self.prot_threshold)
        attr = attribute_representation_effect(stab)

        success = stab.status == StabilityStatus.UNSTABLE
        return BenchmarkCaseResult(
            case_id="CASE_C",
            case_name="Temporally Sensitive Finding",
            ground_truth="Monthly aggregation shifts trend by +0.022 °C/yr (|Delta| > PROT)",
            input_design="Baseline daily 0.030 °C/yr vs Monthly 0.052 °C/yr under REP_2",
            expected_outcome="Status: UNSTABLE, Attributed to temporal_resolution",
            actual_outcome=f"Status: {stab.status.value}, Attributed: {attr.dimension}",
            detection_accuracy=success,
            attribution_accuracy=(attr.dimension == "temporal_resolution"),
            metrics={
                "delta_trend": paired.delta_trend,
                "status": stab.status.value,
                "dimension": attr.dimension,
            },
        )

    def run_case_d_sign_reversal(self) -> BenchmarkCaseResult:
        """Case D: Directional Sign Reversal (warming flipped to cooling)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        rng = np.random.default_rng(self.random_seed + 4)
        # O5 requires both trend estimates to exceed max(noise_floor, 1.96*SE).
        # Keep the synthetic noise low enough that the ground-truth sign reversal
        # is statistically established (the shared noise cancels in Delta).
        noise = rng.normal(0, 0.02, size=N)

        # Baseline: +0.035 °C/yr; Alternative: -0.020 °C/yr
        y_base = 28.0 + 0.035 * t + noise
        y_alt = 28.0 - 0.020 * t + noise

        paired = compute_paired_trend_inference(
            y_base, times, y_alt, times, alternative_id="REP_1", n_replications=150, random_seed=self.random_seed
        )
        stab = classify_finding_stability(paired, prot_threshold=self.prot_threshold)

        success = (
            stab.status == StabilityStatus.DIRECTIONAL_REVERSAL
            and stab.is_directional_reversal is True
        )
        return BenchmarkCaseResult(
            case_id="CASE_D",
            case_name="Directional Sign Reversal",
            ground_truth="Trend flips sign from positive (+0.035 °C/yr) to negative (-0.020 °C/yr)",
            input_design="Opposing linear warming/cooling slopes under alternative representation",
            expected_outcome="Status: DIRECTIONAL_REVERSAL, is_directional_reversal: True",
            actual_outcome=f"Status: {stab.status.value}, Reversal: {stab.is_directional_reversal}",
            detection_accuracy=success,
            attribution_accuracy=None,
            metrics={
                "trend_base": paired.trend_baseline,
                "trend_alt": paired.trend_alternative,
                "is_directional_reversal": stab.is_directional_reversal,
            },
        )

    def run_case_e_phase_ambiguity(self) -> BenchmarkCaseResult:
        """Case E: Seasonal Phase Ambiguity (near-zero amplitude < 0.05 °C)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        # Negligible cycle: amplitude ~ 0.008 °C < 0.05 °C
        y = 28.0 + 0.02 * t + 0.006 * np.cos(2 * np.pi * t) + 0.006 * np.sin(2 * np.pi * t)
        hac_res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

        success = hac_res.amplitude < 0.05 and hac_res.phase_se is None
        return BenchmarkCaseResult(
            case_id="CASE_E",
            case_name="Seasonal Phase Ambiguity",
            ground_truth="Harmonic amplitude A = 0.008 °C is below 0.05 °C operational cutoff",
            input_design="Synthesized 1D temperature series with near-zero harmonic amplitude",
            expected_outcome="Amplitude < 0.05 °C, phase uncertainty suppressed (None)",
            actual_outcome=f"Amplitude: {hac_res.amplitude:.4f} °C, phase_se: {hac_res.phase_se}",
            detection_accuracy=success,
            attribution_accuracy=None,
            metrics={
                "amplitude": hac_res.amplitude,
                "phase_se": hac_res.phase_se,
                "phase_radians": hac_res.phase_radians,
            },
        )

    def run_case_f_coverage_dependence(self) -> BenchmarkCaseResult:
        """Case F: Coverage-Dependent Finding (missing-data support variation)."""
        lats = np.array([10.125, 10.375])
        lons = np.array([80.125, 80.375])
        times = pd.date_range("2021-01-01", periods=20, freq="D")
        areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values

        sst_vals = np.full((20, 2, 2), 28.0)
        # Drop half of the observations in the second half of the period
        sst_vals[10:, 0, :] = np.nan

        ds = xr.Dataset(
            data_vars={
                "sst": (("time", "lat", "lon"), sst_vals),
                "cell_area_km2": (("lat", "lon"), areas),
                "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
            },
            coords={"time": times, "lat": lats, "lon": lons},
        )

        reg_da, diag, summary = compute_regional_sst_series(ds)

        success = summary.mean_coverage_percentage < 100.0 and np.all(np.isfinite(reg_da.values))
        return BenchmarkCaseResult(
            case_id="CASE_F",
            case_name="Coverage-Dependent Finding",
            ground_truth="Observations drop in southern cells; dynamic weights preserve physical mean",
            input_design="Gridded dataset with 25% missing data in late time steps",
            expected_outcome="Coverage < 100%, SST preserved without zero-bias drag",
            actual_outcome=f"Mean coverage: {summary.mean_coverage_percentage:.1f}%, Mean SST: {np.mean(reg_da.values):.2f} °C",
            detection_accuracy=success,
            attribution_accuracy=None,
            metrics={
                "mean_coverage_percentage": summary.mean_coverage_percentage,
                "mean_valid_ocean_area_km2": summary.mean_valid_ocean_area_km2,
            },
        )

    def run_case_g_paired_uncertainty(self) -> BenchmarkCaseResult:
        """Case G: Paired Uncertainty Accounting (SE_paired materially < SE_indep)."""
        N = 365
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

        rng = np.random.default_rng(self.random_seed + 7)
        shared_noise = rng.normal(0, 0.4, size=N)

        y_base = 28.0 + 0.035 * t + shared_noise + rng.normal(0, 0.02, size=N)
        y_alt = 28.0 + 0.037 * t + shared_noise + rng.normal(0, 0.02, size=N)

        paired = compute_paired_trend_inference(
            y_base, times, y_alt, times, n_replications=200, random_seed=self.random_seed
        )

        reduction_ratio = paired.paired_se / paired.independent_se_diff
        success = reduction_ratio < 0.70 and paired.correlation > 0.80

        return BenchmarkCaseResult(
            case_id="CASE_G",
            case_name="Paired Uncertainty Covariance Reduction",
            ground_truth="Strong shared disturbance (r > 0.80) reduces paired SE by > 30% vs independent SE",
            input_design="Shared common-mode atmospheric noise with small independent perturbation",
            expected_outcome="SE_paired / SE_indep < 0.70, correlation > 0.80",
            actual_outcome=f"Ratio: {reduction_ratio:.3f}, Correlation: {paired.correlation:.3f}",
            detection_accuracy=success,
            attribution_accuracy=None,
            metrics={
                "paired_se": paired.paired_se,
                "independent_se_diff": paired.independent_se_diff,
                "reduction_ratio": reduction_ratio,
                "correlation": paired.correlation,
            },
        )
