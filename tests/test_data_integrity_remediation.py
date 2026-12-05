"""
Data Integrity P0/P1 Remediation Regression Tests:
Part 1: Transformation Replay NaN / Inf Serialization Safety.
Part 2: SQLite WAL Read Consistency for MultisourceStore & StabilityReportGenerator.
"""

from __future__ import annotations

from dataclasses import replace as dc_replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import List

from fastapi.testclient import TestClient
import numpy as np
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityReport,
    DepthRange,
    DepthScope,
    ObservationGeometry,
    PointProfileObservation,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceSystem,
    SourceVariableSpec,
    TemporalExtentSummary,
)
from oceanx.oceanx_engine.orchestration import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.multisource_store import MultisourceStore
from oceanx.oceanx_engine.representation.generators import (
    SpatialRepresentationGenerator,
    TransformationExecutionResult,
    TransformationRegistry,
    TransformationReplayReport,
    materialize_gridded_configuration,
)
from oceanx.reporting.stability_report import StabilityReportGenerator


def _make_base_spec(cfg_id: str = "cfg_tx_base", start: str = "2021-01-01", end: str = "2021-06-30") -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        config_id=cfg_id,
        name="BoB Data Integrity Baseline",
        research_question="Does BoB SST warming persist?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start,
                end_date=end,
                aggregation="daily",
                sampling_frequency="daily",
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


def _assert_strict_rfc_json(model: TransformationReplayReport) -> str:
    payload = model.model_dump()
    raw = json.dumps(payload, allow_nan=False)
    assert "NaN" not in raw and "Infinity" not in raw and "-Infinity" not in raw
    model_json = model.model_dump_json()
    assert "NaN" not in model_json and "Infinity" not in model_json
    parsed = json.loads(raw)
    assert parsed["transformation_id"] == model.transformation_id
    return raw


# ---------------------------------------------------------------------------
# PART 1: Transformation Replay NaN / Inf Serialization Tests
# ---------------------------------------------------------------------------


def test_tx_replay_success_and_strict_json(tmp_path: Path) -> None:
    """Valid transformation replay produces max_abs_diff == 0.0, VERIFIED status, and strict RFC JSON."""
    db = ExperimentDatabase(db_path=tmp_path / "tx_ok.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    tx_reg = TransformationRegistry(db)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_spec = _make_base_spec()
    alt_spec = SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=0.50)
    b_reg = reg.register_configuration(base_spec, tenant_id="t_tx", role="baseline", context=ctx)
    a_reg = reg.register_configuration(
        alt_spec, tenant_id="t_tx", role="alternative", parent_baseline_id=b_reg.config_id, context=ctx
    )

    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=180)
    tx_out = materialize_gridded_configuration(ds, b_reg.config, a_reg.config, context=ctx)
    stored = tx_reg.record(tx_out.provenance, tenant_id="t_tx")

    rep = tx_reg.replay_gridded_transformation(
        stored.transformation_id, ds, b_reg.config, a_reg.config, tenant_id="t_tx", context=ctx
    )
    assert rep.hash_parity_verified is True
    assert rep.observation_count_verified is True
    assert rep.replay_verified is True
    assert rep.replay_status == "VERIFIED"
    assert rep.max_abs_diff == 0.0
    _assert_strict_rfc_json(rep)


def test_tx_replay_hash_mismatch_returns_null_not_nan_or_zero(tmp_path: Path) -> None:
    """Hash mismatch never emits NaN or 0.0; uses nullable contract with HASH_MISMATCH status."""
    db = ExperimentDatabase(db_path=tmp_path / "tx_mismatch.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    tx_reg = TransformationRegistry(db)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_spec = _make_base_spec()
    alt_spec = SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=0.50)
    b_reg = reg.register_configuration(base_spec, tenant_id="t_tx", role="baseline", context=ctx)
    a_reg = reg.register_configuration(
        alt_spec, tenant_id="t_tx", role="alternative", parent_baseline_id=b_reg.config_id, context=ctx
    )

    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=180)
    tx_out = materialize_gridded_configuration(ds, b_reg.config, a_reg.config, context=ctx)
    # Tamper stored output data hash to force a realistic hash mismatch on replay
    tampered_cov = tx_out.provenance.output_coverage.model_copy(update={"data_sha256": "deadbeef" * 8})
    tampered_prov = tx_out.provenance.model_copy(update={"output_coverage": tampered_cov})
    stored = tx_reg.record(tampered_prov, tenant_id="t_tx")

    rep = tx_reg.replay_gridded_transformation(
        stored.transformation_id, ds, b_reg.config, a_reg.config, tenant_id="t_tx", context=ctx
    )
    assert rep.hash_parity_verified is False
    assert rep.replay_verified is False
    assert rep.replay_status == "HASH_MISMATCH"
    assert rep.max_abs_diff is None
    assert rep.diagnostic_message and "mismatch" in rep.diagnostic_message.lower()
    raw = _assert_strict_rfc_json(rep)
    assert '"max_abs_diff": null' in raw


@pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf")])
def test_tx_replay_non_finite_values_sanitized_to_numerical_failure(bad_val: float) -> None:
    """Internal NaN, +Inf, and -Inf never leak into serialized JSON and classify as NUMERICAL_FAILURE."""
    rep = TransformationReplayReport(
        transformation_id="tx_bad_num",
        expected_output_hash="abc",
        replayed_output_hash="abc",
        expected_canonical_sha256="def",
        replayed_canonical_sha256="def",
        hash_parity_verified=True,
        observation_count_verified=True,
        max_abs_diff=bad_val,
    )
    assert rep.max_abs_diff is None
    assert rep.replay_verified is False
    assert rep.replay_status == "NUMERICAL_FAILURE"
    assert rep.diagnostic_message is not None
    raw = _assert_strict_rfc_json(rep)
    assert '"max_abs_diff": null' in raw


def test_tx_replay_internal_inf_dataset_detected(tmp_path: Path, monkeypatch) -> None:
    """Internal +/-Inf generated inside gridded replay dataset triggers NUMERICAL_FAILURE cleanly."""
    import oceanx.oceanx_engine.representation.generators.registry as reg_mod

    db = ExperimentDatabase(db_path=tmp_path / "tx_inf.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    tx_reg = TransformationRegistry(db)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_spec = _make_base_spec()
    alt_spec = SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=0.50)
    b_reg = reg.register_configuration(base_spec, tenant_id="t_tx", role="baseline", context=ctx)
    a_reg = reg.register_configuration(
        alt_spec, tenant_id="t_tx", role="alternative", parent_baseline_id=b_reg.config_id, context=ctx
    )
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=180)
    real_out = materialize_gridded_configuration(ds, b_reg.config, a_reg.config, context=ctx)
    stored = tx_reg.record(real_out.provenance, tenant_id="t_tx")

    # Inject +Inf in materialized replay output
    bad_ds = real_out.dataset.copy(deep=True)
    bad_ds["sst"].values[0, 0, 0] = np.inf
    bad_out = dc_replace(real_out, dataset=bad_ds)
    monkeypatch.setattr(reg_mod, "materialize_gridded_configuration", lambda *a, **kw: bad_out)

    rep = tx_reg.replay_gridded_transformation(
        stored.transformation_id, ds, b_reg.config, a_reg.config, tenant_id="t_tx", context=ctx
    )
    assert rep.replay_verified is False
    assert rep.replay_status == "NUMERICAL_FAILURE"
    assert rep.max_abs_diff is None
    _assert_strict_rfc_json(rep)


def test_tx_replay_api_hash_mismatch_returns_200_valid_json_no_500(tmp_path: Path, monkeypatch) -> None:
    """FastAPI POST /api/v1/representations/transformations/{id}/replay never HTTP 500s on hash mismatch."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "tx_api.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "art"))
    monkeypatch.setenv("OCEANX_API_KEYS", "tx-key:t_txapi:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "tx-key"}

    with TestClient(create_app()) as client:
        svc = exp_routes.get_orchestration_service()
        ctx = DatasetCapabilityContext(is_synthetic=True)
        base_spec = _make_base_spec("cfg_tx_api_base")
        alt_spec = SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=0.50).model_copy(
            update={"config_id": "cfg_tx_api_alt"}
        )
        b_reg = svc.evidence_registry.register_configuration(base_spec, tenant_id="t_txapi", role="baseline", context=ctx)
        a_reg = svc.evidence_registry.register_configuration(
            alt_spec, tenant_id="t_txapi", role="alternative", parent_baseline_id=b_reg.config_id, context=ctx
        )

        ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=180)
        tx_out = materialize_gridded_configuration(ds, b_reg.config, a_reg.config, context=ctx)
        tampered_cov = tx_out.provenance.output_coverage.model_copy(update={"data_sha256": "0" * 64})
        tampered_prov = tx_out.provenance.model_copy(update={"output_coverage": tampered_cov})
        stored = svc.transformation_registry.record(tampered_prov, tenant_id="t_txapi")

        resp = client.post(
            f"/api/v1/representations/transformations/{stored.transformation_id}/replay",
            headers=headers,
            json={
                "baseline_config_id": b_reg.config_id,
                "target_config_id": a_reg.config_id,
                "use_fast_synthetic": True,
            },
        )
        assert resp.status_code == 200, resp.text
        assert "NaN" not in resp.text and "Infinity" not in resp.text
        body = resp.json()
        assert body["hash_parity_verified"] is False
        assert body["replay_verified"] is False
        assert body["replay_status"] == "HASH_MISMATCH"
        assert body["max_abs_diff"] is None

        # Config hash mismatch returns HTTP 422 cleanly (not 500)
        wrong_cfg = svc.evidence_registry.register_configuration(
            SpatialRepresentationGenerator().build_config(base_spec, grid_resolution_deg=1.0).model_copy(
                update={"config_id": "cfg_tx_api_other"}
            ),
            tenant_id="t_txapi",
            role="alternative",
            parent_baseline_id=b_reg.config_id,
            context=ctx,
        )
        err_resp = client.post(
            f"/api/v1/representations/transformations/{stored.transformation_id}/replay",
            headers=headers,
            json={
                "baseline_config_id": b_reg.config_id,
                "target_config_id": wrong_cfg.config_id,
                "use_fast_synthetic": True,
            },
        )
        assert err_resp.status_code == 422

    exp_routes.reset_orchestration_service()


# ---------------------------------------------------------------------------
# PART 2: SQLite WAL Read Consistency Tests
# ---------------------------------------------------------------------------


def _make_source_record(dataset_id: str, system: SourceSystem = SourceSystem.ARGO, label: str = "Full Argo Profile") -> tuple[SourceDatasetRecord, List[PointProfileObservation]]:
    now = datetime.now(timezone.utc).isoformat()
    obs = [
        PointProfileObservation(
            observation_id=f"obs_{dataset_id}_1",
            source_system=system,
            platform_or_station_id="2901001",
            timestamp_utc="2024-02-01T00:00:00Z",
            latitude=10.5,
            longitude=85.5,
            depth_m=5.0,
            variable_name="temp_adjusted",
            value=28.5,
            units="degC",
            qc_flag="1",
        )
    ]
    var_spec = SourceVariableSpec(name="temp_adjusted", canonical_quantity="temperature", units="degC", is_adjusted=True)
    rec = SourceDatasetRecord(
        source_dataset_id=dataset_id,
        source_system=system,
        dataset_label=label,
        observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
        variables=[var_spec],
        primary_variable=var_spec,
        depth_range=DepthRange(
            depth_scope=DepthScope.SUBSURFACE,
            min_depth_m=5.0,
            max_depth_m=5.0,
        ),
        temporal_extent=TemporalExtentSummary(start_utc="2024-02-01T00:00:00Z", end_utc="2024-02-01T00:00:00Z", unique_dates=1),
        qc_accounting=QCAccounting(
            total_raw_measurements=1,
            accepted_measurements=1,
            rejected_qc_measurements=0,
            rejected_missing_or_nan=0,
        ),
        platform_or_station_count=1,
        provenance=SourceProvenanceRecord(
            source_system=system,
            provider="IFREMER",
            dataset_name=label,
            combined_sha256="a" * 64,
            ingested_at_utc=now,
        ),
    )
    return rec, obs


def test_wal_uncheckpointed_commit_visible_to_readonly_multisource_store_and_report(tmp_path: Path, monkeypatch) -> None:
    """
    Committed writes held inside an uncheckpointed WAL must be immediately observed by:
    1. MultisourceStore(..., read_only=True)
    2. StabilityReportGenerator._enrich_multisource_metadata
    while preserving read-only access and snapshot isolation for uncommitted writes.
    """
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    data_dir = tmp_path / "data"
    rw_store = MultisourceStore(data_dir=data_dir, read_only=False)

    # Confirm WAL mode is active
    with sqlite3.connect(str(rw_store.db_path)) as chk:
        jmode = chk.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(jmode).lower() == "wal"

    rec1, obs1 = _make_source_record("ds_wal_1", label="Argo Initial")
    rw_store.save_source_dataset(rec1, obs1, tenant_id="t_wal")

    # Open an active WAL reader snapshot (preventing autocheckpoint from truncating subsequent WAL frames)
    blocker = sqlite3.connect(f"{rw_store.db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=30.0)
    try:
        blocker.execute("BEGIN;")
        assert blocker.execute("SELECT COUNT(*) FROM source_datasets;").fetchone()[0] == 1

        # Commit a second dataset while blocker pins older WAL frame (forcing new commit to stay in -wal)
        rec2, obs2 = _make_source_record("ds_wal_2", label="Full BoB Argo Uncheckpointed")
        rw_store.save_source_dataset(rec2, obs2, tenant_id="t_wal")

        wal_path = Path(f"{rw_store.db_path}-wal")
        assert wal_path.exists() and wal_path.stat().st_size > 0

        # Read-only MultisourceStore MUST observe both committed rows despite uncheckpointed WAL
        ro_store = MultisourceStore(data_dir=data_dir, read_only=True)
        listed = ro_store.list_source_datasets(tenant_id="t_wal")
        assert {r.source_dataset_id for r in listed} == {"ds_wal_1", "ds_wal_2"}
        fetched = ro_store.get_source_dataset("ds_wal_2", tenant_id="t_wal")
        assert fetched.dataset_label == "Full BoB Argo Uncheckpointed"

        # Verify read-only enforcement on ro_store._connect()
        ro_conn = ro_store._connect()
        try:
            with pytest.raises(sqlite3.OperationalError):
                ro_conn.execute(
                    "DELETE FROM source_datasets WHERE source_dataset_id = 'ds_wal_1';"
                )
        finally:
            ro_conn.close()

        # Verify StabilityReportGenerator observes committed uncheckpointed WAL record cleanly
        monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
        monkeypatch.delenv("OCEANX_SOURCES_DIR", raising=False)
        minimal_exp = {
            "summary": {
                "experiment_id": "exp_wal",
                "tenant_id": "t_wal",
                "status": "COMPLETED",
                "stability_result": {},
                "multisource_summary": {},
            },
            "representations": [],
        }
        gen = StabilityReportGenerator(minimal_exp, provenance_data={})
        ms_resolved = gen._resolve_multisource_data()
        ms_argo = ms_resolved.get("argo_summary")
        assert ms_argo is not None
        assert ms_argo["dataset_id"] == "ds_wal_2"
        assert ms_argo["label"] == "Full BoB Argo Uncheckpointed"

        # Active uncommitted write on separate writer must NOT leak into ro_store (snapshot isolation)
        uncommitted = sqlite3.connect(str(rw_store.db_path), timeout=30.0)
        try:
            uncommitted.execute("BEGIN IMMEDIATE;")
            uncommitted.execute(
                """
                INSERT INTO source_datasets (
                    tenant_id, source_dataset_id, source_system, dataset_label,
                    observation_geometry, depth_scope, combined_sha256,
                    observation_file, observation_sha256, record_json, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "t_wal",
                    "ds_wal_uncommitted",
                    "argo",
                    "Uncommitted",
                    "lagrangian_profile",
                    "subsurface",
                    "b" * 64,
                    "missing.json",
                    "c" * 64,
                    rec2.model_dump_json(),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            during_write_ids = {r.source_dataset_id for r in ro_store.list_source_datasets(tenant_id="t_wal")}
            assert "ds_wal_uncommitted" not in during_write_ids
            assert during_write_ids == {"ds_wal_1", "ds_wal_2"}
            uncommitted.rollback()
        finally:
            uncommitted.close()
    finally:
        blocker.rollback()
        blocker.close()

    # Post-checkpoint read consistency & integrity_check
    with sqlite3.connect(str(rw_store.db_path), timeout=30.0) as cp:
        cp.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        integrity = cp.execute("PRAGMA integrity_check;").fetchone()[0]
        assert integrity == "ok"

    ro_after = MultisourceStore(data_dir=data_dir, read_only=True)
    assert {r.source_dataset_id for r in ro_after.list_source_datasets(tenant_id="t_wal")} == {"ds_wal_1", "ds_wal_2"}
