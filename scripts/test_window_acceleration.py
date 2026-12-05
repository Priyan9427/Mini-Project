"""
Test statistical significance of temporal window difference in NOAA OISST 5-year pilot.
"""
import numpy as np
import pandas as pd
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.representation.aggregation import compute_regional_mean

def test_window_difference():
    print("=== TESTING TEMPORAL WINDOW ACCELERATION CLAIM ===")
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
    )
    
    y_series = compute_regional_mean(ds["sst"], ds["cell_area_km2"])
    times = pd.to_datetime(y_series.time.values)
    y = y_series.values
    t = (times - times[0]).total_seconds().values / (365.25 * 86400.0)
    
    # Window 1: Early 3 years (2021-01-01 to 2023-12-31)
    mask1 = (times >= "2021-01-01") & (times <= "2023-12-31")
    t1 = t[mask1]
    y1 = y[mask1]
    hac1 = fit_harmonic_regression_with_hac(y1, timestamps=t1, cadence="daily")
    
    # Window 2: Late 3 years (2023-01-01 to 2025-12-31)
    mask2 = (times >= "2023-01-01") & (times <= "2025-12-31")
    t2 = t[mask2]
    y2 = y[mask2]
    hac2 = fit_harmonic_regression_with_hac(y2, timestamps=t2, cadence="daily")
    
    # Non-overlapping windows: Early 2.5 yr (2021-01-01 to 2023-06-30) vs Late 2.5 yr (2023-07-01 to 2025-12-31)
    midpoint = times[0] + pd.Timedelta(days=len(times)//2)
    mask_early = times < midpoint
    mask_late = times >= midpoint
    hac_early_split = fit_harmonic_regression_with_hac(y[mask_early], timestamps=t[mask_early], cadence="daily")
    hac_late_split = fit_harmonic_regression_with_hac(y[mask_late], timestamps=t[mask_late], cadence="daily")
    
    diff_beta = hac2.trend_slope - hac1.trend_slope
    se_indep = np.sqrt(hac1.hac_se**2 + hac2.hac_se**2)
    t_stat_indep = diff_beta / se_indep if se_indep > 0 else 0
    
    print(f"Window 1 (2021-2023, N={mask1.sum()}): beta = {hac1.trend_slope:+.5f} °C/yr, HAC SE = {hac1.hac_se:.5f}")
    print(f"Window 2 (2023-2025, N={mask2.sum()}): beta = {hac2.trend_slope:+.5f} °C/yr, HAC SE = {hac2.hac_se:.5f}")
    print(f"Estimated Difference Delta_beta: {diff_beta:+.5f} °C/yr")
    print(f"Independent SE of difference: {se_indep:.5f} °C/yr")
    print(f"t-statistic (approx): {t_stat_indep:.3f}")
    from scipy import stats
    p_val = 2 * (1 - stats.norm.cdf(abs(t_stat_indep)))
    print(f"Two-sided p-value: {p_val:.4f}")
    
    print(f"\nNon-overlapping Split (2.5 yr each):")
    print(f"  First 2.5 yr: beta = {hac_early_split.trend_slope:+.5f} °C/yr (SE={hac_early_split.hac_se:.5f})")
    print(f"  Last 2.5 yr:  beta = {hac_late_split.trend_slope:+.5f} °C/yr (SE={hac_late_split.hac_se:.5f})")
    diff_split = hac_late_split.trend_slope - hac_early_split.trend_slope
    se_split = np.sqrt(hac_early_split.hac_se**2 + hac_late_split.hac_se**2)
    t_split = diff_split / se_split
    p_split = 2 * (1 - stats.norm.cdf(abs(t_split)))
    print(f"  Difference: {diff_split:+.5f} °C/yr (SE={se_split:.5f}, t={t_split:.3f}, p={p_split:.4f})")

if __name__ == "__main__":
    test_window_difference()
