"""
Spatial parameter map comparison engine with circular statistics for phase.

Supports:
1. Area-weighted parameter differences (trend, amplitude, intercept, RMSE).
2. Parameter bias, mean absolute difference (MAE), RMSD, and pattern correlation.
3. Circular phase difference and Fisher / Jammalamadaka circular correlation.
4. Parameter-specific common support masking and excluded support accounting.
"""

import logging
import math
from typing import Optional, Tuple
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.analysis.contracts import SpatialComparisonResult
from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas

logger = logging.getLogger(__name__)


def compute_circular_difference(phi_a: np.ndarray, phi_b: np.ndarray) -> np.ndarray:
    """
    Compute minimal signed circular angular difference: Delta = phi_b - phi_a in [-pi, pi].
    Correctly accounts for the branch cut / wrap boundary.
    """
    return np.arctan2(np.sin(phi_b - phi_a), np.cos(phi_b - phi_a))


def compute_circular_mean(phi: np.ndarray, weights: Optional[np.ndarray] = None) -> float:
    """
    Compute circular mean direction in [-pi, pi].
    """
    if weights is None:
        weights = np.ones_like(phi)
    s = np.sum(weights * np.sin(phi))
    c = np.sum(weights * np.cos(phi))
    return float(np.arctan2(s, c))


def compute_circular_correlation(
    phi_a: np.ndarray,
    phi_b: np.ndarray,
    weights: Optional[np.ndarray] = None,
) -> float:
    """
    Compute Jammalamadaka & Sarma (1988) / Fisher circular correlation coefficient.

    Formula:
        r_c = sum(w * sin(a - mean_a) * sin(b - mean_b)) /
              sqrt(sum(w * sin^2(a - mean_a)) * sum(w * sin^2(b - mean_b)))
    """
    if len(phi_a) < 3:
        return np.nan

    if weights is None:
        weights = np.ones_like(phi_a)

    mean_a = compute_circular_mean(phi_a, weights)
    mean_b = compute_circular_mean(phi_b, weights)

    sin_a = np.sin(phi_a - mean_a)
    sin_b = np.sin(phi_b - mean_b)

    num = np.sum(weights * sin_a * sin_b)
    den = np.sqrt(np.sum(weights * (sin_a ** 2)) * np.sum(weights * (sin_b ** 2)))

    if den > 1e-12:
        return float(np.clip(num / den, -1.0, 1.0))
    return 0.0


def _coarsen_field_to_grid(
    source_da: xr.DataArray,
    target_lats: np.ndarray,
    target_lons: np.ndarray,
    is_circular: bool,
    source_areas: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Area-weighted block coarsening of a finer 2D grid onto a coarser integer-multiple grid."""
    n_lat_src, n_lon_src = len(source_da["lat"]), len(source_da["lon"])
    n_lat_dst, n_lon_dst = len(target_lats), len(target_lons)
    block_factor_lat = n_lat_src // n_lat_dst
    block_factor_lon = n_lon_src // n_lon_dst

    if source_areas is not None:
        sub_areas = source_areas
    elif n_lat_src == 1 and n_lon_src == 1:
        sub_areas = np.ones((1, 1), dtype=np.float64)
    else:
        sub_areas = compute_exact_grid_cell_areas(
            source_da["lat"].values, source_da["lon"].values
        ).values

    vals = source_da.values.reshape(n_lat_dst, block_factor_lat, n_lon_dst, block_factor_lon)
    w_reshaped = sub_areas.reshape(n_lat_dst, block_factor_lat, n_lon_dst, block_factor_lon)
    valid_sub = np.isfinite(vals)
    w_valid = np.where(valid_sub, w_reshaped, 0.0)

    if not is_circular:
        w_sum = w_valid.sum(axis=(1, 3))
        num = np.where(valid_sub, w_reshaped * vals, 0.0).sum(axis=(1, 3))
        with np.errstate(divide="ignore", invalid="ignore"):
            coarsened = np.where(w_sum > 0.0, num / w_sum, np.nan)
    else:
        s_sum = np.where(valid_sub, w_reshaped * np.sin(vals), 0.0).sum(axis=(1, 3))
        c_sum = np.where(valid_sub, w_reshaped * np.cos(vals), 0.0).sum(axis=(1, 3))
        coarsened = np.where((s_sum**2 + c_sum**2) > 0.0, np.arctan2(s_sum, c_sum), np.nan)

    return coarsened, w_reshaped


def _block_nanmean_4d(arr_4d: np.ndarray) -> np.ndarray:
    """Compute nanmean along axes (1, 3) without empty-slice RuntimeWarnings."""
    valid = np.isfinite(arr_4d)
    counts = np.sum(valid, axis=(1, 3))
    sums = np.where(valid, arr_4d, 0.0).sum(axis=(1, 3))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(counts > 0, sums / counts, np.nan)


def compare_parameter_maps(
    map_baseline: xr.DataArray,
    map_alternative: xr.DataArray,
    parameter_name: str = "trend",
    baseline_id: str = "REP_0",
    alternative_id: str = "REP_X",
    is_circular: bool = False,
    amp_baseline: Optional[xr.DataArray] = None,
    amp_alternative: Optional[xr.DataArray] = None,
    min_amplitude: float = 0.05,
) -> SpatialComparisonResult:
    """
    Compare two 2D parameter fields across representations using area weighting.

    Handles resolution differences (e.g. 0.25° vs 0.50° or 1.00°) by coarsening the
    baseline map to the alternative grid via area-weighted block averaging on common support.

    Parameters:
    -----------
    map_baseline : xr.DataArray
        2D parameter map for baseline.
    map_alternative : xr.DataArray
        2D parameter map for alternative.
    parameter_name : str
        Label of parameter compared (e.g. 'trend', 'amplitude', 'phase_radians').
    baseline_id : str
        Baseline representation ID.
    alternative_id : str
        Alternative representation ID.
    is_circular : bool
        If True, applies circular difference and circular correlation (for phase).
    amp_baseline : Optional[xr.DataArray]
        Amplitude map for baseline (required if is_circular=True to enforce cutoff).
    amp_alternative : Optional[xr.DataArray]
        Amplitude map for alternative.
    min_amplitude : float
        Operational cutoff for phase identifiability (default: 0.05°C).

    Returns:
    --------
    SpatialComparisonResult
        Complete area-weighted comparison metrics.
    """
    # Align spatial dimensions: if baseline is finer than alternative, aggregate to alternative
    n_lat_a, n_lon_a = len(map_baseline["lat"]), len(map_baseline["lon"])
    n_lat_b, n_lon_b = len(map_alternative["lat"]), len(map_alternative["lon"])
    if n_lat_a == 0 or n_lon_a == 0 or n_lat_b == 0 or n_lon_b == 0:
        raise ValueError(
            f"Empty spatial grid cannot be compared: baseline={(n_lat_a, n_lon_a)}, alternative={(n_lat_b, n_lon_b)}."
        )

    coarsened_side = "none"
    if (n_lat_a, n_lon_a) != (n_lat_b, n_lon_b):
        if n_lat_a >= n_lat_b and n_lon_a >= n_lon_b and (n_lat_a % n_lat_b == 0) and (n_lon_a % n_lon_b == 0):
            aligned_a, _ = _coarsen_field_to_grid(
                map_baseline,
                map_alternative["lat"].values,
                map_alternative["lon"].values,
                is_circular=is_circular,
            )
            aligned_b = map_alternative.values
            eval_lats = map_alternative["lat"].values
            eval_lons = map_alternative["lon"].values
            coarsened_side = "baseline"
        elif n_lat_b >= n_lat_a and n_lon_b >= n_lon_a and (n_lat_b % n_lat_a == 0) and (n_lon_b % n_lon_a == 0):
            aligned_a = map_baseline.values
            aligned_b, _ = _coarsen_field_to_grid(
                map_alternative,
                map_baseline["lat"].values,
                map_baseline["lon"].values,
                is_circular=is_circular,
            )
            eval_lats = map_baseline["lat"].values
            eval_lons = map_baseline["lon"].values
            coarsened_side = "alternative"
        else:
            raise ValueError(
                f"Incompatible spatial grids for comparison: baseline={(n_lat_a, n_lon_a)}, "
                f"alternative={(n_lat_b, n_lon_b)}. Dimensions must match or be integer multiples."
            )
    else:
        aligned_a = map_baseline.values
        aligned_b = map_alternative.values
        eval_lats = map_baseline["lat"].values
        eval_lons = map_baseline["lon"].values

    # Cell areas on evaluation grid (guard singleton 1x1 grid where coordinate spacing cannot be inferred by diff)
    if len(eval_lats) == 1 and len(eval_lons) == 1:
        explicit_res = map_alternative.attrs.get("spatial_res_deg") or map_baseline.attrs.get("spatial_res_deg")
        if explicit_res is not None:
            eval_areas = compute_exact_grid_cell_areas(eval_lats, eval_lons, resolution=float(explicit_res)).values
        else:
            eval_areas = np.ones((1, 1), dtype=np.float64)
    else:
        eval_areas = compute_exact_grid_cell_areas(eval_lats, eval_lons).values

    # Determine common support mask
    common_mask = np.isfinite(aligned_a) & np.isfinite(aligned_b)

    # For phase, also require both seasonal amplitudes to exceed min_amplitude
    if is_circular:
        if amp_baseline is not None and amp_alternative is not None:
            if coarsened_side == "baseline":
                bf_lat, bf_lon = n_lat_a // n_lat_b, n_lon_a // n_lon_b
                mean_amp_a = _block_nanmean_4d(amp_baseline.values.reshape(n_lat_b, bf_lat, n_lon_b, bf_lon))
                amp_b_val = amp_alternative.values
            elif coarsened_side == "alternative":
                bf_lat, bf_lon = n_lat_b // n_lat_a, n_lon_b // n_lon_a
                mean_amp_a = amp_baseline.values
                amp_b_val = _block_nanmean_4d(amp_alternative.values.reshape(n_lat_a, bf_lat, n_lon_a, bf_lon))
            else:
                mean_amp_a = amp_baseline.values
                amp_b_val = amp_alternative.values

            phase_eligible = (mean_amp_a >= min_amplitude) & (amp_b_val >= min_amplitude)
            common_mask = common_mask & phase_eligible

    common_cells = int(np.sum(common_mask))
    total_w = float(np.sum(eval_areas[common_mask])) if common_cells > 0 else 0.0
    if common_cells == 0 or total_w <= 0.0:
        return SpatialComparisonResult(
            baseline_id=baseline_id,
            alternative_id=alternative_id,
            parameter_name=parameter_name,
            common_support_cells=0,
            common_support_area_km2=0.0,
            mean_baseline=np.nan,
            mean_alternative=np.nan,
            mean_difference=np.nan,
            mean_absolute_difference=np.nan,
            rmsd=np.nan,
            pattern_correlation=np.nan,
            is_circular=is_circular,
            circular_correlation=np.nan if is_circular else None,
        )

    val_a = aligned_a[common_mask]
    val_b = aligned_b[common_mask]
    weights = eval_areas[common_mask]

    if not is_circular:
        # Standard linear metrics
        diff = val_b - val_a
        abs_diff = np.abs(diff)
        sq_diff = diff ** 2

        mean_a = float(np.sum(weights * val_a) / total_w)
        mean_b = float(np.sum(weights * val_b) / total_w)
        mean_diff = float(np.sum(weights * diff) / total_w)
        mae = float(np.sum(weights * abs_diff) / total_w)
        rmsd = float(np.sqrt(np.sum(weights * sq_diff) / total_w))

        # Weighted Pearson pattern correlation
        var_a = np.sum(weights * ((val_a - mean_a) ** 2)) / total_w
        var_b = np.sum(weights * ((val_b - mean_b) ** 2)) / total_w
        cov_ab = np.sum(weights * (val_a - mean_a) * (val_b - mean_b)) / total_w

        if var_a > 1e-12 and var_b > 1e-12:
            r_pattern = float(cov_ab / np.sqrt(var_a * var_b))
        else:
            r_pattern = 0.0

        circ_corr = None

    else:
        # Circular metrics for phase
        circ_diff = compute_circular_difference(val_a, val_b)
        circ_abs_diff = np.abs(circ_diff)
        circ_sq_diff = circ_diff ** 2

        mean_a = compute_circular_mean(val_a, weights)
        mean_b = compute_circular_mean(val_b, weights)
        mean_diff = float(np.sum(weights * circ_diff) / total_w)
        mae = float(np.sum(weights * circ_abs_diff) / total_w)
        rmsd = float(np.sqrt(np.sum(weights * circ_sq_diff) / total_w))
        r_pattern = 0.0

        circ_corr = compute_circular_correlation(val_a, val_b, weights)

    return SpatialComparisonResult(
        baseline_id=baseline_id,
        alternative_id=alternative_id,
        parameter_name=parameter_name,
        common_support_cells=common_cells,
        common_support_area_km2=total_w,
        mean_baseline=mean_a,
        mean_alternative=mean_b,
        mean_difference=mean_diff,
        mean_absolute_difference=mae,
        rmsd=rmsd,
        pattern_correlation=float(r_pattern),
        is_circular=is_circular,
        circular_correlation=circ_corr,
    )
