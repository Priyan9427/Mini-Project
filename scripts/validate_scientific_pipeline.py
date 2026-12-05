"""
OceanX — Reproducible Scientific Data Pipeline and Representation Engine Validation Script.

Executes end-to-end verification of:
1. Exact spherical quadrangle area calculations and conservation theorem.
2. Construction of all five frozen oceanographic representations (REP_0 through REP_4).
3. Area accounting and dynamic observation support calculations.
4. Inclusive 50% threshold enforcement on static GOM and dynamic VM.
5. Regional mean computation using time-dependent valid ocean area weighting.
6. RFC 8785 canonical Representation Manifest generation with SHA-256 digests.
7. Harmonic regression input preparation for Day 4 statistical analysis.
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import time

# Ensure repository root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod, settings
from oceanx.oceanx_engine.representation.builder import (
    FROZEN_REPRESENTATIONS,
    build_all_representations,
    generate_representation_manifest,
    prepare_harmonic_regression_input,
    validate_representation,
)
from oceanx.oceanx_engine.representation.coarsening import summarize_coarse_area_accounting
from oceanx.oceanx_engine.representation.spherical import (
    compare_exact_vs_cosine_weights,
    compute_exact_grid_cell_areas,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("OceanXValidation")


def run_pipeline_validation():
    print("=" * 80)
    print("OCEANX V2 — SCIENTIFIC DATA PIPELINE AND REPRESENTATION ENGINE VALIDATION")
    print("=" * 80)
    start_wall = time.perf_counter()

    # 1. SPHERICAL AREA VERIFICATION
    print("\n[Stage 1] Verifying Exact Spherical Quadrangle Area Calculations...")
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)
    areas_2d = compute_exact_grid_cell_areas(lats, lons, resolution=0.25)
    total_domain_area = float(areas_2d.sum().values)

    comp = compare_exact_vs_cosine_weights(lats, resolution=0.25)
    print(f"  Domain Grid: 40 x 40 cells (0.25° resolution)")
    print(f"  Total Domain Spherical Area: {total_domain_area:,.2f} km^2")
    print(f"  Exact vs Cosine Max Relative Error: {comp['max_relative_error']:.2e} (< 1e-5 threshold)")
    print(f"  Exact vs Cosine Mean Relative Error: {comp['mean_relative_error']:.2e}")
    assert comp["max_relative_error"] < 1e-5, "Spherical weight comparison failed threshold!"

    # 2. DATASET INGESTION & BASELINE ASSEMBLY
    print("\n[Stage 2] Assembling Multi-Day Baseline Dataset (Bay of Bengal 2021-01-01 to 2021-01-31)...")
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-31")
    t0 = time.perf_counter()
    ds_baseline = create_synthetic_oisst_dataset(
        num_days=31,
        start_date="2021-01-01",
        include_land_cells=True,
    )
    t_ingest = time.perf_counter() - t0
    print(f"  Assembled Baseline: {ds_baseline.dims['time']} days, lat={len(ds_baseline.lat)}, lon={len(ds_baseline.lon)} in {t_ingest:.3f}s")

    # 3. REPRESENTATION ENGINE GENERATION
    print("\n[Stage 3] Constructing All Five Frozen Representations (REP_0 - REP_4)...")
    t0 = time.perf_counter()
    representations = build_all_representations(ds_baseline, study_period=period)
    t_build = time.perf_counter() - t0
    print(f"  Generated {len(representations)} representations in {t_build:.3f}s:")

    for rep_id, rep_ds in representations.items():
        cfg = FROZEN_REPRESENTATIONS[rep_id]
        n_times = len(rep_ds["time"]) if "time" in rep_ds.coords else 1
        n_lats = len(rep_ds["lat"])
        n_lons = len(rep_ds["lon"])
        sst_shape = rep_ds["sst"].shape
        print(f"  - {rep_id} ({cfg.name}): Shape {sst_shape}, Res={cfg.spatial_resolution}°, Cadence={cfg.temporal_resolution}")

    # 4. AREA ACCOUNTING & CONSERVATION VERIFICATION
    print("\n[Stage 4] Verifying Area Conservation Across Spatial Coarsening...")
    for rep_id in ["REP_3", "REP_4"]:
        summary = summarize_coarse_area_accounting(representations[rep_id])
        reconstructed = summary.total_admitted_ocean_area_km2 + summary.total_excluded_coastal_area_km2
        diff = abs(reconstructed - summary.total_effective_ocean_area_km2)
        print(f"  {rep_id} ({summary.spatial_resolution}°):")
        print(f"    Total Geometric Area:     {summary.total_geometric_area_km2:,.2f} km^2")
        print(f"    Effective Ocean Area:     {summary.total_effective_ocean_area_km2:,.2f} km^2")
        print(f"    Admitted Ocean Area:      {summary.total_admitted_ocean_area_km2:,.2f} km^2 ({summary.ocean_cells_admitted} cells)")
        print(f"    Excluded Coastal Area:    {summary.total_excluded_coastal_area_km2:,.2f} km^2 ({summary.land_cells_excluded} cells)")
        print(f"    Area Conservation Delta:  {diff:.2e} km^2")
        assert diff < 1e-4, f"Area conservation discrepancy in {rep_id}!"

    # 5. SCIENTIFIC INVARIANT AUDIT
    print("\n[Stage 5] Auditing Scientific Invariants Across All Representations...")
    for rep_id, rep_ds in representations.items():
        val = validate_representation(rep_ds, rep_id)
        status_str = "PASS" if val["valid"] else "FAIL"
        print(f"  {rep_id}: [{status_str}] Invariants verified: {list(val['invariants'].keys())}")
        assert val["valid"], f"Validation failed for {rep_id}!"

    # 6. DYNAMIC REGIONAL AREA WEIGHTED MEAN
    print("\n[Stage 6] Evaluating Time-Dependent Area-Weighted Regional Means...")
    for rep_id, rep_ds in representations.items():
        reg_prep = prepare_harmonic_regression_input(rep_ds, spatial_mode="regional")
        sst_series = reg_prep["sst_data"]
        mean_val = float(np.nanmean(sst_series))
        std_val = float(np.nanstd(sst_series))
        print(f"  {rep_id}: N={len(sst_series)} steps, Mean SST = {mean_val:.3f} °C (std = {std_val:.3f} °C)")
        assert np.isfinite(mean_val), f"Non-finite regional mean in {rep_id}!"

    # 7. RFC 8785 CANONICAL MANIFEST GENERATION
    print("\n[Stage 7] Generating RFC 8785 Canonical Representation Manifest...")
    manifest = generate_representation_manifest(representations, study_period=period)
    print(f"  Manifest Version: {manifest.manifest_version}")
    print(f"  Standard: {manifest.canonicalization_standard}")
    print(f"  Digest Algorithm: {manifest.hash_algorithm}")
    for rep_id, prov in manifest.representations.items():
        print(f"  - {rep_id}: SHA-256 = {prov.canonical_sha256[:16]}...{prov.canonical_sha256[-8:]}")

    total_wall = time.perf_counter() - start_wall
    print("\n" + "=" * 80)
    print(f"SCIENTIFIC PIPELINE & REPRESENTATION ENGINE VERIFICATION: ALL PASS in {total_wall:.2f}s")
    print("=" * 80)
    return True


if __name__ == "__main__":
    success = run_pipeline_validation()
    sys.exit(0 if success else 1)
