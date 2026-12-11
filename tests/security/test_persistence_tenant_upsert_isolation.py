"""Regression tests: tenant-scoped persistence upserts must never overwrite another tenant's rows.

These cover a latent cross-tenant mutation class where a globally unique identifier
collides, or is supplied directly to the persistence API. Read paths are already
tenant-filtered, so an overwritten row silently surfaces the other tenant's state
under the original owner's identity.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    AlternativeRunRecord,
    AnalysisProcedureLock,
    ControlledInvestigationResult,
    InvestigationRunOutcome,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _investigation(investigation_id: str, tenant_id: str, *, status: str) -> ControlledInvestigationResult:
    ts = _now_iso()
    return ControlledInvestigationResult(
        investigation_id=investigation_id,
        name=f"Investigation {investigation_id}",
        research_question="Does the tenant boundary hold?",
        tenant_id=tenant_id,
        status=status,
        execution_mode="sequential",
        baseline_config_id="cfg_base",
        alternative_config_ids=["cfg_alt"],
        schedule_policy=SchedulePolicy(),
        progress=ScheduleProgressSnapshot(total_runs=2),
        analysis_lock=AnalysisProcedureLock(
            lock_hash="lock_hash",
            analysis_version="v1",
            model_specification="harmonic_regression",
            uncertainty_method="mbb",
            statistical_parameters={"prot_threshold": 0.010},
        ),
        overall_stability="UNAVAILABLE",
        is_synthetic=True,
        global_seed=42,
        created_at_utc=ts,
        started_at_utc=ts,
    )


def _run(
    investigation_id: str,
    run_id: str,
    outcome: InvestigationRunOutcome,
    *,
    rep_id: str = "cfg_alt",
) -> AlternativeRunRecord:
    ts = _now_iso()
    return AlternativeRunRecord(
        run_id=run_id,
        investigation_id=investigation_id,
        rep_id=rep_id,
        role="alternative",
        config_id="cfg_alt",
        config_version=1,
        config_hash="cfg_hash",
        outcome_status=outcome,
        stability_status="STABLE",
        worker_id="regression",
        started_at_utc=ts,
        completed_at_utc=ts,
    )


@pytest.fixture
def db(tmp_path) -> ExperimentDatabase:
    return ExperimentDatabase(db_path=tmp_path / "tenant_upserts.db", artifact_dir=tmp_path / "artifacts")


def test_controlled_investigation_upsert_rejects_cross_tenant_collision(db: ExperimentDatabase) -> None:
    db.save_controlled_investigation(
        _investigation("inv_shared", "tenant_alpha", status=LifecycleState.QUEUED.value),
        baseline_config_id="cfg_base",
        baseline_config_hash="h_base",
    )

    with pytest.raises(PermissionError):
        db.save_controlled_investigation(
            _investigation("inv_shared", "tenant_beta", status=LifecycleState.RUNNING.value),
            baseline_config_id="cfg_base",
            baseline_config_hash="h_base",
        )

    alpha_row = db.get_controlled_investigation("tenant_alpha", "inv_shared")
    assert alpha_row is not None
    assert alpha_row["tenant_id"] == "tenant_alpha"
    assert alpha_row["status"] == LifecycleState.QUEUED.value
    assert db.get_controlled_investigation("tenant_beta", "inv_shared") is None


def test_controlled_investigation_run_upsert_rejects_cross_tenant_collision(db: ExperimentDatabase) -> None:
    db.save_controlled_investigation(
        _investigation("inv_shared", "tenant_alpha", status=LifecycleState.RUNNING.value),
        baseline_config_id="cfg_base",
        baseline_config_hash="h_base",
    )
    db.save_controlled_investigation_run(
        _run("inv_shared", "run_alpha", InvestigationRunOutcome.SUCCESS),
        tenant_id="tenant_alpha",
    )

    with pytest.raises(PermissionError):
        db.save_controlled_investigation_run(
            _run("inv_shared", "run_beta", InvestigationRunOutcome.ANALYSIS_FAILURE),
            tenant_id="tenant_beta",
        )

    runs = db.list_controlled_investigation_runs("tenant_alpha", "inv_shared")
    assert len(runs) == 1
    assert runs[0]["run_id"] == "run_alpha"
    assert runs[0]["tenant_id"] == "tenant_alpha"
    assert runs[0]["outcome_status"] == InvestigationRunOutcome.SUCCESS.value


def test_replay_verification_upsert_rejects_cross_tenant_collision(db: ExperimentDatabase) -> None:
    manifest = build_experiment_manifest(
        experiment_id="exp_tenant_replay",
        name="Tenant replay probe",
        start_date="2021-01-01",
        end_date="2021-01-05",
        analysis_spec=AnalysisSpecification(min_observations=4, bootstrap_replications=10),
    )
    db.save_experiment_init(manifest, tenant_id="tenant_alpha")

    db.save_replay_verification(
        replay_id="rep_shared",
        experiment_id="exp_tenant_replay",
        tenant_id="tenant_alpha",
        actor_user_id="alpha_user",
        replay_status="RUNNING",
        manifest_hash_verified=True,
        numerical_parity_verified=False,
        classification_parity_verified=False,
        max_numerical_diff=None,
        replay_provenance_sha256=None,
        details={"status": "RUNNING", "owner": "tenant_alpha"},
        executed_at_utc=_now_iso(),
    )

    with pytest.raises(PermissionError):
        db.save_replay_verification(
            replay_id="rep_shared",
            experiment_id="exp_tenant_replay",
            tenant_id="tenant_beta",
            actor_user_id="beta_user",
            replay_status="VERIFIED",
            manifest_hash_verified=True,
            numerical_parity_verified=True,
            classification_parity_verified=True,
            max_numerical_diff=0.0,
            replay_provenance_sha256="f" * 64,
            details={"status": "VERIFIED", "owner": "tenant_beta"},
            executed_at_utc=_now_iso(),
        )

    alpha_row = db.get_replay_verification("exp_tenant_replay", "rep_shared", tenant_id="tenant_alpha")
    assert alpha_row is not None
    assert alpha_row["tenant_id"] == "tenant_alpha"
    assert alpha_row["replay_status"] == "RUNNING"
    assert alpha_row["details_json"] == '{"status": "RUNNING", "owner": "tenant_alpha"}'


def test_evidence_link_upsert_rejects_cross_tenant_collision(db: ExperimentDatabase) -> None:
    manifest = build_experiment_manifest(
        experiment_id="exp_tenant_links",
        name="Tenant evidence-link probe",
        start_date="2021-01-01",
        end_date="2021-01-05",
        analysis_spec=AnalysisSpecification(min_observations=4, bootstrap_replications=10),
    )
    db.save_experiment_init(manifest, tenant_id="tenant_alpha")

    db.link_experiment_evidence_config(
        tenant_id="tenant_alpha",
        experiment_id="exp_tenant_links",
        rep_id="REP_1",
        config_id="cfg_alpha",
        config_version=1,
        config_hash="a" * 64,
        role="alternative",
        validation_id=None,
        linked_at_utc=_now_iso(),
    )

    with pytest.raises(PermissionError):
        db.link_experiment_evidence_config(
            tenant_id="tenant_beta",
            experiment_id="exp_tenant_links",
            rep_id="REP_1",
            config_id="cfg_beta",
            config_version=1,
            config_hash="b" * 64,
            role="alternative",
            validation_id=None,
            linked_at_utc=_now_iso(),
        )

    links = db.get_experiment_evidence_links("tenant_alpha", "exp_tenant_links")
    assert len(links) == 1
    assert links[0]["tenant_id"] == "tenant_alpha"
    assert links[0]["config_id"] == "cfg_alpha"
