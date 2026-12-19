"""Experiment replay must compare every value it serves, and must not verify a failed run."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes

HEADERS = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}


def _run(client: TestClient, **analysis) -> tuple[str, str]:
    resp = client.post(
        "/api/v1/experiments",
        headers=HEADERS,
        json={
            "name": "Replay completeness",
            "start_date": "2021-01-01",
            "end_date": "2021-06-30",
            "use_fast_synthetic": True,
            "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10, **analysis},
            "global_seed": 42,
        },
    )
    assert resp.status_code == 202, resp.text
    exp_id = resp.json()["experiment_id"]
    deadline = time.perf_counter() + 180.0
    while time.perf_counter() < deadline:
        status = client.get(f"/api/v1/experiments/{exp_id}/status", headers=HEADERS).json()
        if status["is_terminal"]:
            return exp_id, status["status"]
        time.sleep(0.1)
    raise AssertionError(f"experiment did not finish: {status}")


def _replay(client: TestClient, exp_id: str) -> dict:
    resp = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=HEADERS)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("exp_replay")
    patch = pytest.MonkeyPatch()
    patch.setenv("OCEANX_DB_PATH", str(root / "replay.db"))
    patch.setenv("OCEANX_ARTIFACT_DIR", str(root / "art"))
    patch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "1000000")
    exp_routes.reset_orchestration_service()
    try:
        with TestClient(create_app()) as c:
            yield c
    finally:
        exp_routes.reset_orchestration_service()
        patch.undo()


@pytest.fixture(scope="module")
def completed(client):
    exp_id, status = _run(client)
    assert status == "COMPLETED"
    with exp_routes.get_orchestration_service().db.get_connection() as conn:
        row = conn.execute(
            "SELECT comparison_id, status, details_json FROM comparisons WHERE experiment_id = ? ORDER BY comparison_id",
            (exp_id,),
        ).fetchone()
        return exp_id, row["comparison_id"], row["status"], row["details_json"]


def _store(completed, details: dict, status: str) -> None:
    exp_id, comp_id, _, _ = completed
    with exp_routes.get_orchestration_service().db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ?, status = ? WHERE experiment_id = ? AND comparison_id = ?",
            (json.dumps(details), status, exp_id, comp_id),
        )
        conn.commit()


def test_untouched_experiment_is_verified(client, completed):
    _store(completed, json.loads(completed[3]), completed[2])
    body = _replay(client, completed[0])
    assert body["replay_status"] == "VERIFIED", body["mismatches"]


def _set_status(details):
    return "FAILED"


def _set_attribution(details):
    details["attribution"]["dimension"] = "altered_dimension"


def _set_effective_se(details):
    details["stability_classification"]["tost_result"]["se"] = 99.0


def _set_se_method(details):
    details["stability_classification"]["tost_result"]["se_method"] = "altered"


def _set_interval(details):
    details["stability_classification"]["paired_ci_90"] = [-9.0, 9.0]


def _set_independent_se(details):
    details["paired_inference"]["independent_se_diff"] = 99.0


@pytest.mark.parametrize(
    "mutate,label",
    [
        (_set_status, ".status"),
        (_set_attribution, ".attribution.dimension"),
        (_set_effective_se, ".effective_se"),
        (_set_se_method, ".se_method"),
        (_set_interval, ".paired_ci_90"),
        (_set_independent_se, ".independent_se_diff"),
    ],
)
def test_altered_comparison_is_not_verified(client, completed, mutate, label):
    details = json.loads(completed[3])
    status = mutate(details) or completed[2]
    _store(completed, details, status)
    try:
        body = _replay(client, completed[0])
    finally:
        _store(completed, json.loads(completed[3]), completed[2])
    assert body["replay_status"] == "NUMERICAL_MISMATCH", f"{label} altered but replay said {body['replay_status']}"
    assert any(label in m for m in body["mismatches"]), body["mismatches"]


def test_failed_experiment_is_never_verified(client):
    exp_id, status = _run(client, min_observations=1000)
    assert status == "FAILED"
    body = _replay(client, exp_id)
    assert body["replay_status"] == "FAILED", body
    assert body["numerical_parity_verified"] is False
    assert "no comparable finding" in body["error_message"]
