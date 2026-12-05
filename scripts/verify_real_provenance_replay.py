#!/usr/bin/env python3
"""
OceanX V2 — Independent Provenance Replay & Determinism Verification.
Phase 6 (TASK-P6-03) Replay Engine.

Reconstructs an experiment solely from its stored provenance and database record,
re-executes with the recorded PRNG seed, and verifies:
1. RFC 8785 canonical manifest hash matches bit-for-bit.
2. Parameter estimates match within floating-point tolerance (< 1e-12).
3. TOST p-values, paired differences, and stability classifications match identically.
4. RSI score matches within floating-point tolerance (< 1e-12).
"""

import contextlib
import gc
import json
import logging
import math
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.config.settings import BoundingBox
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.orchestration.contracts import ExperimentManifestModel
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.provenance import verify_scientific_provenance_identity
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import verify_stored_manifest

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("oceanx.provenance.replay")


def _clone_db_readonly(src_db: Path, dst_db: Path) -> None:
    """Snapshot an existing SQLite DB using immutable read-only mode so zero bytes or WAL sidecars touch source."""
    if not src_db.exists():
        raise FileNotFoundError(f"Source database not found: {src_db}")
    src_uri = src_db.resolve().as_uri() + "?mode=ro&immutable=1"
    with contextlib.closing(sqlite3.connect(src_uri, uri=True)) as src_conn, contextlib.closing(
        sqlite3.connect(str(dst_db))
    ) as dst_conn:
        src_conn.backup(dst_conn)


def replay_experiment(
    experiment_id: str = "exp_noaa_oisst_20210101_20251231",
    tenant_id: str = "tenant_alpha",
    orig_db_path: Path = Path("data/oceanx_experiments.db"),
    orig_art_dir: Path = Path("data/artifacts"),
    replay_db_path: Path | None = None,
    replay_art_dir: Path | None = None,
):
    logger.info(f"Replaying experiment '{experiment_id}' from recorded provenance (strictly isolated)...")

    tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_prov_replay_", ignore_cleanup_errors=True)
    orig_db = None
    replay_db = None
    orch_orig = None
    try:
        tmp_root = Path(tmp_dir_obj.name)
        readonly_orig_db = tmp_root / "orig_readonly_snapshot.db"
        readonly_orig_art = tmp_root / "orig_readonly_artifacts"
        _clone_db_readonly(Path(orig_db_path), readonly_orig_db)
        src_exp_art = Path(orig_art_dir) / tenant_id / experiment_id
        if src_exp_art.exists():
            shutil.copytree(src_exp_art, readonly_orig_art / tenant_id / experiment_id, dirs_exist_ok=True)
        else:
            readonly_orig_art.mkdir(parents=True, exist_ok=True)

        effective_replay_db = Path(replay_db_path) if replay_db_path is not None else (tmp_root / "replay_experiments.db")
        effective_replay_art = Path(replay_art_dir) if replay_art_dir is not None else (tmp_root / "artifacts_replay")

        # 1. Load original experiment record from read-only snapshot (never mutating production DB)
        orig_db = ExperimentDatabase(db_path=readonly_orig_db, artifact_dir=readonly_orig_art)
        orig_summary = orig_db.get_experiment_summary(experiment_id, tenant_id=tenant_id)
        if not orig_summary:
            raise ValueError(f"Experiment '{experiment_id}' not found in {orig_db_path}")

        orig_manifest_json = orig_summary["manifest_json"]
        orig_expected_hash = str(orig_summary["manifest_hash"])
        orig_seed = orig_summary.get("global_seed", 42)

        logger.info(f"Original Manifest Hash: {orig_expected_hash}")
        logger.info(f"Original Global Seed: {orig_seed}")

        # Verify persisted manifest using the exact shared strict RFC 8785 verification path
        verification = verify_stored_manifest(orig_manifest_json, expected_hash=orig_expected_hash)
        if not verification.is_valid or verification.parsed_manifest is None:
            raise AssertionError(
                f"Manifest verification failed ({verification.error_message or 'canonical hash mismatch'})"
            )
        reconstructed_manifest = verification.parsed_manifest
        orig_manifest = reconstructed_manifest
        logger.info(
            "[VERIFIED] Manifest strictly parsed (profile=%s) and verified with bit-for-bit RFC 8785 agreement (%s).",
            verification.profile_id,
            verification.computed_hash,
        )

        # 2. Retrieve original results via OrchestrationService on isolated snapshot
        from oceanx.api.services.orchestration_service import OrchestrationService
        orch_orig = OrchestrationService(db_path=readonly_orig_db, artifact_dir=readonly_orig_art)
        orig_results = orch_orig.get_experiment_results(experiment_id, tenant_id=tenant_id)

        # 2b. Validate manifest bounding box across all representations and persisted summary
        rep0_raw_bbox = orig_manifest.representations["REP_0"].representation.bounding_box
        required_bbox_keys = ("lat_min", "lat_max", "lon_min", "lon_max")
        for k in required_bbox_keys:
            if k not in rep0_raw_bbox:
                raise AssertionError(f"Manifest REP_0 bounding_box missing required key '{k}'.")
        rep0_bbox = {k: float(rep0_raw_bbox[k]) for k in required_bbox_keys}
        if not all(math.isfinite(v) for v in rep0_bbox.values()):
            raise AssertionError(f"Manifest REP_0 bounding_box contains non-finite coordinate: {rep0_bbox}")
        if not (-90.0 <= rep0_bbox["lat_min"] < rep0_bbox["lat_max"] <= 90.0):
            raise AssertionError(f"Manifest REP_0 bounding_box invalid latitude bounds: {rep0_bbox}")
        if not (-180.0 <= rep0_bbox["lon_min"] < rep0_bbox["lon_max"] <= 360.0):
            raise AssertionError(f"Manifest REP_0 bounding_box invalid longitude bounds: {rep0_bbox}")

        for rep_id, rep_cfg in orig_manifest.representations.items():
            rep_bbox_raw = rep_cfg.representation.bounding_box
            if set(required_bbox_keys) - set(rep_bbox_raw.keys()):
                raise AssertionError(f"Manifest {rep_id} bounding_box missing required keys: {rep_bbox_raw}")
            rep_bbox = {k: float(rep_bbox_raw[k]) for k in required_bbox_keys}
            if rep_bbox != rep0_bbox:
                raise AssertionError(f"[{rep_id}] Manifest bounding_box mismatch against REP_0: {rep_bbox} != {rep0_bbox}")

        if orig_results.summary.bounding_box is not None:
            orig_summary_bbox = {k: float(orig_results.summary.bounding_box[k]) for k in required_bbox_keys if k in orig_results.summary.bounding_box}
            if orig_summary_bbox != rep0_bbox:
                raise AssertionError(
                    f"Original summary bounding_box mismatch against manifest REP_0: {orig_summary_bbox} != {rep0_bbox}"
                )

        bbox_model = BoundingBox(**rep0_bbox)

        # 3. Assemble identical real NOAA observational dataset using exact manifest bounding box
        start_date = orig_manifest.representations["REP_0"].representation.study_period["start_date"]
        end_date = orig_manifest.representations["REP_0"].representation.study_period["end_date"]
        logger.info(
            "Assembling identical observational dataset for %s to %s (bbox=%s)...",
            start_date,
            end_date,
            rep0_bbox,
        )
        ds = assemble_multi_year_dataset(
            start_date=start_date,
            end_date=end_date,
            temporal_resolution="daily",
            apply_masks=True,
            use_official_mask=True,
            spatial_domain=bbox_model,
            allow_download=False,
        )
        # Dataset assembly owns the evidence regime: real NOAA assembly already
        # declares is_synthetic=0, while an injected synthetic fixture must stay
        # synthetic. Relabelling it as empirical would falsify source provenance
        # and make the scientific provenance hash legitimately diverge on replay.

        if "lat" in ds.coords and "lon" in ds.coords:
            ds_lat_min = float(ds.coords["lat"].min())
            ds_lat_max = float(ds.coords["lat"].max())
            ds_lon_min = float(ds.coords["lon"].min())
            ds_lon_max = float(ds.coords["lon"].max())
            assert ds_lat_min >= rep0_bbox["lat_min"] - 1e-6 and ds_lat_max <= rep0_bbox["lat_max"] + 1e-6, (
                f"Dataset latitudes [{ds_lat_min}, {ds_lat_max}] fall outside manifest bounding_box {rep0_bbox}."
            )
            assert ds_lon_min >= rep0_bbox["lon_min"] - 1e-6 and ds_lon_max <= rep0_bbox["lon_max"] + 1e-6, (
                f"Dataset longitudes [{ds_lon_min}, {ds_lon_max}] fall outside manifest bounding_box {rep0_bbox}."
            )

        # 4. Clean replay execution in isolated temp database and artifact directory
        replay_db = ExperimentDatabase(db_path=effective_replay_db, artifact_dir=effective_replay_art)
        replay_runner = ExperimentRunner(
            db=replay_db,
            artifact_dir=effective_replay_art,
            global_seed=orig_seed,
            tenant_id=tenant_id,
        )

        t0 = time.time()
        replay_result = replay_runner.run_experiment(
            manifest=reconstructed_manifest,
            baseline_ds=ds,
            tenant_id=tenant_id,
        )
        t_replay = time.time() - t0
        logger.info(f"Replay execution completed in {t_replay:.2f}s! Status: {replay_result.summary.lifecycle_state.value}")

        replay_summary = replay_db.get_experiment_summary(orig_manifest.experiment_id, tenant_id=tenant_id)
        if replay_summary and replay_summary.get("manifest_json"):
            replay_ver = verify_stored_manifest(replay_summary["manifest_json"])
            if replay_ver.parsed_manifest is not None:
                replay_rep0_bbox = {
                    k: float(replay_ver.parsed_manifest.representations["REP_0"].representation.bounding_box[k])
                    for k in required_bbox_keys
                }
                assert replay_rep0_bbox == rep0_bbox, (
                    f"Replayed manifest REP_0 bounding_box mismatch: {replay_rep0_bbox} != {rep0_bbox}"
                )

        # 5. Numerical and Categorical Verification
        logger.info("Evaluating bitwise & numerical reproducibility (< 1e-12 tolerance):")
        for rep_id in sorted(orig_manifest.representations.keys()):
            rep_orig = orig_results.representations[rep_id]
            rep_rep = replay_result.representations[rep_id]

            trend_orig = rep_orig.regional_trend
            trend_rep = rep_rep.hac_inference.trend
            trend_diff = abs(trend_orig - trend_rep)

            se_orig = rep_orig.hac_se
            se_rep = rep_rep.hac_inference.hac_se
            se_diff = abs(se_orig - se_rep)

            amp_orig = rep_orig.seasonal_amplitude
            amp_rep = rep_rep.hac_inference.amplitude
            amp_diff = abs(amp_orig - amp_rep)

            logger.info(
                f"  [{rep_id}] Trend diff: {trend_diff:.2e}, SE diff: {se_diff:.2e}, Amp diff: {amp_diff:.2e}"
            )
            assert trend_diff < 1e-12, f"[{rep_id}] Trend difference {trend_diff} exceeded 1e-12!"
            assert se_diff < 1e-12, f"[{rep_id}] SE difference {se_diff} exceeded 1e-12!"
            assert amp_diff < 1e-12, f"[{rep_id}] Amp difference {amp_diff} exceeded 1e-12!"

        logger.info("Evaluating comparisons, TOST equivalence, effective SE, SE method & stability classifications:")
        for comp_id in sorted(orig_results.comparisons.keys()):
            comp_orig = orig_results.comparisons[comp_id]
            comp_rep = replay_result.comparisons[comp_id]

            delta_diff = abs(comp_orig.delta_trend - comp_rep.paired_inference.delta_trend)
            tost_orig_p = comp_orig.tost_result.tost_p_value if comp_orig.tost_result else None
            tost_rep_p = comp_rep.stability_classification.tost_p_value if comp_rep.stability_classification else None
            p_diff = abs(tost_orig_p - tost_rep_p) if (tost_orig_p is not None and tost_rep_p is not None) else 0.0

            if (
                comp_orig.effective_se is not None
                and comp_orig.tost_result is not None
                and comp_orig.tost_result.se is not None
            ):
                orig_eff = float(comp_orig.effective_se)
                orig_tost_se = float(comp_orig.tost_result.se)
                assert math.isfinite(orig_eff) and math.isfinite(orig_tost_se), (
                    f"[{comp_id}] Non-finite original effective_se metadata: "
                    f"effective_se={comp_orig.effective_se}, tost_se={comp_orig.tost_result.se}"
                )
                assert abs(orig_eff - orig_tost_se) < 1e-12, (
                    f"[{comp_id}] Contradictory original effective_se ({orig_eff}) vs tost_result.se ({orig_tost_se})!"
                )

            eff_se_orig = (
                float(comp_orig.effective_se)
                if comp_orig.effective_se is not None
                else (float(comp_orig.tost_result.se) if (comp_orig.tost_result and comp_orig.tost_result.se is not None) else None)
            )
            tost_rep_obj = comp_rep.stability_classification.tost_result if comp_rep.stability_classification else None
            eff_se_rep = (
                float(tost_rep_obj.se)
                if (tost_rep_obj is not None and tost_rep_obj.se is not None and math.isfinite(float(tost_rep_obj.se)))
                else None
            )
            assert (eff_se_orig is None) == (eff_se_rep is None), (
                f"[{comp_id}] effective_se presence mismatch: orig={eff_se_orig}, replay={eff_se_rep}"
            )
            eff_se_diff = abs(eff_se_orig - eff_se_rep) if (eff_se_orig is not None and eff_se_rep is not None) else 0.0

            status_orig = comp_orig.stability_status
            status_rep = comp_rep.stability_classification.status.value

            if status_rep != "INVALID" or status_orig in ("STABLE", "UNSTABLE", "DIRECTIONAL_REVERSAL", "INCONCLUSIVE"):
                assert eff_se_orig is not None and math.isfinite(eff_se_orig), (
                    f"[{comp_id}] Missing or non-finite original effective_se for valid comparison."
                )
                assert eff_se_rep is not None and math.isfinite(eff_se_rep), (
                    f"[{comp_id}] Missing or non-finite replay effective_se for valid comparison."
                )

            orig_method_candidates = [
                m.strip()
                for m in (
                    comp_orig.se_method,
                    comp_orig.tost_result.se_method if comp_orig.tost_result else None,
                    comp_orig.uncertainty_method_selected,
                )
                if isinstance(m, str) and m.strip()
            ]
            assert orig_method_candidates, f"[{comp_id}] Missing se_method metadata on original comparison."
            assert len(set(orig_method_candidates)) == 1, (
                f"[{comp_id}] Contradictory se_method metadata on original comparison: {orig_method_candidates}"
            )
            se_method_orig = orig_method_candidates[0]

            rep_method_candidates = [
                m.strip()
                for m in (
                    tost_rep_obj.se_method if tost_rep_obj is not None else None,
                    comp_rep.stability_classification.uncertainty_method_selected if comp_rep.stability_classification else None,
                    comp_rep.uncertainty_method_selected,
                )
                if isinstance(m, str) and m.strip()
            ]
            assert rep_method_candidates, f"[{comp_id}] Missing se_method metadata on replay comparison."
            assert len(set(rep_method_candidates)) == 1, (
                f"[{comp_id}] Contradictory se_method metadata on replay comparison: {rep_method_candidates}"
            )
            se_method_rep = rep_method_candidates[0]
            assert se_method_orig == se_method_rep, (
                f"[{comp_id}] se_method mismatch: orig={se_method_orig!r} != replay={se_method_rep!r}"
            )

            base_cfg = orig_manifest.representations.get(comp_orig.baseline_id)
            alt_cfg = orig_manifest.representations.get(comp_orig.alternative_id)
            assert base_cfg is not None and alt_cfg is not None, (
                f"[{comp_id}] Authoritative manifest missing baseline/alternative representation definitions."
            )
            spec_se_choice = getattr(orig_manifest.analysis_specification, "se_choice", "auto") or "auto"
            is_cross_cadence = (
                base_cfg.representation.temporal_resolution != alt_cfg.representation.temporal_resolution
            )
            if spec_se_choice == "auto":
                expected_se_method = "independent" if is_cross_cadence else "paired"
            elif spec_se_choice in ("paired", "independent", "upper_bound"):
                expected_se_method = spec_se_choice
            else:
                expected_se_method = (
                    "method_b"
                    if (comp_rep.method_b_evaluation is not None and comp_rep.method_b_evaluation.is_permitted)
                    else "independent"
                )
            assert se_method_orig == expected_se_method and se_method_rep == expected_se_method, (
                f"[{comp_id}] se_method violates manifest expectation '{expected_se_method}': "
                f"orig={se_method_orig!r}, replay={se_method_rep!r}"
            )

            logger.info(
                f"  [{comp_id}] Delta diff: {delta_diff:.2e}, Eff SE diff: {eff_se_diff:.2e} ({se_method_orig}), "
                f"TOST p diff: {p_diff:.2e}, Orig Status={status_orig}, Replay Status={status_rep}"
            )
            assert delta_diff < 1e-12, f"[{comp_id}] Delta trend difference {delta_diff} exceeded 1e-12!"
            assert eff_se_diff < 1e-12, f"[{comp_id}] Effective SE difference {eff_se_diff} exceeded 1e-12!"
            assert p_diff < 1e-12, f"[{comp_id}] TOST p-value difference {p_diff} exceeded 1e-12!"
            assert status_orig == status_rep, f"[{comp_id}] Stability status mismatch: {status_orig} != {status_rep}"

        # Verify RSI & Attribution weights
        rsi_diff = abs(orig_results.rsi.rsi_final - replay_result.rsi.rsi_final)
        logger.info(f"RSI Score Diff: {rsi_diff:.2e} (Orig: {orig_results.rsi.rsi_final:.4f}, Replay: {replay_result.rsi.rsi_final:.4f})")
        assert rsi_diff < 1e-12, f"RSI difference {rsi_diff} exceeded 1e-12!"
        if orig_results.multidimensional_attribution and replay_result.multidimensional_attribution:
            orig_attr = orig_results.multidimensional_attribution
            rep_attr = replay_result.multidimensional_attribution
            assert abs(orig_attr.weight_temporal - rep_attr.weight_temporal) < 1e-12
            assert abs(orig_attr.weight_spatial - rep_attr.weight_spatial) < 1e-12

        # Results and provenance are separate retrieval operations: the API result
        # model is a presentational projection and intentionally does not embed the
        # provenance record. Fetch the persisted master record through the
        # tenant-scoped service method so the scientific/execution hashes survive.
        orig_prov = orch_orig.get_experiment_provenance(experiment_id, tenant_id=tenant_id)
        replay_prov = replay_result.provenance
        if orig_prov is not None and replay_prov is not None:
            scientific_verified, scientific_reason = verify_scientific_provenance_identity(
                orig_prov,
                replay_prov,
            )
            if scientific_verified is False:
                raise AssertionError(scientific_reason or "Scientific provenance replay mismatch.")
            if scientific_verified is True:
                logger.info(
                    "[VERIFIED] Scientific provenance identity matches replay (%s).",
                    replay_prov.scientific_provenance_sha256,
                )
            else:
                logger.warning("[NOT COMPARABLE] %s", scientific_reason)

        logger.info("ALL REPLAY FIDELITY CHECKS PASSED WITH ZERO TOLERANCE VIOLATIONS (< 1e-12).")
        return True
    finally:
        orig_db = None
        replay_db = None
        orch_orig = None
        gc.collect()
        tmp_dir_obj.cleanup()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="OceanX Provenance Replay Verifier")
    parser.add_argument("--experiment-id", default="exp_noaa_oisst_20210101_20251231", help="Experiment ID to replay")
    parser.add_argument("--tenant-id", default="tenant_alpha", help="Tenant ID")
    args = parser.parse_args()
    replay_experiment(experiment_id=args.experiment_id, tenant_id=args.tenant_id)
