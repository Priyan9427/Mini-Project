"""
OceanX V2 — Phase 1 Implementation 1 Verification Test Suite.
Real NOAA Execution, Deterministic Orchestration, Lifecycle Consistency, and Provenance.

Validates the 9 core requirements:
1. test_explicit_synthetic_execution: use_fast_synthetic=True creates deterministic synthetic dataset,
   is_synthetic=1, clear synthetic provenance.
2. test_explicit_real_noaa_execution_success: use_fast_synthetic=False with real observational data
   assembles observations, is_synthetic=0, NOAA NCEI provenance, full success across 5 representations.
3. test_real_noaa_assembly_from_disk_cache: assemble_multi_year_dataset loads genuine cached NOAA NetCDF
   files from disk without network access, applies official mask, and verifies real metadata.
4. test_real_data_assembler_invoked: assemble_multi_year_dataset invoked with exact start_date,
   end_date, and bounding box; synthetic generator not called.
5. test_no_synthetic_fallback_after_noaa_failure: when NOAA data assembly fails, zero fallback to
   synthetic data occurs.
6. test_correct_experiment_failure_state: SQLite experiments table records status='FAILED',
   error_message preserved, duration_seconds and timestamps recorded.
7. test_correct_date_range_calculation_five_year: full five-year period 2021-01-01 to 2025-12-31
   evaluates to exactly 1,826 days (including leap day 2024-02-29).
8. test_provenance_distinction_real_vs_synthetic: source provenance, canonical RFC 8785 hash, and
   transformation parameters distinctly separate real and synthetic executions.
9. test_api_visibility_of_execution_failures: GET /api/v1/experiments/{id} and
   GET /api/v1/experiments/{id}/status immediately expose status='FAILED' and error_message.
10. test_worker_lifecycle_consistency: audit events record strictly legal transitions
   (QUEUED -> RUNNING -> COMPLETED or QUEUED -> RUNNING -> FAILED) without state reset or skips.
"""

from datetime import date, datetime
from pathlib import Path
import threading
import time
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pandas as pd
import pytest

from oceanx.api.main import create_app
from oceanx.api.schemas import (
    AnalysisSpecificationInput,
    ExperimentCreateRequest,
)
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.config.settings import settings
from oceanx.oceanx_engine.ingestion.dataset_assembly import (
    DatasetAssemblyError,
    assemble_multi_year_dataset,
)
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.contracts import LifecycleState
from oceanx.oceanx_engine.orchestration.lifecycle import LifecycleManager
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.provenance import build_experiment_provenance
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def test_db(tmp_path: Path):
    """Temporary SQLite database fixture."""
    db_file = tmp_path / "test_impl1.db"
    art_dir = tmp_path / "artifacts"
    return ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)


@pytest.fixture
def orch_service(test_db: ExperimentDatabase):
    """Orchestration service fixture using isolated test database."""
    svc = OrchestrationService(db_path=test_db.db_path, artifact_dir=test_db.artifact_dir)
    yield svc
    svc.shutdown(wait=True)


@pytest.fixture
def api_client(tmp_path: Path):
    """FastAPI TestClient with isolated persistence."""
    app = create_app()
    from oceanx.api.routes import experiments as exp_routes
    db_file = tmp_path / "api_test.db"
    art_dir = tmp_path / "api_art"
    custom_service = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    app.dependency_overrides[exp_routes.get_orchestration_service] = lambda: custom_service
    auth_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    try:
        with TestClient(app, headers=auth_headers) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        custom_service.shutdown(wait=True)


def _wait_for_experiment_terminal(
    svc: OrchestrationService,
    exp_id: str,
    timeout_sec: float = 180.0,
    tenant_id: str = "default_tenant",
):
    """Helper to poll for experiment terminal state."""
    start_t = time.perf_counter()
    while time.perf_counter() - start_t < timeout_sec:
        st = svc.get_experiment_status(exp_id, tenant_id=tenant_id)
        if st.is_terminal:
            return st
        time.sleep(0.1)
    raise TimeoutError(f"Experiment {exp_id} did not reach terminal state within {timeout_sec}s.")


# ---------------------------------------------------------------------------
# 1. Explicit synthetic execution
# ---------------------------------------------------------------------------
def test_explicit_synthetic_execution(orch_service: OrchestrationService):
    """Verify use_fast_synthetic=True runs synthetic generator and sets synthetic provenance."""
    # 180 days ensures sufficient observations for daily, weekly (26), and monthly (6) representations
    req = ExperimentCreateRequest(
        name="Synthetic Verification",
        start_date="2021-01-01",
        end_date="2021-06-30",
        use_fast_synthetic=True,
        analysis_spec=AnalysisSpecificationInput(
            min_observations=4,
            bootstrap_replications=10,
        ),
        global_seed=42,
    )

    resp = orch_service.submit_experiment(req)
    exp_id = resp.experiment_id
    assert resp.status == "QUEUED"

    terminal_status = _wait_for_experiment_terminal(orch_service, exp_id)
    assert terminal_status.status == "COMPLETED"
    assert terminal_status.completed_representations == 5
    assert terminal_status.completed_comparisons == 4

    # Verify summary
    summary = orch_service.get_experiment_summary(exp_id, tenant_id="default_tenant")
    assert summary.is_full_success is True
    assert summary.error_message is None

    # Verify provenance
    prov = orch_service.get_experiment_provenance(exp_id, tenant_id="default_tenant")
    assert "Synthetic" in prov.source_provenance.dataset_provider
    assert prov.source_provenance.source_url == "internal://synthetic_oisst_generator"
    trans_params = prov.transformation_provenance.transformation_parameters
    assert trans_params.get("n_expected_observations") == 181
    assert trans_params.get("n_available_observations") == 181
    assert trans_params.get("n_missing_observations") == 0


# ---------------------------------------------------------------------------
# 2. Explicit real NOAA execution success
# ---------------------------------------------------------------------------
@pytest.mark.real_noaa
def test_explicit_real_noaa_execution_success(orch_service: OrchestrationService):
    """Verify use_fast_synthetic=False executes real NOAA pipeline in process worker and produces NOAA provenance."""
    req = ExperimentCreateRequest(
        name="Real NOAA Observational Run",
        start_date="2021-01-01",
        end_date="2022-01-03",
        use_fast_synthetic=False,
        analysis_spec=AnalysisSpecificationInput(
            min_observations=4,
            bootstrap_replications=10,
        ),
        global_seed=42,
    )

    orig_allow = settings.allow_remote_downloads
    settings.allow_remote_downloads = False
    try:
        resp = orch_service.submit_experiment(req)
        exp_id = resp.experiment_id

        terminal_status = _wait_for_experiment_terminal(orch_service, exp_id, timeout_sec=180.0)
        assert terminal_status.status == "COMPLETED"
        assert terminal_status.completed_representations == 5
        assert terminal_status.completed_comparisons == 4
    finally:
        settings.allow_remote_downloads = orig_allow

    summary = orch_service.get_experiment_summary(exp_id, tenant_id="default_tenant")
    assert summary.is_full_success is True
    assert summary.error_message is None

    prov = orch_service.get_experiment_provenance(exp_id, tenant_id="default_tenant")
    assert prov.source_provenance.dataset_provider == "NOAA NCEI"
    assert "AVHRR-only" in prov.source_provenance.product_type
    assert "synthetic" not in prov.source_provenance.source_url.lower()

    trans_params = prov.transformation_provenance.transformation_parameters
    assert trans_params.get("n_expected_observations") == 368
    assert trans_params.get("n_available_observations") == 368
    assert trans_params.get("n_missing_observations") == 0


# ---------------------------------------------------------------------------
# 3. Real NOAA assembly directly from local disk cache
# ---------------------------------------------------------------------------
@pytest.mark.real_noaa
def test_real_noaa_assembly_from_disk_cache():
    """Verify assemble_multi_year_dataset executes directly against cached NOAA NetCDF files."""
    ingestor = OISSTIngestor()
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2021-01-05",
        ingestor=ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
    )

    assert len(ds.time) == 5
    assert ds.attrs["is_synthetic"] == 0
    assert ds.attrs["data_source"] == "NOAA High-Resolution Daily OISST v2.1 AVHRR-only"
    assert ds.attrs["n_expected_observations"] == 5
    assert ds.attrs["n_available_observations"] == 5
    assert ds.attrs["n_missing_observations"] == 0
    assert "geographic_ocean_mask" in ds
    assert "valid_sst_mask" in ds
    assert "analysis_mask" in ds


# ---------------------------------------------------------------------------
# 4. Real data assembler invoked with exact parameters
# ---------------------------------------------------------------------------
def test_real_data_assembler_invoked(orch_service: OrchestrationService):
    """Verify assemble_multi_year_dataset is invoked with exact study period and bounding box."""
    manifest = build_experiment_manifest(
        experiment_id="exp_real_invoke_check",
        name="Assembler Parameter Check",
        start_date="2021-02-01",
        end_date="2021-02-15",
        lat_min=6.0,
        lat_max=14.0,
        lon_min=81.0,
        lon_max=89.0,
    )

    dummy_ds = create_synthetic_oisst_dataset("2021-02-01", num_days=15)
    dummy_ds.attrs["is_synthetic"] = 0
    dummy_ds.attrs["n_expected_observations"] = 15
    dummy_ds.attrs["n_available_observations"] = 15
    dummy_ds.attrs["n_missing_observations"] = 0

    with patch(
        "oceanx.api.services.orchestration_service.assemble_multi_year_dataset",
        return_value=dummy_ds,
    ) as mock_assemble, patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset"
    ) as mock_synthetic, patch(
        "oceanx.api.services.orchestration_service.ExperimentRunner"
    ) as mock_runner_cls:

        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner

        orch_service._execute_runner_job(
            exp_id="exp_real_invoke_check",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=False,
        )

        assert mock_assemble.called, "assemble_multi_year_dataset must be called in real mode"
        assert not mock_synthetic.called, "create_synthetic_oisst_dataset must NOT be called in real mode"

        kwargs = mock_assemble.call_args[1]
        assert kwargs["start_date"] == "2021-02-01"
        assert kwargs["end_date"] == "2021-02-15"
        assert kwargs["spatial_domain"].lat_min == 6.0
        assert kwargs["spatial_domain"].lat_max == 14.0
        assert kwargs["spatial_domain"].lon_min == 81.0
        assert kwargs["spatial_domain"].lon_max == 89.0


# ---------------------------------------------------------------------------
# 5. No synthetic fallback after NOAA failure
# ---------------------------------------------------------------------------
def test_no_synthetic_fallback_after_noaa_failure(orch_service: OrchestrationService):
    """Verify that when NOAA assembly fails, zero fallback to synthetic data occurs."""
    manifest = build_experiment_manifest(
        experiment_id="exp_failure_no_fallback",
        name="No Fallback Test",
        start_date="2021-01-01",
        end_date="2021-01-10",
    )

    with patch(
        "oceanx.api.services.orchestration_service.assemble_multi_year_dataset",
        side_effect=DatasetAssemblyError("NOAA ingestion error: 5 missing daily files"),
    ) as mock_assemble, patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset"
    ) as mock_synthetic:

        orch_service._execute_runner_job(
            exp_id="exp_failure_no_fallback",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=False,
        )

        assert mock_assemble.called
        assert not mock_synthetic.called, "Must never fall back to synthetic data upon NOAA failure!"

        status = orch_service.get_experiment_status("exp_failure_no_fallback", tenant_id="default_tenant")
        assert status.status == "FAILED"
        assert status.is_terminal is True
        assert "NOAA ingestion error" in str(status.error_message)


# ---------------------------------------------------------------------------
# 6. Correct experiment failure state in database
# ---------------------------------------------------------------------------
def test_correct_experiment_failure_state(orch_service: OrchestrationService, tmp_path: Path, monkeypatch):
    """Verify SQLite database directly records FAILED status, error_message, duration, and timestamps."""
    empty_cache = tmp_path / "empty_cache_failure"
    empty_cache.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache))
    monkeypatch.setattr(settings, "allow_remote_downloads", False)

    req = ExperimentCreateRequest(
        name="Failure Persistence Test",
        start_date="2021-01-01",
        end_date="2022-01-03",
        use_fast_synthetic=False,
    )

    resp = orch_service.submit_experiment(req)
    exp_id = resp.experiment_id

    terminal_status = _wait_for_experiment_terminal(orch_service, exp_id)
    assert terminal_status.status == "FAILED"

    # Query SQLite directly to confirm table columns
    with orch_service.db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM experiments WHERE experiment_id = ?;", (exp_id,))
        row = dict(cursor.fetchone())

    assert row["status"] == "FAILED"
    assert row["is_full_success"] == 0
    assert row["is_partial_scientific_failure"] == 0
    assert row["error_message"] is not None
    assert "dates missing" in row["error_message"] or "Failed to assemble" in row["error_message"]
    assert row["started_at_utc"] is not None
    assert row["completed_at_utc"] is not None
    assert row["duration_seconds"] is not None
    assert row["duration_seconds"] >= 0.0


# ---------------------------------------------------------------------------
# 7. Correct date range calculation for five-year period (1,826 days)
# ---------------------------------------------------------------------------
def test_correct_date_range_calculation_five_year():
    """Verify inclusive 5-year pilot period (2021-01-01 to 2025-12-31) yields exactly 1,826 days."""
    d_start = date(2021, 1, 1)
    d_end = date(2025, 12, 31)

    inclusive_days = (d_end - d_start).days + 1
    assert inclusive_days == 1826, f"Expected 1,826 days, got {inclusive_days}"

    dr = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    assert len(dr) == 1826

    # Verify leap day 2024-02-29 is included
    assert pd.Timestamp("2024-02-29") in dr

    # Verify breakdown: 4 standard years (365 * 4 = 1460) + 1 leap year (366) = 1826
    year_counts = {y: len(dr[dr.year == y]) for y in range(2021, 2026)}
    assert year_counts[2021] == 365
    assert year_counts[2022] == 365
    assert year_counts[2023] == 365
    assert year_counts[2024] == 366  # Leap year
    assert year_counts[2025] == 365


# ---------------------------------------------------------------------------
# 8. Provenance distinction real vs synthetic
# ---------------------------------------------------------------------------
def test_provenance_distinction_real_vs_synthetic():
    """Verify real and synthetic provenance records differ in provider, URL, and canonical hash."""
    prov_real = build_experiment_provenance(
        experiment_id="exp_prov_real",
        study_period_start="2021-01-01",
        study_period_end="2025-12-31",
        is_synthetic=False,
        observation_counts={
            "n_expected_observations": 1826,
            "n_available_observations": 1826,
            "n_missing_observations": 0,
        },
    )

    prov_synth = build_experiment_provenance(
        experiment_id="exp_prov_synth",
        study_period_start="2021-01-01",
        study_period_end="2025-12-31",
        is_synthetic=True,
        observation_counts={
            "n_expected_observations": 1826,
            "n_available_observations": 1826,
            "n_missing_observations": 0,
        },
    )

    # Provider and URL
    assert prov_real.source_provenance.dataset_provider == "NOAA NCEI"
    assert "AVHRR-only" in prov_real.source_provenance.product_type
    assert "synthetic" not in prov_real.source_provenance.source_url.lower()

    assert "Synthetic" in prov_synth.source_provenance.dataset_provider
    assert prov_synth.source_provenance.source_url == "internal://synthetic_oisst_generator"

    # Canonical hash distinction
    assert prov_real.canonical_sha256 != prov_synth.canonical_sha256
    assert len(prov_real.canonical_sha256) == 64
    assert len(prov_synth.canonical_sha256) == 64

    # Observation counts preserved in transformation parameters
    real_params = prov_real.transformation_provenance.transformation_parameters
    synth_params = prov_synth.transformation_provenance.transformation_parameters
    assert real_params["n_expected_observations"] == 1826
    assert synth_params["n_expected_observations"] == 1826


# ---------------------------------------------------------------------------
# 9. API visibility of execution failures
# ---------------------------------------------------------------------------
def test_api_visibility_of_execution_failures(api_client: TestClient, tmp_path: Path, monkeypatch):
    """Verify HTTP API endpoints expose FAILED status and error messages clearly."""
    empty_cache = tmp_path / "empty_cache_api_fail"
    empty_cache.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache))
    monkeypatch.setattr(settings, "allow_remote_downloads", False)

    create_payload = {
        "name": "API Failure Visibility Test",
        "start_date": "2021-01-01",
        "end_date": "2022-01-03",
        "use_fast_synthetic": False,
        "global_seed": 42,
    }

    resp = api_client.post("/api/v1/experiments", json=create_payload)
    assert resp.status_code == 202
    exp_id = resp.json()["experiment_id"]

    # Poll until failure reaches terminal state
    terminal_reached = False
    for _ in range(900):
        st_resp = api_client.get(f"/api/v1/experiments/{exp_id}/status")
        assert st_resp.status_code == 200
        st_data = st_resp.json()
        if st_data["is_terminal"]:
            terminal_reached = True
            assert st_data["status"] == "FAILED"
            assert st_data["error_message"] is not None
            assert "dates missing" in st_data["error_message"] or "Failed to assemble" in st_data["error_message"]
            break
        time.sleep(0.2)

    assert terminal_reached, "Experiment did not reach terminal state via API"

    # Check GET /api/v1/experiments/{id}
    detail_resp = api_client.get(f"/api/v1/experiments/{exp_id}")
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert detail_data["status"] == "FAILED"
    assert detail_data["is_full_success"] is False
    assert detail_data["error_message"] is not None
    assert "dates missing" in detail_data["error_message"] or "Failed to assemble" in detail_data["error_message"]


# ---------------------------------------------------------------------------
# 10. Worker lifecycle consistency
# ---------------------------------------------------------------------------
def test_worker_lifecycle_consistency(orch_service: OrchestrationService, tmp_path: Path, monkeypatch):
    """Verify audit events follow legal transitions without duplicate or resetting states."""
    # A. Test failure path lifecycle across process worker
    empty_cache = tmp_path / "empty_cache_lc"
    empty_cache.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache))
    monkeypatch.setattr(settings, "allow_remote_downloads", False)

    req_fail = ExperimentCreateRequest(
        name="Lifecycle Fail Test",
        start_date="2021-01-01",
        end_date="2022-01-03",
        use_fast_synthetic=False,
    )
    resp_fail = orch_service.submit_experiment(req_fail)
    exp_id_fail = resp_fail.experiment_id

    _wait_for_experiment_terminal(orch_service, exp_id_fail)

    fail_events = orch_service.get_lifecycle_events(exp_id_fail, tenant_id="default_tenant")
    fail_states = [(e.previous_state, e.new_state) for e in fail_events]

    # Verify transitions: None -> CREATED -> VALIDATING -> QUEUED -> RUNNING -> FAILED
    expected_fail_transitions = [
        (None, "CREATED"),
        ("CREATED", "VALIDATING"),
        ("VALIDATING", "QUEUED"),
        ("QUEUED", "RUNNING"),
        ("RUNNING", "FAILED"),
    ]
    assert fail_states == expected_fail_transitions, f"Unexpected transitions: {fail_states}"

    # Verify transition legality
    for prev_s, new_s in fail_states:
        if prev_s is not None:
            p_enum = LifecycleState(prev_s)
            n_enum = LifecycleState(new_s)
            assert n_enum in LifecycleManager.LEGAL_TRANSITIONS[p_enum]

    # B. Test success path lifecycle with explicit synthetic data.
    # The lifecycle state machine is independent of the data source; using
    # synthetic mode keeps this transition test deterministic and free of any
    # dependency on ignored production NOAA cache files.
    req_succ = ExperimentCreateRequest(
        name="Lifecycle Success Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        use_fast_synthetic=True,
        analysis_spec=AnalysisSpecificationInput(
            min_observations=4,
            bootstrap_replications=10,
        ),
    )
    resp_succ = orch_service.submit_experiment(req_succ)
    exp_id_succ = resp_succ.experiment_id

    _wait_for_experiment_terminal(orch_service, exp_id_succ, timeout_sec=180.0)

    succ_events = orch_service.get_lifecycle_events(exp_id_succ, tenant_id="default_tenant")
    succ_states = [(e.previous_state, e.new_state) for e in succ_events]

    # Verify transitions: None -> CREATED -> VALIDATING -> QUEUED -> RUNNING -> COMPLETED
    expected_succ_transitions = [
        (None, "CREATED"),
        ("CREATED", "VALIDATING"),
        ("VALIDATING", "QUEUED"),
        ("QUEUED", "RUNNING"),
        ("RUNNING", "COMPLETED"),
    ]
    assert succ_states == expected_succ_transitions, f"Unexpected transitions: {succ_states}"

    # Verify chronological ordering
    timestamps = [e.timestamp_utc for e in succ_events]
    assert timestamps == sorted(timestamps)


def test_atomic_terminal_status_and_lifecycle_event_persistence(test_db: ExperimentDatabase):
    """Verify terminal completion and failure record status and lifecycle event atomically without split-transaction race."""
    from datetime import timezone
    from oceanx.oceanx_engine.orchestration.contracts import ExperimentExecutionSummary, LifecycleEvent

    # 1. Atomic COMPLETED + terminal_event
    manifest_ok = build_experiment_manifest(
        experiment_id="exp_atomic_ok",
        name="Atomic Completion Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
    )
    test_db.save_experiment_init(manifest_ok, initial_state=LifecycleState.RUNNING, tenant_id="default_tenant")
    now_ok = datetime.now(timezone.utc).isoformat()
    comp_event = LifecycleEvent(
        event_id="evt_atomic_ok",
        experiment_id="exp_atomic_ok",
        timestamp_utc=now_ok,
        previous_state=LifecycleState.RUNNING,
        new_state=LifecycleState.COMPLETED,
        event_type="COMPLETION",
        diagnostic_info={},
    )
    summary_ok = ExperimentExecutionSummary(
        experiment_id="exp_atomic_ok",
        name="Atomic Completion Test",
        lifecycle_state=LifecycleState.COMPLETED,
        is_full_success=True,
        is_partial_scientific_failure=False,
        created_at_utc=manifest_ok.created_at_utc,
        started_at_utc=now_ok,
        completed_at_utc=now_ok,
        duration_seconds=0.5,
        manifest_hash=manifest_ok.manifest_hash,
        global_seed=42,
    )
    test_db.update_experiment_completion("exp_atomic_ok", summary_ok, terminal_event=comp_event)
    sum_row = test_db.get_experiment_summary("exp_atomic_ok", tenant_id="default_tenant")
    evts_ok = test_db.get_experiment_lifecycle_history("exp_atomic_ok", tenant_id="default_tenant")
    assert sum_row is not None and sum_row["status"] == "COMPLETED"
    assert [(e.previous_state.value if e.previous_state else None, e.new_state.value) for e in evts_ok] == [
        ("RUNNING", "COMPLETED")
    ]

    # 2. Atomic FAILED + terminal event via record_terminal_failure (idempotent on duplicate call)
    manifest_fail = build_experiment_manifest(
        experiment_id="exp_atomic_fail",
        name="Atomic Failure Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
    )
    test_db.save_experiment_init(manifest_fail, initial_state=LifecycleState.RUNNING, tenant_id="default_tenant")
    now_fail = datetime.now(timezone.utc).isoformat()
    assert test_db.record_terminal_failure(
        experiment_id="exp_atomic_fail",
        tenant_id="default_tenant",
        error_message="Simulated atomic worker error",
        now_utc=now_fail,
        duration_seconds=0.25,
    ) is True
    assert test_db.record_terminal_failure(
        experiment_id="exp_atomic_fail",
        tenant_id="default_tenant",
        error_message="Duplicate error should be ignored",
        now_utc=now_fail,
    ) is False
    fail_row = test_db.get_experiment_summary("exp_atomic_fail", tenant_id="default_tenant")
    evts_fail = test_db.get_experiment_lifecycle_history("exp_atomic_fail", tenant_id="default_tenant")
    assert fail_row is not None and fail_row["status"] == "FAILED"
    assert fail_row["duration_seconds"] == 0.25
    assert [(e.previous_state.value if e.previous_state else None, e.new_state.value) for e in evts_fail] == [
        ("RUNNING", "FAILED")
    ]
