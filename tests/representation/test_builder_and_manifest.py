"""
Integration tests for Representation Builder, Manifest Generation, and Harmonic Input Preparation.

Verifies:
1. Deterministic generation of all five frozen representations (REP_0 through REP_4).
2. Preservation of baseline dataset immutability.
3. RFC 8785 canonical manifest generation and SHA-256 provenance digests.
4. Harmonic regression input preparation for both pixelwise (3D) and regional (1D) analysis.
5. Automated representation invariant verification.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.representation.builder import (
    FROZEN_REPRESENTATIONS,
    build_all_representations,
    build_representation,
    generate_representation_manifest,
    prepare_harmonic_regression_input,
    validate_representation,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_build_all_five_representations():
    """
    Test that build_all_representations generates all five frozen representations
    with expected spatial and temporal dimensions.
    """
    # 14 days of synthetic observations (spans Jan 04 to Jan 17, 2021)
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-17")
    ds_baseline = create_synthetic_oisst_dataset(num_days=14, start_date="2021-01-04")

    reps = build_all_representations(ds_baseline, study_period=period)

    assert set(reps.keys()) == {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4"}

    # REP_0: Daily, 0.25° (14 days, 40 lat, 40 lon)
    assert reps["REP_0"]["sst"].shape == (14, 40, 40)
    assert reps["REP_0"].attrs["spatial_resolution"] == "0.25 degree"
    assert reps["REP_0"].attrs["temporal_resolution"] == "daily"

    # REP_1: Weekly, 0.25° (2 weeks: Jan 04-10, Jan 11-17; 40 lat, 40 lon)
    assert reps["REP_1"]["sst"].shape == (2, 40, 40)
    assert reps["REP_1"].attrs["temporal_resolution"] == "weekly"

    # REP_2: Monthly, 0.25° (1 month: Jan 2021; 40 lat, 40 lon)
    assert reps["REP_2"]["sst"].shape == (1, 40, 40)
    assert reps["REP_2"].attrs["temporal_resolution"] == "monthly"

    # REP_3: Daily, 0.50° (14 days, 20 lat, 20 lon)
    assert reps["REP_3"]["sst"].shape == (14, 20, 20)
    assert reps["REP_3"].attrs["spatial_resolution"] == "0.5 degree"
    assert reps["REP_3"].attrs["temporal_resolution"] == "daily"

    # REP_4: Daily, 1.00° (14 days, 10 lat, 10 lon)
    assert reps["REP_4"]["sst"].shape == (14, 10, 10)
    assert reps["REP_4"].attrs["spatial_resolution"] == "1.0 degree"
    assert reps["REP_4"].attrs["temporal_resolution"] == "daily"


def test_baseline_immutability():
    """
    Verify that building representations does NOT mutate the source baseline dataset in-place.
    """
    ds_baseline = create_synthetic_oisst_dataset(num_days=5)
    attrs_before = ds_baseline.attrs.copy()
    vars_before = set(ds_baseline.data_vars.keys())

    _ = build_all_representations(ds_baseline)

    assert ds_baseline.attrs == attrs_before
    assert set(ds_baseline.data_vars.keys()) == vars_before


def test_generate_representation_manifest():
    """
    Verify RFC 8785 canonical RepresentationManifest creation and SHA-256 determinism.
    """
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-17")
    ds_baseline = create_synthetic_oisst_dataset(num_days=14, start_date="2021-01-04")
    reps = build_all_representations(ds_baseline, study_period=period)

    manifest1 = generate_representation_manifest(reps, study_period=period)
    manifest2 = generate_representation_manifest(reps, study_period=period)

    # Manifest must contain all 5 representations
    assert len(manifest1.representations) == 5
    for rep_id in ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]:
        assert rep_id in manifest1.representations
        prov = manifest1.representations[rep_id]
        assert len(prov.canonical_sha256) == 64  # Valid SHA-256 hex string

        # Hashes must be bit-for-bit deterministic
        assert prov.canonical_sha256 == manifest2.representations[rep_id].canonical_sha256


def test_prepare_harmonic_regression_input():
    """
    Verify preparation of inputs for AnnualHarmonicFitter across both pixelwise and regional modes.
    """
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-17")
    ds_baseline = create_synthetic_oisst_dataset(num_days=14, start_date="2021-01-04")
    reps = build_all_representations(ds_baseline, study_period=period)

    # 1. Pixelwise preparation on REP_0 (3D)
    prep_3d = prepare_harmonic_regression_input(reps["REP_0"], spatial_mode="pixelwise")
    assert prep_3d["sst_data"].shape == (14, 40, 40)
    assert prep_3d["n_timestamps"] == 14
    assert len(prep_3d["timestamps"]) == 14
    assert prep_3d["spatial_mode"] == "pixelwise"
    assert prep_3d["rep_id"] == "REP_0"

    # 2. Regional preparation on REP_3 (1D time series weighted by valid ocean area)
    prep_reg = prepare_harmonic_regression_input(reps["REP_3"], spatial_mode="regional")
    assert prep_reg["sst_data"].shape == (14,)
    assert prep_reg["n_timestamps"] == 14
    assert prep_reg["spatial_mode"] == "regional"
    assert prep_reg["rep_id"] == "REP_3"
    assert np.all(np.isfinite(prep_reg["sst_data"]))


def test_validate_representation_invariants():
    """
    Verify that validate_representation passes for all five constructed representations.
    """
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-17")
    ds_baseline = create_synthetic_oisst_dataset(num_days=14, start_date="2021-01-04")
    reps = build_all_representations(ds_baseline, study_period=period)

    for rep_id, rep_ds in reps.items():
        val_report = validate_representation(rep_ds, rep_id)
        assert val_report["valid"] is True
        for invar_name, passed in val_report["invariants"].items():
            assert passed is True, f"Invariant {invar_name} failed for {rep_id}"
