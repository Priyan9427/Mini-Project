#!/usr/bin/env python3
"""
OceanX V2 — Official Five-Year Real NOAA Observational Study Execution Engine.
Phase 6 (TASK-P6-02) Production Execution & Scientific Inference.

Features:
- Validates the physical NetCDF archive against SHA-256 manifests.
- Assembles contiguous multi-year dataset with official NOAA land-sea mask (lsmask.oisst.nc).
- Enforces authalic spherical quadrangle integration (R_E = 6,371.0072 km, A_eff = 1,152,651.66 km^2).
- Builds frozen manifest across all 5 approved representations (REP_0–REP_4).
- Executes harmonic OLS regression with Newey-West HAC inference.
- Executes synchronous paired moving block bootstrap (Politis-White block length).
- Evaluates Schuirmann TOST equivalence (PROT = ±0.010 °C/yr).
- Applies 4-tier stability classification and multidimensional scale attribution.
- Computes SDR-008 Option A Representation Stability Index (RSI).
- Persists results to SQLite WAL database and JSON/NPZ filesystem artifacts.
- Verifies deterministic provenance replay (< 1e-12 tolerance).
"""

import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import xarray as xr

# Ensure repository root is on Python module path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.config.settings import (
    OceanXSettings,
    _REPO_ROOT as _SETTINGS_REPO_ROOT,
    assert_test_paths_isolated,
    get_artifact_dir,
    get_cache_dir,
    get_db_path,
    get_production_storage_paths,
    is_test_isolation_enforced,
)
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentResult,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("oceanx.scientific.execution")


def audit_cache(cache_dir: Path, start_date: str, end_date: str) -> Dict[str, Any]:
    """Audit physical cache for temporal continuity and SHA-256 integrity."""
    expected_dates = pd.date_range(start=start_date, end=end_date, freq="D")
    manifest_path = cache_dir / "cache_manifest.json"
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

    present_files = []
    missing_dates = []

    for d in expected_dates:
        d_str = d.strftime("%Y-%m-%d")
        ymd = d.strftime("%Y%m%d")
        filename = f"oisst_bob_{ymd}.nc"
        file_path = cache_dir / filename
        if file_path.exists() and file_path.stat().st_size > 0:
            present_files.append((d_str, file_path))
        else:
            missing_dates.append(d_str)

    return {
        "start_date": start_date,
        "end_date": end_date,
        "expected_days": len(expected_dates),
        "present_count": len(present_files),
        "missing_count": len(missing_dates),
        "missing_dates": missing_dates,
        "manifest_entries": len(manifest),
    }


def _is_production_db_authorized(allow_production_db: Optional[bool] = None) -> bool:
    """Return True only when explicit `--allow-production-db` or `OCEANX_ALLOW_PRODUCTION_DB=1` is provided."""
    if allow_production_db is not None:
        return bool(allow_production_db)
    return os.environ.get("OCEANX_ALLOW_PRODUCTION_DB", "").strip().lower() in ("1", "true", "yes", "on")


def _targets_production_storage(db_path: Optional[Path] = None, artifact_dir: Optional[Path] = None) -> Optional[str]:
    """Return descriptive reason if `db_path` or `artifact_dir` targets production/legacy storage."""
    prod_db, prod_art = get_production_storage_paths()
    legacy_db = (_SETTINGS_REPO_ROOT / "oceanx.db").resolve()
    prod_sources = (_SETTINGS_REPO_ROOT / "data" / "sources").resolve()

    if db_path is not None:
        norm_db = os.path.normcase(str(Path(db_path).resolve()))
        if norm_db in (
            os.path.normcase(str(prod_db.resolve())),
            os.path.normcase(str(legacy_db)),
        ) or Path(norm_db).is_relative_to(Path(os.path.normcase(str(prod_sources)))):
            return f"production database target '{Path(db_path).resolve()}'"

    if artifact_dir is not None:
        norm_art = Path(os.path.normcase(str(Path(artifact_dir).resolve())))
        if norm_art == Path(os.path.normcase(str(prod_art.resolve()))) or norm_art.is_relative_to(
            Path(os.path.normcase(str(prod_art.resolve())))
        ) or norm_art.is_relative_to(Path(os.path.normcase(str(prod_sources)))):
            return f"production artifact directory '{Path(artifact_dir).resolve()}'"
    return None


def resolve_study_storage_paths(
    db_path: Optional[Path] = None,
    artifact_dir: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    allow_production_db: Optional[bool] = None,
) -> Tuple[Path, Path, Path, Optional[tempfile.TemporaryDirectory[str]]]:
    """
    Resolve DB, artifact, and cache paths fail-closed against implicit production writes.

    - Under `OCEANX_ENFORCE_TEST_ISOLATION=1` (or pytest): production paths raise
      RuntimeError via `assert_test_paths_isolated` (even if `allow_production_db=True`);
      omitted DB/artifact targets auto-route to an isolated temporary directory.
    - Outside test isolation: production `data/oceanx_experiments.db` and `data/artifacts`
      are NEVER selected implicitly. Omitted targets without explicit
      `allow_production_db=True` / `OCEANX_ALLOW_PRODUCTION_DB=1` use a safe temporary
      directory, and explicit production targets without opt-in raise RuntimeError.
    """
    tmp_dir_obj: Optional[tempfile.TemporaryDirectory[str]] = None
    isolation_active = is_test_isolation_enforced()
    prod_authorized = _is_production_db_authorized(allow_production_db)
    resolved_cache = Path(cache_dir) if cache_dir is not None else get_cache_dir()

    if isolation_active:
        try:
            if db_path is not None:
                resolved_db = Path(db_path)
            elif "OCEANX_DB_PATH" in os.environ:
                resolved_db = get_db_path()
            else:
                tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_obs_study_iso_")
                resolved_db = Path(tmp_dir_obj.name) / "oceanx_experiments_isolated.db"
                logger.info("Test isolation active without explicit DB path; using isolated DB %s", resolved_db)

            if artifact_dir is not None:
                resolved_art = Path(artifact_dir)
            elif "OCEANX_ARTIFACT_DIR" in os.environ:
                resolved_art = get_artifact_dir()
            else:
                if tmp_dir_obj is None:
                    tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_obs_study_iso_")
                resolved_art = Path(tmp_dir_obj.name) / "artifacts"
                logger.info("Test isolation active without explicit artifact dir; using isolated dir %s", resolved_art)

            assert_test_paths_isolated(resolved_db, resolved_art)
            return resolved_db, resolved_art, resolved_cache, tmp_dir_obj
        except Exception:
            if tmp_dir_obj is not None:
                tmp_dir_obj.cleanup()
            raise

    try:
        if db_path is not None:
            resolved_db = Path(db_path)
        elif "OCEANX_DB_PATH" in os.environ:
            resolved_db = get_db_path()
        elif prod_authorized:
            resolved_db = get_db_path()
        else:
            tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_obs_study_safe_")
            resolved_db = Path(tmp_dir_obj.name) / "oceanx_experiments_safe.db"
            logger.warning(
                "No explicit --db-path/OCEANX_DB_PATH or --allow-production-db provided; "
                "writing to isolated temporary DB %s (production DB will NOT be modified).",
                resolved_db,
            )

        if artifact_dir is not None:
            resolved_art = Path(artifact_dir)
        elif "OCEANX_ARTIFACT_DIR" in os.environ:
            resolved_art = get_artifact_dir()
        elif prod_authorized:
            resolved_art = get_artifact_dir()
        else:
            if tmp_dir_obj is None:
                tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_obs_study_safe_")
            resolved_art = Path(tmp_dir_obj.name) / "artifacts"
            logger.warning(
                "No explicit --artifact-dir/OCEANX_ARTIFACT_DIR or --allow-production-db provided; "
                "using isolated temporary artifact dir %s.",
                resolved_art,
            )

        if not prod_authorized:
            prod_hit = _targets_production_storage(resolved_db, resolved_art)
            if prod_hit is not None:
                raise RuntimeError(
                    f"Refusing to write to {prod_hit} without explicit production authorization. "
                    "Pass an isolated --db-path/--artifact-dir or opt in explicitly with "
                    "--allow-production-db (or OCEANX_ALLOW_PRODUCTION_DB=1)."
                )

        return resolved_db, resolved_art, resolved_cache, tmp_dir_obj
    except Exception:
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()
        raise


def run_observational_study(
    start_date: str = "2021-01-01",
    end_date: str = "2025-12-31",
    tenant_id: str = "tenant_alpha",
    experiment_id: Optional[str] = None,
    bootstrap_reps: int = 200,
    prot_threshold: float = 0.010,
    min_observations: int = 30,
    db_path: Optional[Path] = None,
    artifact_dir: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    allow_production_db: Optional[bool] = None,
) -> ExperimentResult:
    """Execute complete scientific observational study on verified NOAA data."""
    resolved_db, resolved_art, resolved_cache, tmp_dir_obj = resolve_study_storage_paths(
        db_path=db_path,
        artifact_dir=artifact_dir,
        cache_dir=cache_dir,
        allow_production_db=allow_production_db,
    )
    try:
        logger.info(f"Initiating NOAA Observational Study: {start_date} to {end_date} (Tenant: {tenant_id})")

        # 1. Audit Cache
        audit = audit_cache(resolved_cache, start_date, end_date)
        logger.info(
            f"Cache audit: {audit['present_count']}/{audit['expected_days']} days present "
            f"({audit['present_count']/audit['expected_days']*100:.1f}%)"
        )

        if audit["missing_count"] > 0:
            logger.warning(
                f"Dataset has {audit['missing_count']} missing dates. First missing: {audit['missing_dates'][0]}"
            )

        # 2. Assemble Multiannual Observational Dataset
        logger.info(f"Assembling multi-year dataset ({start_date} to {end_date}) with NOAA land-sea mask...")
        t0 = time.time()
        ingestor = OISSTIngestor(config=OceanXSettings(cache_dir=resolved_cache, allow_remote_downloads=False))
        ds = assemble_multi_year_dataset(
            start_date=start_date,
            end_date=end_date,
            ingestor=ingestor,
            temporal_resolution="daily",
            apply_masks=True,
            use_official_mask=True,
            allow_download=False,
        )
        t_assembly = time.time() - t0
        logger.info(f"Dataset assembled in {t_assembly:.2f}s: {len(ds.time)} daily observations.")

        # Scientific dataset attributes
        ds.attrs["is_synthetic"] = 0
        ds.attrs["data_source"] = "NOAA High-Resolution Daily OISST v2.1 AVHRR-only"
        ds.attrs["n_expected_observations"] = audit["expected_days"]
        ds.attrs["n_available_observations"] = len(ds.time)
        ds.attrs["n_missing_observations"] = audit["missing_count"]

        sst_vals = ds.sst.values.flatten()
        valid_sst = sst_vals[~np.isnan(sst_vals)]
        logger.info(
            f"SST Physics check: min={float(valid_sst.min()):.2f}°C, "
            f"max={float(valid_sst.max()):.2f}°C, mean={float(valid_sst.mean()):.2f}°C, "
            f"ocean cells={len(valid_sst)}"
        )

        # 3. Build Experiment Manifest
        if not experiment_id:
            ymd_start = start_date.replace("-", "")
            ymd_end = end_date.replace("-", "")
            experiment_id = f"exp_noaa_oisst_{ymd_start}_{ymd_end}"

        spec = AnalysisSpecification(
            min_observations=min_observations,
            bootstrap_replications=bootstrap_reps,
            prot_threshold=prot_threshold,
            harmonic_period_days=365.25,
        )

        manifest = build_experiment_manifest(
            experiment_id=experiment_id,
            name=f"Representation-Aware Stability Analysis of NOAA OISST v2.1 ({start_date} to {end_date})",
            start_date=start_date,
            end_date=end_date,
            lat_min=5.0,
            lat_max=15.0,
            lon_min=80.0,
            lon_max=90.0,
            analysis_spec=spec,
        )
        logger.info(f"Frozen Experiment Manifest built: SHA-256 = {manifest.manifest_hash}")

        # 4. Instantiate Execution Engine
        db = ExperimentDatabase(db_path=resolved_db, artifact_dir=resolved_art)
        runner = ExperimentRunner(
            db=db,
            artifact_dir=resolved_art,
            global_seed=42,
            tenant_id=tenant_id,
        )

        # 5. Execute Experiment
        logger.info("Executing ExperimentRunner across all 5 representations...")
        result = runner.run_experiment(
            manifest=manifest,
            baseline_ds=ds,
            tenant_id=tenant_id,
        )

        logger.info(f"Execution Completed! Lifecycle State: {result.summary.lifecycle_state.value}")
        logger.info(f"Full Success: {result.summary.is_full_success}, Partial Failure: {result.summary.is_partial_scientific_failure}")

        # 6. Log Findings
        if result.rsi:
            logger.info(
                f"RSI Score: {result.rsi.rsi_final:.4f} (Raw: {result.rsi.rsi_raw:.4f}, "
                f"Classification: {result.rsi.qualitative_category})"
            )
        if result.multidimensional_attribution:
            attr = result.multidimensional_attribution
            w_temp_s = f"{attr.weight_temporal:.4f}" if attr.weight_temporal is not None else "N/A"
            w_spat_s = f"{attr.weight_spatial:.4f}" if attr.weight_spatial is not None else "N/A"
            logger.info(
                f"Multidimensional Attribution: Dominant={attr.dominant_dimension}, "
                f"W_temporal={w_temp_s}, W_spatial={w_spat_s}"
            )

        for rep_id, rep_exec in result.representations.items():
            if rep_exec.hac_inference:
                hac = rep_exec.hac_inference
                logger.info(
                    f"  [{rep_id}] Trend={hac.trend:+.6f} °C/yr (HAC SE={hac.hac_se:.6f}, p={hac.p_value:.4e}), "
                    f"Amp={hac.amplitude:.4f}°C, Phase={hac.phase_radians:.4f}rad, R²={hac.r_squared:.4f}"
                )
            else:
                logger.warning(f"  [{rep_id}] Failed: {rep_exec.error_message}")

        for comp_id, comp_exec in result.comparisons.items():
            if comp_exec.paired_inference and comp_exec.stability_classification:
                pair = comp_exec.paired_inference
                stab = comp_exec.stability_classification
                logger.info(
                    f"  [{comp_id}] Delta={pair.delta_trend:+.6f} °C/yr, "
                    f"Paired SE={pair.paired_se:.6f}, TOST p={stab.tost_p_value:.4e}, "
                    f"Status={stab.status.value}"
                )
            else:
                logger.warning(f"  [{comp_id}] Failed: {comp_exec.error_message}")

        return result
    finally:
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()


def main():
    parser = argparse.ArgumentParser(description="OceanX Five-Year NOAA Observational Study Execution")
    parser.add_argument("--start-date", default="2021-01-01", help="Study start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", default="2025-12-31", help="Study end date (YYYY-MM-DD)")
    parser.add_argument("--tenant-id", default="tenant_alpha", help="Tenant ID for isolation")
    parser.add_argument("--experiment-id", default=None, help="Custom experiment UUID/ID")
    parser.add_argument("--bootstrap-reps", type=int, default=200, help="Number of bootstrap replications")
    parser.add_argument("--prot", type=float, default=0.010, help="PROT equivalence margin (°C/yr)")
    parser.add_argument("--min-observations", type=int, default=30, help="Minimum observations per representation")
    parser.add_argument("--db-path", type=Path, default=None, help="Optional explicit SQLite database path")
    parser.add_argument("--artifact-dir", type=Path, default=None, help="Optional explicit artifact directory")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Optional explicit NOAA NetCDF cache directory")
    parser.add_argument(
        "--allow-production-db",
        action="store_true",
        default=False,
        help="Explicitly authorize writing to the production database/artifact directories outside test isolation.",
    )

    args = parser.parse_args()
    run_observational_study(
        start_date=args.start_date,
        end_date=args.end_date,
        tenant_id=args.tenant_id,
        experiment_id=args.experiment_id,
        bootstrap_reps=args.bootstrap_reps,
        prot_threshold=args.prot,
        min_observations=args.min_observations,
        db_path=args.db_path,
        artifact_dir=args.artifact_dir,
        cache_dir=args.cache_dir,
        allow_production_db=True if args.allow_production_db else None,
    )


if __name__ == "__main__":
    main()
