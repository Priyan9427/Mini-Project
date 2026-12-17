"""Replay must not report success for evidence it did not check.

Each case alters one stored value that a reader of the results would rely on, then
replays. A replay that still reports success is the defect these tests guard against.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence.registry import EvidenceConfigurationRegistry
from oceanx.oceanx_engine.evidence.validator import DatasetCapabilityContext
from oceanx.oceanx_engine.orchestration.investigation_contracts import SchedulePolicy
from oceanx.oceanx_engine.orchestration.investigation_engine import ControlledInvestigationEngine
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.representation.generators.spatial import SpatialRepresentationGenerator
from oceanx.oceanx_engine.representation.generators.temporal import TemporalRepresentationGenerator
from tests.orchestration.test_controlled_investigation_engine import _make_baseline, _quick_spec

TENANT = "t_parity"


def _time_varying_dataset(num_days: int = 730):
    """Stock synthetic grid plus a trend, a season and noise, so statistics are not degenerate."""
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=num_days)
    days = np.arange(num_days)
    rng = np.random.default_rng(7)
    noise = np.zeros(num_days)
    for i in range(1, num_days):
        noise[i] = 0.9 * noise[i - 1] + rng.normal(0.0, 0.1)
    signal = 0.1 * days / 365.25 + 0.7 * np.cos(2 * np.pi * days / 365.25) + noise
    ds["sst"] = ds["sst"] + signal.astype(np.float32)[:, None, None, None]
    return ds


@pytest.fixture(scope="module")
def completed(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("replay_parity")
    db = ExperimentDatabase(db_path=root / "parity.db", artifact_dir=root / "art")
    reg = EvidenceConfigurationRegistry(db)
    engine = ControlledInvestigationEngine(db, evidence_registry=reg)
    ctx = DatasetCapabilityContext(is_synthetic=True)
    base = _make_baseline(cfg_id="cfg_parity_base")
    b_reg = reg.register_configuration(base, tenant_id=TENANT, role="baseline", context=ctx)
    alts = [
        TemporalRepresentationGenerator().build_config(base, aggregation="weekly").model_copy(
            update={"config_id": "cfg_parity_weekly", "name": "Weekly"}
        ),
        SpatialRepresentationGenerator().build_config(base, grid_resolution_deg=0.50).model_copy(
            update={"config_id": "cfg_parity_050", "name": "0.50 deg"}
        ),
    ]
    alt_ids = [
        reg.register_configuration(
            a, tenant_id=TENANT, role="alternative", parent_baseline_id=b_reg.config_id, context=ctx
        ).config_id
        for a in alts
    ]
    ds = _time_varying_dataset()
    res = engine.execute_investigation(
        name="Parity",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=alt_ids,
        baseline_ds=ds,
        analysis_spec=_quick_spec(),
        schedule_policy=SchedulePolicy(execution_mode="sequential", max_workers=1),
        global_seed=77,
        tenant_id=TENANT,
        is_synthetic=True,
        context=ctx,
    )
    with db.get_connection() as conn:
        original = conn.execute(
            "SELECT result_json FROM controlled_investigations WHERE investigation_id = ?", (res.investigation_id,)
        ).fetchone()[0]
    return db, engine, ds, ctx, res.investigation_id, original


def _replay_after(completed, mutate=None):
    db, engine, ds, ctx, inv_id, original = completed
    payload = json.loads(original)
    if mutate is not None:
        mutate(payload)
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE controlled_investigations SET result_json = ? WHERE investigation_id = ?",
            (json.dumps(payload), inv_id),
        )
        conn.commit()
    return engine.replay_investigation(inv_id, baseline_ds=ds, tenant_id=TENANT, context=ctx)


def _alts(payload):
    return [r for r in payload["runs"] if r["role"] == "alternative"]


def test_untouched_investigation_replays_exactly(completed):
    stored = json.loads(completed[5])
    assert all(r["effective_se"] and r["tost_p_value"] is not None for r in _alts(stored)), "fixture is degenerate"
    rep = _replay_after(completed)
    assert rep.replay_tier == "EXACT_REPLAY", rep.details
    assert rep.replay_verified is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("uncertainty_se", 99.0),
        ("paired_se", 99.0),
        ("effective_se", 99.0),
        ("independent_se_diff", 99.0),
        ("tost_p_value", 0.999),
        ("paired_ci_90", [-9.0, 9.0]),
        ("paired_ci_95", [-9.0, 9.0]),
        ("se_method", "upper_bound"),
        ("finding_direction", "cooling"),
        ("effect_estimate", None),
        ("delta_trend", None),
    ],
)
def test_altered_run_value_is_not_verified(completed, field, value):
    def mutate(payload):
        for run in _alts(payload):
            assert run[field] != value
            run[field] = value

    rep = _replay_after(completed, mutate)
    assert rep.replay_verified is False, f"{field} was altered but replay reported {rep.replay_tier}"
    assert rep.replay_tier == "FAILED_MISMATCH"
    assert any(field in m for m in rep.details["mismatches"]), rep.details["mismatches"]


@pytest.mark.parametrize("field,value", [("rsi_score", 0.01), ("overall_stability", "UNSTABLE")])
def test_altered_investigation_summary_is_not_verified(completed, field, value):
    rep = _replay_after(completed, lambda p: p.update({field: value}))
    assert rep.replay_verified is False, rep.replay_tier
    assert any(field in m for m in rep.details["mismatches"])


def test_altered_baseline_uncertainty_is_not_verified(completed):
    def mutate(payload):
        payload["baseline_finding"]["uncertainty_information"]["bootstrap_se"] = 99.0

    rep = _replay_after(completed, mutate)
    assert rep.replay_verified is False
    assert rep.baseline_parity_verified is False


def test_altered_lineage_hash_is_not_verified(completed):
    def mutate(payload):
        for run in _alts(payload):
            run["lineage"]["lineage_sha256"] = "0" * 64

    rep = _replay_after(completed, mutate)
    assert rep.replay_verified is False
    assert rep.lineage_hash_verified is False


def test_missing_run_is_not_verified(completed):
    def mutate(payload):
        payload["runs"] = [r for r in payload["runs"] if r["config_id"] != "cfg_parity_weekly"]

    rep = _replay_after(completed, mutate)
    assert rep.replay_verified is False
    assert rep.run_parity_verified is False


def test_small_numerical_drift_is_compatible_not_exact(completed):
    def mutate(payload):
        for run in _alts(payload):
            run["effect_estimate"] += 1e-8

    rep = _replay_after(completed, mutate)
    assert rep.replay_tier == "COMPATIBLE_REPLAY", rep.details
    assert rep.replay_verified is True
