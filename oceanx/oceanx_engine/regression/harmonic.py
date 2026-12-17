"""
Harmonic Regression Engine for Oceanographic Observations.

Implements annual harmonic decomposition:
    y(t) = β_0 + β_1 * t + β_2 * cos(2π * t) + β_3 * sin(2π * t) + ε(t)

where:
    - t is continuous time coordinate in solar years (365.25 days/year)
      relative to reference origin t_0.
    - β_0 is baseline sea surface temperature (°C).
    - β_1 is linear warming/cooling trend rate (°C/year).
    - β_2 is annual cosine harmonic coefficient (°C).
    - β_3 is annual sine harmonic coefficient (°C).
    - A = sqrt(β_2^2 + β_3^2) is annual cycle amplitude (°C).
    - θ = arctan2(β_3, β_2) is phase in radians [-π, π].
    - cycle_day_of_peak is fractional day in the 365.25-day cycle [1.0, 366.25],
      representing cycle-relative peak timing from cycle start t=0, invariant to calendar leap years.
    - day_of_peak is an alias for cycle_day_of_peak retained for backwards compatibility.
    - annual_peak_doy is Gregorian calendar day-of-year [1, 366] of the first
      predicted peak following reference origin t_0 (explicitly origin- and leap-year-dependent).
      Must NOT be interpreted as an origin-independent climatological day of year.
    - annual_peak_date is Gregorian calendar date (MM-DD) of the first predicted
      peak following reference origin t_0 (explicitly origin-dependent).
    - ε(t) is residual disturbance time series.

Cycle Peak Timing vs Gregorian Calendar Dates:
    - `cycle_day_of_peak` (and alias `day_of_peak`):
      Fractional day in the periodic 365.25-day cycle:
          cycle_day_of_peak = ((θ / 2π) mod 1.0) * period_days + 1.0 ∈ [1.0, 366.25]
      This represents cycle-relative peak position from cycle start t=0.
      It depends solely on the harmonic phase θ and period_days.
    - `annual_peak_doy` and `annual_peak_date`:
      Calendar representations of the first predicted peak occurrence after reference origin t_0:
          peak_dt = t_0 + ((θ / 2π) mod 1.0) * period_days
      *CRITICAL DISTINCTION*: These values depend explicitly on `time_origin` and
      Gregorian calendar leap-year conventions. They must NOT be conflated with
      origin-independent climatological DOYs. Future API versions may provide
      `origin_relative_peak_doy` as a clearer name; existing names are preserved for API stability.

Numerical Stability Guarantee:
    Uses QR decomposition / SVD least-squares directly on X without forming
    the normal equations X^T @ X, preserving condition number and avoiding precision loss.

Phase Identifiability & Operational Threshold:
    `min_amplitude` is a configurable operational amplitude cutoff (default: 0.05°C)
    used to suppress reporting spurious phase angle and peak timing on flat or
    near-constant time series where arctan2(β_3, β_2) becomes ill-conditioned.

    CRITICAL SCIENTIFIC DISTINCTION:
    - 0.05°C is NOT an established physical noise floor of NOAA AVHRR-only OISST v2.1.
      Sensor noise and optimal interpolation reconstruction uncertainties in OISST
      are spatially and temporally variable (typically 0.2°C to 0.5°C globally).
    - True statistical phase identifiability cannot be determined by amplitude alone.
      By the multivariate delta method, the asymptotic variance of estimated phase is:
          Var(θ̂) ≈ σ² / (N_eff * A²)
      where σ is the residual standard deviation (RMSE), A is seasonal amplitude,
      and N_eff is the effective temporal sample size accounting for serial autocorrelation.
    - Thus, a low-amplitude cycle in low noise (e.g., A = 0.04°C, σ = 0.01°C, N = 365)
      may be highly identifiable, while a larger amplitude in high noise (e.g., A = 0.06°C,
      σ = 1.0°C, N = 30) is noise-dominated.
    - Day 2 strictly enforces `min_amplitude` as an operational cutoff to suppress
      undefined/erratic phase reporting on flat series without claiming statistical confidence.
    - Statistically rigorous phase uncertainty quantification—including HAC standard errors,
      delta-method confidence intervals, and Moving Block Bootstrap (MBB) with Politis-White
      block length selection—is explicitly deferred to Day 3.
"""

from datetime import datetime, timezone
from enum import Enum
import logging
import math
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
from scipy import stats
import xarray as xr

from oceanx.oceanx_engine.analysis.contracts import SeasonalDiagnosticStatus
from oceanx.oceanx_engine.ingestion.validation import CoordinateError

logger = logging.getLogger(__name__)

SOLAR_YEAR_DAYS: float = 365.25
MAX_CONDITION_NUMBER: float = 1e12
DEFAULT_MIN_AMPLITUDE: float = 0.05  # °C: operational threshold for identifiable phase
# Absolute tolerance for the operational cutoff comparison. A series generated
# exactly at the cutoff can produce a least-squares amplitude a few ulps below
# it depending on the BLAS/LAPACK kernel; that roundoff must not flip the
# identifiability decision.
AMPLITUDE_CUTOFF_ATOL: float = 1e-12


class HarmonicRegression:
    """
    Pixel-wise and series-wise vectorized annual harmonic regression.

    Parameters:
    -----------
    period_days : float
        Fundamental period of annual cycle in days (default: 365.25 solar days).
    min_observations : int
        Minimum number of non-NaN observations required to perform regression.
        Pixels/series with fewer valid observations are rejected, returning NaN for all
        model parameters and diagnostics, while preserving the actual valid count (default: 30).
    min_amplitude : float
        Configurable operational amplitude cutoff (°C) used to suppress spurious phase
        angle and peak timing estimation on flat or near-constant series. When A is below
        min_amplitude by more than a 1e-12 °C numerical tolerance, phase, day_of_peak,
        annual_peak_doy, and annual_peak_date evaluate to NaN / empty string,
        while baseline intercept, trend, harmonic coefficients, and amplitude remain fully
        available. Default: 0.05°C (operational guardrail, not a physical noise floor).
    include_residuals : bool
        Whether to compute and return fitted values and residual fields (default: True).
    time_origin : Optional[Union[pd.Timestamp, str, np.datetime64]]
        Reference origin t_0. If None, the first observation timestamp is used.
    """

    def __init__(
        self,
        period_days: float = SOLAR_YEAR_DAYS,
        min_observations: int = 30,
        min_amplitude: float = DEFAULT_MIN_AMPLITUDE,
        include_residuals: bool = True,
        time_origin: Optional[Union[pd.Timestamp, str, np.datetime64]] = None,
        enforce_scientific_validity: bool = False,
        min_temporal_span_days: float = SOLAR_YEAR_DAYS,
        max_condition_number: float = 1000.0,
        max_plausible_trend: float = 10.0,
        max_plausible_amplitude: float = 10.0,
        model_specification: str = "model_a",
        evaluate_seasonal_diagnostic: bool = True,
        diagnostic_alpha: float = 0.01,
        min_semiannual_amplitude: float = 0.05,
        max_autocorrelation_phi: float = 0.80,
        diagnostic_bandwidth: Optional[int] = None,
        diagnostic_method: str = "sieve_bootstrap",
        diagnostic_bootstraps: int = 4999,
        diagnostic_random_seed: Optional[int] = 42,
        max_spectral_radius: Optional[float] = None,
    ):
        self.period_days = float(period_days)
        self.min_observations = int(min_observations)
        self.min_amplitude = float(min_amplitude)
        self.include_residuals = include_residuals
        self.time_origin = pd.Timestamp(time_origin) if time_origin is not None else None
        self.enforce_scientific_validity = bool(enforce_scientific_validity)
        self.min_temporal_span_days = float(min_temporal_span_days)
        self.max_condition_number = float(max_condition_number)
        self.max_plausible_trend = float(max_plausible_trend)
        self.max_plausible_amplitude = float(max_plausible_amplitude)

        spec = str(model_specification).lower().strip()
        if spec not in ("model_a", "model_b"):
            raise ValueError(f"Invalid model_specification: {model_specification!r}. Must be 'model_a' or 'model_b'.")
        self.model_specification = spec
        self.evaluate_seasonal_diagnostic = bool(evaluate_seasonal_diagnostic)
        self.diagnostic_alpha = float(diagnostic_alpha)
        self.min_semiannual_amplitude = float(min_semiannual_amplitude)
        self.max_autocorrelation_phi = float(max_autocorrelation_phi)
        self.diagnostic_bandwidth = int(diagnostic_bandwidth) if diagnostic_bandwidth is not None else None
        self.diagnostic_method = str(diagnostic_method).lower()
        self.diagnostic_bootstraps = int(diagnostic_bootstraps)
        self.diagnostic_random_seed = int(diagnostic_random_seed) if diagnostic_random_seed is not None else 42
        self.max_spectral_radius = float(max_spectral_radius) if max_spectral_radius is not None else float(max_autocorrelation_phi)

    def validate_scientific_identifiability(
        self,
        t: np.ndarray,
        y: np.ndarray,
        result: Optional[Dict[str, Any]] = None,
        min_temporal_span_days: Optional[float] = None,
        max_condition_number: Optional[float] = None,
        max_plausible_trend: Optional[float] = None,
        max_plausible_amplitude: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate scientific identifiability, numerical conditioning, and physical plausibility.

        Distinguishes:
        - Execution success (least-squares solve completed)
        - Numerical convergence (condition number of design matrix)
        - Temporal span sufficiency (covers fundamental annual cycle >= 365.25 days)
        - Physical plausibility (trend within ±10°C/yr, amplitude <= 10°C)
        """
        req_span = min_temporal_span_days if min_temporal_span_days is not None else self.min_temporal_span_days
        req_cond = max_condition_number if max_condition_number is not None else self.max_condition_number
        req_trend = max_plausible_trend if max_plausible_trend is not None else self.max_plausible_trend
        req_amp = max_plausible_amplitude if max_plausible_amplitude is not None else self.max_plausible_amplitude

        valid_idx = np.isfinite(y) & np.isfinite(t)
        n_valid = int(np.sum(valid_idx))

        failure_reasons: List[str] = []

        if n_valid < self.min_observations:
            failure_reasons.append(
                f"Insufficient valid observations ({n_valid}) to compute regression (min required: {self.min_observations})."
            )
            return {
                "is_valid": False,
                "status": "INSUFFICIENT_OBSERVATIONS",
                "temporal_span_days": 0.0,
                "condition_number": np.nan,
                "trend_collinearity": np.nan,
                "failure_reasons": failure_reasons,
            }

        t_v = t[valid_idx]
        span_days = float((np.max(t_v) - np.min(t_v)) * self.period_days) if len(t_v) > 1 else 0.0

        if span_days < req_span:
            failure_reasons.append(
                f"Insufficient temporal observation span ({span_days:.1f} days) to identify annual harmonic cycle (min required: {req_span:.1f} days / 1.0 solar year)."
            )

        X_v = self.construct_design_matrix(t_v)
        rank = int(np.linalg.matrix_rank(X_v))
        if rank < 4:
            failure_reasons.append(f"Design matrix rank {rank} < 4 is rank-deficient.")
            cond = np.inf
            corr_t_sin = np.nan
        else:
            cond = float(np.linalg.cond(X_v))
            if cond > req_cond or np.isnan(cond):
                failure_reasons.append(
                    f"Design matrix condition number ({cond:.1f}) exceeds numerical stability threshold ({req_cond:.1f}); severe variance inflation."
                )
            # Check collinearity between trend and sine harmonic
            try:
                corr_matrix = np.corrcoef(t_v, np.sin(2.0 * np.pi * t_v))
                corr_t_sin = float(corr_matrix[0, 1])
                if abs(corr_t_sin) > 0.99:
                    failure_reasons.append(
                        f"Linear trend and annual sine harmonic are severely collinear (Pearson r = {corr_t_sin:.5f} > 0.99)."
                    )
            except Exception:
                corr_t_sin = np.nan

        # Physical plausibility of estimates
        if result is not None:
            trend = result.get("trend")
            amplitude = result.get("amplitude")
            if trend is not None and np.isfinite(trend) and abs(trend) > req_trend:
                failure_reasons.append(
                    f"Estimated annual trend ({trend:.2f}°C/yr) exceeds physical plausibility bound (±{req_trend:.1f}°C/yr)."
                )
            if amplitude is not None and np.isfinite(amplitude) and amplitude > req_amp:
                failure_reasons.append(
                    f"Estimated seasonal amplitude ({amplitude:.2f}°C) exceeds physical plausibility bound ({req_amp:.1f}°C)."
                )

        is_valid = len(failure_reasons) == 0
        if is_valid:
            status = "VALIDATED"
        elif span_days < req_span:
            status = "INSUFFICIENT_TEMPORAL_SPAN"
        elif rank < 4 or cond > req_cond:
            status = "NUMERICALLY_ILL_CONDITIONED"
        else:
            status = "SCIENTIFIC_VALIDATION_FAILED"

        return {
            "is_valid": is_valid,
            "status": status,
            "temporal_span_days": round(span_days, 2),
            "condition_number": round(cond, 2) if np.isfinite(cond) else cond,
            "trend_collinearity": round(corr_t_sin, 5) if np.isfinite(corr_t_sin) else corr_t_sin,
            "failure_reasons": failure_reasons,
        }

    def compute_time_coordinate(
        self,
        time_coord: xr.DataArray,
    ) -> Tuple[np.ndarray, pd.Timestamp]:
        """
        Validate time coordinate and convert to continuous fractional solar years.
        Rejects empty, non-monotonic, or duplicate timestamps.
        """
        if "time" not in time_coord.dims and time_coord.name != "time":
            raise CoordinateError("Input must contain a 'time' coordinate.")

        try:
            raw_times = pd.to_datetime(time_coord.values)
        except Exception as e:
            raise CoordinateError(f"Unsupported or unparseable time coordinate: {e}") from e

        if len(raw_times) == 0:
            raise CoordinateError("Time coordinate cannot be empty.")

        if raw_times.isna().any():
            raise CoordinateError("Time coordinate contains NaT or unparseable missing timestamps.")

        if len(raw_times) != len(set(raw_times)):
            raise CoordinateError("Duplicate timestamps detected in time coordinate.")

        time_diffs = np.diff(raw_times.astype(np.int64))
        if np.any(time_diffs <= 0):
            raise CoordinateError("Time coordinate must be strictly monotonically increasing.")

        origin = self.time_origin if self.time_origin is not None else raw_times[0]

        deltas_ns = (raw_times - origin).total_seconds()
        solar_year_seconds = self.period_days * 86400.0
        t_years = deltas_ns / solar_year_seconds

        return t_years.to_numpy(dtype=np.float64), origin

    def construct_design_matrix(
        self,
        t: np.ndarray,
        model_spec: Optional[str] = None,
    ) -> np.ndarray:
        """
        Construct design matrix X:
        - Model A (default): X = [1, t, cos(2πt), sin(2πt)] (4 columns)
        - Model B (experimental): X = [1, t, cos(2πt), sin(2πt), cos(4πt), sin(4πt)] (6 columns)
        """
        spec = (model_spec or self.model_specification).lower().strip()
        N = len(t)
        omega = 2.0 * np.pi
        cols = [
            np.ones(N, dtype=np.float64),
            t,
            np.cos(omega * t),
            np.sin(omega * t),
        ]
        if spec == "model_b":
            cols.extend([
                np.cos(2.0 * omega * t),
                np.sin(2.0 * omega * t),
            ])
        return np.column_stack(cols)

    def coefficient_vector(self, fit_stats: Dict[str, Any]) -> np.ndarray:
        """Coefficients of a single-series fit, in the column order of construct_design_matrix."""
        names = ["intercept", "trend", "cos_coef", "sin_coef"]
        if self.model_specification.lower().strip() == "model_b":
            names += ["semiannual_cos_coef", "semiannual_sin_coef"]
        return np.array([fit_stats[name] for name in names], dtype=np.float64)

    def diagnose_seasonal_misspecification(
        self,
        t: np.ndarray,
        y: np.ndarray,
        base_fit: Optional[Dict[str, Any]] = None,
        alpha: Optional[float] = None,
        min_semi_amplitude: Optional[float] = None,
        min_semiannual_amplitude: Optional[float] = None,
        max_autocorrelation_phi: Optional[float] = None,
        max_spectral_radius: Optional[float] = None,
        bootstrap_replications: Optional[int] = None,
        random_seed: Optional[int] = None,
        method: Optional[str] = None,
        bandwidth: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate seasonal model misspecification via dependence-aware testing.
        Defaults to authoritative Null-Imposed Autoregressive Sieve Bootstrap.
        Optionally supports prewhitened HAC Wald test when method="hac_wald".
        """
        chosen_method = str(method).lower() if method is not None else getattr(self, "diagnostic_method", "sieve_bootstrap")
        if chosen_method == "sieve_bootstrap":
            from oceanx.oceanx_engine.analysis.seasonal_bootstrap import run_null_imposed_sieve_bootstrap

            alpha_eff = float(alpha) if alpha is not None else self.diagnostic_alpha
            if min_semi_amplitude is None and min_semiannual_amplitude is not None:
                min_semi_amplitude = min_semiannual_amplitude
            min_amp_eff = float(min_semi_amplitude) if min_semi_amplitude is not None else self.min_semiannual_amplitude

            max_spec_rad = (
                float(max_spectral_radius)
                if max_spectral_radius is not None
                else (float(max_autocorrelation_phi) if max_autocorrelation_phi is not None else self.max_spectral_radius)
            )
            n_boot = int(bootstrap_replications) if bootstrap_replications is not None else getattr(self, "diagnostic_bootstraps", 4999)
            seed = int(random_seed) if random_seed is not None else getattr(self, "diagnostic_random_seed", 42)

            return run_null_imposed_sieve_bootstrap(
                t=t,
                y=y,
                alpha=alpha_eff,
                min_semiannual_amplitude=min_amp_eff,
                max_spectral_radius=max_spec_rad,
                n_bootstraps=n_boot,
                random_seed=seed,
                period_days=self.period_days,
                min_temporal_span_days=self.min_temporal_span_days,
                min_observations=self.min_observations,
            )

        from scipy import stats
        from oceanx.oceanx_engine.analysis.hac import compute_hac_covariance, compute_frequency_aware_bandwidth

        alpha_eff = float(alpha) if alpha is not None else self.diagnostic_alpha
        if min_semi_amplitude is None and min_semiannual_amplitude is not None:
            min_semi_amplitude = min_semiannual_amplitude
        min_amp_eff = float(min_semi_amplitude) if min_semi_amplitude is not None else self.min_semiannual_amplitude

        valid_idx = np.isfinite(y) & np.isfinite(t)
        n_valid = int(np.sum(valid_idx))

        failure_reasons: List[str] = []

        # Data sufficiency checks
        min_req_obs = max(self.min_observations, 15)
        if n_valid < min_req_obs:
            failure_reasons.append(
                f"Insufficient valid observations ({n_valid} < {min_req_obs}) to evaluate seasonal diagnostic."
            )
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "classical_f_stat": None,
                "classical_p_value": None,
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "noise_floor_adjusted_amplitude": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "n_semiannual_cycles": None,
                "innovation_autocorr_lag1": None,
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        t_v = t[valid_idx]
        y_v = y[valid_idx]

        span_days = float((np.max(t_v) - np.min(t_v)) * self.period_days) if len(t_v) > 1 else 0.0
        semiannual_period_days = self.period_days / 2.0
        n_semi_cycles = float(span_days / semiannual_period_days) if semiannual_period_days > 0 else 0.0

        if span_days < self.min_temporal_span_days:
            failure_reasons.append(
                f"Insufficient temporal observation span ({span_days:.1f} days < {self.min_temporal_span_days:.1f} days; "
                f"{n_semi_cycles:.2f} semiannual cycles) to distinguish semiannual cycles from annual harmonics and linear trend."
            )
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "classical_f_stat": None,
                "classical_p_value": None,
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "noise_floor_adjusted_amplitude": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "n_semiannual_cycles": round(n_semi_cycles, 2),
                "innovation_autocorr_lag1": None,
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        # Check conditioning of Model B
        X_B = self.construct_design_matrix(t_v, model_spec="model_b")
        rank_B = int(np.linalg.matrix_rank(X_B))
        if rank_B < 6:
            failure_reasons.append(f"Model B design matrix is rank-deficient (rank {rank_B} < 6).")
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "classical_f_stat": None,
                "classical_p_value": None,
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "noise_floor_adjusted_amplitude": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "n_semiannual_cycles": round(n_semi_cycles, 2),
                "innovation_autocorr_lag1": None,
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        cond_B = float(np.linalg.cond(X_B))
        if cond_B > self.max_condition_number or np.isnan(cond_B):
            failure_reasons.append(
                f"Model B condition number ({cond_B:.1f}) exceeds numerical threshold ({self.max_condition_number:.1f})."
            )
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "classical_f_stat": None,
                "classical_p_value": None,
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "noise_floor_adjusted_amplitude": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "n_semiannual_cycles": round(n_semi_cycles, 2),
                "innovation_autocorr_lag1": None,
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        # 1. Fit Model A
        X_A = self.construct_design_matrix(t_v, model_spec="model_a")
        try:
            Q_A, R_A = np.linalg.qr(X_A, mode="reduced")
            beta_A = np.linalg.solve(R_A, Q_A.T @ y_v)
        except Exception:
            beta_A, _, _, _ = np.linalg.lstsq(X_A, y_v, rcond=None)
        res_A = y_v - X_A @ beta_A
        ssr_A = float(np.sum(res_A**2))

        # 2. Fit Model B
        try:
            Q_B, R_B = np.linalg.qr(X_B, mode="reduced")
            beta_B = np.linalg.solve(R_B, Q_B.T @ y_v)
        except Exception:
            beta_B, _, _, _ = np.linalg.lstsq(X_B, y_v, rcond=None)
        res_B = y_v - X_B @ beta_B
        ssr_B = float(np.sum(res_B**2))

        # 3. Classical F-test (audit reference)
        df1 = 2
        df2 = max(1, n_valid - 6)
        f_class = float(((ssr_A - ssr_B) / df1) / (ssr_B / df2)) if ssr_B > 1e-15 else 0.0
        p_class = float(1.0 - stats.f.cdf(max(0.0, f_class), df1, df2))

        # 4. Prewhitened Vector Score Covariance & High-Autocorrelation Guard
        from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance
        try:
            V_pw, phi_estimates, sel_order, n_eff, bw = compute_prewhitened_hac_covariance(
                X_B, res_B, timestamps=t_v, bandwidth=bandwidth, small_sample_correction=True,
                period_days=self.period_days, max_ar_order=2
            )
        except Exception as e:
            logger.warning(f"Prewhitened score HAC computation failed: {e}")
            failure_reasons.append(f"Prewhitened score HAC calculation failed: {e}")
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "hac_chi2_p_value": None,
                "classical_f_stat": round(f_class, 4),
                "classical_p_value": float(p_class),
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "estimated_phi": 0.0,
                "effective_sample_size": float(n_valid),
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        primary_phi = float(phi_estimates[0])
        total_persistence = float(sum(abs(p) for p in phi_estimates))
        max_phi_eff = float(max_autocorrelation_phi) if max_autocorrelation_phi is not None else getattr(self, "max_autocorrelation_phi", 0.80)

        # 5. Check for strong autocorrelation limit
        if total_persistence >= max_phi_eff or n_eff < 60.0:
            semi_amp = float(np.sqrt(beta_B[4]**2 + beta_B[5]**2))
            semi_phase = float(np.arctan2(beta_B[5], beta_B[4]))
            warn_msg = (
                f"High residual serial autocorrelation (total persistence={total_persistence:.3f} >= {max_phi_eff:.2f}, "
                f"N_eff={n_eff:.1f} < 60) prevents reliable distinction between red-noise persistence and "
                f"a periodic semiannual harmonic. Diagnostic is inconclusive. Model A estimates preserved."
            )
            failure_reasons.append(warn_msg)
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "hac_chi2_p_value": None,
                "classical_f_stat": round(f_class, 4),
                "classical_p_value": float(p_class),
                "semiannual_amplitude": round(semi_amp, 5),
                "semiannual_amplitude_se": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": round(semi_phase, 5),
                "estimated_phi": round(primary_phi, 4),
                "effective_sample_size": round(n_eff, 1),
                "delta_bic": None,
                "bandwidth": None,
                "warning": warn_msg,
                "failure_reasons": failure_reasons,
            }

        # 6. Spectral Recoloring for Semiannual Block at frequency omega_semi
        omega_semi_daily = 4.0 * np.pi / self.period_days
        try:
            if sel_order == 1:
                cos_w = math.cos(omega_semi_daily)
                recolor_semi = 1.0 / max(1e-4, 1.0 + primary_phi**2 - 2.0 * primary_phi * cos_w)
            else:
                p1, p2 = phi_estimates[0], phi_estimates[1]
                re_part = 1.0 - p1 * math.cos(omega_semi_daily) - p2 * math.cos(2.0 * omega_semi_daily)
                im_part = p1 * math.sin(omega_semi_daily) + p2 * math.sin(2.0 * omega_semi_daily)
                recolor_semi = 1.0 / max(1e-4, re_part**2 + im_part**2)

            V_gamma = V_pw[4:6, 4:6] * recolor_semi
            gamma = beta_B[4:6]

            # Numerical stability and positive-definiteness check
            if np.linalg.cond(V_gamma) > 1e12 or np.isnan(V_gamma).any():
                raise ValueError("Ill-conditioned HAC covariance matrix for semiannual block.")

            eigvals_gamma = np.linalg.eigvalsh(V_gamma)
            if np.any(eigvals_gamma <= 0):
                raise ValueError("HAC covariance matrix for semiannual block is not strictly positive definite.")

            W_hac = float(gamma.T @ np.linalg.inv(V_gamma) @ gamma)
            F_hac = float(W_hac / 2.0)
            p_chi2 = float(1.0 - stats.chi2.cdf(max(0.0, W_hac), 2))
            p_f = float(1.0 - stats.f.cdf(max(0.0, F_hac), 2, df2))
            p_hac = p_chi2  # Authoritative asymptotic chi2 p-value
        except Exception as e:
            logger.warning(f"Prewhitened HAC Wald computation encountered exception: {e}")
            failure_reasons.append(f"Prewhitened HAC covariance calculation failed: {e}")
            return {
                "status": SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
                "is_misspecified": False,
                "selected_model": "model_a",
                "alternative_model_available": "model_b",
                "hac_wald_stat": None,
                "hac_f_stat": None,
                "hac_p_value": None,
                "hac_chi2_p_value": None,
                "classical_f_stat": round(f_class, 4),
                "classical_p_value": float(p_class),
                "semiannual_amplitude": None,
                "semiannual_amplitude_se": None,
                "noise_floor_adjusted_amplitude": None,
                "debiased_amplitude": None,
                "semiannual_phase_radians": None,
                "n_semiannual_cycles": round(n_semi_cycles, 2),
                "innovation_autocorr_lag1": None,
                "estimated_phi": round(primary_phi, 4),
                "effective_sample_size": round(n_eff, 1),
                "delta_bic": None,
                "bandwidth": None,
                "warning": None,
                "failure_reasons": failure_reasons,
            }

        # 7. Physical metrics & Information Criterion
        semi_amp = float(np.sqrt(gamma[0]**2 + gamma[1]**2))
        semi_phase = float(np.arctan2(gamma[1], gamma[0]))

        # Delta-method standard error for amplitude with fallback near zero
        if semi_amp > 1e-4:
            grad = np.array([gamma[0] / semi_amp, gamma[1] / semi_amp])
            var_amp = float(grad.T @ V_gamma @ grad)
            semi_amp_se = float(math.sqrt(max(0.0, var_amp)))
        else:
            semi_amp_se = float(math.sqrt(max(0.0, 0.5 * (V_gamma[0, 0] + V_gamma[1, 1]))))

        # Noise-floor adjusted amplitude accounting for positive Rayleigh/Rice noise bias
        var_trace = float(V_gamma[0, 0] + V_gamma[1, 1])
        debiased_amp = float(math.sqrt(max(0.0, semi_amp**2 - var_trace)))

        log_ssr_A = float(np.log(max(1e-15, ssr_A / n_valid)))
        log_ssr_B = float(np.log(max(1e-15, ssr_B / n_valid)))
        bic_A = n_valid * log_ssr_A + 4.0 * np.log(n_valid)
        bic_B = n_valid * log_ssr_B + 6.0 * np.log(n_valid)
        delta_bic = float(bic_B - bic_A)

        # 8. Classification decision (statistical rejection only; exploratory cutoff is non-gating)
        is_misspecified = bool(p_hac < alpha_eff)
        exceeds_exploratory = bool(debiased_amp >= min_amp_eff)

        if is_misspecified:
            status = SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
            exp_note = (
                ""
                if exceeds_exploratory
                else f" [below exploratory reference {min_amp_eff:.2f}°C; statistical detection NOT suppressed]"
            )
            warning = (
                f"Potential seasonal model misspecification detected: statistically significant "
                f"semiannual harmonic component present (Prewhitened HAC Wald F={F_hac:.2f}, p={p_hac:.4e} < {alpha_eff}, "
                f"amplitude={semi_amp:.3f}°C, adjusted={debiased_amp:.3f}°C, Delta BIC={delta_bic:+.1f}){exp_note}. "
                f"Model A estimates preserved without silent substitution."
            )
        else:
            status = SeasonalDiagnosticStatus.PASSED.value
            warning = None

        semiannual_period_days = self.period_days / 2.0
        n_semi_cycles = float(span_days / semiannual_period_days) if semiannual_period_days > 0 else 0.0

        return {
            "status": status,
            "is_misspecified": is_misspecified,
            "selected_model": "model_a",
            "alternative_model_available": "model_b",
            "test_method": "prewhitened_hac_wald_experimental",
            "method_name": "prewhitened_hac_wald_experimental",
            "method_version": "1.1.1-experimental",
            "method_status": "EXPERIMENTAL_UNAPPROVED",
            "hac_wald_stat": round(W_hac, 4),
            "hac_f_stat": round(F_hac, 4),
            "hac_p_value": float(p_hac),
            "hac_chi2_p_value": float(p_chi2),
            "classical_f_stat": round(f_class, 4),
            "classical_p_value": float(p_class),
            "semiannual_amplitude": round(semi_amp, 5),
            "semiannual_amplitude_se": round(semi_amp_se, 5),
            "noise_floor_adjusted_amplitude": round(debiased_amp, 5),
            "debiased_amplitude": round(debiased_amp, 5),
            "exploratory_amplitude_threshold": float(min_amp_eff),
            "exploratory_amplitude_threshold_status": "EXPLORATORY_UNAPPROVED_NON_GATING",
            "exceeds_exploratory_amplitude_threshold": exceeds_exploratory,
            "semiannual_phase_radians": round(semi_phase, 5),
            "n_semiannual_cycles": round(n_semi_cycles, 2),
            "innovation_autocorr_lag1": None,
            "estimated_phi": round(primary_phi, 4),
            "effective_sample_size": round(n_eff, 1),
            "delta_bic": round(delta_bic, 2),
            "bandwidth": int(bw),
            "warning": warning,
            "failure_reasons": failure_reasons,
        }

    def fit_single_series(
        self,
        t: np.ndarray,
        y: np.ndarray,
        origin: Optional[pd.Timestamp] = None,
    ) -> Dict[str, Any]:
        """
        Fit harmonic regression for a 1D time series y(t) with QR/SVD least squares.
        Supports Model A (annual-only production default) and Model B (annual+semiannual experimental).
        """
        valid_idx = np.isfinite(y) & np.isfinite(t)
        n_valid = int(np.sum(valid_idx))

        req_rank = 6 if self.model_specification == "model_b" else 4
        req_min_obs = max(self.min_observations, 15 if self.model_specification == "model_b" else self.min_observations)

        nan_result: Dict[str, Any] = {
            "intercept": np.nan,
            "trend": np.nan,
            "cos_coef": np.nan,
            "sin_coef": np.nan,
            "amplitude": np.nan,
            "phase_radians": np.nan,
            "cycle_day_of_peak": np.nan,
            "day_of_peak": np.nan,
            "annual_peak_doy": np.nan,
            "annual_peak_date": "",
            "r_squared": np.nan,
            "rmse": np.nan,
            "amplitude_to_rmse_ratio": np.nan,
            "valid_observations": int(n_valid),
            "is_scientifically_valid": False,
            "scientific_status": "STATISTICALLY_INVALID" if n_valid < req_min_obs else "NUMERICALLY_ILL_CONDITIONED",
            "scientific_diagnostics": {
                "is_valid": False,
                "status": "STATISTICALLY_INVALID" if n_valid < req_min_obs else "NUMERICALLY_ILL_CONDITIONED",
                "temporal_span_days": 0.0,
                "condition_number": np.nan,
                "trend_collinearity": np.nan,
                "failure_reasons": [
                    f"Insufficient valid observations ({n_valid}) to compute regression (min required: {req_min_obs})."
                ] if n_valid < req_min_obs else ["Rank deficient or ill-conditioned design matrix."],
            },
            "model_specification": self.model_specification,
            "seasonal_diagnostic": {
                "status": SeasonalDiagnosticStatus.NOT_EVALUATED.value,
                "is_misspecified": False,
                "selected_model": self.model_specification,
                "failure_reasons": ["Fit aborted due to insufficient data or ill conditioning."],
            },
        }
        if self.model_specification == "model_b":
            nan_result.update({
                "semiannual_cos_coef": np.nan,
                "semiannual_sin_coef": np.nan,
                "semiannual_amplitude": np.nan,
                "semiannual_phase_radians": np.nan,
                "model_provenance": "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION",
            })

        # 1. Enforce minimum observation count
        if n_valid < req_min_obs:
            return nan_result

        t_v = t[valid_idx]
        y_v = y[valid_idx]
        X_v = self.construct_design_matrix(t_v)

        # 2. Check rank and condition number
        rank = np.linalg.matrix_rank(X_v)
        if rank < req_rank:
            logger.warning(f"Design matrix rank {rank} < {req_rank}. Cannot uniquely identify parameters.")
            return nan_result

        cond = float(np.linalg.cond(X_v))
        if cond > MAX_CONDITION_NUMBER or np.isnan(cond):
            logger.warning(f"Design matrix condition number {cond:.2e} exceeds threshold. Returning NaN.")
            return nan_result

        # 3. Stable solve: QR decomposition without forming X.T @ X
        try:
            Q, R = np.linalg.qr(X_v, mode="reduced")
            beta = np.linalg.solve(R, Q.T @ y_v)
        except Exception:
            try:
                beta, _, _, _ = np.linalg.lstsq(X_v, y_v, rcond=None)
            except Exception as e:
                logger.warning(f"Least squares solve failed: {e}")
                return nan_result

        beta_0 = float(beta[0])
        beta_1 = float(beta[1])
        beta_2 = float(beta[2])
        beta_3 = float(beta[3])

        amplitude = float(np.sqrt(beta_2**2 + beta_3**2))

        # Peak timing and phase identifiability check
        if amplitude < self.min_amplitude - AMPLITUDE_CUTOFF_ATOL or np.isnan(amplitude):
            phase_radians = np.nan
            cycle_day_of_peak = np.nan
            annual_peak_doy = np.nan
            annual_peak_date = ""
        else:
            phase_radians = float(np.arctan2(beta_3, beta_2))
            t_cycle = float((phase_radians / (2.0 * np.pi)) % 1.0)
            cycle_day_of_peak = float((t_cycle * self.period_days) + 1.0)
            ref_origin = origin if origin is not None else (self.time_origin if self.time_origin is not None else pd.Timestamp("2021-01-01"))
            try:
                peak_dt = ref_origin + pd.Timedelta(days=t_cycle * self.period_days)
                annual_peak_doy = float(peak_dt.day_of_year)
                annual_peak_date = peak_dt.strftime("%m-%d")
            except Exception as e:
                logger.debug(f"Gregorian date conversion exception: {e}")
                annual_peak_doy = np.nan
                annual_peak_date = ""

        # Diagnostics
        y_fit = X_v @ beta
        res = y_v - y_fit
        rss = float(np.sum(res**2))
        tss = float(np.sum((y_v - np.mean(y_v))**2))

        if tss > 1e-12:
            r2 = float(np.clip(1.0 - (rss / tss), 0.0, 1.0))
        else:
            r2 = 0.0

        rmse = float(np.sqrt(rss / n_valid))

        if np.isfinite(rmse) and rmse > 1e-10 and np.isfinite(amplitude):
            amp_rmse_ratio = float(amplitude / rmse)
        elif rmse <= 1e-10 and amplitude <= 1e-10:
            amp_rmse_ratio = 0.0
        elif rmse <= 1e-10 and amplitude > 1e-10:
            amp_rmse_ratio = np.inf
        else:
            amp_rmse_ratio = np.nan

        # Scientific validation & identifiability evaluation
        sci_diag = self.validate_scientific_identifiability(
            t_v, y_v, {"trend": float(beta_1), "amplitude": amplitude}
        )

        # 4. Seasonal Model Misspecification Evaluation
        if self.model_specification == "model_a" and self.evaluate_seasonal_diagnostic:
            seasonal_diag = self.diagnose_seasonal_misspecification(
                t_v, y_v,
                base_fit={"intercept": beta_0, "trend": beta_1, "cos_coef": beta_2, "sin_coef": beta_3, "amplitude": amplitude},
                alpha=self.diagnostic_alpha,
                min_semi_amplitude=self.min_semiannual_amplitude,
                max_autocorrelation_phi=self.max_autocorrelation_phi,
                bandwidth=self.diagnostic_bandwidth,
            )
            sci_diag["seasonal_diagnostic"] = seasonal_diag

            if seasonal_diag["status"] != SeasonalDiagnosticStatus.PASSED.value:
                sci_diag["seasonal_warning"] = seasonal_diag.get("warning")
                logger.warning(f"Harmonic regression [{self.model_specification}]: {seasonal_diag.get('warning', seasonal_diag['status'])}")
        else:
            seasonal_diag = {
                "status": SeasonalDiagnosticStatus.NOT_EVALUATED.value,
                "is_misspecified": False,
                "selected_model": self.model_specification,
                "reason": "Model B already specifies semiannual harmonics" if self.model_specification == "model_b" else "Diagnostic evaluation disabled",
            }
            sci_diag["seasonal_diagnostic"] = seasonal_diag

        if self.enforce_scientific_validity and not sci_diag["is_valid"]:
            logger.warning(
                f"Harmonic regression rejected by scientific validation policy: {sci_diag['status']} ({sci_diag['failure_reasons']})"
            )
            invalid_res = dict(nan_result)
            invalid_res.update({
                "is_scientifically_valid": False,
                "scientific_status": sci_diag["status"],
                "scientific_diagnostics": sci_diag,
                "seasonal_diagnostic": seasonal_diag,
            })
            return invalid_res

        out_res = {
            "intercept": float(beta_0),
            "trend": float(beta_1),
            "cos_coef": float(beta_2),
            "sin_coef": float(beta_3),
            "amplitude": amplitude,
            "phase_radians": phase_radians,
            "cycle_day_of_peak": cycle_day_of_peak,
            "day_of_peak": cycle_day_of_peak,
            "annual_peak_doy": annual_peak_doy,
            "annual_peak_date": annual_peak_date,
            "r_squared": r2,
            "rmse": rmse,
            "amplitude_to_rmse_ratio": amp_rmse_ratio,
            "valid_observations": int(n_valid),
            "is_scientifically_valid": sci_diag["is_valid"],
            "scientific_status": sci_diag["status"],
            "scientific_diagnostics": sci_diag,
            "model_specification": self.model_specification,
            "model_provenance": "AUTHORITATIVE_PRODUCTION_BASELINE" if self.model_specification == "model_a" else "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION",
            "seasonal_diagnostic": seasonal_diag,
        }

        if self.model_specification == "model_b":
            beta_4 = float(beta[4])
            beta_5 = float(beta[5])
            semi_amp = float(np.sqrt(beta_4**2 + beta_5**2))
            if semi_amp >= self.min_amplitude - AMPLITUDE_CUTOFF_ATOL:
                semi_phase = float(np.arctan2(beta_5, beta_4))
            else:
                semi_phase = np.nan
            out_res.update({
                "semiannual_cos_coef": beta_4,
                "semiannual_sin_coef": beta_5,
                "semiannual_amplitude": semi_amp,
                "semiannual_phase_radians": semi_phase,
                "model_provenance": "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION",
            })

        return out_res

    def fit(self, da: xr.DataArray) -> xr.Dataset:
        """
        Fit harmonic regression across 1D time series or 3D (time, lat, lon) gridded field.
        Guarantees numerically stable QR solve without forming normal equations X.T @ X.
        Enforces identical min_observations and phase-identifiability rules across 1D and 3D paths.
        """
        if "time" not in da.dims:
            raise ValueError("Input DataArray must contain a 'time' dimension.")
        if da.ndim > 1 and ("lat" not in da.dims or "lon" not in da.dims):
            raise ValueError(
                f"Multi-dimensional input must contain 'lat' and 'lon' dimensions. Got: {da.dims}"
            )

        t, origin = self.compute_time_coordinate(da["time"])
        N = len(t)
        X = self.construct_design_matrix(t)

        # 1D Series case
        if da.ndim == 1:
            series_stats = self.fit_single_series(t, da.values, origin=origin)
            data_vars = {}
            for k, v in series_stats.items():
                if k in ("is_scientifically_valid", "scientific_status", "scientific_diagnostics", "seasonal_diagnostic", "model_specification", "model_provenance"):
                    continue
                elif k == "annual_peak_date":
                    data_vars[k] = ((), str(v))
                elif k == "valid_observations":
                    data_vars[k] = ((), np.int32(v))
                else:
                    data_vars[k] = ((), float(v) if np.isscalar(v) else v)

            ds_out = xr.Dataset(data_vars=data_vars)
            ds_out.attrs["is_scientifically_valid"] = int(series_stats.get("is_scientifically_valid", False))
            ds_out.attrs["scientific_status"] = str(series_stats.get("scientific_status", ""))
            ds_out.attrs["model_specification"] = str(series_stats.get("model_specification", self.model_specification))
            ds_out.attrs["model_provenance"] = str(series_stats.get("model_provenance", "AUTHORITATIVE_PRODUCTION_BASELINE"))
            if "seasonal_diagnostic" in series_stats and isinstance(series_stats["seasonal_diagnostic"], dict):
                s_diag = series_stats["seasonal_diagnostic"]
                ds_out.attrs["seasonal_diagnostic_status"] = str(s_diag.get("status", ""))
                p_val = s_diag.get("p_value") if s_diag.get("p_value") is not None else s_diag.get("hac_p_value")
                if p_val is not None:
                    ds_out.attrs["seasonal_diagnostic_p_value"] = float(p_val)
                if s_diag.get("semiannual_amplitude") is not None:
                    ds_out.attrs["semiannual_amplitude"] = float(s_diag["semiannual_amplitude"])

            if self.include_residuals:
                if not np.isnan(series_stats["intercept"]):
                    if self.model_specification == "model_b":
                        beta = np.array([
                            series_stats["intercept"],
                            series_stats["trend"],
                            series_stats["cos_coef"],
                            series_stats["sin_coef"],
                            series_stats["semiannual_cos_coef"],
                            series_stats["semiannual_sin_coef"],
                        ])
                    else:
                        beta = np.array([
                            series_stats["intercept"],
                            series_stats["trend"],
                            series_stats["cos_coef"],
                            series_stats["sin_coef"],
                        ])
                    y_fit = X @ beta
                    res = np.where(np.isfinite(da.values), da.values - y_fit, np.nan)
                    ds_out["fitted_values"] = (("time",), y_fit)
                    ds_out["residuals"] = (("time",), res)
                else:
                    # Rejected fit: return NaNs for fitted values and residuals
                    ds_out["fitted_values"] = (("time",), np.full(N, np.nan, dtype=np.float64))
                    ds_out["residuals"] = (("time",), np.full(N, np.nan, dtype=np.float64))
                ds_out = ds_out.assign_coords(time=da["time"])

            self._attach_metadata(ds_out, origin)
            return ds_out

        # Gridded 3D case (time, lat, lon)
        da_ordered = da.transpose("time", "lat", "lon")
        n_lat = len(da_ordered["lat"])
        n_lon = len(da_ordered["lon"])
        P = n_lat * n_lon

        Y_2d = da_ordered.values.reshape(N, P)

        K = int(X.shape[1])
        B_out = np.full((K, P), np.nan, dtype=np.float64)
        r2_arr = np.full(P, np.nan, dtype=np.float64)
        rmse_arr = np.full(P, np.nan, dtype=np.float64)

        valid_mask_2d = np.isfinite(Y_2d)
        n_valid_per_pixel = np.sum(valid_mask_2d, axis=0)
        n_valid_arr = n_valid_per_pixel.astype(np.int32)

        # 1. Fully observed pixels: strictly enforce min_observations
        fully_observed_pixels = np.where(
            (n_valid_per_pixel == N) & (n_valid_per_pixel >= self.min_observations)
        )[0]
        if len(fully_observed_pixels) > 0:
            grid_sci_valid = True
            if self.enforce_scientific_validity:
                # Shared time-grid validity checks (span >= req_span, cond <= max_condition_number, |corr| <= 0.99)
                grid_diag = self.validate_scientific_identifiability(
                    t, np.zeros(N, dtype=np.float64), result=None
                )
                if not grid_diag["is_valid"]:
                    grid_sci_valid = False
                    logger.warning(
                        f"Full-pixel batched harmonic regression rejected by scientific validation policy: "
                        f"{grid_diag['status']} ({grid_diag['failure_reasons']})"
                    )

            if grid_sci_valid:
                rank_X = np.linalg.matrix_rank(X)
                cond_X = float(np.linalg.cond(X))

                if rank_X == K and cond_X <= MAX_CONDITION_NUMBER:
                    Y_full = Y_2d[:, fully_observed_pixels]
                    try:
                        Q, R = np.linalg.qr(X, mode="reduced")
                        B_full = np.linalg.solve(R, Q.T @ Y_full)
                    except Exception:
                        B_full, _, _, _ = np.linalg.lstsq(X, Y_full, rcond=None)

                    Y_fit_full = X @ B_full
                    res_full = Y_full - Y_fit_full
                    rss_full = np.sum(res_full**2, axis=0)
                    y_mean_full = np.mean(Y_full, axis=0)
                    tss_full = np.sum((Y_full - y_mean_full)**2, axis=0)

                    safe_tss = np.where(tss_full > 1e-12, tss_full, 1.0)
                    r2_full = np.where(tss_full > 1e-12, 1.0 - (rss_full / safe_tss), 0.0)
                    r2_full = np.clip(r2_full, 0.0, 1.0)
                    rmse_full = np.sqrt(rss_full / N)

                    if self.enforce_scientific_validity:
                        trend_full = B_full[1, :]
                        amp_full = np.sqrt(B_full[2, :] ** 2 + B_full[3, :] ** 2)
                        valid_phys = (
                            (np.isnan(trend_full) | (np.abs(trend_full) <= self.max_plausible_trend))
                            & (np.isnan(amp_full) | (amp_full <= self.max_plausible_amplitude))
                        )
                        valid_pixels = fully_observed_pixels[valid_phys]
                        B_out[:, valid_pixels] = B_full[:, valid_phys]
                        r2_arr[valid_pixels] = r2_full[valid_phys]
                        rmse_arr[valid_pixels] = rmse_full[valid_phys]
                    else:
                        B_out[:, fully_observed_pixels] = B_full
                        r2_arr[fully_observed_pixels] = r2_full
                        rmse_arr[fully_observed_pixels] = rmse_full
                else:
                    logger.warning(
                        f"Full design matrix rank {rank_X} < {K} or cond {cond_X:.2e} > threshold. "
                        "Cannot solve batched regression."
                    )

        # 2. Partially observed pixels (>= min_observations and < N)
        # 3D spatial parameter maps discard seasonal diagnostics; skip per-pixel sieve bootstrap overhead here.
        partially_observed_pixels = np.where(
            (n_valid_per_pixel >= self.min_observations) & (n_valid_per_pixel < N)
        )[0]

        prev_eval_diag = self.evaluate_seasonal_diagnostic
        self.evaluate_seasonal_diagnostic = False
        try:
            for p_idx in partially_observed_pixels:
                y_col = Y_2d[:, p_idx]
                stats = self.fit_single_series(t, y_col, origin=origin)
                B_out[0, p_idx] = stats["intercept"]
                B_out[1, p_idx] = stats["trend"]
                B_out[2, p_idx] = stats["cos_coef"]
                B_out[3, p_idx] = stats["sin_coef"]
                if K >= 6:
                    B_out[4, p_idx] = stats.get("semiannual_cos_coef", np.nan)
                    B_out[5, p_idx] = stats.get("semiannual_sin_coef", np.nan)
                r2_arr[p_idx] = stats["r_squared"]
                rmse_arr[p_idx] = stats["rmse"]
        finally:
            self.evaluate_seasonal_diagnostic = prev_eval_diag

        # Reshape parameter maps back to (lat, lon)
        intercept_map = B_out[0, :].reshape(n_lat, n_lon)
        trend_map = B_out[1, :].reshape(n_lat, n_lon)
        cos_map = B_out[2, :].reshape(n_lat, n_lon)
        sin_map = B_out[3, :].reshape(n_lat, n_lon)
        valid_obs_map = n_valid_arr.reshape(n_lat, n_lon)
        r2_map = r2_arr.reshape(n_lat, n_lon)
        rmse_map = rmse_arr.reshape(n_lat, n_lon)

        amplitude_map = np.sqrt(cos_map**2 + sin_map**2)

        amp_rmse_ratio_map = np.full((n_lat, n_lon), np.nan, dtype=np.float64)
        pos_rmse = np.isfinite(rmse_map) & (rmse_map > 1e-10) & np.isfinite(amplitude_map)
        amp_rmse_ratio_map[pos_rmse] = amplitude_map[pos_rmse] / rmse_map[pos_rmse]
        zero_rmse_zero_amp = (rmse_map <= 1e-10) & (amplitude_map <= 1e-10) & np.isfinite(rmse_map)
        amp_rmse_ratio_map[zero_rmse_zero_amp] = 0.0
        zero_rmse_pos_amp = (rmse_map <= 1e-10) & (amplitude_map > 1e-10) & np.isfinite(rmse_map)
        amp_rmse_ratio_map[zero_rmse_pos_amp] = np.inf

        # Identifiability check: when A is below min_amplitude (beyond numerical
        # roundoff), phase & peak metrics are NaN
        identifiable = (amplitude_map >= self.min_amplitude - AMPLITUDE_CUTOFF_ATOL) & np.isfinite(amplitude_map)

        phase_map = np.full((n_lat, n_lon), np.nan, dtype=np.float64)
        cycle_day_map = np.full((n_lat, n_lon), np.nan, dtype=np.float64)
        annual_doy_map = np.full((n_lat, n_lon), np.nan, dtype=np.float64)
        annual_date_map = np.full((n_lat, n_lon), "", dtype=object)

        if np.any(identifiable):
            phase_calc = np.arctan2(sin_map, cos_map)
            phase_map[identifiable] = phase_calc[identifiable]
            t_cycle = (phase_calc / (2.0 * np.pi)) % 1.0
            cycle_day_map[identifiable] = (t_cycle[identifiable] * self.period_days) + 1.0

            # Vectorized Gregorian calendar day-of-year and date calculation
            ident_idx = np.where(identifiable)
            if len(ident_idx[0]) > 0:
                d_offsets = t_cycle[ident_idx] * self.period_days
                peak_dts = origin + pd.to_timedelta(d_offsets, unit="D")
                annual_doy_map[ident_idx] = peak_dts.day_of_year.values.astype(np.float64)
                annual_date_map[ident_idx] = peak_dts.strftime("%m-%d").values

        coords = {"lat": da_ordered["lat"], "lon": da_ordered["lon"]}

        ds_out = xr.Dataset(
            data_vars={
                "intercept": (("lat", "lon"), intercept_map),
                "trend": (("lat", "lon"), trend_map),
                "cos_coef": (("lat", "lon"), cos_map),
                "sin_coef": (("lat", "lon"), sin_map),
                "amplitude": (("lat", "lon"), amplitude_map),
                "phase_radians": (("lat", "lon"), phase_map),
                "cycle_day_of_peak": (("lat", "lon"), cycle_day_map),
                "day_of_peak": (("lat", "lon"), cycle_day_map),
                "annual_peak_doy": (("lat", "lon"), annual_doy_map),
                "annual_peak_date": (("lat", "lon"), annual_date_map),
                "r_squared": (("lat", "lon"), r2_map),
                "rmse": (("lat", "lon"), rmse_map),
                "amplitude_to_rmse_ratio": (("lat", "lon"), amp_rmse_ratio_map),
                "valid_observations": (("lat", "lon"), valid_obs_map),
            },
            coords=coords,
        )
        if K >= 6:
            semi_cos_map = B_out[4, :].reshape(n_lat, n_lon)
            semi_sin_map = B_out[5, :].reshape(n_lat, n_lon)
            ds_out["semiannual_cos_coef"] = (("lat", "lon"), semi_cos_map)
            ds_out["semiannual_sin_coef"] = (("lat", "lon"), semi_sin_map)
            ds_out["semiannual_amplitude"] = (("lat", "lon"), np.sqrt(semi_cos_map**2 + semi_sin_map**2))

        # Fitted values and residuals
        if self.include_residuals:
            fitted_2d = np.full((N, P), np.nan, dtype=np.float64)
            valid_model_pixels = np.where(~np.isnan(B_out[0, :]))[0]
            if len(valid_model_pixels) > 0:
                fitted_2d[:, valid_model_pixels] = X @ B_out[:, valid_model_pixels]

            fitted_3d = fitted_2d.reshape(N, n_lat, n_lon)
            residuals_3d = np.where(
                np.isfinite(da_ordered.values) & np.isfinite(fitted_3d),
                da_ordered.values - fitted_3d,
                np.nan,
            )

            ds_out["fitted_values"] = (("time", "lat", "lon"), fitted_3d)
            ds_out["residuals"] = (("time", "lat", "lon"), residuals_3d)
            ds_out = ds_out.assign_coords(time=da_ordered["time"])

        self._attach_metadata(ds_out, origin)
        return ds_out

    def _attach_metadata(self, ds: xr.Dataset, origin: pd.Timestamp) -> None:
        """Attach scientific metadata and variable units."""
        ds.attrs["model"] = "HarmonicRegression"
        ds.attrs["formula"] = "y(t) = β_0 + β_1*t + β_2*cos(2π*t) + β_3*sin(2π*t) + ε(t)"
        ds.attrs["numerical_method"] = "Stable QR decomposition / SVD (no normal equation X.T @ X formation)"
        ds.attrs["period_days"] = self.period_days
        ds.attrs["min_observations"] = self.min_observations
        ds.attrs["min_amplitude_threshold"] = self.min_amplitude
        ds.attrs["min_amplitude_description"] = (
            "Configurable operational amplitude cutoff (default: 0.05°C) used to suppress "
            "spurious phase angle and peak date estimation on flat or near-constant series. "
            "Amplitudes within 1e-12 °C of the cutoff are treated as at the cutoff so the "
            "identifiability decision does not depend on BLAS/LAPACK roundoff. "
            "This is an operational guardrail, NOT an established physical noise floor of "
            "NOAA AVHRR-only OISST v2.1. Formal inferential phase uncertainty quantification "
            "(accounting for residual variability, temporal autocorrelation, and sample size via "
            "HAC standard errors and block bootstrap) is deferred to Day 3 uncertainty analysis."
        )
        ds.attrs["time_origin"] = origin.isoformat()
        ds.attrs["time_origin_description"] = (
            "Reference origin timestamp t_0. annual_peak_doy and annual_peak_date represent "
            "the first predicted peak occurrence following this origin."
        )
        ds.attrs["time_units"] = "solar years (365.25 days/year)"
        ds.attrs["max_condition_number"] = MAX_CONDITION_NUMBER
        ds.attrs["fit_timestamp"] = datetime.now(timezone.utc).isoformat()

        var_meta = {
            "intercept": {"long_name": "Harmonic baseline intercept", "units": "degC"},
            "trend": {"long_name": "Linear trend rate", "units": "degC/year"},
            "cos_coef": {"long_name": "Annual cosine harmonic coefficient", "units": "degC"},
            "sin_coef": {"long_name": "Annual sine harmonic coefficient", "units": "degC"},
            "amplitude": {"long_name": "Annual cycle amplitude", "units": "degC"},
            "phase_radians": {"long_name": "Annual cycle phase angle (NaN if A < min_amplitude)", "units": "radians"},
            "cycle_day_of_peak": {
                "long_name": "Fractional day of peak in 365.25-day harmonic cycle (cycle-relative, 1.0 to 366.25)",
                "units": "days (1-366.25)",
                "description": "Day within periodic cycle relative to cycle start t=0; invariant to calendar leap years.",
            },
            "day_of_peak": {
                "long_name": "Fractional day of peak in 365.25-day harmonic cycle (alias)",
                "units": "days (1-366.25)",
                "description": "Alias for cycle_day_of_peak retained for backwards compatibility.",
            },
            "annual_peak_doy": {
                "long_name": "Gregorian day of year of first predicted peak following reference origin",
                "units": "day of year (1-366)",
                "description": (
                    "Day of year [1, 366] in the Gregorian year of the first peak after time_origin. "
                    "Explicitly origin- and leap-year-dependent; NOT a general climatological DOY. "
                    "Future versions recommend origin_relative_peak_doy."
                ),
            },
            "annual_peak_date": {
                "long_name": "Gregorian calendar date (MM-DD) of first predicted peak following reference origin",
                "units": "MM-DD",
                "description": "Calendar date (MM-DD) of first peak after time_origin; explicitly origin-dependent.",
            },
            "r_squared": {"long_name": "Coefficient of determination", "units": "dimensionless"},
            "rmse": {"long_name": "Root mean squared error", "units": "degC"},
            "amplitude_to_rmse_ratio": {
                "long_name": "Ratio of annual cycle amplitude to residual RMSE",
                "units": "dimensionless",
                "description": "Signal-to-variability diagnostic for phase identifiability.",
            },
            "valid_observations": {"long_name": "Count of valid observations used in fit", "units": "count"},
        }
        for var_name, meta in var_meta.items():
            if var_name in ds.data_vars:
                ds[var_name].attrs.update(meta)

        if "fitted_values" in ds.data_vars:
            ds["fitted_values"].attrs.update({
                "long_name": "Harmonic fitted SST",
                "units": "degC",
            })
        if "residuals" in ds.data_vars:
            ds["residuals"].attrs.update({
                "long_name": "Harmonic regression residuals",
                "units": "degC",
            })
