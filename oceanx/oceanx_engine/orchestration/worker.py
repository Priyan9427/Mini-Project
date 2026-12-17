"""
Windows spawn-safe process worker module for OceanX experiment execution and replay.

All worker entry points and payloads are pure top-level symbols using plain
JSON/primitive arguments so `concurrent.futures.ProcessPoolExecutor` works
deterministically across Windows `spawn` and POSIX `fork` platforms without
sharing database connections or non-picklable service state.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import time
from typing import Any, Callable, Dict, Optional, Tuple, Union
import uuid

from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.config.settings import BoundingBox, OceanXSettings, get_cache_dir, settings
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.contracts import (
    SUPPORTED_MANIFEST_VERSIONS,
    ExperimentManifestModel,
    ExperimentResult,
    LifecycleState,
    ManifestProfileSpec,
    ManifestValidationError,
    classify_manifest_profile,
    parse_stored_manifest_strict,
)
from oceanx.oceanx_engine.orchestration.lifecycle import LifecycleEvent
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ManifestVerificationResult:
    """Result of strict stored-manifest parsing and canonical RFC 8785 verification."""
    is_valid: bool
    expected_hash: str
    computed_hash: str = ""
    profile_id: Optional[str] = None
    manifest_version: Optional[str] = None
    error_message: Optional[str] = None
    parsed_manifest: Optional[ExperimentManifestModel] = None


def _resolve_manifest_profile(
    manifest: ExperimentManifestModel,
    profile: Optional[Union[str, ManifestProfileSpec]] = None,
) -> Union[str, ManifestProfileSpec]:
    """Resolve explicit or strictly verified compatibility profile for `manifest`."""
    if not isinstance(manifest.manifest_version, str) or (
        manifest.manifest_version not in SUPPORTED_MANIFEST_VERSIONS
    ):
        raise ManifestValidationError(f"Unsupported manifest_version '{manifest.manifest_version}'.")
    if profile is not None:
        return profile
    recorded_profile_id = manifest.get_verified_profile_id()
    if recorded_profile_id is not None:
        return recorded_profile_id
    return classify_manifest_profile(
        manifest.manifest_version,
        manifest.analysis_specification.model_fields_set,
    )


def compute_manifest_canonical_hash(
    manifest: ExperimentManifestModel,
    *,
    profile: Optional[Union[str, ManifestProfileSpec]] = None,
) -> str:
    """Compute RFC 8785 canonical SHA-256 hash of a manifest excluding `manifest_hash`."""
    resolved_profile = _resolve_manifest_profile(manifest, profile=profile)
    payload: Dict[str, Any] = {
        "manifest_version": manifest.manifest_version,
        "experiment_id": manifest.experiment_id,
        "name": manifest.name,
        "created_at_utc": manifest.created_at_utc,
        "representations": {k: v.to_canonical_manifest_dict() for k, v in manifest.representations.items()},
        "analysis_specification": manifest.analysis_specification.to_canonical_manifest_dict(profile=resolved_profile),
        "comparisons": [c.model_dump() for c in manifest.comparisons],
    }
    if manifest.description is not None:
        payload["description"] = manifest.description
    if manifest.research_question is not None:
        payload["research_question"] = manifest.research_question
    return compute_canonical_sha256(payload)


def verify_manifest_canonical_hash(
    manifest: ExperimentManifestModel,
    expected_hash: Optional[str] = None,
    *,
    profile: Optional[Union[str, ManifestProfileSpec]] = None,
) -> Tuple[bool, str, str]:
    """
    Verify RFC 8785 canonical hash integrity of an ExperimentManifestModel.
    Returns `(is_valid, expected, computed)`. Fails closed on any validation or version error.
    """
    exp_val = str(expected_hash or manifest.manifest_hash)
    try:
        computed = compute_manifest_canonical_hash(manifest, profile=profile)
    except (ManifestValidationError, ValueError, TypeError):
        return False, exp_val, ""
    is_valid = (computed == manifest.manifest_hash) and (computed == exp_val)
    return is_valid, exp_val, computed


def verify_stored_manifest(
    raw_json: str,
    expected_hash: Optional[str] = None,
) -> ManifestVerificationResult:
    """
    Authoritative shared verification entrypoint for persisted manifest JSON across
    API replay, spawned worker replay, and standalone provenance verification.

    Enforces strict raw JSON checks (duplicate keys, unexpected fields, invalid types,
    unsupported manifest_version, partial field profiles), identifies the compatibility
    profile before Pydantic conversion, validates omitted historical defaults, and
    verifies bit-for-bit RFC 8785 SHA-256 parity.
    """
    exp_hint = str(expected_hash or "")
    try:
        parsed = parse_stored_manifest_strict(raw_json)
    except (ManifestValidationError, ValueError, TypeError) as exc:
        return ManifestVerificationResult(
            is_valid=False,
            expected_hash=exp_hint,
            computed_hash="",
            profile_id=None,
            manifest_version=None,
            error_message=f"Manifest validation failed: {exc}",
            parsed_manifest=None,
        )

    manifest = parsed.manifest
    resolved_expected = str(expected_hash) if expected_hash is not None else str(manifest.manifest_hash)
    try:
        computed = compute_manifest_canonical_hash(manifest, profile=parsed.profile)
    except (ManifestValidationError, ValueError, TypeError) as exc:
        return ManifestVerificationResult(
            is_valid=False,
            expected_hash=resolved_expected,
            computed_hash="",
            profile_id=parsed.profile.profile_id,
            manifest_version=manifest.manifest_version,
            error_message=f"Canonical manifest serialization failed: {exc}",
            parsed_manifest=None,
        )

    is_valid = (computed == manifest.manifest_hash) and (computed == resolved_expected)
    if not is_valid:
        return ManifestVerificationResult(
            is_valid=False,
            expected_hash=resolved_expected,
            computed_hash=computed,
            profile_id=parsed.profile.profile_id,
            manifest_version=manifest.manifest_version,
            error_message=(
                f"Canonical manifest hash mismatch: stored='{resolved_expected}', "
                f"computed='{computed}'."
            ),
            parsed_manifest=None,
        )

    return ManifestVerificationResult(
        is_valid=True,
        expected_hash=resolved_expected,
        computed_hash=computed,
        profile_id=parsed.profile.profile_id,
        manifest_version=manifest.manifest_version,
        error_message=None,
        parsed_manifest=manifest,
    )


def build_baseline_dataset_for_manifest(
    manifest: ExperimentManifestModel,
    use_fast_synthetic: bool = False,
    cache_dir: Optional[Path] = None,
    allow_remote_downloads: Optional[bool] = None,
    assemble_fn: Callable[..., Any] = assemble_multi_year_dataset,
    synthetic_fn: Callable[..., Any] = create_synthetic_oisst_dataset,
) -> Any:
    """Assemble either the explicit synthetic benchmark dataset or NOAA OISST observational dataset."""
    rep0_meta = manifest.representations["REP_0"].representation
    start_date_str = rep0_meta.study_period["start_date"]
    end_date_str = rep0_meta.study_period["end_date"]
    d_start = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    d_end = datetime.strptime(end_date_str, "%Y-%m-%d").date()

    if d_start > d_end:
        raise ValueError(f"Requested start_date ({start_date_str}) cannot be after end_date ({end_date_str}).")

    lat_min = float(rep0_meta.bounding_box.get("lat_min", settings.bbox.lat_min))
    lat_max = float(rep0_meta.bounding_box.get("lat_max", settings.bbox.lat_max))
    lon_min = float(rep0_meta.bounding_box.get("lon_min", settings.bbox.lon_min))
    lon_max = float(rep0_meta.bounding_box.get("lon_max", settings.bbox.lon_max))

    if use_fast_synthetic:
        num_days = (d_end - d_start).days + 1
        baseline_ds = synthetic_fn(
            start_date=start_date_str,
            num_days=num_days,
            lat_range=(lat_min + 0.125, lat_max - 0.125),
            lon_range=(lon_min + 0.125, lon_max - 0.125),
        )
        baseline_ds.attrs["is_synthetic"] = 1
        baseline_ds.attrs["data_source"] = "Synthetic Benchmark (Deterministic Model)"
        baseline_ds.attrs["n_expected_observations"] = num_days
        baseline_ds.attrs["n_available_observations"] = len(baseline_ds.time)
        baseline_ds.attrs["n_missing_observations"] = 0
        return baseline_ds

    bbox = BoundingBox(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)
    resolved_cache = Path(cache_dir) if cache_dir is not None else get_cache_dir()
    allow_dl = settings.allow_remote_downloads if allow_remote_downloads is None else bool(allow_remote_downloads)
    cfg = OceanXSettings(cache_dir=resolved_cache, allow_remote_downloads=allow_dl)
    ingestor = OISSTIngestor(config=cfg)
    baseline_ds = assemble_fn(
        start_date=start_date_str,
        end_date=end_date_str,
        ingestor=ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        spatial_domain=bbox,
        allow_download=allow_dl,
    )
    baseline_ds.attrs["is_synthetic"] = 0
    baseline_ds.attrs["data_source"] = "NOAA High-Resolution Daily OISST v2.1 AVHRR-only"
    if "n_expected_observations" not in baseline_ds.attrs:
        expected_days = (d_end - d_start).days + 1
        baseline_ds.attrs["n_expected_observations"] = expected_days
        baseline_ds.attrs["n_available_observations"] = len(baseline_ds.time)
        baseline_ds.attrs["n_missing_observations"] = 0
    return baseline_ds


def execute_experiment_job(
    db: ExperimentDatabase,
    exp_id: str,
    manifest: ExperimentManifestModel,
    global_seed: int,
    use_fast_synthetic: bool = False,
    tenant_id: str = "default_tenant",
    cancel_check: Optional[Callable[[], bool]] = None,
    cache_dir: Optional[Path] = None,
    allow_remote_downloads: Optional[bool] = None,
    assemble_fn: Callable[..., Any] = assemble_multi_year_dataset,
    synthetic_fn: Callable[..., Any] = create_synthetic_oisst_dataset,
    runner_cls: Any = ExperimentRunner,
    enforce_claim: bool = True,
) -> Optional[ExperimentResult]:
    """
    Execute an experiment pipeline deterministically against `db`.
    Shared between process-pool workers and direct in-process test callers.
    """
    t_start = time.perf_counter()
    worker_pid = os.getpid()
    valid_tenant = db._validate_tenant_id(tenant_id)

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT tenant_id, status FROM experiments WHERE experiment_id = ?;", (exp_id,))
            existing_row = cursor.fetchone()
            if existing_row is None:
                conn.execute(
                    """
                    INSERT INTO experiments (
                        experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
                        is_partial_scientific_failure, created_at_utc, global_seed, manifest_json
                    ) VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?);
                    """,
                    (
                        exp_id,
                        valid_tenant,
                        manifest.name,
                        manifest.manifest_hash,
                        LifecycleState.QUEUED.value,
                        manifest.created_at_utc,
                        global_seed,
                        manifest.model_dump_json(),
                    ),
                )
                conn.commit()
            elif existing_row["tenant_id"] != valid_tenant:
                raise PermissionError(
                    f"Worker execution unauthorized: experiment '{exp_id}' belongs to a different tenant."
                )

        if enforce_claim:
            claimed = db.claim_experiment_for_execution(exp_id, valid_tenant, worker_pid=worker_pid)
            if not claimed:
                logger.warning(f"Duplicate or non-queued execution skipped for experiment {exp_id}.")
                return None
        else:
            now_utc = datetime.now(timezone.utc).isoformat()
            run_event = LifecycleEvent(
                event_id=f"evt_{uuid.uuid4().hex[:12]}",
                experiment_id=exp_id,
                timestamp_utc=now_utc,
                previous_state=LifecycleState.QUEUED,
                new_state=LifecycleState.RUNNING,
                event_type="WORKER_STARTED",
                diagnostic_info={
                    "use_fast_synthetic": use_fast_synthetic,
                    "worker_pid": worker_pid,
                },
            )
            db.record_lifecycle_event(exp_id, run_event)
            with db.get_connection() as conn:
                conn.execute(
                    "UPDATE experiments SET started_at_utc = COALESCE(started_at_utc, ?) WHERE experiment_id = ?;",
                    (now_utc, exp_id),
                )
                conn.commit()

        baseline_ds = build_baseline_dataset_for_manifest(
            manifest=manifest,
            use_fast_synthetic=use_fast_synthetic,
            cache_dir=cache_dir,
            allow_remote_downloads=allow_remote_downloads,
            assemble_fn=assemble_fn,
            synthetic_fn=synthetic_fn,
        )
        db.record_stage_progress(
            exp_id,
            "STAGE_DATASET_VALIDATED",
            {
                "stage": "DATASET_VALIDATION",
                "message": "Baseline dataset validated and ready for representation analysis.",
                "n_timesteps": int(len(baseline_ds.time)) if hasattr(baseline_ds, "time") else None,
            },
        )

        effective_cancel = cancel_check or (lambda: db.is_cancellation_requested(exp_id, valid_tenant))
        runner = runner_cls(
            db=db,
            artifact_dir=db.artifact_dir,
            global_seed=global_seed,
            tenant_id=valid_tenant,
        )
        res = runner.run_experiment(
            manifest=manifest,
            baseline_ds=baseline_ds,
            cancel_check=effective_cancel,
            tenant_id=valid_tenant,
        )
        return res

    except Exception as e:
        t_end = time.perf_counter()
        duration_s = round(t_end - t_start, 3)
        now_utc = datetime.now(timezone.utc).isoformat()
        logger.exception(f"Fatal error in worker execution for {exp_id}: {e}")
        try:
            db.record_terminal_failure(
                experiment_id=exp_id,
                tenant_id=valid_tenant,
                error_message=str(e),
                now_utc=now_utc,
                event_type="EXPERIMENT_FAILED",
                diagnostic_info={"error": str(e), "error_type": type(e).__name__, "worker_pid": worker_pid},
                duration_seconds=duration_s,
            )
        except Exception as db_exc:
            logger.error(f"Failed recording failure status for {exp_id}: {db_exc}")
        raise


def run_experiment_process_worker(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Top-level Windows-spawn-safe worker executed inside ProcessPoolExecutor.
    Constructs isolated SQLite WAL connections inside the child process.
    """
    exp_id = str(payload["exp_id"])
    tenant_id = str(payload["tenant_id"])
    global_seed = int(payload["global_seed"])
    use_fast_synthetic = bool(payload.get("use_fast_synthetic", False))
    db_path = Path(payload["db_path"])
    artifact_dir = Path(payload["artifact_dir"])
    if payload.get("enforce_test_isolation"):
        os.environ["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    os.environ["OCEANX_DB_PATH"] = str(db_path)
    os.environ["OCEANX_ARTIFACT_DIR"] = str(artifact_dir)
    cache_dir = Path(payload["cache_dir"]) if payload.get("cache_dir") else None
    allow_remote_downloads = payload.get("allow_remote_downloads")
    manifest = ExperimentManifestModel.model_validate_json(payload["manifest_json"])

    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)

    res = execute_experiment_job(
        db=db,
        exp_id=exp_id,
        manifest=manifest,
        global_seed=global_seed,
        use_fast_synthetic=use_fast_synthetic,
        tenant_id=tenant_id,
        cancel_check=lambda: db.is_cancellation_requested(exp_id, tenant_id),
        cache_dir=cache_dir,
        allow_remote_downloads=allow_remote_downloads,
        enforce_claim=True,
    )
    if res is None:
        return {
            "experiment_id": exp_id,
            "tenant_id": tenant_id,
            "status": "SKIPPED_DUPLICATE",
            "worker_pid": os.getpid(),
        }

    return {
        "experiment_id": exp_id,
        "tenant_id": tenant_id,
        "status": res.summary.lifecycle_state.value,
        "is_full_success": res.summary.is_full_success,
        "is_partial_scientific_failure": res.summary.is_partial_scientific_failure,
        "worker_pid": os.getpid(),
    }


def run_replay_process_worker(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Top-level Windows-spawn-safe worker for full scientific replay verification.
    Re-executes the stored manifest inside an isolated replay workspace so original
    database records and artifacts remain immutable.
    """
    t0 = time.perf_counter()
    raw_manifest_json = payload.get("manifest_json", "")
    expected_hash = str(payload["expected_manifest_hash"])
    tenant_id = str(payload["tenant_id"])
    global_seed = int(payload["global_seed"])
    use_fast_synthetic = bool(payload.get("use_fast_synthetic", False))
    replay_db_path = Path(payload["replay_db_path"])
    replay_artifact_dir = Path(payload["replay_artifact_dir"])
    if payload.get("enforce_test_isolation"):
        os.environ["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    os.environ["OCEANX_DB_PATH"] = str(replay_db_path)
    os.environ["OCEANX_ARTIFACT_DIR"] = str(replay_artifact_dir)
    cache_dir = Path(payload["cache_dir"]) if payload.get("cache_dir") else None
    allow_remote_downloads = payload.get("allow_remote_downloads")

    verification = verify_stored_manifest(raw_manifest_json, expected_hash=expected_hash)
    if not verification.is_valid or verification.parsed_manifest is None:
        return {
            "replay_status": "FAILED",
            "manifest_hash_verified": False,
            "expected_manifest_hash": expected_hash,
            "computed_manifest_hash": verification.computed_hash or None,
            "error_message": verification.error_message or "Manifest canonical SHA-256 verification failed.",
            "worker_pid": os.getpid(),
            "duration_seconds": round(time.perf_counter() - t0, 4),
        }
    manifest = verification.parsed_manifest
    computed_hash = verification.computed_hash

    replay_db = ExperimentDatabase(db_path=replay_db_path, artifact_dir=replay_artifact_dir)
    baseline_ds = build_baseline_dataset_for_manifest(
        manifest=manifest,
        use_fast_synthetic=use_fast_synthetic,
        cache_dir=cache_dir,
        allow_remote_downloads=allow_remote_downloads,
    )
    runner = ExperimentRunner(
        db=replay_db,
        artifact_dir=replay_artifact_dir,
        global_seed=global_seed,
        tenant_id=tenant_id,
    )
    res = runner.run_experiment(
        manifest=manifest,
        baseline_ds=baseline_ds,
        tenant_id=tenant_id,
    )

    rep_outputs: Dict[str, Dict[str, Any]] = {}
    for rep_id, rep_res in res.representations.items():
        hac = rep_res.hac_inference
        rep_outputs[rep_id] = {
            "status": rep_res.status,
            "regional_trend": float(hac.trend) if hac is not None else None,
            "hac_se": float(hac.hac_se) if hac is not None else None,
            "seasonal_amplitude": float(hac.amplitude) if hac is not None else None,
            "seasonal_phase_rad": float(hac.phase_radians) if hac is not None else None,
        }

    comp_outputs: Dict[str, Dict[str, Any]] = {}
    for comp_id, comp_res in res.comparisons.items():
        pi = comp_res.paired_inference
        st = comp_res.stability_classification
        tost = st.tost_result if st is not None else None
        comp_outputs[comp_id] = {
            "status": comp_res.status,
            "delta_trend": float(pi.delta_trend) if pi is not None else None,
            "paired_se": float(pi.paired_se) if pi is not None else None,
            "tost_p_value": float(st.tost_p_value) if st is not None else None,
            "is_equivalent": bool(tost.is_equivalent) if tost is not None else None,
            "stability_status": st.status.value if st is not None else None,
            "is_directional_reversal": bool(st.is_directional_reversal) if st is not None else False,
            # Served to readers alongside the values above, so replay must reproduce them too.
            "effective_se": float(tost.se) if tost is not None else None,
            "se_method": (
                tost.se_method
                if tost is not None
                else (st.uncertainty_method_selected if st is not None else None)
            ),
            "independent_se_diff": (
                float(pi.independent_se_diff) if pi is not None and pi.independent_se_diff is not None else None
            ),
            "paired_ci_90": [float(v) for v in st.paired_ci_90] if st is not None else None,
            "paired_ci_95": [float(v) for v in st.paired_ci_95] if st is not None else None,
            "attribution_dimension": (
                comp_res.attribution.model_dump(mode="json").get("dimension")
                if comp_res.attribution is not None
                else None
            ),
        }

    rsi_outputs: Dict[str, Any] = {}
    if res.rsi is not None:
        rsi_outputs = {
            "rsi_final": float(res.rsi.rsi_final),
            "rsi_raw": float(res.rsi.rsi_raw),
            "rsi_temporal": float(res.rsi.rsi_temporal) if res.rsi.rsi_temporal is not None else None,
            "rsi_spatial": float(res.rsi.rsi_spatial) if res.rsi.rsi_spatial is not None else None,
            "rsi_sampling": float(res.rsi.rsi_sampling) if res.rsi.rsi_sampling is not None else None,
            "rsi_dimension_equal": (
                float(res.rsi.rsi_dimension_equal) if res.rsi.rsi_dimension_equal is not None else None
            ),
            "coverage_ratio": float(res.rsi.coverage_ratio),
            "valid_representations_count": int(res.rsi.valid_representations_count),
            "has_directional_reversal": bool(res.rsi.has_directional_reversal),
        }

    return {
        "replay_status": "EXECUTED",
        "manifest_hash_verified": True,
        "expected_manifest_hash": expected_hash,
        "computed_manifest_hash": computed_hash,
        "lifecycle_state": res.summary.lifecycle_state.value,
        "is_full_success": res.summary.is_full_success,
        "overall_stability": res.summary.overall_stability,
        "representations": rep_outputs,
        "comparisons": comp_outputs,
        "rsi": rsi_outputs,
        "provenance_sha256": res.provenance.canonical_sha256 if res.provenance else None,
        "scientific_provenance_sha256": (
            res.provenance.scientific_provenance_sha256 if res.provenance else None
        ),
        "execution_lineage_sha256": (
            res.provenance.execution_lineage_sha256 if res.provenance else None
        ),
        "worker_pid": os.getpid(),
        "duration_seconds": round(time.perf_counter() - t0, 4),
    }


def mp_experiment_process_entry(payload: Dict[str, Any], result_queue: Any) -> None:
    """Spawned child entrypoint wrapping `run_experiment_process_worker` for killable timeout isolation."""
    try:
        res = run_experiment_process_worker(payload)
        result_queue.put(("ok", res))
    except Exception as exc:
        result_queue.put(("err", type(exc).__name__, str(exc)))


def mp_replay_process_entry(payload: Dict[str, Any], result_queue: Any) -> None:
    """Spawned child entrypoint wrapping `run_replay_process_worker` for killable timeout isolation."""
    try:
        res = run_replay_process_worker(payload)
        result_queue.put(("ok", res))
    except Exception as exc:
        result_queue.put(("err", type(exc).__name__, str(exc)))
