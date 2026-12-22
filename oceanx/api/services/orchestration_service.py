"""
Orchestration Service managing process-based background experiment execution,
lifecycle progression, startup recovery, artifact retrieval, replay verification,
and SQLite persistence.
"""

from datetime import datetime, timezone
import json
import logging
import math
import multiprocessing
import os
from pathlib import Path, PurePosixPath
import queue
import shutil
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import uuid

from oceanx.api.schemas import (
    AnalysisSpecificationInput,
    ArtifactMetadataResponse,
    BaselineInvestigationCreateRequest,
    ComparisonDetailResponse,
    ControlledInvestigationCreateRequest,
    EvidenceConfigCompareRequest,
    EvidenceConfigDetailResponse,
    EvidenceConfigRegisterRequest,
    EvidenceConfigValidateRequest,
    EvidenceExperimentSubmitRequest,
    ExperimentCreateRequest,
    ExperimentCreateResponse,
    ExperimentEvidenceLinkResponse,
    RepresentationGenerateRequest,
    TransformationReplayRequest,
    ExperimentResultsResponse,
    ExperimentStatusResponse,
    ExperimentSummaryResponse,
    LifecycleEventResponse,
    MultidimensionalAttributionResponse,
    PaginatedExperimentHistoryResponse,
    ProvenanceResponse,
    ReplayJobStatusResponse,
    ReplayVerificationResponse,
    ReportPreviewResponse,
    RepresentationDetailResponse,
    RSIResponse,
    TOSTDetailResponse,
    WorkspaceDatasetSummary,
    WorkspaceExperimentCounts,
    WorkspaceLatestScientificSummary,
    WorkspaceSummaryResponse,
)
from oceanx.api.services.dataset_service import DatasetService
from oceanx.reporting.stability_report import StabilityReportGenerator
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.contracts import StabilityClassificationResult, StabilityStatus
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.config.settings import (
    get_cache_dir,
    is_test_isolation_enforced,
    settings,
)
from oceanx.oceanx_engine.ingestion.dataset_assembly import (
    assemble_multi_year_dataset,
    DatasetAssemblyError,
)
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ComparisonSpecification,
    EvidenceConfiguration,
    ExperimentManifestModel,
    ExperimentProvenanceRecord,
    LifecycleState,
    parse_stored_manifest_strict,
)
from oceanx.oceanx_engine.orchestration.replay_parity import ParityCheck
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    ControlledInvestigationResult,
    InvestigationReplayVerification,
    PlatformEvaluationSummary,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.orchestration.investigation_engine import (
    ControlledInvestigationEngine,
    build_analysis_procedure_lock,
)
from oceanx.oceanx_engine.stability import (
    MultidimensionalStabilityProfile,
    StabilityBenchmarkEvaluation,
    analyze_controlled_investigation_stability,
    build_controlled_investigation_report,
    evaluate_stability_detection_benchmarks,
)
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceComparisonReport,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    EvidenceValidationResult,
    FormalRepresentationSpec,
    RegisteredEvidenceConfig,
    RegistryValidationGateError,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
    build_configs_from_legacy_map,
)
from oceanx.oceanx_engine.orchestration.multisource_store import MultisourceStore
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.representation.generators import (
    ControlledRepresentationGenerator,
    GenerationProtocolSummary,
    TransformationProvenanceRecord,
    TransformationRegistry,
    TransformationReplayReport,
    materialize_gridded_configuration,
)
from oceanx.oceanx_engine.representation.sampling import format_sampling_rep_id
from oceanx.oceanx_engine.representation.subdomain import (
    bboxes_equal,
    format_spatial_subdomain_rep_id,
)
from oceanx.oceanx_engine.orchestration.lifecycle import (
    TERMINAL_LIFECYCLE_STATES,
    LifecycleEvent,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import (
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_DB_PATH,
    ExperimentDatabase,
)
from oceanx.oceanx_engine.orchestration.process_identity import (
    ProcessIdentityInspector,
    get_process_creation_time_ns,
    inspect_process_identity,
)
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import (
    compute_manifest_canonical_hash,
    execute_experiment_job,
    mp_experiment_process_entry,
    mp_replay_process_entry,
    run_experiment_process_worker,
    run_replay_process_worker,
    verify_manifest_canonical_hash,
    verify_stored_manifest,
)
from oceanx.oceanx_engine.representation.builder import FROZEN_REPRESENTATIONS
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256

logger = logging.getLogger(__name__)

_TERMINAL_STATE_NAMES = frozenset(s.value for s in TERMINAL_LIFECYCLE_STATES)
REPLAY_TOLERANCE = 1e-12

_ARTIFACT_CONTENT_TYPES = {
    ".nc": "application/x-netcdf",
    ".json": "application/json",
    ".csv": "text/csv",
    ".md": "text/markdown",
    ".txt": "text/plain",
}


def _artifact_filename(file_path: str) -> str:
    """Return the basename of a stored artifact reference on any host platform.

    Legacy rows may contain Windows absolute paths while the service runs on
    POSIX (for example the Linux Docker deployment). ``pathlib.Path`` on POSIX
    treats backslashes as literal characters, so separators are normalized
    before extraction. New rows store canonical POSIX ``tenant/experiment/file``
    references, which this function returns unchanged.
    """
    return PurePosixPath(str(file_path).replace("\\", "/")).name


def _infer_content_type(file_path: str) -> str:
    ext = PurePosixPath(_artifact_filename(file_path)).suffix.lower()
    return _ARTIFACT_CONTENT_TYPES.get(ext, "application/octet-stream")


def _finite_float(val: Any) -> Optional[float]:
    """Return finite float or None."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _finite_pair(val: Any) -> Optional[Tuple[float, float]]:
    """Return a 2-tuple of finite floats or None if either bound is non-finite."""
    if not isinstance(val, (list, tuple)) or len(val) != 2:
        return None
    lo = _finite_float(val[0])
    hi = _finite_float(val[1])
    if lo is None or hi is None:
        return None
    return (lo, hi)


def _sanitize_json_floats(val: Any) -> Any:
    """Recursively convert NaN/Inf floats inside nested JSON containers to None."""
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, dict):
        return {k: _sanitize_json_floats(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_sanitize_json_floats(v) for v in val]
    if isinstance(val, tuple):
        return tuple(_sanitize_json_floats(v) for v in val)
    return val


_SIX_SCIENTIFIC_CATEGORIES = (
    "STABLE",
    "UNSTABLE",
    "INCONCLUSIVE",
    "DIRECTIONAL_REVERSAL",
    "UNSUPPORTED",
    "MISSING_OR_INELIGIBLE",
)


def _presentation_conclusion_category(
    *,
    status: Optional[str],
    stability_status: Optional[str],
    is_directional_reversal: bool,
    detail: Optional[Dict[str, Any]],
    error_message: Optional[str] = None,
) -> str:
    """Resolve a persisted comparison to the canonical six display categories.

    Newer records persist ``conclusion_category`` directly. Legacy experiment
    rows predate that field, so this presentation-only adapter maps their
    persisted stability status and execution status onto the same categories.
    It does not change classifications, thresholds, or scientific results.
    """
    detail = detail or {}
    candidates: List[Any] = [
        detail.get("conclusion_category"),
        (detail.get("stability_classification") or {}).get("conclusion_category")
        if isinstance(detail.get("stability_classification"), dict)
        else None,
        (detail.get("finding_comparison") or {}).get("conclusion_category")
        if isinstance(detail.get("finding_comparison"), dict)
        else None,
    ]
    for candidate in candidates:
        value = str(candidate) if candidate is not None else ""
        if value in _SIX_SCIENTIFIC_CATEGORIES:
            return value

    narrative = " ".join(
        str(part)
        for part in (
            detail.get("justification"),
            error_message,
            (detail.get("stability_classification") or {}).get("justification")
            if isinstance(detail.get("stability_classification"), dict)
            else None,
        )
        if part
    ).upper()
    if "UNSUPPORTED" in narrative:
        return "UNSUPPORTED"

    if status != "SUCCESS":
        return "MISSING_OR_INELIGIBLE"
    normalized = str(stability_status or "").upper()
    if normalized in _SIX_SCIENTIFIC_CATEGORIES:
        return normalized
    if is_directional_reversal:
        return "DIRECTIONAL_REVERSAL"
    return "MISSING_OR_INELIGIBLE"


def _drain_result_queue_nonblocking(result_queue: Any, current: Any) -> Any:
    """Read once from an IPC queue without blocking to prevent pipe-buffer deadlock before join."""
    if result_queue is None or current is not None:
        return current
    try:
        return result_queue.get_nowait()
    except (queue.Empty, TimeoutError):
        return None


class UnsupportedOnExperimentPathError(ValueError):
    """Legacy exception type retained for import compatibility.

    The registered experiment path now applies temporal windows and seasonal
    selections through ``ExperimentRunner``; it no longer raises this error for
    those configurations.
    """


class ProcessTerminationError(RuntimeError):
    """Raised when a worker process cannot be confirmed terminated and reaped."""

    def __init__(
        self,
        message: str,
        pid: Optional[int] = None,
        alive: Optional[bool] = True,
        reaped: bool = False,
        cause: Optional[BaseException] = None,
    ):
        super().__init__(message)
        self.pid = pid
        self.alive = alive
        self.reaped = reaped
        self.cause = cause


def _safe_exitcode(proc: Any) -> Optional[int]:
    """Read `proc.exitcode` defensively once process exit is confirmed."""
    try:
        return getattr(proc, "exitcode", None)
    except Exception:
        return None


def _safe_join(proc: Any, timeout: Optional[float] = None) -> Optional[BaseException]:
    """Invoke `proc.join(...)` safely and return any exception without discarding reap failures."""
    try:
        if timeout is None:
            proc.join()
        else:
            proc.join(timeout=timeout)
        return None
    except Exception as exc:
        return exc


def _check_process_alive_or_raise(
    proc: Any,
    pid: Optional[int],
    context: str,
    fallback_cause: Optional[BaseException] = None,
) -> bool:
    """
    Query `proc.is_alive()` strictly. If querying liveness itself raises an exception,
    termination cannot be confirmed and `ProcessTerminationError` is raised immediately.
    """
    try:
        return bool(proc.is_alive())
    except Exception as exc:
        raise ProcessTerminationError(
            f"Unable to confirm liveness of worker PID {pid} during {context} ({type(exc).__name__}): {exc}",
            pid=pid,
            alive=None,
            reaped=False,
            cause=exc,
        ) from (fallback_cause or exc)


def _confirm_exited_and_reaped(
    proc: Any,
    pid: Optional[int],
    join_timeout: Optional[float],
    context: str,
    expected_create_time_ns: Optional[int] = None,
    process_inspector: Optional[ProcessIdentityInspector] = None,
) -> bool:
    """
    Non-destructively confirm that a worker process has exited AND joined/reaped cleanly.
    When `proc` is unavailable (e.g., cross-restart orphan) and `pid` is recorded, confirms
    exit via OS process identity inspection and refuses deletion if alive or unverified.
    """
    if proc is None:
        if pid is None:
            return True
        inspector = process_inspector or inspect_process_identity
        info = inspector(pid, expected_create_time_ns)
        return str(info.get("state")) in ("DEAD", "PID_REUSED_OR_MISMATCH")
    try:
        if proc.is_alive():
            return False
        join_exc = _safe_join(proc, timeout=join_timeout)
        if join_exc is not None:
            logger.warning(f"Failed reaping exited worker PID {pid} during {context}: {join_exc}")
            return False
        return not bool(proc.is_alive())
    except Exception as exc:
        logger.warning(f"Unable to confirm exit/reap state for worker PID {pid} during {context}: {exc}")
        return False


def _terminate_and_join_process(proc: Any, grace_seconds: float = 2.0) -> Optional[int]:
    """
    Terminate a worker process, verify OS exit, confirm join/reap succeeded, and raise
    `ProcessTerminationError` preserving whether the process remained alive, could not be
    confirmed alive, or exited but failed to join/reap.
    """
    if proc is None:
        return None

    pid = getattr(proc, "pid", None)
    terminate_exc: Optional[BaseException] = None
    kill_exc: Optional[BaseException] = None

    if not _check_process_alive_or_raise(proc, pid, "initial alive check"):
        join_exc = _safe_join(proc, timeout=min(0.5, max(0.05, float(grace_seconds))))
        if _check_process_alive_or_raise(proc, pid, "post-reap alive check", fallback_cause=join_exc):
            raise ProcessTerminationError(
                f"Worker PID {pid} reported alive after reap attempt.",
                pid=pid,
                alive=True,
                reaped=False,
                cause=join_exc,
            )
        if join_exc is not None:
            raise ProcessTerminationError(
                f"Worker PID {pid} exited before termination but failed to join/reap "
                f"({type(join_exc).__name__}): {join_exc}",
                pid=pid,
                alive=False,
                reaped=False,
                cause=join_exc,
            )
        return _safe_exitcode(proc)

    # 1. Graceful termination attempt + grace wait
    try:
        proc.terminate()
    except Exception as exc:
        terminate_exc = exc
        logger.warning(f"Graceful terminate() failed for worker PID {pid}: {exc}")

    term_join_exc = _safe_join(proc, timeout=grace_seconds)
    alive_after_term = _check_process_alive_or_raise(
        proc,
        pid,
        "post-terminate confirmation",
        fallback_cause=term_join_exc or terminate_exc,
    )
    if not alive_after_term:
        if term_join_exc is not None:
            raise ProcessTerminationError(
                f"Worker PID {pid} exited after terminate() but failed to join/reap "
                f"({type(term_join_exc).__name__}): {term_join_exc}",
                pid=pid,
                alive=False,
                reaped=False,
                cause=term_join_exc,
            )
        return _safe_exitcode(proc)

    # 2. Forceful termination attempt + final wait
    kill_fn = getattr(proc, "kill", None)
    if callable(kill_fn):
        try:
            kill_fn()
        except Exception as exc:
            kill_exc = exc
            logger.error(f"Forceful kill() failed for worker PID {pid}: {exc}")
    elif terminate_exc is None:
        # Fallback if a custom process object does not implement kill()
        try:
            proc.terminate()
        except Exception as exc:
            kill_exc = exc
            logger.error(f"Fallback forceful terminate() failed for worker PID {pid}: {exc}")

    kill_join_exc = _safe_join(proc, timeout=grace_seconds)
    alive_after_kill = _check_process_alive_or_raise(
        proc,
        pid,
        "final post-kill confirmation",
        fallback_cause=kill_exc or kill_join_exc or terminate_exc,
    )

    # 3. Explicit final confirmation & reaping — never report success if still alive or unreaped
    if alive_after_kill:
        cause = kill_exc or kill_join_exc or terminate_exc
        detail = f"Worker PID {pid} remained alive after terminate and forceful kill."
        if cause is not None:
            detail += f" Last error ({type(cause).__name__}): {cause}"
        raise ProcessTerminationError(detail, pid=pid, alive=True, reaped=False, cause=cause)

    if kill_join_exc is not None:
        raise ProcessTerminationError(
            f"Worker PID {pid} exited after forceful kill() but failed to join/reap "
            f"({type(kill_join_exc).__name__}): {kill_join_exc}",
            pid=pid,
            alive=False,
            reaped=False,
            cause=kill_join_exc,
        )

    return _safe_exitcode(proc)


def _remove_tree_with_retry(target_dir: Path, attempts: int = 5, delay_s: float = 0.05) -> None:
    """Delete a temporary workspace directory after worker termination, retrying transient Windows locks."""
    if not target_dir.exists():
        return
    last_exc: Optional[Exception] = None
    for idx in range(attempts):
        try:
            shutil.rmtree(target_dir)
            return
        except FileNotFoundError:
            return
        except OSError as exc:
            last_exc = exc
            if idx + 1 < attempts:
                time.sleep(delay_s)
    if last_exc is not None:
        logger.warning(f"Could not fully remove temporary replay directory '{target_dir}': {last_exc}")


class OrchestrationService:
    """Service orchestrating process-based background experiments and results querying."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        artifact_dir: Optional[Path] = None,
        max_workers: Optional[int] = None,
        job_timeout_seconds: Optional[float] = 3600.0,
        worker_acquire_timeout_seconds: float = 30.0,
    ):
        self.db = ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
        self.artifact_dir = self.db.artifact_dir
        self.evidence_registry = EvidenceConfigurationRegistry(self.db)
        self.transformation_registry = TransformationRegistry(self.db)
        self.investigation_engine = ControlledInvestigationEngine(
            self.db,
            evidence_registry=self.evidence_registry,
            transformation_registry=self.transformation_registry,
        )
        cpu_count = os.cpu_count() or 1
        self.max_workers = max(1, int(max_workers)) if max_workers is not None else max(1, min(4, cpu_count))
        self.job_timeout_seconds = job_timeout_seconds
        self.worker_acquire_timeout_seconds = max(0.01, float(worker_acquire_timeout_seconds))
        self._mp_ctx = multiprocessing.get_context("spawn")
        self._worker_semaphore = threading.BoundedSemaphore(self.max_workers)
        self._active_tasks: Dict[str, Dict[str, Any]] = {}
        self._active_investigations: Dict[str, Dict[str, Any]] = {}
        self._active_replay_processes: Dict[str, Any] = {}
        self._active_replay_jobs: Dict[str, Dict[str, Any]] = {}
        self._pending_replay_cleanups: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._ctrl_replay_lock = threading.Lock()
        self._replay_state_lock = threading.RLock()
        self._supervisor_instance_id = f"sup_{uuid.uuid4().hex[:12]}"
        self._supervisor_pid = os.getpid()
        self._supervisor_create_time_ns = get_process_creation_time_ns(self._supervisor_pid)
        self._process_inspector: ProcessIdentityInspector = inspect_process_identity
        self._replay_parity_hook: Optional[Callable[[str, str], None]] = None
        self._is_shut_down = False

    def _validate_tenant_id(self, tenant_id: str) -> str:
        """Validate that tenant_id is a non-empty string without illegal path or traversal sequences."""
        return self.db._validate_tenant_id(tenant_id)

    def _parse_stored_manifest(self, exp_row: Dict[str, Any]) -> Optional[ExperimentManifestModel]:
        raw = exp_row.get("manifest_json")
        if not raw:
            return None
        try:
            return parse_stored_manifest_strict(raw).manifest
        except Exception as exc:
            logger.warning(f"Failed parsing stored manifest_json for {exp_row.get('experiment_id')}: {exc}")
            return None

    def recover_interrupted_experiments(
        self,
        reason: str = "Application restarted while experiment execution was incomplete.",
        process_inspector: Optional[ProcessIdentityInspector] = None,
    ) -> Dict[str, Any]:
        """Mark genuinely interrupted experiments/replays FAILED while preserving active jobs & workspaces."""
        with self._lock:
            active_exp_ids: Set[str] = set(self._active_tasks.keys())
            active_inv_ids: Set[str] = set(self._active_investigations.keys())
        with self._replay_state_lock:
            active_rep_ids: Set[str] = set(self._active_replay_jobs.keys())
        result = self.db.recover_interrupted_experiments(
            reason=reason,
            active_experiment_ids=active_exp_ids,
            active_replay_ids=active_rep_ids,
            active_investigation_ids=active_inv_ids,
            process_inspector=process_inspector or self._process_inspector,
        )
        # Re-hydrate any preserved cleanup_pending workspaces into memory so deferred cleanup
        # can safely delete them once orphaned workers confirm exited.
        try:
            with self.db.get_connection() as conn:
                rows = conn.execute(
                    "SELECT replay_id, experiment_id, tenant_id, actor_user_id, executed_at_utc, details_json "
                    "FROM replay_verifications WHERE replay_status IN ('FAILED', 'CANCELLED');"
                ).fetchall()
            with self._lock:
                for rr in rows:
                    rep_id = str(rr["replay_id"])
                    try:
                        dtl = json.loads(rr["details_json"]) if rr["details_json"] else {}
                    except Exception:
                        continue
                    if isinstance(dtl, dict) and dtl.get("cleanup_pending") and dtl.get("workspace_path"):
                        self._pending_replay_cleanups.setdefault(
                            rep_id,
                            {
                                "workspace_path": str(dtl["workspace_path"]),
                                "process": None,
                                "worker_pid": dtl.get("worker_pid"),
                                "worker_create_time_ns": dtl.get("worker_create_time_ns"),
                                "experiment_id": str(rr["experiment_id"]),
                                "tenant_id": str(rr["tenant_id"]),
                                "actor_user_id": rr["actor_user_id"],
                                "executed_at_utc": str(rr["executed_at_utc"]),
                                "reason": str(dtl.get("recovery_state") or "cleanup_pending_hydrated"),
                                "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                            },
                        )
        except Exception as exc:
            logger.warning(f"Failed hydrating pending replay workspaces during startup recovery: {exc}")
        return result

    def shutdown(self, wait: bool = True) -> None:
        """Shut down active worker supervisors and terminate child worker processes cleanly."""
        with self._lock:
            self._is_shut_down = True
            active_items = list(self._active_tasks.values())
            active_replays = list(self._active_replay_processes.values())
            active_invs = list(self._active_investigations.values())
        with self._replay_state_lock:
            active_replay_jobs = list(self._active_replay_jobs.values())

        for inv in active_invs:
            ev = inv.get("cancel_event")
            if ev is not None:
                ev.set()

        termination_errors: List[ProcessTerminationError] = []
        for info in active_items:
            cancel_flag = info.get("cancel_flag")
            if cancel_flag is not None:
                cancel_flag.set()
            proc = info.get("process")
            if proc is not None and not wait:
                try:
                    _terminate_and_join_process(proc)
                except ProcessTerminationError as term_exc:
                    termination_errors.append(term_exc)
                    logger.error(f"Shutdown termination failure: {term_exc}")

        for rj in active_replay_jobs:
            rcancel = rj.get("cancel_flag")
            if rcancel is not None:
                rcancel.set()
        if not wait:
            for rep_proc in active_replays:
                if rep_proc is not None:
                    try:
                        _terminate_and_join_process(rep_proc)
                    except ProcessTerminationError as term_exc:
                        termination_errors.append(term_exc)
                        logger.error(f"Shutdown replay termination failure: {term_exc}")

        for info in active_items:
            thread = info.get("thread")
            if thread is not None and thread.is_alive():
                thread.join(timeout=None if wait else 3.0)

        for rj in active_replay_jobs:
            thread = rj.get("thread")
            if thread is not None and thread.is_alive():
                thread.join(timeout=None if wait else 3.0)

        for inv in active_invs:
            thread = inv.get("thread")
            if thread is not None and thread.is_alive():
                thread.join(timeout=None if wait else 3.0)

        self.cleanup_pending_replay_workspaces()

        if termination_errors:
            raise ProcessTerminationError(
                f"Failed to terminate {len(termination_errors)} active worker(s) during shutdown: "
                + "; ".join(str(e) for e in termination_errors),
                pid=termination_errors[0].pid,
                alive=termination_errors[0].alive,
                reaped=False,
                cause=termination_errors[0],
            )

    def _record_terminal_worker_error(
        self,
        exp_id: str,
        tenant_id: str,
        error_msg: str,
        event_type: str = "EXPERIMENT_FAILED",
        diagnostic_extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Mark a non-terminal experiment as FAILED if a worker crashes or times out."""
        try:
            now_utc = datetime.now(timezone.utc).isoformat()
            diag = {"error": error_msg}
            if diagnostic_extra:
                diag.update(diagnostic_extra)
            self.db.record_terminal_failure(
                experiment_id=exp_id,
                tenant_id=tenant_id,
                error_message=error_msg,
                now_utc=now_utc,
                event_type=event_type,
                diagnostic_info=diag,
            )
        except Exception as exc:
            logger.error(f"Failed recording worker error for {exp_id}: {exc}")

    def _supervise_experiment_process(
        self,
        exp_id: str,
        valid_tenant: str,
        worker_payload: Dict[str, Any],
        cancel_flag: threading.Event,
    ) -> None:
        """
        Execute `run_experiment_process_worker` inside an isolated killable child process,
        enforcing hard OS-level termination upon timeout and blocking stale terminal overwrites.
        """
        acquired = False
        proc = None
        result_queue = None
        termination_already_failed = False
        try:
            while not acquired:
                if cancel_flag.is_set() or self._is_shut_down:
                    return
                acquired = self._worker_semaphore.acquire(timeout=0.05)

            if cancel_flag.is_set() or self._is_shut_down:
                return

            result_queue = self._mp_ctx.Queue(maxsize=1)
            proc = self._mp_ctx.Process(
                target=mp_experiment_process_entry,
                args=(worker_payload, result_queue),
                daemon=False,
            )
            with self._lock:
                task = self._active_tasks.get(exp_id)
                if task is not None:
                    task["process"] = proc
            proc.start()
            worker_pid = proc.pid

            timeout_val = float(self.job_timeout_seconds) if (self.job_timeout_seconds and self.job_timeout_seconds > 0) else None
            deadline = (time.monotonic() + timeout_val) if timeout_val is not None else None
            timed_out = False
            outcome = None

            while True:
                outcome = _drain_result_queue_nonblocking(result_queue, outcome)
                alive = _check_process_alive_or_raise(proc, worker_pid, "supervisor polling")
                if not alive:
                    break
                if cancel_flag.is_set() and self._is_shut_down:
                    _terminate_and_join_process(proc)
                    return
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    _safe_join(proc, timeout=min(0.05, remaining))
                else:
                    _safe_join(proc, timeout=0.05)

            outcome = _drain_result_queue_nonblocking(result_queue, outcome)

            if timed_out:
                try:
                    exitcode = _terminate_and_join_process(proc)
                except ProcessTerminationError as term_exc:
                    termination_already_failed = True
                    with self._lock:
                        task = self._active_tasks.get(exp_id)
                        if task is not None:
                            task["timed_out"] = True
                            task["termination_failed"] = True
                            task["termination_error"] = str(term_exc)
                    logger.error(
                        f"Experiment {exp_id} exceeded worker timeout ({timeout_val}s) "
                        f"AND worker termination/reaping failed: {term_exc}"
                    )
                    self._record_terminal_worker_error(
                        exp_id=exp_id,
                        tenant_id=valid_tenant,
                        error_msg=(
                            f"Experiment timed out after {timeout_val} seconds and worker termination/reaping failed: "
                            f"{term_exc}"
                        ),
                        event_type="WORKER_TERMINATION_FAILED",
                        diagnostic_extra={
                            "timeout_seconds": timeout_val,
                            "worker_pid": worker_pid,
                            "worker_alive_after_termination": term_exc.alive,
                            "worker_reaped": bool(term_exc.reaped),
                            "termination_error": str(term_exc),
                            "recovery_state": (
                                "EXITED_REAP_FAILED"
                                if term_exc.alive is False
                                else "TERMINATION_FAILED_ORPHAN_ACTIVE"
                            ),
                        },
                    )
                    return

                with self._lock:
                    task = self._active_tasks.get(exp_id)
                    if task is not None:
                        task["timed_out"] = True
                        task["terminated_worker_pid"] = worker_pid
                logger.error(
                    f"Experiment {exp_id} exceeded worker timeout ({timeout_val}s); "
                    f"terminated and reaped worker PID {worker_pid} (exitcode={exitcode})."
                )
                self._record_terminal_worker_error(
                    exp_id=exp_id,
                    tenant_id=valid_tenant,
                    error_msg=f"Experiment execution timed out after {timeout_val} seconds.",
                    event_type="WORKER_TIMEOUT",
                    diagnostic_extra={
                        "timeout_seconds": timeout_val,
                        "terminated_worker_pid": worker_pid,
                        "worker_exitcode": exitcode,
                        "worker_alive_after_termination": False,
                        "worker_reaped": True,
                    },
                )
                return

            exitcode = _terminate_and_join_process(proc, grace_seconds=0.5)
            outcome = _drain_result_queue_nonblocking(result_queue, outcome)

            if outcome and outcome[0] == "err":
                _, err_type, err_msg = outcome
                logger.error(f"Process worker raised exception for {exp_id}: {err_type}: {err_msg}")
                self._record_terminal_worker_error(
                    exp_id=exp_id,
                    tenant_id=valid_tenant,
                    error_msg=f"Worker process error ({err_type}): {err_msg}",
                    event_type="EXPERIMENT_FAILED",
                    diagnostic_extra={"error_type": err_type, "worker_pid": worker_pid},
                )
            elif exitcode not in (0, None):
                self._record_terminal_worker_error(
                    exp_id=exp_id,
                    tenant_id=valid_tenant,
                    error_msg=f"Worker process exited abnormally with code {exitcode}.",
                    event_type="EXPERIMENT_FAILED",
                    diagnostic_extra={"exitcode": exitcode, "worker_pid": worker_pid},
                )
        except ProcessTerminationError as term_exc:
            termination_already_failed = True
            logger.error(f"Worker termination/reaping failure for {exp_id}: {term_exc}")
            self._record_terminal_worker_error(
                exp_id=exp_id,
                tenant_id=valid_tenant,
                error_msg=f"Worker termination/reaping failed: {term_exc}",
                event_type="WORKER_TERMINATION_FAILED",
                diagnostic_extra={
                    "worker_pid": getattr(proc, "pid", None) if proc is not None else None,
                    "worker_alive_after_termination": term_exc.alive,
                    "worker_reaped": bool(term_exc.reaped),
                    "termination_error": str(term_exc),
                    "recovery_state": (
                        "EXITED_REAP_FAILED"
                        if term_exc.alive is False
                        else "TERMINATION_FAILED_ORPHAN_ACTIVE"
                    ),
                },
            )
        finally:
            if proc is not None and not termination_already_failed:
                try:
                    needs_cleanup = bool(proc.is_alive())
                except Exception:
                    needs_cleanup = True
                if needs_cleanup:
                    try:
                        _terminate_and_join_process(proc)
                    except ProcessTerminationError as term_exc:
                        logger.error(f"Final supervisor termination/reaping failure for {exp_id}: {term_exc}")
                        self._record_terminal_worker_error(
                            exp_id=exp_id,
                            tenant_id=valid_tenant,
                            error_msg=f"Worker termination/reaping failed during cleanup: {term_exc}",
                            event_type="WORKER_TERMINATION_FAILED",
                            diagnostic_extra={
                                "worker_pid": getattr(proc, "pid", None),
                                "worker_alive_after_termination": term_exc.alive,
                                "worker_reaped": bool(term_exc.reaped),
                                "termination_error": str(term_exc),
                                "recovery_state": (
                                    "EXITED_REAP_FAILED"
                                    if term_exc.alive is False
                                    else "TERMINATION_FAILED_ORPHAN_ACTIVE"
                                ),
                            },
                        )
                        proc = None
                if proc is not None:
                    proc_close = getattr(proc, "close", None)
                    if callable(proc_close):
                        try:
                            proc_close()
                        except Exception:
                            pass
            if result_queue is not None:
                try:
                    result_queue.close()
                    result_queue.join_thread()
                except Exception:
                    pass
            if acquired:
                self._worker_semaphore.release()
            with self._lock:
                self._active_tasks.pop(exp_id, None)

    def submit_experiment(
        self,
        req: ExperimentCreateRequest,
        tenant_id: str = "default_tenant",
        experiment_id: Optional[str] = None,
    ) -> ExperimentCreateResponse:
        """
        Create and enqueue a new scientific experiment to execute in a child process.
        Returns immediately with experiment UUID and manifest hash.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self._is_shut_down:
            raise ValueError("OrchestrationService has shut down and cannot enqueue new experiments.")
        exp_id = self.db._validate_safe_identifier(experiment_id or str(uuid.uuid4()), "experiment_id")

        with self._lock:
            task = self._active_tasks.get(exp_id)
            if task is not None:
                sup_t = task.get("thread")
                if sup_t is not None and not sup_t.is_alive():
                    self._active_tasks.pop(exp_id, None)
                else:
                    existing_summary = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
                    if not (existing_summary and existing_summary["status"] in _TERMINAL_STATE_NAMES):
                        raise ValueError(f"Experiment '{exp_id}' is already queued or running.")
        existing_exp = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if existing_exp is not None:
            raise ValueError(f"Duplicate execution prevented: experiment '{exp_id}' already exists.")

        spec_kwargs: Dict[str, Any] = {}
        if req.analysis_spec:
            spec_kwargs = {
                "harmonic_period_days": req.analysis_spec.harmonic_period_days,
                "min_observations": req.analysis_spec.min_observations,
                "bootstrap_replications": req.analysis_spec.bootstrap_replications,
                "prot_threshold": req.analysis_spec.prot_threshold,
                "operational_phase_cutoff": req.analysis_spec.operational_phase_cutoff,
                "model_specification": req.analysis_spec.model_specification,
                "evaluate_seasonal_diagnostic": req.analysis_spec.evaluate_seasonal_diagnostic,
                "seasonal_diagnostic_alpha": req.analysis_spec.seasonal_diagnostic_alpha,
                "min_semiannual_amplitude": req.analysis_spec.min_semiannual_amplitude,
                "seasonal_diagnostic_bootstraps": req.analysis_spec.seasonal_diagnostic_bootstraps,
                "seasonal_diagnostic_seed": req.analysis_spec.seasonal_diagnostic_seed,
            }

        analysis_spec = AnalysisSpecification(**spec_kwargs)

        if req.baseline_config_id is not None or req.registered_config_ids:
            if not req.baseline_config_id:
                raise ValueError("baseline_config_id is required when registered_config_ids are provided.")
            cap_ctx = self._build_capability_context(
                is_synthetic=bool(req.use_fast_synthetic),
                tenant_id=valid_tenant,
            )
            b_reg, alt_regs, val_results = self.evidence_registry.assert_executable_for_experiment(
                req.baseline_config_id,
                list(req.registered_config_ids or []),
                tenant_id=valid_tenant,
                context=cap_ctx,
            )
            manifest, registered_links = self._build_manifest_from_registered_configs(
                exp_id=exp_id,
                name=req.name,
                description=req.description,
                research_question=req.research_question or b_reg.config.research_question,
                analysis_spec=analysis_spec,
                baseline_reg=b_reg,
                alternative_regs=alt_regs,
                val_results=val_results,
            )
        else:
            manifest = build_experiment_manifest(
                experiment_id=exp_id,
                name=req.name,
                description=req.description,
                research_question=req.research_question,
                start_date=req.start_date,
                end_date=req.end_date,
                lat_min=req.lat_min,
                lat_max=req.lat_max,
                lon_min=req.lon_min,
                lon_max=req.lon_max,
                analysis_spec=analysis_spec,
                temporal_resolutions=req.temporal_resolutions,
                spatial_resolutions=req.spatial_resolutions,
                sampling_densities=req.sampling_densities,
                spatial_subdomains=(
                    [sub.model_dump() for sub in req.spatial_subdomains]
                    if req.spatial_subdomains is not None
                    else None
                ),
                sampling_strategy=req.sampling_strategy,
                sampling_seed=req.sampling_seed if req.sampling_seed is not None else req.global_seed,
                seasonal_selections=req.seasonal_selections,
            )
            registered_links = self._validate_and_register_manifest_configs(
                manifest=manifest,
                tenant_id=valid_tenant,
                is_synthetic=bool(req.use_fast_synthetic),
            )

        return self._dispatch_manifest_experiment(
            manifest=manifest,
            global_seed=req.global_seed,
            use_fast_synthetic=bool(req.use_fast_synthetic),
            tenant_id=valid_tenant,
            registered_links=registered_links,
        )

    def _dispatch_manifest_experiment(
        self,
        *,
        manifest: ExperimentManifestModel,
        global_seed: int,
        use_fast_synthetic: bool,
        tenant_id: str,
        registered_links: Optional[List[Dict[str, Any]]] = None,
    ) -> ExperimentCreateResponse:
        """Persist initial manifest state, record evidence links, and spawn worker process."""
        exp_id = manifest.experiment_id
        # Initialize in persistence store immediately with tenant binding
        self.db.save_experiment_init(
            manifest,
            initial_state=LifecycleState.CREATED,
            global_seed=global_seed,
            tenant_id=tenant_id,
        )

        created_time = manifest.created_at_utc
        for link in registered_links or []:
            self.db.link_experiment_evidence_config(
                tenant_id=tenant_id,
                experiment_id=exp_id,
                rep_id=link["rep_id"],
                config_id=link["config_id"],
                config_version=link["config_version"],
                config_hash=link["config_hash"],
                role=link["role"],
                validation_id=link.get("validation_id"),
                linked_at_utc=created_time,
            )

        init_event = LifecycleEvent(
            event_id=f"evt_{uuid.uuid4().hex[:12]}",
            experiment_id=exp_id,
            timestamp_utc=created_time,
            previous_state=None,
            new_state=LifecycleState.CREATED,
            event_type="INITIALIZE",
            diagnostic_info={"message": "Experiment record initialized."},
        )
        self.db.record_lifecycle_event(exp_id, init_event)

        val_event = LifecycleEvent(
            event_id=f"evt_{uuid.uuid4().hex[:12]}",
            experiment_id=exp_id,
            timestamp_utc=created_time,
            previous_state=LifecycleState.CREATED,
            new_state=LifecycleState.VALIDATING,
            event_type="VALIDATION_START",
            diagnostic_info={"message": "Manifest, evidence configurations, and parameters validated."},
        )
        self.db.record_lifecycle_event(exp_id, val_event)

        queue_event = LifecycleEvent(
            event_id=f"evt_{uuid.uuid4().hex[:12]}",
            experiment_id=exp_id,
            timestamp_utc=created_time,
            previous_state=LifecycleState.VALIDATING,
            new_state=LifecycleState.QUEUED,
            event_type="QUEUED",
            diagnostic_info={"message": "Experiment queued for process-pool worker execution."},
        )
        self.db.record_lifecycle_event(exp_id, queue_event)

        effective_cache_dir = (
            get_cache_dir()
            if ("OCEANX_CACHE_DIR" in os.environ or "OCEANX_DATA_DIR" in os.environ)
            else settings.cache_dir
        )
        worker_payload: Dict[str, Any] = {
            "exp_id": exp_id,
            "manifest_json": manifest.model_dump_json(),
            "global_seed": int(global_seed),
            "use_fast_synthetic": bool(use_fast_synthetic),
            "tenant_id": tenant_id,
            "db_path": str(self.db.db_path),
            "artifact_dir": str(self.artifact_dir),
            "cache_dir": str(effective_cache_dir),
            "allow_remote_downloads": bool(settings.allow_remote_downloads),
            "enforce_test_isolation": is_test_isolation_enforced(),
        }

        cancel_flag = threading.Event()
        sup_thread = threading.Thread(
            target=self._supervise_experiment_process,
            args=(exp_id, tenant_id, worker_payload, cancel_flag),
            name=f"oceanx-supervisor-{exp_id[:8]}",
            daemon=True,
        )
        with self._lock:
            self._is_shut_down = False
            self._active_tasks[exp_id] = {
                "thread": sup_thread,
                "process": None,
                "cancel_flag": cancel_flag,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "manifest": manifest,
                "tenant_id": tenant_id,
                "timed_out": False,
            }
        sup_thread.start()

        return ExperimentCreateResponse(
            experiment_id=exp_id,
            name=manifest.name,
            status="QUEUED",
            created_at_utc=manifest.created_at_utc,
            manifest_hash=manifest.manifest_hash,
            message="Experiment successfully created and dispatched to background process worker.",
        )

    def _execute_runner_job(
        self,
        exp_id: str,
        manifest: ExperimentManifestModel,
        global_seed: int,
        cancel_flag: threading.Event,
        use_fast_synthetic: bool = False,
        tenant_id: str = "default_tenant",
    ) -> None:
        """
        In-process execution wrapper retained for unit/regression test harnesses that
        explicitly patch module-level symbols on `orchestration_service`.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        try:
            execute_experiment_job(
                db=self.db,
                exp_id=exp_id,
                manifest=manifest,
                global_seed=global_seed,
                use_fast_synthetic=use_fast_synthetic,
                tenant_id=valid_tenant,
                cancel_check=lambda: cancel_flag.is_set() or self.db.is_cancellation_requested(exp_id, valid_tenant),
                cache_dir=get_cache_dir(),
                assemble_fn=assemble_multi_year_dataset,
                synthetic_fn=create_synthetic_oisst_dataset,
                runner_cls=ExperimentRunner,
                enforce_claim=False,
            )
        except Exception:
            # Exception is already recorded in DB as FAILED by execute_experiment_job
            pass
        finally:
            with self._lock:
                self._active_tasks.pop(exp_id, None)

    def cancel_experiment(self, exp_id: str, tenant_id: str) -> Dict[str, Any]:
        """Request cooperative cancellation of an active experiment, enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        exp = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if not exp:
            raise KeyError(f"Experiment '{exp_id}' not found.")

        current_status = exp["status"]
        if current_status in _TERMINAL_STATE_NAMES:
            return {"status": current_status, "message": f"Experiment already in terminal state '{current_status}'."}

        new_status = self.db.mark_cancellation_requested(exp_id, tenant_id=valid_tenant)
        with self._lock:
            task = self._active_tasks.get(exp_id)
            if task is not None:
                cancel_ev = task.get("cancel_flag")
                if cancel_ev is not None:
                    cancel_ev.set()

        return {"status": new_status, "message": "Cancellation request delivered to runner."}

    @staticmethod
    def _compute_elapsed_seconds(
        start_iso: Optional[str],
        end_iso: Optional[str] = None,
    ) -> Optional[float]:
        if not start_iso:
            return None
        try:
            start_dt = datetime.fromisoformat(str(start_iso).replace("Z", "+00:00"))
            end_dt = (
                datetime.fromisoformat(str(end_iso).replace("Z", "+00:00"))
                if end_iso
                else datetime.now(timezone.utc)
            )
            return max(0.0, round((end_dt - start_dt).total_seconds(), 2))
        except Exception:
            return None

    @staticmethod
    def _derive_experiment_stage(
        status_str: str,
        latest_event: Optional[LifecycleEventResponse],
        completed_reps: int,
        expected_reps: int,
        completed_comps: int,
        expected_comps: int,
        latest_stage_event: Optional[str] = None,
    ) -> Tuple[str, str]:
        if status_str == LifecycleState.CREATED.value:
            return "WAITING_FOR_EXECUTION", "Waiting for execution (experiment record initialized)"
        if status_str == LifecycleState.VALIDATING.value:
            return "DATASET_VALIDATION", "Validating manifest & domain specification"
        if status_str == LifecycleState.QUEUED.value:
            return "WAITING_FOR_EXECUTION", "Queued — awaiting isolated worker process"
        if status_str == LifecycleState.CANCELLING.value:
            return "CANCELLING", "Cancelling — stopping worker safely"
        if status_str == LifecycleState.COMPLETED.value:
            return "COMPLETED", "Completed — findings, RSI profile & provenance ready"
        if status_str == LifecycleState.PARTIAL_FAILURE.value:
            return "PARTIAL_FAILURE", "Partial scientific failure — inspect diagnostics"
        if status_str == LifecycleState.CANCELLED.value:
            return "CANCELLED", "Cancelled — execution stopped upon request"
        if status_str == LifecycleState.FAILED.value:
            return "FAILED", "Failed — execution halted"

        ev_type = latest_stage_event or (latest_event.event_type if latest_event else "")
        if ev_type == "STAGE_ATTRIBUTION_AND_PROFILE":
            return "ATTRIBUTION_AND_PROFILE", "Generating attribution, RSI profile & cryptographic provenance"
        if ev_type == "STAGE_COMPARISON_CLASSIFICATION":
            return (
                "COMPARISON_AND_CLASSIFICATION",
                f"Comparing findings & running TOST classification ({completed_comps}/{expected_comps})",
            )
        if ev_type == "STAGE_ALTERNATIVE_CONSTRUCTION" or completed_reps >= 1:
            return (
                "ALTERNATIVE_ANALYSIS",
                f"Processing alternative representations ({completed_reps}/{expected_reps})",
            )
        if ev_type == "STAGE_BASELINE_ANALYSIS":
            return "BASELINE_ANALYSIS", "Running baseline representation analysis (REP_0)"
        if ev_type == "STAGE_DATASET_VALIDATED":
            return "DATASET_VALIDATION", "Dataset validated — preparing baseline analysis"
        return "DATASET_VALIDATION", "Worker active — acquiring & validating dataset"

    def get_experiment_status(self, exp_id: str, tenant_id: str) -> ExperimentStatusResponse:
        """Query live execution status and lifecycle event count, enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        exp = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if not exp:
            raise KeyError(f"Experiment '{exp_id}' not found.")

        manifest = self._parse_stored_manifest(exp)
        expected_reps = len(manifest.representations) if manifest and manifest.representations else 5
        expected_comps = len(manifest.comparisons) if manifest and manifest.comparisons else 4
        boot_reps = (
            int(manifest.analysis_specification.bootstrap_replications)
            if manifest and manifest.analysis_specification
            else None
        )

        history = self.db.get_experiment_lifecycle_history(exp_id, tenant_id=valid_tenant)
        stage_history = self.db.get_stage_progress_history(exp_id, tenant_id=valid_tenant)
        latest_stage_event = str(stage_history[-1]["check_name"]) if stage_history else None
        latest_stage_ts = str(stage_history[-1]["timestamp_utc"]) if stage_history else None
        latest_event = None
        if history:
            last = history[-1]
            latest_event = LifecycleEventResponse(
                event_id=last.event_id,
                timestamp_utc=last.timestamp_utc,
                previous_state=last.previous_state.value if last.previous_state else None,
                new_state=last.new_state.value,
                event_type=last.event_type,
                diagnostic_info=last.diagnostic_info,
            )

        with self.db.get_connection() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM representations WHERE experiment_id = ? AND status = 'SUCCESS';", (exp_id,))
            completed_reps = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM comparisons WHERE experiment_id = ? AND status = 'SUCCESS';", (exp_id,))
            completed_comps = c.fetchone()[0]

        is_term = exp["status"] in _TERMINAL_STATE_NAMES

        err_msg = exp.get("error_message")
        if not err_msg and latest_event and latest_event.diagnostic_info:
            err_msg = latest_event.diagnostic_info.get("error")

        cancel_reason = None
        for ev in reversed(history):
            if ev.new_state in (LifecycleState.CANCELLING, LifecycleState.CANCELLED):
                cancel_reason = (
                    ev.diagnostic_info.get("reason")
                    or ev.diagnostic_info.get("message")
                    or "Cancellation requested."
                )
                break

        stage_code, stage_label = self._derive_experiment_stage(
            status_str=exp["status"],
            latest_event=latest_event,
            completed_reps=int(completed_reps),
            expected_reps=expected_reps,
            completed_comps=int(completed_comps),
            expected_comps=expected_comps,
            latest_stage_event=latest_stage_event,
        )

        started_at = exp.get("started_at_utc")
        created_at = exp.get("created_at_utc")
        completed_at = exp.get("completed_at_utc")
        ts_candidates = [
            ts for ts in (
                latest_event.timestamp_utc if latest_event is not None else None,
                latest_stage_ts,
                completed_at,
                started_at,
                created_at,
            )
            if ts
        ]
        last_updated = max(ts_candidates) if ts_candidates else None
        duration_sec = exp.get("duration_seconds")
        elapsed_sec = (
            round(float(duration_sec), 2)
            if is_term and duration_sec is not None
            else self._compute_elapsed_seconds(started_at or created_at, completed_at if is_term else None)
        )

        return ExperimentStatusResponse(
            experiment_id=exp_id,
            status=exp["status"],
            is_terminal=is_term,
            events_count=len(history),
            completed_representations=int(completed_reps),
            total_representations=expected_reps,
            completed_comparisons=int(completed_comps),
            total_comparisons=expected_comps,
            current_stage=stage_code,
            stage_label=stage_label,
            created_at_utc=created_at,
            started_at_utc=started_at,
            last_updated_utc=last_updated,
            completed_at_utc=completed_at,
            elapsed_seconds=elapsed_sec,
            bootstrap_replications=boot_reps,
            cancellation_reason=cancel_reason,
            latest_event=latest_event,
            error_message=err_msg,
        )

    def _enrich_experiment_rows(
        self,
        rows: List[Dict[str, Any]],
        valid_tenant: str,
    ) -> List[ExperimentSummaryResponse]:
        """Batch-enrich experiment summary rows with zero N+1 queries."""
        if not rows:
            return []

        exp_ids = [r["experiment_id"] for r in rows]

        rep0_by_exp: Dict[str, Dict[str, Any]] = {}
        comps_by_exp: Dict[str, List[Dict[str, Any]]] = {eid: [] for eid in exp_ids}
        prov_by_exp: Dict[str, Dict[str, Any]] = {}
        replay_by_exp: Dict[str, str] = {}

        _sql_batch = 400
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            for start_idx in range(0, len(exp_ids), _sql_batch):
                chunk = exp_ids[start_idx : start_idx + _sql_batch]
                placeholders = ",".join("?" for _ in chunk)

                cursor.execute(
                    f"SELECT experiment_id, regional_trend, hac_se FROM representations WHERE rep_id = 'REP_0' AND experiment_id IN ({placeholders});",
                    tuple(chunk),
                )
                for rr in cursor.fetchall():
                    rep0_by_exp[rr["experiment_id"]] = dict(rr)

                cursor.execute(
                    f"""
                    SELECT experiment_id, alternative_id, changed_dimension, status, delta_trend, stability_status, is_directional_reversal, details_json
                    FROM comparisons WHERE experiment_id IN ({placeholders});
                    """,
                    tuple(chunk),
                )
                for cr in cursor.fetchall():
                    comps_by_exp.setdefault(cr["experiment_id"], []).append(dict(cr))

                cursor.execute(
                    f"""
                    SELECT experiment_id, provenance_json FROM provenance_records
                    WHERE experiment_id IN ({placeholders}) AND record_type = 'MASTER_PROVENANCE'
                    ORDER BY id ASC;
                    """,
                    tuple(chunk),
                )
                for pr in cursor.fetchall():
                    try:
                        prov_by_exp[pr["experiment_id"]] = json.loads(pr["provenance_json"])
                    except Exception:
                        pass

                try:
                    cursor.execute(
                        f"""
                        SELECT experiment_id, replay_status, executed_at_utc
                        FROM replay_verifications WHERE experiment_id IN ({placeholders})
                        ORDER BY executed_at_utc ASC;
                        """,
                        tuple(chunk),
                    )
                    for rpr in cursor.fetchall():
                        replay_by_exp[rpr["experiment_id"]] = str(rpr["replay_status"])
                except Exception:
                    pass

        summaries: List[ExperimentSummaryResponse] = []
        for r in rows:
            eid = r["experiment_id"]
            manifest_raw: Dict[str, Any] = {}
            try:
                manifest_raw = json.loads(r["manifest_json"]) if r.get("manifest_json") else {}
            except Exception:
                manifest_raw = {}

            reps_cfg = manifest_raw.get("representations") or {}
            rep0_cfg = (reps_cfg.get("REP_0") or {}).get("representation") or {}
            comp0_cfg = (reps_cfg.get("REP_0") or {}).get("composition") or {}
            anal_cfg = manifest_raw.get("analysis_specification") or {}
            study_p = rep0_cfg.get("study_period") or {}
            bbox = rep0_cfg.get("bounding_box") or {}
            prot_val = anal_cfg.get("prot_threshold")
            if prot_val is not None:
                try:
                    prot_val = float(prot_val)
                except Exception:
                    prot_val = None

            prov_dict = prov_by_exp.get(eid) or {}
            src_prov = prov_dict.get("source_provenance") or {}
            trans_params = (prov_dict.get("transformation_provenance") or {}).get("transformation_parameters") or {}
            exec_mode: Optional[str] = None
            if src_prov:
                prod = str(src_prov.get("product_type") or "")
                surl = str(src_prov.get("source_url") or "")
                if "Synthetic" in prod or "synthetic" in surl.lower():
                    exec_mode = "synthetic"
                else:
                    n_avail = int(trans_params.get("n_available_observations") or 0)
                    n_exp = int(trans_params.get("n_expected_observations") or 0)
                    if n_avail > 0 and n_exp > 0 and n_avail < n_exp:
                        exec_mode = f"partial_archive ({n_avail}/{n_exp} days)"
                    else:
                        exec_mode = "full_archive"

            comp_rows = comps_by_exp.get(eid, [])
            overall_stability: Optional[str] = None
            rsi_score: Optional[float] = None
            dominant_dim: Optional[str] = None

            if comp_rows:
                stab_dict: Dict[str, StabilityClassificationResult] = {}
                dim_by_rep: Dict[str, str] = {}
                for cr in comp_rows:
                    alt_id = cr["alternative_id"]
                    dim_by_rep[alt_id] = cr["changed_dimension"]
                    if cr["status"] == "SUCCESS" and cr.get("details_json"):
                        try:
                            dtl = json.loads(cr["details_json"])
                            st = dtl.get("stability_classification")
                            if isinstance(st, dict):
                                stab_dict[alt_id] = StabilityClassificationResult.model_validate(st)
                        except Exception:
                            pass

                if stab_dict:
                    expected_comps = len(manifest_raw.get("comparisons") or comp_rows)
                    if any(s.status == StabilityStatus.DIRECTIONAL_REVERSAL for s in stab_dict.values()):
                        overall_stability = "DIRECTIONAL_REVERSAL"
                    elif (
                        all(s.status == StabilityStatus.STABLE for s in stab_dict.values())
                        and len(stab_dict) == expected_comps
                    ):
                        overall_stability = "STABLE"
                    elif any(s.status == StabilityStatus.UNSTABLE for s in stab_dict.values()):
                        overall_stability = "UNSTABLE"
                    else:
                        overall_stability = "INCONCLUSIVE"

                    try:
                        rsi_eval = compute_rsi(
                            stab_dict,
                            prot_threshold=float(prot_val) if prot_val is not None else DEFAULT_PROT_THRESHOLD,
                            total_expected_reps=expected_comps,
                            dimension_by_rep=dim_by_rep,
                        )
                        rsi_score = float(rsi_eval.rsi_final)
                    except Exception:
                        pass

                    try:
                        attr_eval = compute_multidimensional_attribution(
                            stab_dict,
                            dimension_by_rep=dim_by_rep,
                        )
                        dominant_dim = attr_eval.dominant_dimension
                    except Exception:
                        pass

            rep0_row = rep0_by_exp.get(eid) or {}
            summaries.append(
                ExperimentSummaryResponse(
                    experiment_id=eid,
                    name=r["name"],
                    description=manifest_raw.get("description"),
                    research_question=manifest_raw.get("research_question"),
                    status=r["status"],
                    is_full_success=bool(r["is_full_success"]),
                    is_partial_scientific_failure=bool(r["is_partial_scientific_failure"]),
                    created_at_utc=r["created_at_utc"],
                    started_at_utc=r.get("started_at_utc"),
                    completed_at_utc=r.get("completed_at_utc"),
                    duration_seconds=r.get("duration_seconds"),
                    manifest_hash=r["manifest_hash"],
                    global_seed=int(r["global_seed"]),
                    error_message=r.get("error_message"),
                    execution_mode=exec_mode,
                    overall_stability=overall_stability,
                    rsi_score=rsi_score,
                    dominant_dimension=dominant_dim,
                    baseline_trend=rep0_row.get("regional_trend"),
                    baseline_hac_se=rep0_row.get("hac_se"),
                    prot_threshold=prot_val,
                    start_date=study_p.get("start_date"),
                    end_date=study_p.get("end_date"),
                    bounding_box={k: float(v) for k, v in bbox.items()} if bbox else None,
                    n_representations=len(reps_cfg) if reps_cfg else None,
                    n_comparisons=len(manifest_raw.get("comparisons") or []) if manifest_raw else None,
                    latest_replay_status=replay_by_exp.get(eid),
                    dataset_name=src_prov.get("dataset_name") or comp0_cfg.get("source_dataset"),
                )
            )
        return summaries

    def count_experiments(self, tenant_id: str) -> Dict[str, int]:
        """Return lightweight lifecycle counts for a tenant without loading full rows.

        Executes a single aggregating SQL query so the caller pays no
        per-experiment serialization cost — suitable for high-frequency
        dashboard polling.

        Returns a dict with keys: total, running, completed, failed.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        _RUNNING_STATES = ("CREATED", "VALIDATING", "QUEUED", "RUNNING", "CANCELLING")
        _COMPLETED_STATES = ("COMPLETED", "PARTIAL_FAILURE")
        _FAILED_STATES = ("FAILED", "CANCELLED")
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status, COUNT(*) FROM experiments WHERE tenant_id = ? GROUP BY status;",
                (valid_tenant,),
            )
            by_status: Dict[str, int] = {str(r[0]): int(r[1]) for r in cursor.fetchall()}
        return {
            "total": sum(by_status.values()),
            "running": sum(by_status.get(s, 0) for s in _RUNNING_STATES),
            "completed": sum(by_status.get(s, 0) for s in _COMPLETED_STATES),
            "failed": sum(by_status.get(s, 0) for s in _FAILED_STATES),
        }

    def list_experiments(self, tenant_id: str, limit: int = 50) -> List[ExperimentSummaryResponse]:
        """List experiments from SQLite persistence, strictly isolated by tenant."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        rows = self.db.list_experiments(tenant_id=valid_tenant, limit=limit)
        return self._enrich_experiment_rows(rows, valid_tenant)

    def list_experiments_history(
        self,
        tenant_id: str,
        limit: int = 25,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None,
        stability: Optional[str] = None,
        dataset_mode: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: str = "created_at_utc",
        sort_dir: str = "desc",
    ) -> PaginatedExperimentHistoryResponse:
        """Filtered, sorted, and paginated historical experiment listing scoped to a tenant."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        sort_cols = {
            "created_at_utc": "created_at_utc",
            "name": "name",
            "status": "status",
            "duration_seconds": "duration_seconds",
        }
        col_sql = sort_cols.get(sort_by, "created_at_utc")
        dir_sql = "ASC" if str(sort_dir).lower() == "asc" else "DESC"

        where_clauses = ["tenant_id = ?"]
        params: List[Any] = [valid_tenant]
        if search and search.strip():
            escaped_q = (
                search.strip()
                .lower()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            term = f"%{escaped_q}%"
            where_clauses.append(
                "(LOWER(name) LIKE ? ESCAPE '\\' "
                "OR LOWER(COALESCE(json_extract(manifest_json,'$.research_question'),'')) LIKE ? ESCAPE '\\' "
                "OR LOWER(COALESCE(json_extract(manifest_json,'$.description'),'')) LIKE ? ESCAPE '\\' "
                "OR LOWER(experiment_id) LIKE ? ESCAPE '\\')"
            )
            params.extend([term, term, term, term])
        if status and status.strip() and status.upper() != "ALL":
            where_clauses.append("status = ?")
            params.append(status.strip().upper())
        if date_from and date_from.strip():
            where_clauses.append("SUBSTR(created_at_utc, 1, 10) >= ?")
            params.append(date_from.strip())
        if date_to and date_to.strip():
            where_clauses.append("SUBSTR(created_at_utc, 1, 10) <= ?")
            params.append(date_to.strip())

        where_sql = " AND ".join(where_clauses)
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"SELECT * FROM experiments WHERE {where_sql} ORDER BY {col_sql} {dir_sql};",
                tuple(params),
            )
            all_rows = [dict(r) for r in cursor.fetchall()]

        needs_post_filter = bool(
            (stability and stability.upper() != "ALL")
            or (dataset_mode and dataset_mode.lower() in ("empirical", "synthetic"))
        )
        if not needs_post_filter:
            total = len(all_rows)
            page_rows = all_rows[offset : offset + limit]
            items = self._enrich_experiment_rows(page_rows, valid_tenant)
            return PaginatedExperimentHistoryResponse(
                items=items,
                total=total,
                limit=limit,
                offset=offset,
                has_more=(offset + len(items)) < total,
            )

        enriched = self._enrich_experiment_rows(all_rows, valid_tenant)
        filtered = []
        for item in enriched:
            if stability and stability.upper() != "ALL":
                if (item.overall_stability or "").upper() != stability.upper():
                    continue
            if dataset_mode and dataset_mode.lower() in ("empirical", "synthetic"):
                mode_val = (item.execution_mode or "").lower()
                is_syn = mode_val == "synthetic"
                is_emp = mode_val.startswith("full_archive") or mode_val.startswith("partial_archive") or mode_val == "empirical"
                if dataset_mode.lower() == "synthetic" and not is_syn:
                    continue
                if dataset_mode.lower() == "empirical" and not is_emp:
                    continue
            filtered.append(item)

        total = len(filtered)
        page_items = filtered[offset : offset + limit]
        return PaginatedExperimentHistoryResponse(
            items=page_items,
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(page_items)) < total,
        )

    def get_workspace_summary(
        self,
        tenant_id: str,
        dataset_service: Optional[DatasetService] = None,
    ) -> WorkspaceSummaryResponse:
        """Compile authoritative dataset, lifecycle count, and latest scientific findings for Overview."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        ds_svc = dataset_service or DatasetService()
        ds_info = ds_svc.get_dataset_info()
        ds_cov = ds_svc.get_dataset_coverage(n_points=10)

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status, COUNT(*) FROM experiments WHERE tenant_id = ? GROUP BY status;",
                (valid_tenant,),
            )
            counts_by_status = {str(r[0]): int(r[1]) for r in cursor.fetchall()}
            cursor.execute(
                """
                SELECT * FROM experiments
                WHERE tenant_id = ? AND status IN ('COMPLETED', 'PARTIAL_FAILURE')
                ORDER BY created_at_utc DESC LIMIT 1;
                """,
                (valid_tenant,),
            )
            latest_done_row = cursor.fetchone()
            latest_replay_row = None
            try:
                cursor.execute(
                    """
                    SELECT replay_id, replay_status, executed_at_utc
                    FROM replay_verifications
                    WHERE tenant_id = ?
                    ORDER BY executed_at_utc DESC LIMIT 1;
                    """,
                    (valid_tenant,),
                )
                latest_replay_row = cursor.fetchone()
            except Exception:
                latest_replay_row = None
            controlled_inv_total = 0
            try:
                cursor.execute(
                    "SELECT COUNT(*) FROM controlled_investigations WHERE tenant_id = ?;",
                    (valid_tenant,),
                )
                row = cursor.fetchone()
                if row:
                    controlled_inv_total = int(row[0])
            except Exception:
                controlled_inv_total = 0

        total_exps = sum(counts_by_status.values())
        running_exps = sum(
            counts_by_status.get(s, 0)
            for s in ("CREATED", "VALIDATING", "QUEUED", "RUNNING", "CANCELLING")
        )

        latest_scientific: Optional[WorkspaceLatestScientificSummary] = None
        if latest_done_row is not None:
            done_exp_id = str(latest_done_row["experiment_id"])
            try:
                res = self.get_experiment_results(done_exp_id, tenant_id=valid_tenant)
                rep0 = res.representations.get("REP_0")
                category_counts = {category: 0 for category in _SIX_SCIENTIFIC_CATEGORIES}
                for comparison in res.comparisons.values():
                    category = comparison.conclusion_category or _presentation_conclusion_category(
                        status=comparison.status,
                        stability_status=comparison.stability_status,
                        is_directional_reversal=comparison.is_directional_reversal,
                        detail={},
                        error_message=comparison.error_message,
                    )
                    if category in category_counts:
                        category_counts[category] += 1
                stable_cnt = category_counts["STABLE"]
                inconc = category_counts["INCONCLUSIVE"]
                unstab = category_counts["UNSTABLE"]
                rev_cnt = category_counts["DIRECTIONAL_REVERSAL"]
                diag_statuses: Dict[str, str] = {}
                for rid, rep in res.representations.items():
                    s_diag = rep.seasonal_diagnostic or (
                        rep.coverage_diagnostics.get("seasonal_diagnostic")
                        if isinstance(rep.coverage_diagnostics, dict)
                        else None
                    )
                    if isinstance(s_diag, dict) and s_diag.get("status"):
                        diag_statuses[rid] = str(s_diag["status"])

                latest_scientific = WorkspaceLatestScientificSummary(
                    experiment_id=done_exp_id,
                    experiment_name=res.summary.name,
                    created_at_utc=res.summary.created_at_utc,
                    execution_mode=res.summary.execution_mode,
                    overall_stability=res.summary.overall_stability,
                    rsi_final=res.rsi.rsi_final if res.rsi else None,
                    rsi_dimension_equal=res.rsi.rsi_dimension_equal if res.rsi else None,
                    rsi_category=res.rsi.qualitative_category if res.rsi else None,
                    rsi_qualitative_provisional=True,
                    rsi_formula_spec="SDR-008 Option A",
                    baseline_trend=rep0.regional_trend if rep0 else None,
                    baseline_hac_se=rep0.hac_se if rep0 else None,
                    baseline_p_value=rep0.p_value if rep0 else None,
                    dominant_dimension=(
                        res.multidimensional_attribution.dominant_dimension
                        if res.multidimensional_attribution
                        else None
                    ),
                    temporal_weight=(
                        res.multidimensional_attribution.weight_temporal
                        if res.multidimensional_attribution
                        else None
                    ),
                    spatial_weight=(
                        res.multidimensional_attribution.weight_spatial
                        if res.multidimensional_attribution
                        else None
                    ),
                    sampling_weight=(
                        res.multidimensional_attribution.weight_sampling
                        if res.multidimensional_attribution
                        else None
                    ),
                    temporal_impact=(
                        res.multidimensional_attribution.temporal_impact
                        if res.multidimensional_attribution
                        else None
                    ),
                    spatial_impact=(
                        res.multidimensional_attribution.spatial_impact
                        if res.multidimensional_attribution
                        else None
                    ),
                    sampling_impact=(
                        res.multidimensional_attribution.sampling_impact
                        if res.multidimensional_attribution
                        else None
                    ),
                    stable_count=stable_cnt,
                    inconclusive_count=inconc,
                    unstable_count=unstab,
                    reversal_count=rev_cnt,
                    unsupported_count=category_counts["UNSUPPORTED"],
                    missing_or_ineligible_count=category_counts["MISSING_OR_INELIGIBLE"],
                    seasonal_diagnostic_statuses=diag_statuses,
                    unsupported_dimensions=["multi_sensor_satellite", "in_situ_argo", "depth_representation"],
                )
            except Exception as exc:
                logger.warning(f"Failed enriching latest scientific summary for {done_exp_id}: {exc}")

        return WorkspaceSummaryResponse(
            dataset=WorkspaceDatasetSummary(
                dataset_id=ds_info.dataset_id,
                dataset_name=ds_info.dataset_name,
                product_type=ds_info.product_type,
                version=ds_info.version,
                study_domain=ds_info.study_domain,
                spatial_resolution=ds_info.spatial_resolution,
                start_date=ds_cov.study_period_start,
                end_date=ds_cov.study_period_end,
                total_expected_days=ds_cov.total_expected_days,
                unique_available_valid_dates=ds_cov.unique_available_valid_dates,
                missing_date_count=ds_cov.missing_date_count,
                invalid_file_count=ds_cov.invalid_file_count,
                duplicate_file_count=ds_cov.duplicate_file_count,
                temporal_coverage_pct=ds_cov.temporal_coverage_pct,
                mean_spatial_coverage_pct=ds_cov.mean_spatial_coverage_pct,
                effective_ocean_area_km2=ds_info.effective_ocean_area_km2,
                admitted_ocean_cells=ds_info.admitted_ocean_cells,
                is_complete_archive=ds_cov.is_complete_archive,
            ),
            experiments=WorkspaceExperimentCounts(
                total=total_exps,
                completed=counts_by_status.get("COMPLETED", 0),
                failed=counts_by_status.get("FAILED", 0),
                partial_failure=counts_by_status.get("PARTIAL_FAILURE", 0),
                running=running_exps,
                cancelled=counts_by_status.get("CANCELLED", 0),
                controlled_investigations_total=controlled_inv_total,
                latest_replay_status=str(latest_replay_row[1]) if latest_replay_row else None,
                latest_replay_id=str(latest_replay_row[0]) if latest_replay_row else None,
                latest_replay_at_utc=str(latest_replay_row[2]) if latest_replay_row else None,
            ),
            latest_scientific=latest_scientific,
        )

    def _gather_multisource_report_data(self, tenant_id: str, exp_id: str) -> Dict[str, Any]:
        """Collect available multisource datasets, compatibility assessments, and replay verifications for reporting."""
        data: Dict[str, Any] = {
            "datasets": [],
            "argo_summary": None,
            "noaa_argo_colocation": None,
            "rama_summary": None,
            "boboa_summary": None,
            "compatibility_matrix": [],
            "replay_status": None,
        }
        try:
            from oceanx.api.services.multisource_service import MultisourceService, NOAA_BASELINE_ID
            from oceanx.oceanx_engine.config.settings import get_cache_dir, get_data_dir, get_sources_dir

            db_parent = self.db.db_path.parent if hasattr(self.db, "db_path") else None
            explicit_data_dir = getattr(self, "data_dir", None)
            if explicit_data_dir is not None:
                base_dir = Path(explicit_data_dir)
            elif os.environ.get("OCEANX_DATA_DIR") or os.environ.get("OCEANX_CACHE_DIR"):
                base_dir = get_data_dir()
            elif db_parent is not None:
                base_dir = db_parent
            else:
                base_dir = get_data_dir()

            if (
                os.environ.get("OCEANX_CACHE_DIR")
                or os.environ.get("OCEANX_DATA_DIR")
                or base_dir.resolve() == get_data_dir().resolve()
            ):
                resolved_cache_dir = get_cache_dir()
            else:
                resolved_cache_dir = base_dir / "cache"

            if (
                os.environ.get("OCEANX_SOURCES_DIR")
                or os.environ.get("OCEANX_DATA_DIR")
                or base_dir.resolve() == get_data_dir().resolve()
            ):
                resolved_sources_dir = get_sources_dir()
            else:
                resolved_sources_dir = base_dir / "sources"

            ms_service = MultisourceService(
                data_dir=base_dir,
                cache_dir=resolved_cache_dir,
                sources_dir=resolved_sources_dir,
                read_only=True,
            )
            data["catalog_checked"] = True
            data["resolved_data_dir"] = str(base_dir)
            data["resolved_cache_dir"] = str(resolved_cache_dir)
            datasets = ms_service.list_datasets(tenant_id=tenant_id)
            data["datasets"] = [d.model_dump() for d in datasets]

            for d in datasets:
                if d.source_dataset_id == NOAA_BASELINE_ID:
                    continue
                if d.source_system.value == "argo" and ("Full" in d.dataset_label or d.depth_range.depth_scope.value == "full_profile"):
                    data["argo_summary"] = {
                        "dataset_id": d.source_dataset_id,
                        "label": d.dataset_label,
                        "platforms": d.platform_or_station_count,
                        "profiles": len(d.profile_summaries),
                        "raw_levels": d.qc_accounting.total_raw_measurements,
                        "accepted_measurements": d.qc_accounting.accepted_measurements,
                        "rejected_qc": d.qc_accounting.rejected_qc_measurements,
                        "rejected_nan": getattr(d.qc_accounting, "rejected_missing_or_nan", 0),
                        "depth_min_m": d.depth_range.min_depth_m,
                        "depth_max_m": d.depth_range.max_depth_m,
                        "vertical_bins": [b.model_dump() for b in d.vertical_bins],
                    }
                    try:
                        eval_res = ms_service.evaluate_compatibility(
                            baseline_dataset_id=NOAA_BASELINE_ID,
                            comparison_dataset_id=d.source_dataset_id,
                            tenant_id=tenant_id,
                            persist=False,
                        )
                        data["compatibility_matrix"].append(eval_res["report"])
                        data["noaa_argo_colocation"] = eval_res.get("colocated_diagnostic") or {
                            "status": "UNAVAILABLE",
                            "colocated_pairs": 0,
                            "matched_noaa_dates": 0,
                            "note": "Colocation diagnostic unavailable for the configured dataset/cache.",
                        }
                    except Exception as exc:
                        logger.warning(f"Error evaluating compatibility for {d.source_dataset_id}: {exc}")

                elif d.source_system.value == "rama":
                    first_stat = d.station_summaries[0] if d.station_summaries else None
                    first_prof = d.profile_summaries[0] if d.profile_summaries else None
                    coord_str = (
                        f"{abs(first_stat.latitude):.1f}°{'S' if first_stat.latitude < 0 else 'N'}, "
                        f"{abs(first_stat.longitude):.1f}°{'W' if first_stat.longitude < 0 else 'E'}"
                        if first_stat
                        else None
                    )
                    if "BOBOA" in d.dataset_label or "boboa" in d.source_dataset_id:
                        rej_nan = getattr(d.qc_accounting, "rejected_missing_or_nan", 0)
                        acc_cnt = d.qc_accounting.accepted_measurements
                        valid_obs_sample = None
                        if acc_cnt > 0 and (first_prof or first_stat):
                            valid_obs_sample = {
                                "time": first_prof.timestamp_utc if first_prof else first_stat.start_utc,
                                "sst_degC": (
                                    first_prof.near_surface_temp_degC
                                    if (first_prof and first_prof.near_surface_temp_degC is not None)
                                    else (first_stat.mean_surface_temp_degC if first_stat else None)
                                ),
                                "depth_m": (
                                    first_prof.min_depth_m
                                    if (first_prof and first_prof.min_depth_m is not None)
                                    else (
                                        first_stat.available_depths_m[0]
                                        if (first_stat and first_stat.available_depths_m)
                                        else None
                                    )
                                ),
                            }
                        data["boboa_summary"] = {
                            "dataset_id": d.source_dataset_id,
                            "label": d.dataset_label,
                            "location": coord_str,
                            "temporal_start": d.temporal_extent.start_utc if d.temporal_extent else None,
                            "temporal_end": d.temporal_extent.end_utc if d.temporal_extent else None,
                            "stations": [s.model_dump() for s in d.station_summaries],
                            "total_records": d.qc_accounting.total_raw_measurements,
                            "accepted_measurements": acc_cnt,
                            "rejected_nan": rej_nan,
                            "valid_observation": valid_obs_sample,
                            "warning": (
                                f"Sparse telemetry ({rej_nan} NaNs rejected; {acc_cnt} valid observation(s)); "
                                "insufficient for time series."
                            ),
                        }
                    else:
                        st_id = first_stat.platform_or_station_id if first_stat else None
                        data["rama_summary"] = {
                            "dataset_id": d.source_dataset_id,
                            "label": d.dataset_label,
                            "station_id": st_id,
                            "wmo_platform_code": first_stat.wmo_platform_code if first_stat else None,
                            "location": f"{coord_str} (Tropical Indian Ocean)" if coord_str else None,
                            "stations": [s.model_dump() for s in d.station_summaries],
                            "accepted_measurements": d.qc_accounting.accepted_measurements,
                            "depths": first_stat.available_depths_m if first_stat else [],
                            "warning": (
                                f"Station {st_id or 'RAMA'} sits at {coord_str or 'out-of-domain coordinates'}, "
                                "outside Bay of Bengal (5°–15°N, 80°–90°E)."
                            ),
                        }
                    try:
                        eval_res = ms_service.evaluate_compatibility(
                            baseline_dataset_id=NOAA_BASELINE_ID,
                            comparison_dataset_id=d.source_dataset_id,
                            tenant_id=tenant_id,
                            persist=False,
                        )
                        data["compatibility_matrix"].append(eval_res["report"])
                    except Exception as exc:
                        logger.warning(f"Error evaluating compatibility for {d.source_dataset_id}: {exc}")
        except Exception as exc:
            logger.warning(f"Could not load multisource service for report: {exc}")

        try:
            replays = self.db.get_replay_verifications(exp_id, tenant_id=tenant_id)
            data["replay_status"] = replays[0] if replays else None
        except Exception as exc:
            logger.warning(f"Error querying replay_verifications for {exp_id}: {exc}")
            data["replay_status"] = {
                "replay_status": "ERROR",
                "experiment_id": exp_id,
                "error_message": f"Failed to read replay verification ledger: {exc}",
            }

        return data

    def get_report_preview(self, exp_id: str, tenant_id: str) -> ReportPreviewResponse:
        """Build authoritative Markdown and structured JSON scientific report preview."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        pkg = self.export_experiment(exp_id, export_format="json", tenant_id=valid_tenant)
        ms_data = pkg.get("multisource") or self._gather_multisource_report_data(valid_tenant, exp_id)
        gen = StabilityReportGenerator(pkg, multisource_data=ms_data)
        json_report = gen.generate_json_report()
        md_report = gen.generate_markdown_report()
        summary = pkg["experiment"]["summary"]
        return ReportPreviewResponse(
            experiment_id=exp_id,
            experiment_name=summary.get("name") or exp_id,
            execution_mode=summary.get("execution_mode"),
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
            markdown=md_report,
            json_report=json_report,
        )

    def get_experiment_summary(self, exp_id: str, tenant_id: str) -> ExperimentSummaryResponse:
        """Retrieve single experiment summary, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        r = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if not r:
            raise KeyError(f"Experiment '{exp_id}' not found.")
        return self._enrich_experiment_rows([r], valid_tenant)[0]

    def get_lifecycle_events(self, exp_id: str, tenant_id: str) -> List[LifecycleEventResponse]:
        """Retrieve full event timeline for an experiment, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        exp = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if not exp:
            raise KeyError(f"Experiment '{exp_id}' not found.")
        events = self.db.get_experiment_lifecycle_history(exp_id, tenant_id=valid_tenant)
        return [
            LifecycleEventResponse(
                event_id=e.event_id,
                timestamp_utc=e.timestamp_utc,
                previous_state=e.previous_state.value if e.previous_state else None,
                new_state=e.new_state.value,
                event_type=e.event_type,
                diagnostic_info=e.diagnostic_info,
            )
            for e in events
        ]

    def get_experiment_results(self, exp_id: str, tenant_id: str) -> ExperimentResultsResponse:
        """Retrieve detailed scientific findings and comparative stability metrics, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        exp_row = self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant)
        if not exp_row:
            raise KeyError(f"Experiment '{exp_id}' not found.")
        summary = self.get_experiment_summary(exp_id, tenant_id=valid_tenant)

        manifest = self._parse_stored_manifest(exp_row)
        prot_threshold = (
            float(manifest.analysis_specification.prot_threshold)
            if manifest and manifest.analysis_specification
            else DEFAULT_PROT_THRESHOLD
        )
        expected_comparisons = len(manifest.comparisons) if manifest and manifest.comparisons else 4

        rep_dict: Dict[str, RepresentationDetailResponse] = {}
        comp_dict: Dict[str, ComparisonDetailResponse] = {}

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM representations WHERE experiment_id = ?;", (exp_id,))
            for row in cursor.fetchall():
                rep_id = row["rep_id"]
                res_obj = json.loads(row["result_json"]) if row["result_json"] else {}
                hac = res_obj.get("hac_inference") or {}
                boot = res_obj.get("bootstrap_result") or {}
                reg_sum = res_obj.get("regional_summary") or {}
                cov = res_obj.get("coverage_diagnostics") or {}

                manifest_rep_cfg = manifest.representations.get(rep_id) if manifest else None
                default_temp_res = manifest_rep_cfg.representation.temporal_resolution if manifest_rep_cfg else "daily"
                default_spat_res = float(manifest_rep_cfg.representation.spatial_resolution) if manifest_rep_cfg else 0.25

                raw_rep_name = res_obj.get("config", {}).get("name")
                default_rep_name = (
                    FROZEN_REPRESENTATIONS[rep_id].name
                    if rep_id in FROZEN_REPRESENTATIONS
                    else rep_id
                )
                resolved_rep_name = (
                    raw_rep_name
                    if (isinstance(raw_rep_name, str) and raw_rep_name.strip() and raw_rep_name != rep_id)
                    else default_rep_name
                )

                sanitized_cov = _sanitize_json_floats(cov) if cov else {}
                sanitized_diag = _sanitize_json_floats(cov.get("seasonal_diagnostic")) if cov else None
                sanitized_spatial = _sanitize_json_floats(res_obj.get("spatial_parameter_summary", {}) or {})

                rep_dict[rep_id] = RepresentationDetailResponse(
                    rep_id=rep_id,
                    name=resolved_rep_name,
                    status=row["status"],
                    temporal_resolution=res_obj.get("config", {}).get("representation", {}).get("temporal_resolution", default_temp_res),
                    spatial_resolution=float(res_obj.get("config", {}).get("representation", {}).get("spatial_resolution", default_spat_res)),
                    regional_trend=_finite_float(row["regional_trend"]),
                    hac_se=_finite_float(row["hac_se"]),
                    p_value=_finite_float(hac.get("p_value")) if hac else None,
                    t_stat=_finite_float(hac.get("t_stat")) if hac else None,
                    seasonal_amplitude=_finite_float(row["seasonal_amplitude"]),
                    seasonal_phase_rad=_finite_float(row["seasonal_phase_rad"]),
                    ci_90_lower=_finite_float(hac.get("ci_90_lower")) if hac else None,
                    ci_90_upper=_finite_float(hac.get("ci_90_upper")) if hac else None,
                    ci_95_lower=_finite_float(hac.get("ci_95_lower")) if hac else None,
                    ci_95_upper=_finite_float(hac.get("ci_95_upper")) if hac else None,
                    bootstrap_trend_mean=_finite_float(boot.get("trend_boot_mean")) if boot else None,
                    bootstrap_trend_se=_finite_float(boot.get("trend_boot_se")) if boot else None,
                    n_observations=reg_sum.get("n_timesteps") if reg_sum else None,
                    rmse=_finite_float(hac.get("rmse")) if hac else None,
                    r_squared=_finite_float(hac.get("r_squared")) if hac else None,
                    effective_ocean_area_km2=_finite_float(cov.get("effective_ocean_area_km2")) if cov else None,
                    mean_coverage_percentage=_finite_float(cov.get("mean_coverage_percentage")) if cov else None,
                    valid_pixel_count=cov.get("valid_analyzed_cells") if cov else None,
                    eligible_ocean_cells=cov.get("eligible_ocean_cells") if cov else None,
                    spatial_coverage=_finite_float(cov.get("spatial_coverage")) if cov else None,
                    daily_spatial_coverage=_finite_float(
                        cov.get("daily_spatial_coverage")
                        if cov and cov.get("daily_spatial_coverage") is not None
                        else (
                            float(cov["mean_coverage_percentage"]) / 100.0
                            if cov and cov.get("mean_coverage_percentage") is not None
                            else None
                        )
                    ),
                    pixel_union_spatial_coverage=_finite_float(
                        cov.get("pixel_union_spatial_coverage")
                        if cov and cov.get("pixel_union_spatial_coverage") is not None
                        else (cov.get("spatial_coverage") if cov else None)
                    ),
                    temporal_completeness=_finite_float(cov.get("temporal_completeness")) if cov else None,
                    coverage_diagnostics=sanitized_cov,
                    seasonal_diagnostic=sanitized_diag,
                    warnings=res_obj.get("warnings", []),
                    spatial_parameter_summary=sanitized_spatial,
                    dimension_role=(
                        cov.get("dimension_role")
                        or (manifest_rep_cfg.representation.dimension_role if manifest_rep_cfg else None)
                    ),
                    sampling_density=_finite_float(
                        cov.get("sampling_density")
                        if cov and cov.get("sampling_density") is not None
                        else (manifest_rep_cfg.representation.sampling_density if manifest_rep_cfg else None)
                    ),
                    sampling_strategy=(
                        cov.get("sampling_strategy")
                        or (manifest_rep_cfg.representation.sampling_strategy if manifest_rep_cfg else None)
                    ),
                    sampling_seed=(
                        cov.get("sampling_seed")
                        if cov and cov.get("sampling_seed") is not None
                        else (manifest_rep_cfg.representation.sampling_seed if manifest_rep_cfg else None)
                    ),
                    provenance_hash=row["provenance_hash"],
                    error_message=row["error_message"],
                )

            stability_dict: Dict[str, StabilityClassificationResult] = {}
            cursor.execute("SELECT * FROM comparisons WHERE experiment_id = ?;", (exp_id,))
            for row in cursor.fetchall():
                comp_id = row["comparison_id"]
                dtl = json.loads(row["details_json"]) if row["details_json"] else {}
                p_inf = dtl.get("paired_inference") or {}
                stab = dtl.get("stability_classification") or {}
                spat = dtl.get("spatial_comparison") or {}
                attr = dtl.get("attribution") or {}

                tost_data = stab.get("tost_result") if stab else None
                tost_obj = None
                if tost_data:
                    try:
                        tost_obj = TOSTDetailResponse.model_validate(tost_data)
                    except Exception:
                        pass

                if stab and row["status"] == "SUCCESS":
                    try:
                        stab_cls = StabilityClassificationResult.model_validate(stab)
                        stability_dict[row["alternative_id"]] = stab_cls
                    except Exception:
                        pass

                eff_se = _finite_float(tost_obj.se) if tost_obj is not None else None
                se_method = (
                    tost_obj.se_method
                    if tost_obj is not None
                    else (stab.get("uncertainty_method_selected") or dtl.get("uncertainty_method_selected"))
                )
                unc_selected = dtl.get("uncertainty_method_selected") or (
                    stab.get("uncertainty_method_selected") if stab else None
                )
                method_b_eval = _sanitize_json_floats(
                    dtl.get("method_b_evaluation") or (stab.get("method_b_evaluation") if stab else None)
                )
                indep_se = _finite_float(p_inf.get("independent_se_diff"))

                comp_dict[comp_id] = ComparisonDetailResponse(
                    comparison_id=comp_id,
                    baseline_id=row["baseline_id"],
                    alternative_id=row["alternative_id"],
                    changed_dimension=row["changed_dimension"],
                    fixed_dimensions=dtl.get("fixed_dimensions", {}),
                    status=row["status"],
                    delta_trend=_finite_float(row["delta_trend"]),
                    paired_se=_finite_float(row["paired_se"]),
                    effective_se=eff_se,
                    se_method=se_method,
                    uncertainty_method_selected=unc_selected,
                    independent_se_diff=indep_se,
                    se_baseline=_finite_float(p_inf.get("se_baseline")),
                    se_alternative=_finite_float(p_inf.get("se_alternative")),
                    se_upper_bound=_finite_float(p_inf.get("se_upper_bound")),
                    tost_p_value=_finite_float(row["tost_p_value"]),
                    stability_status=row["stability_status"],
                    conclusion_category=_presentation_conclusion_category(
                        status=row["status"],
                        stability_status=row["stability_status"],
                        is_directional_reversal=bool(row["is_directional_reversal"]),
                        detail=dtl,
                        error_message=row["error_message"],
                    ),
                    is_directional_reversal=bool(row["is_directional_reversal"]),
                    paired_ci_90=_finite_pair(stab.get("paired_ci_90")) if stab and "paired_ci_90" in stab else None,
                    paired_ci_95=_finite_pair(stab.get("paired_ci_95")) if stab and "paired_ci_95" in stab else None,
                    spatial_mae=_finite_float(spat.get("mean_absolute_difference")) if spat else None,
                    spatial_rmsd=_finite_float(spat.get("rmsd")) if spat else None,
                    pattern_correlation=_finite_float(spat.get("pattern_correlation")) if spat else None,
                    attribution=_sanitize_json_floats(attr),
                    method_b_evaluation=method_b_eval,
                    justification=stab.get("justification") if stab else None,
                    tost_result=tost_obj,
                    paired_support_summary=_sanitize_json_floats(dtl.get("paired_support_summary") or {}),
                    error_message=row["error_message"],
                )

        rsi_resp = None
        multi_attr_resp = None
        dimension_by_rep = {
            c.alternative_id: c.changed_dimension
            for c in manifest.comparisons
        } if manifest and manifest.comparisons else {
            c.alternative_id: c.changed_dimension
            for c in comp_dict.values()
        }
        evidence_cfgs = manifest.representations if manifest and manifest.representations else None
        if stability_dict:
            try:
                rsi_eval = compute_rsi(
                    stability_dict,
                    prot_threshold=prot_threshold,
                    total_expected_reps=expected_comparisons,
                    dimension_by_rep=dimension_by_rep,
                )
                rsi_resp = RSIResponse(
                    rsi_final=rsi_eval.rsi_final,
                    rsi_raw=rsi_eval.rsi_raw,
                    rsi_temporal=rsi_eval.rsi_temporal,
                    rsi_spatial=rsi_eval.rsi_spatial,
                    rsi_sampling=rsi_eval.rsi_sampling,
                    rsi_dimension_equal=rsi_eval.rsi_dimension_equal,
                    dimension_weights_in_rsi=rsi_eval.dimension_weights_in_rsi,
                    coverage_ratio=rsi_eval.coverage_ratio,
                    valid_representations_count=rsi_eval.valid_representations_count,
                    has_directional_reversal=rsi_eval.has_directional_reversal,
                    reversal_penalty_applied=rsi_eval.reversal_penalty_applied,
                    scores_by_rep=rsi_eval.scores_by_rep,
                    qualitative_category=rsi_eval.qualitative_category,
                    interpretation=rsi_eval.interpretation,
                )
                summary.rsi_score = rsi_eval.rsi_final
            except Exception as e_rsi:
                logger.warning(f"Failed to calculate RSI for {exp_id}: {e_rsi}")

            try:
                attr_eval = compute_multidimensional_attribution(
                    stability_dict,
                    dimension_by_rep=dimension_by_rep,
                    evidence_configs=evidence_cfgs,
                )
                multi_attr_resp = MultidimensionalAttributionResponse(
                    temporal_impact=attr_eval.temporal_impact,
                    spatial_impact=attr_eval.spatial_impact,
                    sampling_impact=attr_eval.sampling_impact,
                    weight_temporal=attr_eval.weight_temporal,
                    weight_spatial=attr_eval.weight_spatial,
                    weight_sampling=attr_eval.weight_sampling,
                    dominant_dimension=attr_eval.dominant_dimension,
                    max_discrepancy_rep=attr_eval.max_discrepancy_rep,
                    max_discrepancy_delta=attr_eval.max_discrepancy_delta,
                    temporal_reps_evaluated=attr_eval.temporal_reps_evaluated,
                    spatial_reps_evaluated=attr_eval.spatial_reps_evaluated,
                    sampling_reps_evaluated=attr_eval.sampling_reps_evaluated,
                    single_attributions={k: v.model_dump() for k, v in attr_eval.single_attributions.items()},
                    attribution_statement=attr_eval.attribution_statement,
                    limitations=attr_eval.limitations,
                )
            except Exception as e_attr:
                logger.warning(f"Failed to calculate multidimensional attribution for {exp_id}: {e_attr}")

            if any(s.status == StabilityStatus.DIRECTIONAL_REVERSAL for s in stability_dict.values()):
                summary.overall_stability = "DIRECTIONAL_REVERSAL"
            elif all(s.status == StabilityStatus.STABLE for s in stability_dict.values()) and len(stability_dict) == expected_comparisons:
                summary.overall_stability = "STABLE"
            elif any(s.status == StabilityStatus.UNSTABLE for s in stability_dict.values()):
                summary.overall_stability = "UNSTABLE"
            else:
                summary.overall_stability = "INCONCLUSIVE"

        return ExperimentResultsResponse(
            experiment_id=exp_id,
            summary=summary,
            representations=rep_dict,
            comparisons=comp_dict,
            manifest_hash=summary.manifest_hash,
            rsi=rsi_resp,
            multidimensional_attribution=multi_attr_resp,
        )

    def get_provenance(self, exp_id: str, tenant_id: str) -> ProvenanceResponse:
        """Retrieve master cryptographic provenance record, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        self.get_experiment_summary(exp_id, tenant_id=valid_tenant)

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM provenance_records WHERE experiment_id = ? AND record_type = 'MASTER_PROVENANCE' ORDER BY id DESC LIMIT 1;",
                (exp_id,),
            )
            row = cursor.fetchone()
            if not row:
                cursor.execute(
                    "SELECT * FROM provenance_records WHERE experiment_id = ? ORDER BY id DESC LIMIT 1;",
                    (exp_id,),
                )
                row = cursor.fetchone()
            if not row:
                raise KeyError(f"Provenance record for experiment '{exp_id}' not found.")

            prov_data = json.loads(row["provenance_json"])
            return ProvenanceResponse(
                experiment_id=exp_id,
                canonical_sha256=row["canonical_sha256"],
                source_provenance=prov_data.get("source_provenance", {}),
                transformation_provenance=prov_data.get("transformation_provenance", {}),
                analysis_provenance=prov_data.get("analysis_provenance", {}),
                software_provenance=prov_data.get("software_provenance", {}),
            )

    def get_experiment_provenance(self, exp_id: str, tenant_id: str) -> Optional[ExperimentProvenanceRecord]:
        """Retrieve full domain model provenance record for an experiment, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.db.get_provenance_record(exp_id, tenant_id=valid_tenant)

    def list_artifacts(self, exp_id: str, tenant_id: str) -> List[ArtifactMetadataResponse]:
        """List registered artifacts for a tenant's experiment without leaking filesystem paths."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        if not self.db.get_experiment_summary(safe_exp_id, tenant_id=valid_tenant):
            raise KeyError(f"Experiment '{safe_exp_id}' not found.")

        artifacts = self.db.get_experiment_artifacts(safe_exp_id, tenant_id=valid_tenant)
        responses: List[ArtifactMetadataResponse] = []
        for art in artifacts:
            safe_filename = _artifact_filename(art.file_path)
            responses.append(
                ArtifactMetadataResponse(
                    artifact_id=art.artifact_id,
                    experiment_id=art.experiment_id,
                    associated_id=art.associated_id,
                    artifact_type=art.artifact_type,
                    filename=safe_filename,
                    content_type=_infer_content_type(safe_filename),
                    file_size_bytes=art.file_size_bytes,
                    sha256_checksum=art.sha256_checksum,
                    created_at_utc=art.created_at_utc,
                    download_url=f"/api/v1/experiments/{safe_exp_id}/artifacts/{art.artifact_id}/download",
                )
            )
        return responses

    def resolve_artifact_download(
        self,
        exp_id: str,
        artifact_id: str,
        tenant_id: str,
    ) -> Tuple[ArtifactMetadataResponse, Path]:
        """Resolve an artifact's download path safely with strict tenant and symlink containment."""
        meta, resolved_path = self.db.resolve_artifact_file(
            experiment_id=exp_id,
            artifact_id=artifact_id,
            tenant_id=tenant_id,
        )
        safe_filename = resolved_path.name
        info = ArtifactMetadataResponse(
            artifact_id=meta.artifact_id,
            experiment_id=meta.experiment_id,
            associated_id=meta.associated_id,
            artifact_type=meta.artifact_type,
            filename=safe_filename,
            content_type=_infer_content_type(safe_filename),
            file_size_bytes=meta.file_size_bytes,
            sha256_checksum=meta.sha256_checksum,
            created_at_utc=meta.created_at_utc,
            download_url=f"/api/v1/experiments/{meta.experiment_id}/artifacts/{meta.artifact_id}/download",
        )
        return info, resolved_path

    def cleanup_pending_replay_workspaces(
        self,
        process_inspector: Optional[ProcessIdentityInspector] = None,
    ) -> Dict[str, Any]:
        """
        Safely remove previously preserved replay workspaces only if their tracked worker
        process is now confirmed exited. Never deletes a workspace while its worker is alive.
        """
        cleaned: List[str] = []
        still_active: List[str] = []
        with self._lock:
            pending_items = list(self._pending_replay_cleanups.items())

        temp_root = Path(tempfile.gettempdir()).resolve()
        for rep_id, entry in pending_items:
            proc = entry.get("process")
            ws_path = Path(entry["workspace_path"])
            try:
                ws_resolved = ws_path.resolve()
                safe_ws = ws_path.name.startswith(f"oceanx_replay_{rep_id}_") and ws_resolved.is_relative_to(temp_root)
            except Exception:
                safe_ws = False
            if not safe_ws:
                logger.warning(f"Refusing to clean unsafe pending replay workspace path '{ws_path}' for '{rep_id}'.")
                still_active.append(rep_id)
                continue
            if not _confirm_exited_and_reaped(
                proc,
                entry.get("worker_pid"),
                join_timeout=0.05,
                context=f"cleanup_pending_replay_workspaces({rep_id})",
                expected_create_time_ns=entry.get("worker_create_time_ns"),
                process_inspector=process_inspector or self._process_inspector,
            ):
                still_active.append(rep_id)
                continue
            _remove_tree_with_retry(ws_path)
            if not ws_path.exists():
                cleaned.append(rep_id)
                with self._lock:
                    self._pending_replay_cleanups.pop(rep_id, None)
                exp_id_ref = entry.get("experiment_id")
                tenant_ref = entry.get("tenant_id")
                if exp_id_ref and tenant_ref:
                    try:
                        row = self.db.get_replay_verification(exp_id_ref, rep_id, tenant_id=tenant_ref)
                        if row:
                            job_state = self._row_to_replay_job_status(row)
                            updated_state = job_state.model_copy(
                                update={
                                    "stage": "FAILED" if job_state.status == "FAILED" else job_state.stage,
                                    "stage_label": "Orphaned worker exited — preserved workspace cleaned cleanly"
                                    if job_state.recovery_pending
                                    else job_state.stage_label,
                                    "cleanup_pending": False,
                                    "recovery_pending": False,
                                    "recovery_state": "DEFERRED_CLEANUP_COMPLETED",
                                    "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                                }
                            )
                            self._persist_replay_job_state(
                                updated_state,
                                tenant_id=tenant_ref,
                                actor_user_id=entry.get("actor_user_id"),
                                executed_at=str(row.get("executed_at_utc") or updated_state.updated_at_utc),
                                manifest_ok=bool(row.get("manifest_hash_verified", False)),
                            )
                    except Exception as exc:
                        logger.warning(f"Failed updating deferred cleanup DB state for {rep_id}: {exc}")
            else:
                still_active.append(rep_id)

        return {"cleaned": cleaned, "still_pending": still_active}

    def replay_experiment(
        self,
        exp_id: str,
        tenant_id: str,
        actor_user_id: Optional[str] = None,
    ) -> ReplayVerificationResponse:
        """
        Synchronously verify canonical manifest integrity, re-execute stored experiment
        configuration in an isolated child process, and compare parity within 1e-12.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self._is_shut_down:
            raise ValueError("OrchestrationService has shut down and cannot accept new replay jobs.")
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        exp_row = self.db.get_experiment_summary(safe_exp_id, tenant_id=valid_tenant)
        if not exp_row:
            raise KeyError(f"Experiment '{safe_exp_id}' not found.")
        _exp_status = str(exp_row.get("status") or "").upper()
        if _exp_status and _exp_status not in _TERMINAL_STATE_NAMES:
            raise ValueError(
                f"Experiment '{safe_exp_id}' is still {_exp_status}; replay verification "
                "requires a terminal experiment so persisted artifacts are complete."
            )

        replay_id = f"rep_{uuid.uuid4().hex[:12]}"
        executed_at = datetime.now(timezone.utc).isoformat()
        resp, _was_cancelled, _cleanup_pending = self._execute_replay_job_core(
            safe_exp_id=safe_exp_id,
            valid_tenant=valid_tenant,
            exp_row=exp_row,
            actor_user_id=actor_user_id,
            replay_id=replay_id,
            executed_at=executed_at,
            persist_as_job=False,
        )
        return resp

    def _persist_replay_job_state(
        self,
        job_state: ReplayJobStatusResponse,
        tenant_id: str,
        actor_user_id: Optional[str],
        executed_at: str,
        manifest_ok: bool = False,
    ) -> None:
        res = job_state.result
        self.db.save_replay_verification(
            replay_id=job_state.replay_id,
            experiment_id=job_state.experiment_id,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            replay_status=job_state.status,
            manifest_hash_verified=bool(res.manifest_hash_verified) if res else manifest_ok,
            numerical_parity_verified=bool(res.numerical_parity_verified) if res else False,
            classification_parity_verified=bool(res.classification_parity_verified) if res else False,
            max_numerical_diff=res.max_numerical_diff if res else None,
            replay_provenance_sha256=res.replay_provenance_sha256 if res else None,
            details=job_state.model_dump(),
            executed_at_utc=executed_at,
        )

    def _row_to_replay_job_status(self, row: Dict[str, Any]) -> ReplayJobStatusResponse:
        replay_id = str(row["replay_id"])
        exp_id = str(row["experiment_id"])
        status_str = str(row["replay_status"])
        try:
            dtl = json.loads(row["details_json"]) if row.get("details_json") else {}
        except Exception:
            dtl = {}

        with self._lock:
            cleanup_pending = replay_id in self._pending_replay_cleanups
        with self._replay_state_lock:
            live_job = dict(self._active_replay_jobs.get(replay_id) or {})

        # New async job envelope stored in details_json
        if isinstance(dtl, dict) and "stage" in dtl and "is_terminal" in dtl:
            dtl_copy = dict(dtl)
            dtl_copy.setdefault("replay_id", replay_id)
            dtl_copy.setdefault("experiment_id", exp_id)
            dtl_copy["cleanup_pending"] = bool(cleanup_pending or dtl_copy.get("cleanup_pending", False))
            live_status = str(live_job.get("status") or "") if live_job else ""
            live_terminal = live_status in ("VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED")
            db_terminal = bool(dtl_copy.get("is_terminal"))
            # Terminal state must only be exposed after it is committed with its
            # result. Conversely, a committed terminal row must not be downgraded
            # by a stale non-terminal live entry. Merge live execution metadata
            # only while both views are non-terminal.
            if live_job and not db_terminal and not live_terminal:
                dtl_copy["status"] = live_job.get("status", dtl_copy.get("status", status_str))
                dtl_copy["stage"] = live_job.get("stage", dtl_copy["stage"])
                dtl_copy["stage_label"] = live_job.get("stage_label", dtl_copy.get("stage_label", ""))
                if live_job.get("worker_pid") is not None:
                    dtl_copy["worker_pid"] = live_job["worker_pid"]
                if live_job.get("worker_create_time_ns") is not None:
                    dtl_copy["worker_create_time_ns"] = live_job["worker_create_time_ns"]
                if live_job.get("workspace_path") is not None:
                    dtl_copy["workspace_path"] = live_job["workspace_path"]
                dtl_copy["updated_at_utc"] = live_job.get("updated_at_utc", dtl_copy.get("updated_at_utc"))
            elif not live_job and status_str in ("QUEUED", "RUNNING", "CANCELLING", "VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED"):
                dtl_copy["status"] = status_str
            dtl_copy.setdefault("stage_label", str(dtl_copy.get("stage") or status_str))
            is_term = dtl_copy["status"] in ("VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED")
            dtl_copy["is_terminal"] = is_term
            if not is_term:
                dtl_copy["elapsed_seconds"] = self._compute_elapsed_seconds(dtl_copy.get("started_at_utc"))
            elif dtl_copy.get("elapsed_seconds") is None:
                dtl_copy["elapsed_seconds"] = self._compute_elapsed_seconds(
                    dtl_copy.get("started_at_utc"),
                    dtl_copy.get("completed_at_utc"),
                )
            return ReplayJobStatusResponse.model_validate(dtl_copy)

        # Legacy synchronous ReplayVerificationResponse row stored in details_json
        result_obj = None
        if isinstance(dtl, dict) and "replay_status" in dtl:
            try:
                result_obj = ReplayVerificationResponse.model_validate(dtl)
            except Exception:
                result_obj = None

        mapped_status = status_str if status_str in (
            "QUEUED", "RUNNING", "CANCELLING", "VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED"
        ) else "FAILED"
        is_term = mapped_status in ("VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED")
        return ReplayJobStatusResponse(
            replay_id=replay_id,
            experiment_id=exp_id,
            status=mapped_status,  # type: ignore[arg-type]
            stage=mapped_status if is_term else "RE_EXECUTING_WORKER",
            stage_label=(
                f"Completed ({mapped_status})" if is_term else "Executing isolated replay verification"
            ),
            is_terminal=is_term,
            worker_pid=result_obj.worker_pid if result_obj else None,
            started_at_utc=row.get("executed_at_utc"),
            updated_at_utc=row.get("executed_at_utc"),
            completed_at_utc=row.get("executed_at_utc") if is_term else None,
            elapsed_seconds=result_obj.duration_seconds if result_obj else None,
            cleanup_pending=cleanup_pending,
            error_message=result_obj.error_message if result_obj else None,
            result=result_obj,
        )

    def start_replay_job(
        self,
        exp_id: str,
        tenant_id: str,
        actor_user_id: Optional[str] = None,
    ) -> ReplayJobStatusResponse:
        """Enqueue an asynchronous replay verification job returning immediately with replay_id."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self._is_shut_down:
            raise ValueError("OrchestrationService has shut down and cannot accept new replay jobs.")
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        exp_row = self.db.get_experiment_summary(safe_exp_id, tenant_id=valid_tenant)
        if not exp_row:
            raise KeyError(f"Experiment '{safe_exp_id}' not found.")
        _exp_status = str(exp_row.get("status") or "").upper()
        if _exp_status and _exp_status not in _TERMINAL_STATE_NAMES:
            raise ValueError(
                f"Experiment '{safe_exp_id}' is still {_exp_status}; replay verification "
                "requires a terminal experiment so persisted artifacts are complete."
            )

        replay_id = f"rep_{uuid.uuid4().hex[:12]}"
        started_at = datetime.now(timezone.utc).isoformat()
        cancel_flag = threading.Event()
        initial_job = ReplayJobStatusResponse(
            replay_id=replay_id,
            experiment_id=safe_exp_id,
            status="QUEUED",
            stage="QUEUED",
            stage_label="Queued — preparing isolated replay verification",
            is_terminal=False,
            supervisor_instance_id=self._supervisor_instance_id,
            supervisor_pid=self._supervisor_pid,
            supervisor_create_time_ns=self._supervisor_create_time_ns,
            started_at_utc=started_at,
            updated_at_utc=started_at,
            elapsed_seconds=0.0,
            cleanup_pending=False,
        )
        self._persist_replay_job_state(initial_job, tenant_id=valid_tenant, actor_user_id=actor_user_id, executed_at=started_at)

        def _worker_thread() -> None:
            def _on_stage(
                st: str,
                stage: str,
                label: str,
                wpid: Optional[int],
                manifest_ok: bool = False,
                worker_create_time_ns: Optional[int] = None,
                workspace_path: Optional[str] = None,
            ) -> None:
                now_iso = datetime.now(timezone.utc).isoformat()
                with self._replay_state_lock:
                    info = self._active_replay_jobs.get(replay_id)
                    if info is not None:
                        if info.get("terminal_committed"):
                            return
                        if wpid is not None:
                            info["worker_pid"] = wpid
                        if worker_create_time_ns is not None:
                            info["worker_create_time_ns"] = worker_create_time_ns
                        if workspace_path is not None:
                            info["workspace_path"] = workspace_path
                        is_cancelling = bool(cancel_flag.is_set() or info.get("status") == "CANCELLING")
                        effective_status = "CANCELLING" if is_cancelling else st
                        if not is_cancelling:
                            info["status"] = effective_status
                            info["stage"] = stage
                            info["stage_label"] = label
                        info["updated_at_utc"] = now_iso
                        eff_wpid = info.get("worker_pid", wpid)
                        eff_wct = info.get("worker_create_time_ns", worker_create_time_ns)
                        eff_ws = info.get("workspace_path", workspace_path)
                        eff_stage = info.get("stage", stage)
                        eff_label = info.get("stage_label", label)
                    else:
                        if cancel_flag.is_set():
                            return
                        effective_status = st
                        eff_wpid = wpid
                        eff_wct = worker_create_time_ns
                        eff_ws = workspace_path
                        eff_stage = stage
                        eff_label = label

                    prog = ReplayJobStatusResponse(
                        replay_id=replay_id,
                        experiment_id=safe_exp_id,
                        status=effective_status,  # type: ignore[arg-type]
                        stage=eff_stage,
                        stage_label=eff_label,
                        is_terminal=False,
                        worker_pid=eff_wpid,
                        worker_create_time_ns=eff_wct,
                        supervisor_instance_id=self._supervisor_instance_id,
                        supervisor_pid=self._supervisor_pid,
                        supervisor_create_time_ns=self._supervisor_create_time_ns,
                        workspace_path=eff_ws,
                        started_at_utc=started_at,
                        updated_at_utc=now_iso,
                        elapsed_seconds=self._compute_elapsed_seconds(started_at),
                        cleanup_pending=False,
                    )
                    try:
                        self._persist_replay_job_state(
                            prog,
                            tenant_id=valid_tenant,
                            actor_user_id=actor_user_id,
                            executed_at=started_at,
                            manifest_ok=manifest_ok,
                        )
                    except Exception as exc:
                        logger.warning(f"Failed updating intermediate replay status for {replay_id}: {exc}")

            try:
                resp, was_cancelled, cleanup_pend = self._execute_replay_job_core(
                    safe_exp_id=safe_exp_id,
                    valid_tenant=valid_tenant,
                    exp_row=exp_row,
                    actor_user_id=actor_user_id,
                    replay_id=replay_id,
                    executed_at=started_at,
                    cancel_event=cancel_flag,
                    on_stage=_on_stage,
                    persist_as_job=True,
                )

                with self._replay_state_lock:
                    done_at = datetime.now(timezone.utc).isoformat()
                    final_cancelled = bool(was_cancelled or cancel_flag.is_set())
                    term_status = "CANCELLED" if final_cancelled else resp.replay_status
                    term_stage = "CANCELLED" if final_cancelled else resp.replay_status
                    term_label = (
                        "Cancelled — isolated replay worker terminated safely"
                        if final_cancelled
                        else (
                            "Verified — numerical & classification parity confirmed"
                            if resp.replay_status == "VERIFIED"
                            else (
                                "Numerical or classification mismatch detected"
                                if resp.replay_status == "NUMERICAL_MISMATCH"
                                else "Failed — replay verification halted"
                            )
                        )
                    )
                    info = self._active_replay_jobs.get(replay_id)
                    eff_wct = info.get("worker_create_time_ns") if info else None
                    eff_ws = info.get("workspace_path") if info else None
                    final_job = ReplayJobStatusResponse(
                        replay_id=replay_id,
                        experiment_id=safe_exp_id,
                        status=term_status,  # type: ignore[arg-type]
                        stage=term_stage,
                        stage_label=term_label,
                        is_terminal=True,
                        worker_pid=resp.worker_pid,
                        worker_create_time_ns=eff_wct,
                        supervisor_instance_id=self._supervisor_instance_id,
                        supervisor_pid=self._supervisor_pid,
                        supervisor_create_time_ns=self._supervisor_create_time_ns,
                        workspace_path=eff_ws if cleanup_pend else None,
                        started_at_utc=started_at,
                        updated_at_utc=done_at,
                        completed_at_utc=done_at,
                        elapsed_seconds=self._compute_elapsed_seconds(started_at, done_at),
                        cleanup_pending=cleanup_pend,
                        recovery_pending=cleanup_pend,
                        recovery_state="WORKER_CLEANUP_PENDING" if cleanup_pend else None,
                        error_message=(
                            resp.error_message
                            if not (final_cancelled and not resp.error_message)
                            else "Replay verification cancelled prior to final parity commit."
                        ),
                        result=None if final_cancelled else resp,
                    )
                    if info is not None:
                        info["status"] = term_status
                        info["stage"] = term_stage
                        info["stage_label"] = term_label
                        info["terminal_committed"] = True
                        info["updated_at_utc"] = done_at
                    self._persist_replay_job_state(
                        final_job,
                        tenant_id=valid_tenant,
                        actor_user_id=actor_user_id,
                        executed_at=started_at,
                        manifest_ok=bool(resp.manifest_hash_verified),
                    )
            except Exception as exc:
                with self._replay_state_lock:
                    done_at = datetime.now(timezone.utc).isoformat()
                    info = self._active_replay_jobs.get(replay_id)
                    if info is not None:
                        info["status"] = "FAILED"
                        info["stage"] = "FAILED"
                        info["terminal_committed"] = True
                        info["updated_at_utc"] = done_at
                    err_job = ReplayJobStatusResponse(
                        replay_id=replay_id,
                        experiment_id=safe_exp_id,
                        status="FAILED",
                        stage="FAILED",
                        stage_label="Failed — unexpected replay supervisor error",
                        is_terminal=True,
                        supervisor_instance_id=self._supervisor_instance_id,
                        supervisor_pid=self._supervisor_pid,
                        supervisor_create_time_ns=self._supervisor_create_time_ns,
                        started_at_utc=started_at,
                        updated_at_utc=done_at,
                        completed_at_utc=done_at,
                        elapsed_seconds=self._compute_elapsed_seconds(started_at, done_at),
                        cleanup_pending=replay_id in self._pending_replay_cleanups,
                        recovery_pending=replay_id in self._pending_replay_cleanups,
                        error_message=f"Replay execution failed ({type(exc).__name__}): {exc}",
                        result=None,
                    )
                    try:
                        self._persist_replay_job_state(
                            err_job,
                            tenant_id=valid_tenant,
                            actor_user_id=actor_user_id,
                            executed_at=started_at,
                        )
                    except Exception as db_exc:
                        logger.error(f"Failed persisting replay error state for {replay_id}: {db_exc}")
            finally:
                with self._replay_state_lock:
                    self._active_replay_jobs.pop(replay_id, None)

        sup_thread = threading.Thread(
            target=_worker_thread,
            name=f"oceanx-replay-{replay_id[:10]}",
            daemon=True,
        )
        with self._replay_state_lock:
            self._active_replay_jobs[replay_id] = {
                "thread": sup_thread,
                "cancel_flag": cancel_flag,
                "experiment_id": safe_exp_id,
                "tenant_id": valid_tenant,
                "status": "QUEUED",
                "stage": "QUEUED",
                "stage_label": "Queued — preparing isolated replay verification",
                "started_at_utc": started_at,
                "updated_at_utc": started_at,
                "worker_pid": None,
                "worker_create_time_ns": None,
                "workspace_path": None,
                "terminal_committed": False,
            }
        sup_thread.start()
        return initial_job

    def get_replay_job_status(self, exp_id: str, replay_id: str, tenant_id: str) -> ReplayJobStatusResponse:
        """Retrieve current status of a tenant-isolated replay verification job."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        safe_rep_id = self.db._validate_safe_identifier(replay_id, "replay_id")
        if safe_rep_id in self._pending_replay_cleanups:
            self.cleanup_pending_replay_workspaces()
        row = self.db.get_replay_verification(safe_exp_id, safe_rep_id, tenant_id=valid_tenant)
        if not row:
            raise KeyError(f"Replay job '{safe_rep_id}' not found.")
        return self._row_to_replay_job_status(row)

    def list_replay_jobs(self, exp_id: str, tenant_id: str) -> List[ReplayJobStatusResponse]:
        """List replay verification jobs/results for an experiment, ordered most-recent first."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        if not self.db.get_experiment_summary(safe_exp_id, tenant_id=valid_tenant):
            raise KeyError(f"Experiment '{safe_exp_id}' not found.")
        if self._pending_replay_cleanups:
            self.cleanup_pending_replay_workspaces()
        rows = self.db.get_replay_verifications(safe_exp_id, tenant_id=valid_tenant)
        return [self._row_to_replay_job_status(r) for r in rows]

    def cancel_replay_job(self, exp_id: str, replay_id: str, tenant_id: str) -> ReplayJobStatusResponse:
        """Request explicit cooperative/process termination of an active replay job."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self.db._validate_safe_identifier(exp_id, "experiment_id")
        safe_rep_id = self.db._validate_safe_identifier(replay_id, "replay_id")

        with self._replay_state_lock:
            row = self.db.get_replay_verification(safe_exp_id, safe_rep_id, tenant_id=valid_tenant)
            if not row:
                raise KeyError(f"Replay job '{safe_rep_id}' not found.")

            cur = self._row_to_replay_job_status(row)
            job_entry = self._active_replay_jobs.get(safe_rep_id)
            if cur.is_terminal or (job_entry is not None and job_entry.get("terminal_committed")):
                return cur

            now_iso = datetime.now(timezone.utc).isoformat()
            if job_entry is None and cur.status in ("QUEUED", "RUNNING", "CANCELLING"):
                worker_dead = cur.worker_pid is None
                if not worker_dead and cur.worker_pid is not None:
                    w_info = self._process_inspector(cur.worker_pid, cur.worker_create_time_ns)
                    worker_dead = w_info.get("state") in ("DEAD", "PID_REUSED_OR_MISMATCH")
                if worker_dead:
                    cancelled_state = cur.model_copy(
                        update={
                            "status": "CANCELLED",
                            "stage": "CANCELLED",
                            "stage_label": "Cancelled — queued or orphaned replay job finalized",
                            "is_terminal": True,
                            "completed_at_utc": now_iso,
                            "updated_at_utc": now_iso,
                            "error_message": cur.error_message or "Replay verification cancelled before active execution.",
                        }
                    )
                    self._persist_replay_job_state(
                        cancelled_state,
                        tenant_id=valid_tenant,
                        actor_user_id=row.get("actor_user_id"),
                        executed_at=str(row["executed_at_utc"]),
                        manifest_ok=bool(row.get("manifest_hash_verified", False)),
                    )
                    return cancelled_state

            if job_entry is not None:
                cancel_ev = job_entry.get("cancel_flag")
                if cancel_ev is not None:
                    cancel_ev.set()
                job_entry["status"] = "CANCELLING"
                job_entry["stage"] = "CANCELLING"
                job_entry["stage_label"] = "Cancelling — terminating isolated replay worker safely"
                job_entry["updated_at_utc"] = now_iso

            cancelling_state = cur.model_copy(
                update={
                    "status": "CANCELLING",
                    "stage": "CANCELLING",
                    "stage_label": "Cancelling — terminating isolated replay worker safely",
                    "updated_at_utc": now_iso,
                }
            )
            self._persist_replay_job_state(
                cancelling_state,
                tenant_id=valid_tenant,
                actor_user_id=row.get("actor_user_id"),
                executed_at=str(row["executed_at_utc"]),
            )
            return cancelling_state

    def _execute_replay_job_core(
        self,
        safe_exp_id: str,
        valid_tenant: str,
        exp_row: Dict[str, Any],
        actor_user_id: Optional[str],
        replay_id: str,
        executed_at: str,
        cancel_event: Optional[threading.Event] = None,
        on_stage: Optional[Callable[[str, str, str, Optional[int], bool], None]] = None,
        persist_as_job: bool = False,
    ) -> Tuple[ReplayVerificationResponse, bool, bool]:
        """Core replay verifier shared cleanly between synchronous and asynchronous endpoints."""
        expected_hash = str(exp_row["manifest_hash"])

        def _notify(
            st: str,
            stage: str,
            label: str,
            wpid: Optional[int] = None,
            manifest_ok: bool = False,
            worker_create_time_ns: Optional[int] = None,
            workspace_path: Optional[str] = None,
        ) -> None:
            if on_stage is not None:
                try:
                    on_stage(
                        st,
                        stage,
                        label,
                        wpid,
                        manifest_ok,
                        worker_create_time_ns=worker_create_time_ns,
                        workspace_path=workspace_path,
                    )
                except TypeError:
                    on_stage(st, stage, label, wpid, manifest_ok)

        def _persist_replay_outcome(resp: ReplayVerificationResponse, provenance_payload: Dict[str, Any]) -> ReplayVerificationResponse:
            prov_sha = compute_canonical_sha256(provenance_payload)
            resp.replay_provenance_sha256 = prov_sha
            self.db.save_replay_provenance_record(safe_exp_id, prov_sha, provenance_payload)
            if not persist_as_job:
                self.db.save_replay_verification(
                    replay_id=resp.replay_id,
                    experiment_id=safe_exp_id,
                    tenant_id=valid_tenant,
                    actor_user_id=actor_user_id,
                    replay_status=resp.replay_status,
                    manifest_hash_verified=resp.manifest_hash_verified,
                    numerical_parity_verified=resp.numerical_parity_verified,
                    classification_parity_verified=resp.classification_parity_verified,
                    max_numerical_diff=resp.max_numerical_diff,
                    replay_provenance_sha256=prov_sha,
                    details=resp.model_dump(),
                    executed_at_utc=resp.executed_at_utc,
                )
            return resp

        def _is_cancelled(check_db: bool = True) -> bool:
            if cancel_event is not None and cancel_event.is_set():
                return True
            if check_db and persist_as_job:
                try:
                    db_row = self.db.get_replay_verification(safe_exp_id, replay_id, tenant_id=valid_tenant)
                    if db_row and db_row.get("replay_status") in ("CANCELLING", "CANCELLED"):
                        if cancel_event is not None:
                            cancel_event.set()
                        return True
                except Exception:
                    pass
            return False

        _notify("RUNNING", "VERIFYING_MANIFEST", "Verifying canonical RFC 8785 manifest integrity")

        raw_manifest_json = exp_row.get("manifest_json")
        if not isinstance(raw_manifest_json, str) or not raw_manifest_json.strip():
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=False,
                expected_manifest_hash=expected_hash,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message="Stored manifest_json is missing or invalid; replay aborted.",
                executed_at_utc=executed_at,
            )
            return _persist_replay_outcome(resp, {"replay_id": replay_id, "status": "FAILED", "reason": resp.error_message}), False, False

        verification = verify_stored_manifest(raw_manifest_json, expected_hash=expected_hash)
        if not verification.is_valid or verification.parsed_manifest is None:
            computed_hash_val = verification.computed_hash or None
            err_msg = verification.error_message or "Canonical manifest hash verification failed; replay aborted."
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=False,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash_val,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message=err_msg,
                executed_at_utc=executed_at,
            )
            prov_fail: Dict[str, Any] = {
                "replay_id": replay_id,
                "status": "FAILED",
                "reason": err_msg,
                "expected_manifest_hash": expected_hash,
            }
            if computed_hash_val is not None:
                prov_fail["computed_manifest_hash"] = computed_hash_val
            return _persist_replay_outcome(resp, prov_fail), False, False

        manifest = verification.parsed_manifest
        computed_hash = verification.computed_hash

        orig_results = self.get_experiment_results(safe_exp_id, tenant_id=valid_tenant)
        if not orig_results.representations:
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=True,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message="Original experiment has no persisted representation outputs to compare against.",
                executed_at_utc=executed_at,
            )
            return _persist_replay_outcome(resp, {"replay_id": replay_id, "status": "FAILED", "reason": resp.error_message}), False, False

        if _is_cancelled():
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=True,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message="Replay verification cancelled before launching worker process.",
                executed_at_utc=executed_at,
            )
            return _persist_replay_outcome(resp, {"replay_id": replay_id, "status": "CANCELLED"}), True, False

        prov = self.db.get_provenance_record(safe_exp_id, tenant_id=valid_tenant)
        if prov is not None:
            is_synthetic = (
                "Synthetic" in prov.source_provenance.product_type
                or "synthetic" in prov.source_provenance.source_url.lower()
            )
        else:
            is_synthetic = False

        effective_cache_dir = (
            get_cache_dir()
            if ("OCEANX_CACHE_DIR" in os.environ or "OCEANX_DATA_DIR" in os.environ)
            else settings.cache_dir
        )
        tmp_replay_dir = Path(tempfile.mkdtemp(prefix=f"oceanx_replay_{replay_id}_"))
        proc = None
        result_queue = None
        worker_pid: Optional[int] = None
        worker_create_time_ns: Optional[int] = None
        worker_confirmed_reaped = False
        termination_failure_exc: Optional[ProcessTerminationError] = None
        replay_resp: Optional[ReplayVerificationResponse] = None
        replay_prov_payload: Optional[Dict[str, Any]] = None
        was_cancelled = False

        try:
            payload = {
                "manifest_json": exp_row["manifest_json"],
                "expected_manifest_hash": expected_hash,
                "tenant_id": valid_tenant,
                "global_seed": int(exp_row["global_seed"]),
                "use_fast_synthetic": bool(is_synthetic),
                "replay_db_path": str(tmp_replay_dir / "replay.db"),
                "replay_artifact_dir": str(tmp_replay_dir / "artifacts"),
                "cache_dir": str(effective_cache_dir),
                "allow_remote_downloads": bool(settings.allow_remote_downloads),
                "enforce_test_isolation": is_test_isolation_enforced(),
            }
            timeout_val = float(self.job_timeout_seconds) if (self.job_timeout_seconds and self.job_timeout_seconds > 0) else None
            deadline = (time.monotonic() + timeout_val) if timeout_val is not None else None
            result_queue = self._mp_ctx.Queue(maxsize=1)
            proc = self._mp_ctx.Process(
                target=mp_replay_process_entry,
                args=(payload, result_queue),
                daemon=False,
            )
            with self._lock:
                self._active_replay_processes[replay_id] = proc
            proc.start()
            worker_pid = proc.pid
            worker_create_time_ns = get_process_creation_time_ns(worker_pid)
            _notify(
                "RUNNING",
                "RE_EXECUTING_WORKER",
                f"Re-executing experiment in isolated worker PID {worker_pid}",
                worker_pid,
                True,
                worker_create_time_ns=worker_create_time_ns,
                workspace_path=str(tmp_replay_dir),
            )

            timed_out = False
            outcome = None
            poll_ticks = 0
            while True:
                outcome = _drain_result_queue_nonblocking(result_queue, outcome)
                alive = _check_process_alive_or_raise(proc, worker_pid, "replay polling")
                if not alive:
                    break
                poll_ticks += 1
                if _is_cancelled(check_db=(poll_ticks % 10 == 0)) or self._is_shut_down:
                    was_cancelled = True
                    exitcode = _terminate_and_join_process(proc)
                    worker_confirmed_reaped = True
                    replay_resp = ReplayVerificationResponse(
                        experiment_id=safe_exp_id,
                        replay_id=replay_id,
                        replay_status="FAILED",
                        manifest_hash_verified=True,
                        expected_manifest_hash=expected_hash,
                        computed_manifest_hash=computed_hash,
                        numerical_parity_verified=False,
                        classification_parity_verified=False,
                        error_message=f"Replay verification cancelled; worker PID {worker_pid} terminated (exitcode={exitcode}).",
                        worker_pid=worker_pid,
                        executed_at_utc=executed_at,
                    )
                    replay_prov_payload = {
                        "replay_id": replay_id,
                        "status": "CANCELLED",
                        "worker_pid": worker_pid,
                        "exitcode": exitcode,
                    }
                    break
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    _safe_join(proc, timeout=min(0.05, remaining))
                else:
                    _safe_join(proc, timeout=0.05)

            if not was_cancelled and timed_out:
                try:
                    exitcode = _terminate_and_join_process(proc)
                    worker_confirmed_reaped = True
                except ProcessTerminationError as term_exc:
                    termination_failure_exc = term_exc
                    raise term_exc
                raise TimeoutError(
                    f"Replay execution timed out after {timeout_val}s; terminated replay worker PID {worker_pid} (exitcode={exitcode})."
                )

            if not was_cancelled:
                outcome = _drain_result_queue_nonblocking(result_queue, outcome)
                exitcode = _terminate_and_join_process(proc, grace_seconds=0.5)
                worker_confirmed_reaped = True
                outcome = _drain_result_queue_nonblocking(result_queue, outcome)
                if outcome is None:
                    raise RuntimeError(
                        f"Replay worker PID {worker_pid} exited (code={exitcode}) without returning output."
                    )
                if outcome[0] == "err":
                    raise RuntimeError(f"{outcome[1]}: {outcome[2]}")
                worker_out = outcome[1]
        except ProcessTerminationError as term_exc:
            termination_failure_exc = term_exc
            was_cancelled = False
            replay_resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=True,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message=(
                    f"Replay execution failed and worker termination/reaping could not be confirmed "
                    f"(cleanup pending): {term_exc}"
                ),
                worker_pid=worker_pid,
                executed_at_utc=executed_at,
            )
            replay_prov_payload = {
                "replay_id": replay_id,
                "status": (
                    "EXITED_REAP_FAILED_CLEANUP_PENDING"
                    if term_exc.alive is False
                    else "TERMINATION_FAILED_CLEANUP_PENDING"
                ),
                "cleanup_pending": True,
                "worker_pid": worker_pid,
                "worker_alive": term_exc.alive,
                "worker_reaped": bool(term_exc.reaped),
                "preserved_workspace": str(tmp_replay_dir),
                "error": str(term_exc),
            }
        except Exception as exc:
            if proc is not None and not worker_confirmed_reaped:
                try:
                    _terminate_and_join_process(proc)
                    worker_confirmed_reaped = True
                except ProcessTerminationError as term_exc:
                    termination_failure_exc = term_exc
            elif proc is None:
                worker_confirmed_reaped = True

            if termination_failure_exc is not None:
                replay_resp = ReplayVerificationResponse(
                    experiment_id=safe_exp_id,
                    replay_id=replay_id,
                    replay_status="FAILED",
                    manifest_hash_verified=True,
                    expected_manifest_hash=expected_hash,
                    computed_manifest_hash=computed_hash,
                    numerical_parity_verified=False,
                    classification_parity_verified=False,
                    error_message=(
                        f"Replay execution failed and worker termination/reaping could not be confirmed "
                        f"(cleanup pending): {termination_failure_exc}"
                    ),
                    worker_pid=worker_pid,
                    executed_at_utc=executed_at,
                )
                replay_prov_payload = {
                    "replay_id": replay_id,
                    "status": (
                        "EXITED_REAP_FAILED_CLEANUP_PENDING"
                        if termination_failure_exc.alive is False
                        else "TERMINATION_FAILED_CLEANUP_PENDING"
                    ),
                    "cleanup_pending": True,
                    "worker_pid": worker_pid,
                    "worker_alive": termination_failure_exc.alive,
                    "worker_reaped": bool(termination_failure_exc.reaped),
                    "preserved_workspace": str(tmp_replay_dir),
                    "error": str(termination_failure_exc),
                }
            else:
                replay_resp = ReplayVerificationResponse(
                    experiment_id=safe_exp_id,
                    replay_id=replay_id,
                    replay_status="FAILED",
                    manifest_hash_verified=True,
                    expected_manifest_hash=expected_hash,
                    computed_manifest_hash=computed_hash,
                    numerical_parity_verified=False,
                    classification_parity_verified=False,
                    error_message=f"Replay re-execution failed ({type(exc).__name__}): {exc}",
                    worker_pid=worker_pid,
                    executed_at_utc=executed_at,
                )
                replay_prov_payload = {"replay_id": replay_id, "status": "FAILED", "error": str(exc)}
        finally:
            with self._lock:
                self._active_replay_processes.pop(replay_id, None)
            if result_queue is not None:
                try:
                    result_queue.close()
                    result_queue.join_thread()
                except Exception:
                    pass
            if proc is not None and worker_confirmed_reaped and termination_failure_exc is None:
                proc_close = getattr(proc, "close", None)
                if callable(proc_close):
                    try:
                        proc_close()
                    except Exception:
                        pass

        # Conditional workspace cleanup — strictly NEVER delete unless worker is confirmed exited AND reaped
        can_cleanup = (termination_failure_exc is None) and (proc is None or worker_confirmed_reaped)
        if can_cleanup:
            _remove_tree_with_retry(tmp_replay_dir)
            cleanup_pend = False
        else:
            cleanup_pend = True
            logger.error(
                f"Preserving replay workspace '{tmp_replay_dir}' for replay '{replay_id}': "
                f"worker PID {worker_pid} termination/reaping could not be confirmed (cleanup pending)."
            )
            with self._lock:
                self._pending_replay_cleanups[replay_id] = {
                    "workspace_path": str(tmp_replay_dir),
                    "process": proc,
                    "worker_pid": worker_pid,
                    "worker_create_time_ns": worker_create_time_ns,
                    "experiment_id": safe_exp_id,
                    "tenant_id": valid_tenant,
                    "actor_user_id": actor_user_id,
                    "executed_at_utc": executed_at,
                    "reason": str(termination_failure_exc) if termination_failure_exc else "worker_unreaped_or_alive",
                    "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                }

        def _cancelled_during_verification(stage_desc: str) -> Tuple[ReplayVerificationResponse, bool, bool]:
            c_resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=True,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash,
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message=f"Replay verification cancelled {stage_desc}.",
                worker_pid=worker_pid,
                executed_at_utc=executed_at,
            )
            c_prov = {
                "replay_id": replay_id,
                "status": "CANCELLED",
                "stage": stage_desc,
                "worker_pid": worker_pid,
            }
            return _persist_replay_outcome(c_resp, c_prov), True, cleanup_pend

        if replay_resp is not None and replay_prov_payload is not None:
            return _persist_replay_outcome(replay_resp, replay_prov_payload), was_cancelled, cleanup_pend

        if worker_out.get("replay_status") == "FAILED":
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status="FAILED",
                manifest_hash_verified=bool(worker_out.get("manifest_hash_verified", False)),
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=worker_out.get("computed_manifest_hash"),
                numerical_parity_verified=False,
                classification_parity_verified=False,
                error_message=worker_out.get("error_message", "Replay worker failed."),
                worker_pid=worker_out.get("worker_pid"),
                duration_seconds=worker_out.get("duration_seconds"),
                executed_at_utc=executed_at,
            )
            return _persist_replay_outcome(resp, {"replay_id": replay_id, "worker_out": worker_out}), False, cleanup_pend

        parity_hook = getattr(self, "_replay_parity_hook", None)
        if callable(parity_hook):
            parity_hook("before_parity", replay_id)

        if _is_cancelled() or self._is_shut_down:
            return _cancelled_during_verification("before final parity verification")

        _notify(
            "RUNNING",
            "VERIFYING_PARITY",
            "Comparing numerical estimates (<= 1e-12) and stability classifications",
            worker_pid,
            True,
        )

        if callable(parity_hook):
            parity_hook("during_parity", replay_id)

        if _is_cancelled() or self._is_shut_down:
            return _cancelled_during_verification("during final parity verification")

        mismatches: List[str] = []
        max_diff = 0.0
        numerical_ok = True
        classification_ok = True

        expected_scientific_sha = (
            prov.scientific_provenance_sha256 if prov is not None else None
        )
        replay_scientific_sha = worker_out.get("scientific_provenance_sha256")
        scientific_ok: Optional[bool] = None
        scientific_reason: Optional[str] = None
        if expected_scientific_sha is None:
            scientific_reason = (
                "Original provenance predates the scientific/execution hash split; "
                "scientific identity replay comparison is not available."
            )
        elif replay_scientific_sha is None:
            scientific_ok = False
            scientific_reason = "Replayed provenance did not emit a scientific provenance hash."
            mismatches.append(scientific_reason)
        elif expected_scientific_sha != replay_scientific_sha:
            scientific_ok = False
            scientific_reason = (
                "Scientific provenance hash mismatch: "
                f"expected {expected_scientific_sha}, replayed {replay_scientific_sha}."
            )
            mismatches.append(scientific_reason)
        else:
            scientific_ok = True

        def _compare_float(label: str, v_orig: Optional[float], v_rep: Optional[float], store: Dict[str, Any], field: str) -> None:
            nonlocal max_diff, numerical_ok
            if v_orig is None and v_rep is None:
                store[field] = {"original": None, "replay": None, "abs_diff": 0.0, "within_tolerance": True}
                return
            if v_orig is None or v_rep is None:
                numerical_ok = False
                mismatches.append(f"{label}.{field}: missing value (orig={v_orig}, replay={v_rep})")
                store[field] = {"original": v_orig, "replay": v_rep, "abs_diff": None, "within_tolerance": False}
                return
            o_f = float(v_orig)
            r_f = float(v_rep)
            if math.isnan(o_f) and math.isnan(r_f):
                store[field] = {"original": None, "replay": None, "abs_diff": 0.0, "within_tolerance": True}
                return
            if not (math.isfinite(o_f) and math.isfinite(r_f)):
                numerical_ok = False
                mismatches.append(f"{label}.{field}: non-finite comparison (orig={o_f}, replay={r_f})")
                store[field] = {"original": o_f, "replay": r_f, "abs_diff": None, "within_tolerance": False}
                return
            diff = abs(o_f - r_f)
            if diff > max_diff:
                max_diff = diff
            ok = diff <= REPLAY_TOLERANCE
            if not ok:
                numerical_ok = False
                mismatches.append(f"{label}.{field}: diff={diff:.3e} > tol={REPLAY_TOLERANCE:.1e} (orig={o_f}, replay={r_f})")
            store[field] = {"original": o_f, "replay": r_f, "abs_diff": diff, "within_tolerance": ok}

        rep_diffs: Dict[str, Any] = {}
        replayed_reps = worker_out.get("representations", {})
        for rep_id, orig_rep in orig_results.representations.items():
            entry: Dict[str, Any] = {}
            rep_new = replayed_reps.get(rep_id)
            if rep_new is None:
                numerical_ok = False
                mismatches.append(f"{rep_id}: missing in replay outputs")
                rep_diffs[rep_id] = {"missing": True}
                continue
            if orig_rep.status != rep_new.get("status"):
                classification_ok = False
                mismatches.append(f"{rep_id}.status: orig={orig_rep.status} vs replay={rep_new.get('status')}")
            _compare_float(rep_id, orig_rep.regional_trend, rep_new.get("regional_trend"), entry, "regional_trend")
            _compare_float(rep_id, orig_rep.hac_se, rep_new.get("hac_se"), entry, "hac_se")
            _compare_float(rep_id, orig_rep.seasonal_amplitude, rep_new.get("seasonal_amplitude"), entry, "seasonal_amplitude")
            _compare_float(rep_id, orig_rep.seasonal_phase_rad, rep_new.get("seasonal_phase_rad"), entry, "seasonal_phase_rad")
            rep_diffs[rep_id] = entry

        comp_diffs: Dict[str, Any] = {}
        replayed_comps = worker_out.get("comparisons", {})
        for comp_id, orig_comp in orig_results.comparisons.items():
            entry = {}
            comp_new = replayed_comps.get(comp_id)
            if comp_new is None:
                numerical_ok = False
                classification_ok = False
                mismatches.append(f"{comp_id}: missing in replay outputs")
                comp_diffs[comp_id] = {"missing": True}
                continue
            _compare_float(comp_id, orig_comp.delta_trend, comp_new.get("delta_trend"), entry, "delta_trend")
            _compare_float(comp_id, orig_comp.paired_se, comp_new.get("paired_se"), entry, "paired_se")
            _compare_float(comp_id, orig_comp.tost_p_value, comp_new.get("tost_p_value"), entry, "tost_p_value")

            served = ParityCheck(REPLAY_TOLERANCE)
            served_numbers = [
                served.number(f"{comp_id}.{field}", getattr(orig_comp, field), comp_new.get(field))
                for field in ("effective_se", "independent_se_diff")
            ] + [
                served.interval(f"{comp_id}.{field}", getattr(orig_comp, field), comp_new.get(field))
                for field in ("paired_ci_90", "paired_ci_95")
            ]
            served_labels = [
                served.same(f"{comp_id}.status", orig_comp.status, comp_new.get("status")),
                served.same(f"{comp_id}.se_method", orig_comp.se_method, comp_new.get("se_method")),
                served.same(
                    f"{comp_id}.attribution.dimension",
                    (orig_comp.attribution or {}).get("dimension"),
                    comp_new.get("attribution_dimension"),
                ),
            ]
            numerical_ok = numerical_ok and all(served_numbers)
            classification_ok = classification_ok and all(served_labels)
            max_diff = max(max_diff, served.max_diff)
            mismatches.extend(served.mismatches)

            orig_eq = orig_comp.tost_result.is_equivalent if orig_comp.tost_result else None
            rep_eq = comp_new.get("is_equivalent")
            eq_match = orig_eq == rep_eq
            if not eq_match:
                classification_ok = False
                mismatches.append(f"{comp_id}.is_equivalent: orig={orig_eq} vs replay={rep_eq}")

            stab_match = orig_comp.stability_status == comp_new.get("stability_status")
            if not stab_match:
                classification_ok = False
                mismatches.append(f"{comp_id}.stability_status: orig={orig_comp.stability_status} vs replay={comp_new.get('stability_status')}")

            rev_match = orig_comp.is_directional_reversal == bool(comp_new.get("is_directional_reversal", False))
            if not rev_match:
                classification_ok = False
                mismatches.append(f"{comp_id}.is_directional_reversal: orig={orig_comp.is_directional_reversal} vs replay={comp_new.get('is_directional_reversal')}")

            entry["tost_equivalent"] = {"original": orig_eq, "replay": rep_eq, "matched": eq_match}
            entry["stability_status"] = {"original": orig_comp.stability_status, "replay": comp_new.get("stability_status"), "matched": stab_match}
            entry["is_directional_reversal"] = {"original": orig_comp.is_directional_reversal, "replay": bool(comp_new.get("is_directional_reversal", False)), "matched": rev_match}
            comp_diffs[comp_id] = entry

        rsi_diffs: Dict[str, Any] = {}
        replayed_rsi = worker_out.get("rsi", {})
        if orig_results.rsi is not None:
            _compare_float("RSI", orig_results.rsi.rsi_final, replayed_rsi.get("rsi_final"), rsi_diffs, "rsi_final")
            _compare_float("RSI", orig_results.rsi.rsi_raw, replayed_rsi.get("rsi_raw"), rsi_diffs, "rsi_raw")
            _compare_float("RSI", orig_results.rsi.rsi_temporal, replayed_rsi.get("rsi_temporal"), rsi_diffs, "rsi_temporal")
            _compare_float("RSI", orig_results.rsi.rsi_spatial, replayed_rsi.get("rsi_spatial"), rsi_diffs, "rsi_spatial")
            _compare_float("RSI", orig_results.rsi.rsi_sampling, replayed_rsi.get("rsi_sampling"), rsi_diffs, "rsi_sampling")
            if replayed_rsi.get("rsi_dimension_equal") is not None:
                _compare_float(
                    "RSI",
                    orig_results.rsi.rsi_dimension_equal,
                    replayed_rsi.get("rsi_dimension_equal"),
                    rsi_diffs,
                    "rsi_dimension_equal",
                )
            _compare_float("RSI", orig_results.rsi.coverage_ratio, replayed_rsi.get("coverage_ratio"), rsi_diffs, "coverage_ratio")
            if orig_results.rsi.valid_representations_count != replayed_rsi.get("valid_representations_count"):
                classification_ok = False
                mismatches.append(
                    f"RSI.valid_representations_count: orig={orig_results.rsi.valid_representations_count} vs replay={replayed_rsi.get('valid_representations_count')}"
                )
            if orig_results.rsi.has_directional_reversal != bool(replayed_rsi.get("has_directional_reversal", False)):
                classification_ok = False
                mismatches.append(
                    f"RSI.has_directional_reversal: orig={orig_results.rsi.has_directional_reversal} vs replay={replayed_rsi.get('has_directional_reversal')}"
                )

        if orig_results.summary.overall_stability and worker_out.get("overall_stability"):
            if orig_results.summary.overall_stability != worker_out.get("overall_stability"):
                classification_ok = False
                mismatches.append(
                    f"overall_stability: orig={orig_results.summary.overall_stability} vs replay={worker_out.get('overall_stability')}"
                )

        if callable(parity_hook):
            parity_hook("before_final_persist", replay_id)

        with self._replay_state_lock:
            if _is_cancelled() or self._is_shut_down:
                return _cancelled_during_verification("immediately before final parity persistence")

            provenance_ok = scientific_ok is not False
            # Two runs that both produced nothing agree trivially. Reporting that as
            # VERIFIED would present a failed run as a verified finding.
            has_finding = any(r.regional_trend is not None for r in orig_results.representations.values()) and (
                not orig_results.comparisons
                or any(c.stability_status for c in orig_results.comparisons.values())
            )
            replay_error = scientific_reason if scientific_ok is False else None
            if not (numerical_ok and classification_ok and provenance_ok):
                final_status = "NUMERICAL_MISMATCH"
            elif not has_finding:
                final_status = "FAILED"
                numerical_ok = False
                classification_ok = False
                replay_error = (
                    "The original experiment produced no comparable finding, so there is nothing to verify. "
                    "The replay reproduced the same outcome."
                )
            else:
                final_status = "VERIFIED"
            resp = ReplayVerificationResponse(
                experiment_id=safe_exp_id,
                replay_id=replay_id,
                replay_status=final_status,
                manifest_hash_verified=True,
                expected_manifest_hash=expected_hash,
                computed_manifest_hash=computed_hash,
                numerical_parity_verified=numerical_ok,
                classification_parity_verified=classification_ok,
                tolerance=REPLAY_TOLERANCE,
                max_numerical_diff=max_diff,
                representation_diffs=rep_diffs,
                comparison_diffs=comp_diffs,
                rsi_diffs=rsi_diffs,
                mismatches=mismatches,
                error_message=replay_error,
                worker_pid=worker_out.get("worker_pid"),
                duration_seconds=worker_out.get("duration_seconds"),
                expected_scientific_provenance_sha256=expected_scientific_sha,
                replay_scientific_provenance_sha256=replay_scientific_sha,
                scientific_provenance_verified=scientific_ok,
                execution_lineage_sha256=worker_out.get("execution_lineage_sha256"),
                executed_at_utc=executed_at,
            )
            return _persist_replay_outcome(
                resp,
                {
                    "replay_id": replay_id,
                    "experiment_id": safe_exp_id,
                    "tenant_id": valid_tenant,
                    "actor_user_id": actor_user_id,
                    "replay_status": final_status,
                    "expected_manifest_hash": expected_hash,
                    "computed_manifest_hash": computed_hash,
                    "max_numerical_diff": max_diff,
                    "worker_pid": worker_out.get("worker_pid"),
                    "replayed_provenance_sha256": worker_out.get("provenance_sha256"),
                    "executed_at_utc": executed_at,
                },
            ), False, cleanup_pend

    def export_experiment(
        self,
        exp_id: str,
        tenant_id: str,
        export_format: str = "json",
    ) -> Dict[str, Any]:
        """Generate exported research package in JSON format, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        results = self.get_experiment_results(exp_id, tenant_id=valid_tenant)
        try:
            prov = self.get_provenance(exp_id, tenant_id=valid_tenant)
            prov_dict = prov.model_dump()
        except KeyError:
            prov_dict = {}

        return {
            "experiment": results.model_dump(),
            "provenance": prov_dict,
            "multisource": self._gather_multisource_report_data(valid_tenant, exp_id),
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "export_version": "1.0.0",
        }

    # -----------------------------------------------------------------------
    # Evidence Configuration & Scientific Validation Integration (Impl 01)
    # -----------------------------------------------------------------------

    def _build_capability_context(
        self,
        *,
        is_synthetic: bool = False,
        tenant_id: Optional[str] = None,
    ) -> DatasetCapabilityContext:
        """Assemble non-invented capability metadata from cached NOAA archives and multisource catalog."""
        registered_sources: Dict[str, Any] = {}
        try:
            ms_store = MultisourceStore(read_only=True)
            if ms_store.db_path.exists() and tenant_id:
                for rec in ms_store.list_source_datasets(tenant_id=tenant_id):
                    registered_sources[rec.source_dataset_id] = rec
        except Exception as exc:
            logger.debug(f"MultisourceStore lookup skipped in capability context: {exc}")

        return DatasetCapabilityContext(
            available_bbox={
                "lat_min": float(settings.bbox.lat_min),
                "lat_max": float(settings.bbox.lat_max),
                "lon_min": float(settings.bbox.lon_min),
                "lon_max": float(settings.bbox.lon_max),
            },
            native_spatial_resolution_deg=0.25,
            native_temporal_cadence="daily",
            available_depth_scopes=[DepthScope.SATELLITE_SURFACE],
            is_synthetic=bool(is_synthetic),
            registered_sources=registered_sources,
        )

    def _validate_and_register_manifest_configs(
        self,
        *,
        manifest: ExperimentManifestModel,
        tenant_id: str,
        is_synthetic: bool,
    ) -> List[Dict[str, Any]]:
        """
        Convert generated manifest representations into formal `EvidenceConfigSpec`s,
        validate baseline + alternatives BEFORE worker launch, and register valid configs.
        """
        cap_ctx = self._build_capability_context(is_synthetic=is_synthetic, tenant_id=tenant_id)
        baseline_spec, alt_map = build_configs_from_legacy_map(
            manifest.representations,
            research_question=manifest.research_question,
        )
        baseline_reg = self.evidence_registry.register_configuration(
            baseline_spec,
            tenant_id=tenant_id,
            role="baseline",
            context=cap_ctx,
            research_question=manifest.research_question,
            require_executable=True,
        )
        links: List[Dict[str, Any]] = [
            {
                "rep_id": "REP_0",
                "config_id": baseline_reg.config_id,
                "config_version": baseline_reg.version,
                "config_hash": baseline_reg.config_hash,
                "role": "baseline",
                "validation_id": baseline_reg.latest_validation.validation_id if baseline_reg.latest_validation else None,
            }
        ]
        for rep_id, alt_spec in alt_map.items():
            if rep_id == "REP_0":
                continue
            alt_reg = self.evidence_registry.register_configuration(
                alt_spec,
                tenant_id=tenant_id,
                role="alternative",
                parent_baseline_id=baseline_reg.config_id,
                parent_baseline_version=baseline_reg.version,
                context=cap_ctx,
                research_question=manifest.research_question,
                require_executable=True,
            )
            links.append(
                {
                    "rep_id": rep_id,
                    "config_id": alt_reg.config_id,
                    "config_version": alt_reg.version,
                    "config_hash": alt_reg.config_hash,
                    "role": "alternative",
                    "validation_id": alt_reg.latest_validation.validation_id if alt_reg.latest_validation else None,
                }
            )
        return links

    def _resolve_rep_id_for_spec(
        self,
        spec: EvidenceConfigSpec,
        idx: int,
        baseline_bbox: Optional[Dict[str, float]] = None,
    ) -> str:
        t = spec.representation.temporal.aggregation
        s = round(float(spec.representation.spatial.grid_resolution_deg or 0.25), 2)
        d = spec.representation.sampling.sampling_density
        alt_bbox = spec.representation.spatial.bounding_box
        if (
            baseline_bbox is not None
            and spec.dimension_role == "spatial_subdomain"
            and not bboxes_equal(alt_bbox, baseline_bbox)
        ):
            return format_spatial_subdomain_rep_id(alt_bbox)
        # The frozen identities below name full-period representations. A window or
        # season is a different representation, so it must not borrow their IDs.
        if spec.representation.temporal.temporal_windows or spec.representation.temporal.seasonal_selections:
            return f"REP_ALT_{idx}"
        if t == "weekly" and abs(s - 0.25) < 1e-6 and d >= 1.0 - 1e-9:
            return "REP_1"
        if t == "monthly" and abs(s - 0.25) < 1e-6 and d >= 1.0 - 1e-9:
            return "REP_2"
        if t == "daily" and abs(s - 0.50) < 1e-6 and d >= 1.0 - 1e-9:
            return "REP_3"
        if t == "daily" and abs(s - 1.00) < 1e-6 and d >= 1.0 - 1e-9:
            return "REP_4"
        if t == "daily" and abs(s - 0.25) < 1e-6 and d < 1.0 - 1e-9:
            return format_sampling_rep_id(d)
        return f"REP_ALT_{idx}"

    def _build_manifest_from_registered_configs(
        self,
        *,
        exp_id: str,
        name: str,
        description: Optional[str],
        research_question: Optional[str],
        analysis_spec: AnalysisSpecification,
        baseline_reg: RegisteredEvidenceConfig,
        alternative_regs: List[RegisteredEvidenceConfig],
        val_results: List[EvidenceValidationResult],
    ) -> Tuple[ExperimentManifestModel, List[Dict[str, Any]]]:
        """Construct an RFC 8785 verified `ExperimentManifestModel` from registered configs."""
        legacy_configs: Dict[str, EvidenceConfiguration] = {
            "REP_0": baseline_reg.config.to_legacy_evidence_configuration(),
        }
        links: List[Dict[str, Any]] = [
            {
                "rep_id": "REP_0",
                "config_id": baseline_reg.config_id,
                "config_version": baseline_reg.version,
                "config_hash": baseline_reg.config_hash,
                "role": "baseline",
                "validation_id": val_results[0].validation_id if val_results else None,
            }
        ]
        comparisons: List[ComparisonSpecification] = []
        rep0_ev = legacy_configs["REP_0"].representation
        source_name = legacy_configs["REP_0"].composition.source_dataset

        used_rep_ids = {"REP_0"}
        baseline_bbox = rep0_ev.bounding_box
        for idx, alt_reg in enumerate(alternative_regs, start=1):
            candidate_rep_id = self._resolve_rep_id_for_spec(
                alt_reg.config,
                idx,
                baseline_bbox=baseline_bbox,
            )
            if candidate_rep_id in used_rep_ids:
                candidate_rep_id = f"REP_ALT_{idx}"
            used_rep_ids.add(candidate_rep_id)
            alt_legacy = alt_reg.config.to_legacy_evidence_configuration(
                representation_id=None if candidate_rep_id in ("REP_1", "REP_2", "REP_3", "REP_4") else candidate_rep_id,
                representation_name=None if candidate_rep_id in ("REP_1", "REP_2", "REP_3", "REP_4") else alt_reg.name,
            )
            legacy_configs[candidate_rep_id] = alt_legacy

            dims_changed: List[str] = []
            if alt_legacy.representation.temporal_resolution != rep0_ev.temporal_resolution:
                dims_changed.append("temporal_resolution")
            if abs(float(alt_legacy.representation.spatial_resolution) - float(rep0_ev.spatial_resolution)) > 1e-6:
                dims_changed.append("spatial_resolution")
            if alt_legacy.representation.sampling_density is not None and alt_legacy.representation.sampling_density < 1.0:
                dims_changed.append("sampling_density")
            if not bboxes_equal(alt_legacy.representation.bounding_box, baseline_bbox):
                dims_changed.append("spatial_subdomain")
            if alt_legacy.representation.temporal_windows != rep0_ev.temporal_windows:
                dims_changed.append("temporal_window")
            if alt_legacy.representation.seasonal_selections != rep0_ev.seasonal_selections and "temporal_window" not in dims_changed:
                dims_changed.append("temporal_window")
            changed_dim = "+".join(dims_changed) if dims_changed else "temporal_resolution"

            comparisons.append(
                ComparisonSpecification(
                    comparison_id=f"REP_0_vs_{candidate_rep_id}",
                    baseline_id="REP_0",
                    alternative_id=candidate_rep_id,
                    changed_dimension=changed_dim,
                    fixed_dimensions={
                        "bounding_box": rep0_ev.bounding_box,
                        "study_period": rep0_ev.study_period,
                        "min_valid_fraction": rep0_ev.min_valid_fraction,
                        "source_dataset": source_name,
                    },
                    source_identity=source_name,
                    expected_comparability=(
                        f"Registered EvidenceConfigSpec '{alt_reg.config_id}' v{alt_reg.version} "
                        f"compared against baseline '{baseline_reg.config_id}' v{baseline_reg.version}."
                    ),
                )
            )
            links.append(
                {
                    "rep_id": candidate_rep_id,
                    "config_id": alt_reg.config_id,
                    "config_version": alt_reg.version,
                    "config_hash": alt_reg.config_hash,
                    "role": "alternative",
                    "validation_id": val_results[idx].validation_id if idx < len(val_results) else None,
                }
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        clean_desc = description.strip() if isinstance(description, str) and description.strip() else None
        clean_rq = research_question.strip() if isinstance(research_question, str) and research_question.strip() else None
        manifest_payload: Dict[str, Any] = {
            "manifest_version": "1.0.0",
            "experiment_id": exp_id,
            "name": name,
            "created_at_utc": now_utc,
            "representations": {k: v.to_canonical_manifest_dict() for k, v in legacy_configs.items()},
            "analysis_specification": analysis_spec.to_canonical_manifest_dict(profile="v3_seasonal_26"),
            "comparisons": [c.model_dump() for c in comparisons],
        }
        if clean_desc is not None:
            manifest_payload["description"] = clean_desc
        if clean_rq is not None:
            manifest_payload["research_question"] = clean_rq

        manifest_hash = compute_canonical_sha256(manifest_payload)
        manifest_model = ExperimentManifestModel(
            manifest_version="1.0.0",
            experiment_id=exp_id,
            name=name,
            description=clean_desc,
            research_question=clean_rq,
            created_at_utc=now_utc,
            representations=legacy_configs,
            analysis_specification=analysis_spec,
            comparisons=comparisons,
            manifest_hash=manifest_hash,
        )
        manifest_model.set_verified_profile_id("v3_seasonal_26")
        return manifest_model, links

    def define_baseline_investigation(
        self,
        req: BaselineInvestigationCreateRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> RegisteredEvidenceConfig:
        """Define an investigation and validate + register its baseline EvidenceConfigSpec."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        spatial_res = round(float(req.spatial_resolution), 4)
        spec = EvidenceConfigSpec(
            config_id=req.config_id,
            name=req.name,
            description=req.description,
            research_question=req.research_question,
            dimension_role="baseline",
            representation=FormalRepresentationSpec(
                spatial=SpatialRepresentationSpec(
                    bounding_box={
                        "lat_min": float(req.lat_min),
                        "lat_max": float(req.lat_max),
                        "lon_min": float(req.lon_min),
                        "lon_max": float(req.lon_max),
                    },
                    grid_resolution_deg=spatial_res,
                    spatial_aggregation="native_grid" if abs(spatial_res - 0.25) < 1e-6 else "coarsen_conservative",
                    geographic_mask=req.geographic_mask,
                    min_valid_fraction=float(req.min_valid_fraction),
                ),
                temporal=TemporalRepresentationSpec(
                    start_date=req.start_date,
                    end_date=req.end_date,
                    aggregation=req.temporal_resolution,
                    sampling_frequency=req.temporal_resolution,
                ),
                depth=DepthRepresentationSpec(
                    depth_scope=DepthScope.SATELLITE_SURFACE,
                    surface_only=True,
                    min_depth_m=0.2,
                    max_depth_m=0.2,
                    vertical_layers=["SURFACE_0_2M"],
                ),
                sampling=SamplingRepresentationSpec(mode="full", sampling_density=1.0, sampling_strategy="full"),
            ),
            composition=SourceCompositionSpec(),
        )
        ctx = self._build_capability_context(is_synthetic=req.is_synthetic, tenant_id=valid_tenant)
        return self.evidence_registry.register_configuration(
            spec,
            tenant_id=valid_tenant,
            role="baseline",
            context=ctx,
            research_question=req.research_question,
            transformation_metadata={"derivation": "investigation_baseline"},
            require_executable=True,
        )

    def validate_evidence_configuration(
        self,
        req: EvidenceConfigValidateRequest,
        *,
        tenant_id: str = "default_tenant",
        record_history: bool = True,
    ) -> EvidenceValidationResult:
        valid_tenant = self._validate_tenant_id(tenant_id)
        ctx = self._build_capability_context(is_synthetic=req.is_synthetic, tenant_id=valid_tenant)
        return self.evidence_registry.validate_only(
            req.config,
            tenant_id=valid_tenant,
            parent_baseline_id=req.baseline_config_id,
            parent_baseline_version=req.baseline_version,
            context=ctx,
            research_question=req.research_question,
            record_history=record_history,
        )

    def register_evidence_configuration(
        self,
        req: EvidenceConfigRegisterRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> RegisteredEvidenceConfig:
        valid_tenant = self._validate_tenant_id(tenant_id)
        ctx = self._build_capability_context(is_synthetic=req.is_synthetic, tenant_id=valid_tenant)
        return self.evidence_registry.register_configuration(
            req.config,
            tenant_id=valid_tenant,
            role=req.role,
            parent_baseline_id=req.parent_baseline_id,
            parent_baseline_version=req.parent_baseline_version,
            context=ctx,
            research_question=req.research_question,
            transformation_metadata=req.transformation_metadata,
            require_executable=req.require_executable,
        )

    def list_evidence_configurations(
        self,
        *,
        tenant_id: str = "default_tenant",
        parent_baseline_id: Optional[str] = None,
        role: Optional[str] = None,
        outcome: Optional[str] = None,
        limit: int = 100,
    ) -> List[RegisteredEvidenceConfig]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.evidence_registry.list_configurations(
            tenant_id=valid_tenant,
            parent_baseline_id=parent_baseline_id,
            role=role,
            outcome=outcome,
            limit=limit,
        )

    def get_evidence_configuration_detail(
        self,
        config_id: str,
        *,
        tenant_id: str = "default_tenant",
        version: Optional[int] = None,
    ) -> EvidenceConfigDetailResponse:
        valid_tenant = self._validate_tenant_id(tenant_id)
        cfg = self.evidence_registry.get_configuration(config_id, tenant_id=valid_tenant, version=version)
        if cfg is None:
            raise KeyError(f"Evidence configuration '{config_id}' not found.")
        versions = self.evidence_registry.get_versions(config_id, tenant_id=valid_tenant)
        history = self.evidence_registry.get_validation_history(config_id, tenant_id=valid_tenant)
        return EvidenceConfigDetailResponse(
            configuration=cfg,
            versions=versions,
            validation_history=history,
        )

    def get_evidence_validation_history(
        self,
        config_id: str,
        *,
        tenant_id: str = "default_tenant",
        limit: int = 100,
    ) -> List[EvidenceValidationResult]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.evidence_registry.get_validation_history(config_id, tenant_id=valid_tenant, limit=limit)

    def compare_evidence_configurations(
        self,
        req: EvidenceConfigCompareRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> EvidenceComparisonReport:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.evidence_registry.compare_registered(
            req.baseline_config_id,
            req.candidate_config_id,
            tenant_id=valid_tenant,
            baseline_version=req.baseline_version,
            candidate_version=req.candidate_version,
        )

    def submit_registered_experiment(
        self,
        req: EvidenceExperimentSubmitRequest,
        *,
        tenant_id: str = "default_tenant",
        experiment_id: Optional[str] = None,
    ) -> ExperimentCreateResponse:
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self._is_shut_down:
            raise ValueError("OrchestrationService has shut down and cannot enqueue new experiments.")
        exp_id = self.db._validate_safe_identifier(experiment_id or str(uuid.uuid4()), "experiment_id")
        cap_ctx = self._build_capability_context(is_synthetic=bool(req.use_fast_synthetic), tenant_id=valid_tenant)

        baseline_reg, alt_regs, val_results = self.evidence_registry.assert_executable_for_experiment(
            req.baseline_config_id,
            req.alternative_config_ids,
            tenant_id=valid_tenant,
            context=cap_ctx,
        )

        spec_kwargs: Dict[str, Any] = {}
        if req.analysis_spec:
            spec_kwargs = {
                "harmonic_period_days": req.analysis_spec.harmonic_period_days,
                "min_observations": req.analysis_spec.min_observations,
                "bootstrap_replications": req.analysis_spec.bootstrap_replications,
                "prot_threshold": req.analysis_spec.prot_threshold,
                "operational_phase_cutoff": req.analysis_spec.operational_phase_cutoff,
                "model_specification": req.analysis_spec.model_specification,
                "evaluate_seasonal_diagnostic": req.analysis_spec.evaluate_seasonal_diagnostic,
                "seasonal_diagnostic_alpha": req.analysis_spec.seasonal_diagnostic_alpha,
                "min_semiannual_amplitude": req.analysis_spec.min_semiannual_amplitude,
                "seasonal_diagnostic_bootstraps": req.analysis_spec.seasonal_diagnostic_bootstraps,
                "seasonal_diagnostic_seed": req.analysis_spec.seasonal_diagnostic_seed,
            }
        analysis_spec = AnalysisSpecification(**spec_kwargs)

        manifest, links = self._build_manifest_from_registered_configs(
            exp_id=exp_id,
            name=req.name,
            description=req.description,
            research_question=req.research_question or baseline_reg.config.research_question,
            analysis_spec=analysis_spec,
            baseline_reg=baseline_reg,
            alternative_regs=alt_regs,
            val_results=val_results,
        )
        return self._dispatch_manifest_experiment(
            manifest=manifest,
            global_seed=req.global_seed,
            use_fast_synthetic=bool(req.use_fast_synthetic),
            tenant_id=valid_tenant,
            registered_links=links,
        )

    def get_experiment_evidence_links(
        self,
        exp_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> List[ExperimentEvidenceLinkResponse]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self.db.get_experiment_summary(exp_id, tenant_id=valid_tenant) is None:
            raise KeyError(f"Experiment '{exp_id}' not found.")
        rows = self.db.get_experiment_evidence_links(valid_tenant, exp_id)
        return [
            ExperimentEvidenceLinkResponse(
                rep_id=r["rep_id"],
                config_id=r["config_id"],
                config_version=int(r["config_version"]),
                config_hash=r["config_hash"],
                role=r["role"],
                validation_id=r.get("validation_id"),
                linked_at_utc=r["linked_at_utc"],
            )
            for r in rows
        ]

    # -----------------------------------------------------------------------
    # Multidimensional Representation Generation & Transformation Replay (Impl 02)
    # -----------------------------------------------------------------------

    def generate_multidimensional_representations(
        self,
        req: RepresentationGenerateRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> GenerationProtocolSummary:
        """
        Generate controlled 1D/2D/capped-3D alternative representations around a baseline,
        validating every candidate and reporting accepted vs. rejected counts and workload.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        if req.baseline_config_id:
            b_reg = self.evidence_registry.get_configuration(req.baseline_config_id, tenant_id=valid_tenant)
            if b_reg is None:
                raise KeyError(f"Baseline configuration '{req.baseline_config_id}' not found.")
            baseline_spec = b_reg.config
        elif req.baseline is not None:
            if req.register_accepted:
                b_reg = self.define_baseline_investigation(req.baseline, tenant_id=valid_tenant)
                baseline_spec = b_reg.config
            else:
                b_req = req.baseline
                spatial_res = round(float(b_req.spatial_resolution), 4)
                baseline_spec = EvidenceConfigSpec(
                    config_id=b_req.config_id,
                    name=b_req.name,
                    description=b_req.description,
                    research_question=b_req.research_question,
                    dimension_role="baseline",
                    representation=FormalRepresentationSpec(
                        spatial=SpatialRepresentationSpec(
                            bounding_box={
                                "lat_min": float(b_req.lat_min),
                                "lat_max": float(b_req.lat_max),
                                "lon_min": float(b_req.lon_min),
                                "lon_max": float(b_req.lon_max),
                            },
                            grid_resolution_deg=spatial_res,
                            spatial_aggregation="native_grid" if abs(spatial_res - 0.25) < 1e-6 else "coarsen_conservative",
                            geographic_mask=b_req.geographic_mask,
                            min_valid_fraction=float(b_req.min_valid_fraction),
                        ),
                        temporal=TemporalRepresentationSpec(
                            start_date=b_req.start_date,
                            end_date=b_req.end_date,
                            aggregation=b_req.temporal_resolution,
                            sampling_frequency=b_req.temporal_resolution,
                        ),
                        depth=DepthRepresentationSpec(
                            depth_scope=DepthScope.SATELLITE_SURFACE,
                            surface_only=True,
                            min_depth_m=0.2,
                            max_depth_m=0.2,
                            vertical_layers=["SURFACE_0_2M"],
                        ),
                        sampling=SamplingRepresentationSpec(mode="full", sampling_density=1.0, sampling_strategy="full"),
                    ),
                    composition=SourceCompositionSpec(),
                )
        else:
            raise ValueError("Provide either `baseline_config_id` or inline `baseline` parameters.")

        ctx = self._build_capability_context(is_synthetic=req.is_synthetic, tenant_id=valid_tenant)
        gen = ControlledRepresentationGenerator(validator=self.evidence_registry.validator)
        return gen.generate(
            baseline_spec,
            req.protocol,
            context=ctx,
            registry=self.evidence_registry if req.register_accepted else None,
            tenant_id=valid_tenant,
            register_accepted=req.register_accepted,
        )

    def list_transformations(
        self,
        *,
        tenant_id: str = "default_tenant",
        parent_config_id: Optional[str] = None,
        dimension: Optional[str] = None,
        limit: int = 100,
    ) -> List[TransformationProvenanceRecord]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.transformation_registry.list(
            tenant_id=valid_tenant,
            parent_config_id=parent_config_id,
            dimension=dimension,
            limit=limit,
        )

    def get_transformation(
        self,
        transformation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> TransformationProvenanceRecord:
        valid_tenant = self._validate_tenant_id(tenant_id)
        rec = self.transformation_registry.get(transformation_id, tenant_id=valid_tenant)
        if rec is None:
            raise KeyError(f"Transformation '{transformation_id}' not found.")
        return rec

    def replay_transformation(
        self,
        transformation_id: str,
        req: TransformationReplayRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> TransformationReplayReport:
        valid_tenant = self._validate_tenant_id(tenant_id)
        b_reg = self.evidence_registry.get_configuration(req.baseline_config_id, tenant_id=valid_tenant)
        if b_reg is None:
            raise KeyError(f"Baseline configuration '{req.baseline_config_id}' not found.")
        t_reg = self.evidence_registry.get_configuration(req.target_config_id, tenant_id=valid_tenant)
        if t_reg is None:
            raise KeyError(f"Target configuration '{req.target_config_id}' not found.")

        b_tm = b_reg.config.representation.temporal
        start_d = req.start_date or b_tm.start_date
        end_d = req.end_date or b_tm.end_date
        baseline_ds = self._load_baseline_dataset_for_config(
            b_reg.config,
            use_fast_synthetic=req.use_fast_synthetic,
            start_date=start_d,
            end_date=end_d,
            lat_min=req.lat_min,
            lat_max=req.lat_max,
            lon_min=req.lon_min,
            lon_max=req.lon_max,
        )

        ctx = self._build_capability_context(is_synthetic=req.use_fast_synthetic, tenant_id=valid_tenant)
        return self.transformation_registry.replay_gridded_transformation(
            transformation_id,
            baseline_ds,
            b_reg.config,
            t_reg.config,
            tenant_id=valid_tenant,
            context=ctx,
        )

    # -----------------------------------------------------------------------
    # Controlled Investigation Orchestration & Repeated Analysis (Impl 03)
    # -----------------------------------------------------------------------

    def _load_baseline_dataset_for_config(
        self,
        base_cfg: EvidenceConfigSpec,
        *,
        use_fast_synthetic: bool,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
    ) -> Any:
        tm = base_cfg.representation.temporal
        bbox = base_cfg.representation.spatial.bounding_box
        start_d = start_date or tm.start_date
        end_d = end_date or tm.end_date
        b_lat_min = float(bbox["lat_min"]) if lat_min is None else float(lat_min)
        b_lat_max = float(bbox["lat_max"]) if lat_max is None else float(lat_max)
        b_lon_min = float(bbox["lon_min"]) if lon_min is None else float(lon_min)
        b_lon_max = float(bbox["lon_max"]) if lon_max is None else float(lon_max)

        if use_fast_synthetic:
            from datetime import date

            n_days = max(2, (date.fromisoformat(end_d) - date.fromisoformat(start_d)).days + 1)
            return create_synthetic_oisst_dataset(
                start_date=start_d,
                num_days=n_days,
                lat_range=(b_lat_min + 0.125, b_lat_max - 0.125),
                lon_range=(b_lon_min + 0.125, b_lon_max - 0.125),
            )

        from oceanx.oceanx_engine.config.settings import BoundingBox, OceanXSettings

        cache_dir = (
            get_cache_dir()
            if ("OCEANX_CACHE_DIR" in os.environ or "OCEANX_DATA_DIR" in os.environ)
            else settings.cache_dir
        )
        ingestor = OISSTIngestor(config=OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False))
        return assemble_multi_year_dataset(
            start_date=start_d,
            end_date=end_d,
            ingestor=ingestor,
            apply_masks=True,
            use_official_mask=True,
            spatial_domain=BoundingBox(
                lat_min=b_lat_min,
                lat_max=b_lat_max,
                lon_min=b_lon_min,
                lon_max=b_lon_max,
            ),
            allow_download=False,
        )

    @staticmethod
    def _build_analysis_spec_from_input(spec_in: Optional[AnalysisSpecificationInput]) -> AnalysisSpecification:
        if spec_in is None:
            return AnalysisSpecification()
        return AnalysisSpecification(
            harmonic_period_days=spec_in.harmonic_period_days,
            min_observations=spec_in.min_observations,
            bootstrap_replications=spec_in.bootstrap_replications,
            prot_threshold=spec_in.prot_threshold,
            operational_phase_cutoff=spec_in.operational_phase_cutoff,
            model_specification=spec_in.model_specification,
            evaluate_seasonal_diagnostic=spec_in.evaluate_seasonal_diagnostic,
            seasonal_diagnostic_alpha=spec_in.seasonal_diagnostic_alpha,
            min_semiannual_amplitude=spec_in.min_semiannual_amplitude,
            seasonal_diagnostic_bootstraps=spec_in.seasonal_diagnostic_bootstraps,
            seasonal_diagnostic_seed=spec_in.seasonal_diagnostic_seed,
        )

    def start_controlled_investigation(
        self,
        req: ControlledInvestigationCreateRequest,
        *,
        tenant_id: str = "default_tenant",
    ) -> ControlledInvestigationResult:
        valid_tenant = self._validate_tenant_id(tenant_id)
        if self._is_shut_down:
            raise ValueError("OrchestrationService has shut down.")

        baseline_reg = self.evidence_registry.get_configuration(req.baseline_config_id, tenant_id=valid_tenant)
        if baseline_reg is None:
            raise KeyError(f"Baseline EvidenceConfigSpec '{req.baseline_config_id}' not found.")
        for aid in req.alternative_config_ids:
            if self.evidence_registry.get_configuration(aid, tenant_id=valid_tenant) is None:
                raise KeyError(f"Alternative EvidenceConfigSpec '{aid}' not found.")

        spec = self._build_analysis_spec_from_input(req.analysis_spec)
        policy = SchedulePolicy(
            execution_mode=req.execution_mode,
            max_workers=req.max_workers,
            max_retries=req.max_retries,
            max_runs=req.max_runs,
            max_cell_timesteps=req.max_cell_timesteps,
            continue_on_error=req.continue_on_error,
        )
        inv_id = f"inv_{uuid.uuid4().hex[:12]}"
        ctx = self._build_capability_context(is_synthetic=bool(req.use_fast_synthetic), tenant_id=valid_tenant)

        if req.run_sync:
            try:
                ds = self._load_baseline_dataset_for_config(
                    baseline_reg.config,
                    use_fast_synthetic=bool(req.use_fast_synthetic),
                )
            except Exception as exc:
                ds = None
                logger.warning(f"Controlled investigation dataset load failure: {exc}")
            return self.investigation_engine.execute_investigation(
                investigation_id=inv_id,
                name=req.name,
                baseline_config_id=req.baseline_config_id,
                alternative_config_ids=list(req.alternative_config_ids),
                baseline_ds=ds,
                analysis_spec=spec,
                schedule_policy=policy,
                global_seed=int(req.global_seed),
                tenant_id=valid_tenant,
                is_synthetic=bool(req.use_fast_synthetic),
                context=ctx,
            )

        now_utc = datetime.now(timezone.utc).isoformat()
        queued = ControlledInvestigationResult(
            investigation_id=inv_id,
            name=req.name,
            research_question=baseline_reg.config.research_question,
            tenant_id=valid_tenant,
            status=LifecycleState.QUEUED.value,
            execution_mode=policy.execution_mode,
            baseline_config_id=baseline_reg.config_id,
            alternative_config_ids=list(req.alternative_config_ids),
            schedule_policy=policy,
            progress=ScheduleProgressSnapshot(
                total_runs=1 + len(req.alternative_config_ids),
                pending_runs=1 + len(req.alternative_config_ids),
            ),
            analysis_lock=build_analysis_procedure_lock(spec),
            overall_stability="UNAVAILABLE",
            is_synthetic=bool(req.use_fast_synthetic),
            global_seed=int(req.global_seed),
            created_at_utc=now_utc,
        )
        self.db.save_controlled_investigation(
            queued,
            baseline_config_id=baseline_reg.config_id,
            baseline_config_hash=baseline_reg.config_hash,
        )
        cancel_ev = self.investigation_engine.register_cancel_event(inv_id)

        def _bg_worker() -> None:
            acquired = False
            try:
                timeout_s = max(0.01, float(getattr(self, "worker_acquire_timeout_seconds", 30.0)))
                deadline = time.monotonic() + timeout_s
                while not acquired:
                    if cancel_ev.is_set() or self._is_shut_down:
                        self.db.update_controlled_investigation_status(
                            tenant_id=valid_tenant,
                            investigation_id=inv_id,
                            status=LifecycleState.CANCELLED.value,
                            error_message="Cancelled while queued.",
                        )
                        return
                    remaining = deadline - time.monotonic()
                    if remaining <= 0.0:
                        break
                    acquired = self._worker_semaphore.acquire(timeout=min(0.05, remaining))

                if not acquired:
                    timeout_msg = (
                        f"Worker execution aborted: timed out waiting {timeout_s:.2f}s for worker semaphore permit."
                    )
                    logger.warning(f"Controlled investigation {inv_id}: {timeout_msg}")
                    self.db.update_controlled_investigation_status(
                        tenant_id=valid_tenant,
                        investigation_id=inv_id,
                        status=LifecycleState.FAILED.value,
                        error_message=timeout_msg,
                    )
                    return

                if cancel_ev.is_set() or self._is_shut_down:
                    self.db.update_controlled_investigation_status(
                        tenant_id=valid_tenant,
                        investigation_id=inv_id,
                        status=LifecycleState.CANCELLED.value,
                        error_message="Cancelled while queued.",
                    )
                    return
                try:
                    ds = self._load_baseline_dataset_for_config(
                        baseline_reg.config,
                        use_fast_synthetic=bool(req.use_fast_synthetic),
                    )
                except Exception as exc:
                    ds = None
                    logger.warning(f"Background dataset load failure for {inv_id}: {exc}")
                self.investigation_engine.execute_investigation(
                    investigation_id=inv_id,
                    name=req.name,
                    baseline_config_id=req.baseline_config_id,
                    alternative_config_ids=list(req.alternative_config_ids),
                    baseline_ds=ds,
                    analysis_spec=spec,
                    schedule_policy=policy,
                    global_seed=int(req.global_seed),
                    tenant_id=valid_tenant,
                    is_synthetic=bool(req.use_fast_synthetic),
                    context=ctx,
                    cancel_event=cancel_ev,
                )
            except Exception as exc:
                logger.exception(f"Unhandled background worker failure for {inv_id}: {exc}")
                try:
                    self.db.update_controlled_investigation_status(
                        tenant_id=valid_tenant,
                        investigation_id=inv_id,
                        status=LifecycleState.FAILED.value,
                        error_message=f"Controlled investigation worker failed: {exc}",
                    )
                except Exception:
                    pass
            finally:
                if acquired:
                    acquired = False
                    self._worker_semaphore.release()
                with self._lock:
                    self._active_investigations.pop(inv_id, None)

        bg_thread = threading.Thread(target=_bg_worker, name=f"oceanx-ctrl-{inv_id[:10]}", daemon=True)
        with self._lock:
            self._active_investigations[inv_id] = {"thread": bg_thread, "cancel_event": cancel_ev}
        bg_thread.start()
        return queued

    def list_controlled_investigations(
        self,
        *,
        tenant_id: str = "default_tenant",
        limit: int = 50,
    ) -> List[ControlledInvestigationResult]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.investigation_engine.list_investigations(tenant_id=valid_tenant, limit=limit)

    def get_controlled_investigation(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> ControlledInvestigationResult:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.investigation_engine.get_investigation(investigation_id, tenant_id=valid_tenant)

    def cancel_controlled_investigation(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> ControlledInvestigationResult:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.investigation_engine.cancel_investigation(investigation_id, tenant_id=valid_tenant)

    def resume_controlled_investigation(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> ControlledInvestigationResult:
        valid_tenant = self._validate_tenant_id(tenant_id)
        prior = self.investigation_engine.get_investigation(investigation_id, tenant_id=valid_tenant)
        base_id = prior.baseline_config_id or (
            prior.baseline_finding.evidence_configuration["config_id"] if prior.baseline_finding else None
        )
        if not base_id:
            raise ValueError(f"Investigation '{investigation_id}' cannot be resumed without a baseline_config_id.")
        b_reg = self.evidence_registry.get_configuration(base_id, tenant_id=valid_tenant)
        if b_reg is None:
            raise KeyError(f"Baseline EvidenceConfigSpec '{base_id}' not found.")
        ds = self._load_baseline_dataset_for_config(b_reg.config, use_fast_synthetic=prior.is_synthetic)
        ctx = self._build_capability_context(is_synthetic=prior.is_synthetic, tenant_id=valid_tenant)
        return self.investigation_engine.resume_investigation(
            investigation_id,
            baseline_ds=ds,
            tenant_id=valid_tenant,
            context=ctx,
        )

    def replay_controlled_investigation(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
        idempotency_key: Optional[str] = None,
    ) -> InvestigationReplayVerification:
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self._ctrl_replay_lock:
            orig = self.investigation_engine.get_investigation(investigation_id, tenant_id=valid_tenant)
            if idempotency_key:
                for prior in orig.replay_history:
                    if prior.idempotency_key == idempotency_key:
                        return prior
            base_id = orig.baseline_config_id or (
                orig.baseline_finding.evidence_configuration["config_id"] if orig.baseline_finding else None
            )
            if not base_id:
                return self.investigation_engine.replay_investigation(
                    investigation_id,
                    baseline_ds=None,
                    tenant_id=valid_tenant,
                    idempotency_key=idempotency_key,
                )
            b_reg = self.evidence_registry.get_configuration(base_id, tenant_id=valid_tenant)
            if b_reg is None:
                return self.investigation_engine.replay_investigation(
                    investigation_id,
                    baseline_ds=None,
                    tenant_id=valid_tenant,
                    idempotency_key=idempotency_key,
                )
            try:
                ds = self._load_baseline_dataset_for_config(b_reg.config, use_fast_synthetic=orig.is_synthetic)
            except Exception as exc:
                logger.warning(f"Replay dataset unavailable for {investigation_id}: {exc}")
                ds = None
            ctx = self._build_capability_context(is_synthetic=orig.is_synthetic, tenant_id=valid_tenant)
            return self.investigation_engine.replay_investigation(
                investigation_id,
                baseline_ds=ds,
                tenant_id=valid_tenant,
                context=ctx,
                idempotency_key=idempotency_key,
            )

    def list_controlled_investigation_replays(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> List[InvestigationReplayVerification]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        return self.investigation_engine.list_investigation_replays(investigation_id, tenant_id=valid_tenant)

    # -----------------------------------------------------------------------
    # Multidimensional Stability Profile & Attribution (Implementation 04)
    # -----------------------------------------------------------------------

    def get_controlled_investigation_stability_profile(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> MultidimensionalStabilityProfile:
        valid_tenant = self._validate_tenant_id(tenant_id)
        inv = self.investigation_engine.get_investigation(investigation_id, tenant_id=valid_tenant)
        cfg_lookup: Dict[str, EvidenceConfigSpec] = {}
        for cid in [inv.baseline_config_id, *inv.alternative_config_ids, *(r.config_id for r in inv.runs)]:
            if cid and cid not in cfg_lookup:
                reg = self.evidence_registry.get_configuration(cid, tenant_id=valid_tenant)
                if reg is not None:
                    cfg_lookup[cid] = reg.config
        prot_thresh = float(inv.analysis_lock.statistical_parameters.get("prot_threshold", DEFAULT_PROT_THRESHOLD))
        return analyze_controlled_investigation_stability(
            inv,
            config_lookup=cfg_lookup,
            prot_threshold=prot_thresh,
        )

    def evaluate_stability_benchmarks(
        self,
        *,
        prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    ) -> StabilityBenchmarkEvaluation:
        return evaluate_stability_detection_benchmarks(prot_threshold=prot_threshold)

    def get_controlled_investigation_report(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> Dict[str, Any]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        inv = self.investigation_engine.get_investigation(investigation_id, tenant_id=valid_tenant)
        prof = self.get_controlled_investigation_stability_profile(investigation_id, tenant_id=valid_tenant)
        structured, md_str = build_controlled_investigation_report(
            inv,
            prof,
            replay_verification=inv.latest_replay_verification,
            replay_history=inv.replay_history,
        )
        return {
            "investigation_id": inv.investigation_id,
            "evidence_origin": structured["evidence_origin"],
            "is_synthetic": inv.is_synthetic,
            "report": structured,
            "markdown": md_str,
        }

    def get_platform_evaluation_summary(
        self,
        *,
        tenant_id: str = "default_tenant",
    ) -> PlatformEvaluationSummary:
        valid_tenant = self._validate_tenant_id(tenant_id)
        syn_eval = evaluate_stability_detection_benchmarks()
        invs = self.investigation_engine.list_investigations(tenant_id=valid_tenant, limit=200)
        emp = [i for i in invs if not i.is_synthetic]
        syn_runs = [i for i in invs if i.is_synthetic]
        durs = [float(i.duration_seconds) for i in emp if i.duration_seconds is not None]
        mean_dur = round(sum(durs) / len(durs), 3) if durs else None
        return PlatformEvaluationSummary(
            synthetic_benchmark=syn_eval.model_dump(),
            real_data_summary={
                "total_empirical_investigations": len(emp),
                "completed_count": sum(1 for i in emp if i.status == "COMPLETED"),
                "partial_failure_count": sum(1 for i in emp if i.status == "PARTIAL_FAILURE"),
                "failed_count": sum(1 for i in emp if i.status == "FAILED"),
                "cancelled_count": sum(1 for i in emp if i.status == "CANCELLED"),
                "mean_duration_seconds": mean_dur,
                "synthetic_investigations_count": len(syn_runs),
            },
            workflow_comparison=[
                {
                    "capability": "Evidence Representation",
                    "conventional_single_run": "Single ad-hoc scale/cadence without comparability checks",
                    "oceanx_platform": "Versioned EvidenceConfigSpec registry + 1D/2D/3D generator + ScientificEvidenceValidator",
                },
                {
                    "capability": "Repeated Analysis",
                    "conventional_single_run": "Uncontrolled re-runs risk parameter/estimator drift",
                    "oceanx_platform": "AnalysisProcedureLock (Model A + Method A PMBB + Schuirmann TOST locked)",
                },
                {
                    "capability": "Failure & Inconclusive Handling",
                    "conventional_single_run": "Null findings often collapsed as no-effect",
                    "oceanx_platform": "7-way run outcome taxonomy + INCONCLUSIVE / NOT_ASSESSED preserved uncoerced",
                },
                {
                    "capability": "Instability Attribution & Replay",
                    "conventional_single_run": "Manual ad-hoc comparison; limited provenance",
                    "oceanx_platform": "Non-causal multidimensional attribution + RFC 8785 deterministic replay tiers",
                },
            ],
        )
