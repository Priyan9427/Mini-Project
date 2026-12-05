"""
Phase 3 Dimensional Representation Tests: Spatial Scale, Temporal Scale, and Sampling Density.

Uses synthetic gridded datasets only (explicitly labeled synthetic); never modifies production DBs.
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.orchestration.manifest import validate_domain_spatial_compatibility
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
from oceanx.oceanx_engine.representation.builder import (
    attach_baseline_area_accounting,
    build_representation,
    validate_representation,
)
from oceanx.oceanx_engine.representation.contracts import RepresentationConfig
from oceanx.oceanx_engine.representation.sampling import (
    apply_sampling_density,
    format_sampling_rep_id,
    summarize_sampling_coverage,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


# ---------------------------------------------------------------------------
# 1. Spatial Scale Representation Tests
# ---------------------------------------------------------------------------


def test_spatial_scale_baseline_and_coarsening_invariants():
    """Verify 0.25° baseline, 0.50° (2x2), and 1.00° (4x4) preservation, masking, NaNs, and alignment."""
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-20")
    ds_base = create_synthetic_oisst_dataset(num_days=20, start_date="2021-01-01")
    # Inject synthetic localized missing cloud gap in interior ocean
    ds_base["sst"].values[3, 10:12, 10:12] = np.nan

    rep0 = build_representation(ds_base, "REP_0", study_period=period)
    rep3 = build_representation(ds_base, "REP_3", study_period=period)
    rep4 = build_representation(ds_base, "REP_4", study_period=period)

    assert rep0["sst"].shape == (20, 40, 40)
    assert rep3["sst"].shape == (20, 20, 20)
    assert rep4["sst"].shape == (20, 10, 10)

    assert rep3.attrs["source_grid_shape"] == (40, 40)
    assert rep3.attrs["resulting_grid_shape"] == (20, 20)
    assert rep3.attrs["coarsening_block_factor"] == 2
    assert rep4.attrs["coarsening_block_factor"] == 4

    # Land cells never become ocean; missing cells stay NaN without zero-fill
    for rep_id, rep_ds in (("REP_0", rep0), ("REP_3", rep3), ("REP_4", rep4)):
        val_report = validate_representation(rep_ds, rep_id)
        assert val_report["valid"] is True, f"Failed invariants for {rep_id}: {val_report}"
        verify_no_zero_filling(rep_ds["sst"], rep_ds["geographic_ocean_mask"])
        geo_land = ~rep_ds["geographic_ocean_mask"].values.astype(bool)
        if np.any(geo_land):
            # Permanent land cells are always excluded from analysis_mask on all resolutions
            assert not np.any(rep_ds["analysis_mask"].values[:, geo_land])
            if rep_id in ("REP_3", "REP_4"):
                assert np.all(np.isnan(rep_ds["sst"].values[:, geo_land]))

    # Determinism across repeated runs
    rep3_repeat = build_representation(ds_base, "REP_3", study_period=period)
    np.testing.assert_allclose(rep3["sst"].values, rep3_repeat["sst"].values, rtol=0, atol=0, equal_nan=True)
    np.testing.assert_array_equal(rep3["geographic_ocean_mask"].values, rep3_repeat["geographic_ocean_mask"].values)


def test_spatial_domain_compatibility_validation():
    """Verify incompatible domain spans for 0.50°/1.00° coarsening are rejected explicitly."""
    validate_domain_spatial_compatibility(5.0, 15.0, 80.0, 90.0, [0.50, 1.00])
    with pytest.raises(ValueError, match="divisible by 4"):
        validate_domain_spatial_compatibility(5.0, 6.5, 80.0, 90.0, [1.00])
    with pytest.raises(ValueError, match="multiple of 0.25"):
        validate_domain_spatial_compatibility(5.0, 6.1, 80.0, 90.0, [0.50])


# ---------------------------------------------------------------------------
# 2. Temporal Scale Representation Tests
# ---------------------------------------------------------------------------


def test_temporal_scale_weekly_monthly_counts_and_incomplete_bins():
    """Verify weekly/monthly aggregation, boundary leakage protection, incomplete period NaNs, and obs counts."""
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-02-28")
    ds_base = create_synthetic_oisst_dataset(num_days=56, start_date="2021-01-04")
    # Blank out 5 days in the second week (2021-01-11..15) so only 2/7 < ceil(0.5*7)=4 remain valid
    ds_base["sst"].values[7:12, :, :] = np.nan

    rep1 = build_representation(ds_base, "REP_1", study_period=period)
    rep2 = build_representation(ds_base, "REP_2", study_period=period)

    # Monotonic chronological ordering
    t1 = pd.to_datetime(rep1["time"].values)
    t2 = pd.to_datetime(rep2["time"].values)
    assert t1.is_monotonic_increasing and t1.is_unique
    assert t2.is_monotonic_increasing and t2.is_unique
    assert len(t2) == 2  # Jan and Feb 2021

    # Second weekly bin (index 1) has only 2 valid days -> must be NaN (< 4 required)
    assert np.all(np.isnan(rep1["sst"].values[1]))
    assert np.any(np.isfinite(rep1["sst"].values[0]))

    # Explicit observation-count accounting preserved in attributes
    assert rep1.attrs["temporal_binning_rule"] == "W-MON"
    assert rep2.attrs["temporal_binning_rule"] == "MS"
    assert rep1.attrs["contributing_daily_observations_total"] > 0
    assert rep2.attrs["contributing_daily_observations_total"] > 0
    assert rep1.attrs["n_temporal_bins"] == len(t1)

    # Direct temporal helper preserves immutability & determinism
    agg_a = aggregate_temporal_resolution(ds_base, target_freq="weekly", study_period=period, min_valid_frac=0.50)
    agg_b = aggregate_temporal_resolution(ds_base, target_freq="weekly", study_period=period, min_valid_frac=0.50)
    np.testing.assert_allclose(agg_a["sst"].values, agg_b["sst"].values, rtol=0, atol=0, equal_nan=True)


# ---------------------------------------------------------------------------
# 3. Sampling Density Representation Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("density", [1.0, 0.75, 0.50, 0.25])
def test_sampling_density_retention_and_non_fabrication(density: float):
    """Verify 100%/75%/50%/25% sampling retains only genuine observations matching expected fractions."""
    ds_base = attach_baseline_area_accounting(create_synthetic_oisst_dataset(num_days=40, start_date="2021-01-01"))
    sampled = apply_sampling_density(ds_base, density=density, strategy="stratified_observation", seed=42)

    geo = ds_base["geographic_ocean_mask"].values.astype(bool)
    orig_sst = ds_base["sst"].values
    samp_sst = sampled["sst"].values

    orig_valid_mask = np.isfinite(orig_sst) & geo[None, :, :]
    samp_valid_mask = np.isfinite(samp_sst) & geo[None, :, :]

    # Strictly a subset of valid baseline observations: zero invalid/land cells admitted
    assert np.all(samp_valid_mask <= orig_valid_mask)
    assert np.all(np.isnan(samp_sst[:, ~geo]))

    # Zero fabricated measurements: every retained value matches original SST bit-for-bit
    np.testing.assert_array_equal(samp_sst[samp_valid_mask], orig_sst[samp_valid_mask])
    verify_no_zero_filling(sampled["sst"], sampled["geographic_ocean_mask"])

    cov = summarize_sampling_coverage(sampled)
    assert cov["original_observation_count"] == int(np.sum(orig_valid_mask))
    assert cov["retained_observation_count"] == int(np.sum(samp_valid_mask))
    assert cov["realized_retention_fraction"] == pytest.approx(density, abs=0.01)


def test_sampling_determinism_and_seed_sensitivity():
    """Same seed produces identical subsets; different seeds produce distinct subsets."""
    ds_base = attach_baseline_area_accounting(create_synthetic_oisst_dataset(num_days=30, start_date="2021-01-01"))

    s_a1 = apply_sampling_density(ds_base, density=0.50, strategy="stratified_observation", seed=42)
    s_a2 = apply_sampling_density(ds_base, density=0.50, strategy="stratified_observation", seed=42)
    s_b = apply_sampling_density(ds_base, density=0.50, strategy="stratified_observation", seed=99)

    np.testing.assert_allclose(s_a1["sst"].values, s_a2["sst"].values, rtol=0, atol=0, equal_nan=True)
    np.testing.assert_array_equal(s_a1["valid_sst_mask"].values, s_a2["valid_sst_mask"].values)

    mask_a = np.isfinite(s_a1["sst"].values)
    mask_b = np.isfinite(s_b["sst"].values)
    assert not np.array_equal(mask_a, mask_b)


def test_sampling_strategies_and_validation_guards():
    """Verify spatial_pixel and temporal_random strategies, builder hook, and invalid parameter rejection."""
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-30")
    ds_base = create_synthetic_oisst_dataset(num_days=30, start_date="2021-01-01")

    cfg_spat = RepresentationConfig(
        id=format_sampling_rep_id(0.50),
        name="Spatial Pixel 50%",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        description="50% spatial cell subsampling",
        dimension_role="sampling_density",
        sampling_density=0.50,
        sampling_strategy="spatial_pixel",
        sampling_seed=17,
    )
    rep_spat = build_representation(ds_base, cfg_spat.id, study_period=period, config=cfg_spat)
    cov_spat = summarize_sampling_coverage(rep_spat)
    orig_valid_cells = int(np.sum(np.any(np.isfinite(ds_base["sst"].values[:, 0, :, :]) & rep_spat["geographic_ocean_mask"].values.astype(bool)[None, :, :], axis=0)))
    assert cov_spat["retained_unique_ocean_cells"] == int(np.round(0.50 * orig_valid_cells))

    cfg_temp = RepresentationConfig(
        id=format_sampling_rep_id(0.50),
        name="Temporal 50%",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        description="50% date subsampling",
        dimension_role="sampling_density",
        sampling_density=0.50,
        sampling_strategy="temporal_random",
        sampling_seed=17,
    )
    rep_temp = build_representation(ds_base, cfg_temp.id, study_period=period, config=cfg_temp)
    cov_temp = summarize_sampling_coverage(rep_temp)
    assert cov_temp["retained_timesteps_with_data"] == 15

    with pytest.raises(ValueError, match="sampling_density"):
        apply_sampling_density(attach_baseline_area_accounting(ds_base), density=0.0)
    with pytest.raises(ValueError, match="Unsupported sampling strategy"):
        apply_sampling_density(attach_baseline_area_accounting(ds_base), density=0.5, strategy="invalid_strat")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-negative"):
        apply_sampling_density(attach_baseline_area_accounting(ds_base), density=0.5, seed=-1)
