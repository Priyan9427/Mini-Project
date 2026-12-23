"""
DEF-028 Regression Test Suite: Backward-Compatible Manifest Verification & Replay.

Covers all 10 required verification categories strictly in isolated `tmp_path`
workspaces without touching production databases or protected NOAA archives:
  1. Valid V1 (12-key) historical manifest verification.
  2. Valid V2 (17-key) historical manifest verification (matching NOAA 2021-2025 structure).
  3. Valid V3 (26-key) current manifest verification (legacy 5-rep & multi-dim).
  4. Present-field tampering rejection across V1, V2, and V3.
  5. Omitted-field mutation / injection rejection for V1 and V2.
  6. Arbitrary partial AnalysisSpecification field sets rejected even with forged hash.
  7. Duplicate JSON keys rejected at every nesting level.
  8. Unknown fields, malformed/missing JSON, invalid types, and unknown manifest versions fail closed.
  9. API and standalone `scripts.verify_real_provenance_replay` verification parity.
 10. End-to-end synchronous (`POST /replay`) and asynchronous (`POST /replay/jobs`) API replay
     for V1, V2, and V3 historical/current synthetic experiments in isolated `tmp_path`.
"""

import json
from pathlib import Path
import time
from typing import Any, Dict

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.orchestration.contracts import (
    MANIFEST_ANALYSIS_SPEC_V1_FIELDS,
    MANIFEST_ANALYSIS_SPEC_V2_FIELDS,
    MANIFEST_ANALYSIS_SPEC_V3_FIELDS,
    ExperimentManifestModel,
    ManifestValidationError,
    parse_stored_manifest_strict,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import (
    run_replay_process_worker,
    verify_manifest_canonical_hash,
    verify_stored_manifest,
)
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from scripts import verify_real_provenance_replay as standalone_replay


ALPHA_HEADERS = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}


def _build_historical_manifest_json(
    profile_id: str,
    *,
    experiment_id: str = "exp_hist_compat_test",
    name: str = "Historical Compat Run",
    start_date: str = "2021-01-01",
    end_date: str = "2021-06-30",
    min_observations: int = 4,
    bootstrap_replications: int = 10,
    include_optional_meta: bool = False,
) -> tuple[str, str, Dict[str, Any]]:
    """Build an authentic serialized manifest JSON matching V1 (12), V2 (17), or V3 (26) stored shape."""
    base_model = build_experiment_manifest(
        experiment_id=experiment_id,
        name=name,
        start_date=start_date,
        end_date=end_date,
        description="Optional hist desc" if include_optional_meta else None,
        research_question="Optional hist question" if include_optional_meta else None,
    )
    payload: Dict[str, Any] = {
        "manifest_version": "1.0.0",
        "experiment_id": base_model.experiment_id,
        "name": base_model.name,
        "created_at_utc": base_model.created_at_utc,
        "representations": {k: v.to_canonical_manifest_dict() for k, v in base_model.representations.items()},
        "comparisons": [c.model_dump() for c in base_model.comparisons],
    }
    if include_optional_meta:
        payload["description"] = base_model.description
        payload["research_question"] = base_model.research_question

    full_aspec = base_model.analysis_specification.model_dump()
    full_aspec["min_observations"] = min_observations
    full_aspec["bootstrap_replications"] = bootstrap_replications

    if profile_id == "v1_core_12":
        keep_keys = MANIFEST_ANALYSIS_SPEC_V1_FIELDS
    elif profile_id == "v2_validity_17":
        keep_keys = MANIFEST_ANALYSIS_SPEC_V2_FIELDS
    elif profile_id == "v3_seasonal_26":
        keep_keys = MANIFEST_ANALYSIS_SPEC_V3_FIELDS
    else:
        raise ValueError(profile_id)

    payload["analysis_specification"] = {k: full_aspec[k] for k in sorted(keep_keys)}
    canonical_hash = compute_canonical_sha256(payload)
    payload["manifest_hash"] = canonical_hash
    return json.dumps(payload), canonical_hash, payload


def _wait_replay_terminal(client: TestClient, exp_id: str, replay_id: str, timeout: float = 180.0) -> Dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        res = client.get(f"/api/v1/experiments/{exp_id}/replay/jobs/{replay_id}", headers=ALPHA_HEADERS)
        assert res.status_code == 200
        body = res.json()
        if body["is_terminal"]:
            return body
        time.sleep(0.05)
    raise AssertionError(f"Replay job {replay_id} did not terminate within {timeout}s")


@pytest.mark.parametrize(
    "profile_id,expected_len",
    [
        ("v1_core_12", 12),
        ("v2_validity_17", 17),
        ("v3_seasonal_26", 26),
    ],
)
def test_def028_valid_profiles_pass_and_preserve_hashes(profile_id: str, expected_len: int):
    """Categories 1, 2, 3 & 10: V1 (12-key), V2 (17-key), and V3 (26-key) verify cleanly."""
    raw_json, expected_hash, _ = _build_historical_manifest_json(profile_id, include_optional_meta=(profile_id == "v3_seasonal_26"))

    parsed = parse_stored_manifest_strict(raw_json)
    assert parsed.profile.profile_id == profile_id
    assert len(parsed.raw_analysis_spec_keys) == expected_len

    vr = verify_stored_manifest(raw_json, expected_hash=expected_hash)
    assert vr.is_valid is True
    assert vr.profile_id == profile_id
    assert vr.computed_hash == expected_hash
    assert vr.expected_hash == expected_hash
    assert vr.error_message is None

    # Also verify direct ExperimentManifestModel verification matches bit-for-bit
    ok, exp_out, comp_out = verify_manifest_canonical_hash(parsed.manifest, expected_hash=expected_hash)
    assert ok is True
    assert exp_out == expected_hash
    assert comp_out == expected_hash

    reloaded_direct = ExperimentManifestModel.model_validate_json(raw_json)
    ok_direct, _, comp_direct = verify_manifest_canonical_hash(reloaded_direct, expected_hash=expected_hash)
    assert ok_direct is True
    assert comp_direct == expected_hash


@pytest.mark.parametrize("profile_id", ["v1_core_12", "v2_validity_17", "v3_seasonal_26"])
def test_def028_present_field_tampering_rejected(profile_id: str):
    """Category 4: Modifying present fields fails verification across V1, V2, and V3."""
    raw_json, expected_hash, raw_dict = _build_historical_manifest_json(profile_id)

    tampered_name = dict(raw_dict)
    tampered_name["name"] = "Tampered Name"
    vr1 = verify_stored_manifest(json.dumps(tampered_name), expected_hash=expected_hash)
    assert vr1.is_valid is False
    assert vr1.computed_hash != expected_hash

    tampered_aspec = json.loads(raw_json)
    tampered_aspec["analysis_specification"]["min_observations"] = 99
    vr2 = verify_stored_manifest(json.dumps(tampered_aspec), expected_hash=expected_hash)
    assert vr2.is_valid is False

    # Mutating a nested representation field in memory fails too
    parsed = parse_stored_manifest_strict(raw_json)
    parsed.manifest.representations["REP_0"].representation.min_valid_fraction = 0.25
    ok_mem, _, _ = verify_manifest_canonical_hash(parsed.manifest, expected_hash=expected_hash)
    assert ok_mem is False


def test_def028_omitted_field_mutation_rejected():
    """Category 5: Mutating omitted historical defaults in V1 or V2 fails verification."""
    # V2 omits 9 seasonal fields (e.g. seasonal_diagnostic_seed=42)
    v2_json, v2_hash, _ = _build_historical_manifest_json("v2_validity_17")
    parsed_v2 = parse_stored_manifest_strict(v2_json)
    parsed_v2.manifest.analysis_specification.seasonal_diagnostic_seed = 999
    ok_v2_attr, _, _ = verify_manifest_canonical_hash(parsed_v2.manifest, expected_hash=v2_hash)
    assert ok_v2_attr is False

    with pytest.raises(ManifestValidationError):
        parsed_v2.manifest.analysis_specification.to_canonical_manifest_dict(profile="v2_validity_17")

    # Even if loaded without pre-bound _verified_profile_id and mutated in memory
    direct_v2 = ExperimentManifestModel.model_validate_json(v2_json)
    direct_v2.analysis_specification.evaluate_seasonal_diagnostic = False
    ok_direct_mut, _, _ = verify_manifest_canonical_hash(direct_v2, expected_hash=v2_hash)
    assert ok_direct_mut is False

    # V1 omits 14 fields (including enforce_scientific_validity=True, max_condition_number=1000.0)
    v1_json, v1_hash, _ = _build_historical_manifest_json("v1_core_12")
    parsed_v1 = parse_stored_manifest_strict(v1_json)
    parsed_v1.manifest.analysis_specification.enforce_scientific_validity = False
    ok_v1_attr, _, _ = verify_manifest_canonical_hash(parsed_v1.manifest, expected_hash=v1_hash)
    assert ok_v1_attr is False


@pytest.mark.parametrize("drop_count", [1, 2])
def test_def028_arbitrary_partial_profiles_rejected_even_with_forged_hash(drop_count: int):
    """Category 6: Arbitrary partial AnalysisSpecification field sets fail closed."""
    _, _, raw_v2 = _build_historical_manifest_json("v2_validity_17")
    aspec = dict(raw_v2["analysis_specification"])
    for key in sorted(aspec.keys())[:drop_count]:
        aspec.pop(key)

    partial = dict(raw_v2)
    partial["analysis_specification"] = aspec
    partial_no_hash = {k: v for k, v in partial.items() if k != "manifest_hash"}
    forged_hash = compute_canonical_sha256(partial_no_hash)
    partial["manifest_hash"] = forged_hash
    partial_json = json.dumps(partial)

    with pytest.raises(ManifestValidationError, match="partial|profile"):
        parse_stored_manifest_strict(partial_json)

    vr = verify_stored_manifest(partial_json, expected_hash=forged_hash)
    assert vr.is_valid is False
    assert vr.parsed_manifest is None

    # Direct model construction via model_validate_json also fails closed
    direct_partial = ExperimentManifestModel.model_validate_json(partial_json)
    ok_direct, _, _ = verify_manifest_canonical_hash(direct_partial, expected_hash=forged_hash)
    assert ok_direct is False


def test_def028_duplicate_json_keys_rejected_at_all_nesting_levels():
    """Category 7: Duplicate JSON keys at top level or nested dicts fail closed."""
    v2_json, v2_hash, _ = _build_historical_manifest_json("v2_validity_17")

    # Top-level duplicate key
    dup_top = v2_json[:-1] + ', "name": "Shadowed Duplicate"}'
    vr_top = verify_stored_manifest(dup_top, expected_hash=v2_hash)
    assert vr_top.is_valid is False
    assert "Duplicate JSON key" in (vr_top.error_message or "")

    # Nested analysis_specification duplicate key
    dup_nested = v2_json.replace(
        '"min_observations": 4',
        '"min_observations": 4, "min_observations": 99',
        1,
    )
    vr_nested = verify_stored_manifest(dup_nested, expected_hash=v2_hash)
    assert vr_nested.is_valid is False
    assert "Duplicate JSON key" in (vr_nested.error_message or "")


def test_def028_unknown_fields_unknown_versions_and_malformed_json_fail_closed():
    """Category 8: Unknown fields, unsupported versions, bad types, NaN, and malformed JSON fail closed."""
    v2_json, v2_hash, raw_v2 = _build_historical_manifest_json("v2_validity_17")

    # 1. Unknown top-level field
    unk_top = dict(raw_v2)
    unk_top["rogue_field"] = "unexpected"
    unk_top.pop("manifest_hash", None)
    unk_top["manifest_hash"] = compute_canonical_sha256(unk_top)
    assert verify_stored_manifest(json.dumps(unk_top), expected_hash=unk_top["manifest_hash"]).is_valid is False

    # 2. Unknown nested analysis_specification field
    unk_nested = json.loads(v2_json)
    unk_nested["analysis_specification"]["secret_override"] = True
    assert verify_stored_manifest(json.dumps(unk_nested), expected_hash=v2_hash).is_valid is False

    # 3. Unknown manifest_version (even with matching self-hash)
    bad_ver = dict(raw_v2)
    bad_ver["manifest_version"] = "99.0.0"
    bad_ver.pop("manifest_hash", None)
    bad_ver["manifest_hash"] = compute_canonical_sha256(bad_ver)
    vr_ver = verify_stored_manifest(json.dumps(bad_ver), expected_hash=bad_ver["manifest_hash"])
    assert vr_ver.is_valid is False
    assert "manifest_version" in (vr_ver.error_message or "")

    # Direct model check with unknown version also fails closed
    bad_model = ExperimentManifestModel.model_validate_json(json.dumps(bad_ver))
    assert verify_manifest_canonical_hash(bad_model, expected_hash=bad_ver["manifest_hash"])[0] is False

    # 4. Invalid primitive types (string instead of int)
    bad_type = json.loads(v2_json)
    bad_type["analysis_specification"]["min_observations"] = "4"
    assert verify_stored_manifest(json.dumps(bad_type), expected_hash=v2_hash).is_valid is False

    # 5. Malformed / empty / non-finite JSON
    assert verify_stored_manifest("", expected_hash=v2_hash).is_valid is False
    assert verify_stored_manifest("{not-valid-json", expected_hash=v2_hash).is_valid is False
    bad_nan = v2_json.replace("365.25", "NaN", 1)
    assert verify_stored_manifest(bad_nan, expected_hash=v2_hash).is_valid is False


def test_def028_api_worker_and_standalone_parity(tmp_path: Path, monkeypatch):
    """Category 9: API replay, spawned worker, and standalone script agree on pass & tampered failures."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DEV_MODE", "1")

    orig_db_path = tmp_path / "orig_parity.db"
    orig_art_dir = tmp_path / "orig_parity_art"
    replay_db_path = tmp_path / "standalone_replay.db"
    replay_art_dir = tmp_path / "standalone_replay_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(orig_db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(orig_art_dir))
    exp_routes.reset_orchestration_service()

    v2_json, v2_hash, _ = _build_historical_manifest_json(
        "v2_validity_17",
        experiment_id="exp_v2_parity",
        name="V2 Parity Experiment",
        start_date="2021-01-01",
        end_date="2022-02-04",
    )
    parsed_v2 = parse_stored_manifest_strict(v2_json)
    ds = create_synthetic_oisst_dataset(num_days=400, start_date="2021-01-01")
    monkeypatch.setattr(
        standalone_replay,
        "assemble_multi_year_dataset",
        lambda *args, **kwargs: create_synthetic_oisst_dataset(num_days=400, start_date="2021-01-01"),
    )
    db = ExperimentDatabase(db_path=orig_db_path, artifact_dir=orig_art_dir)
    ExperimentRunner(db=db, artifact_dir=orig_art_dir, global_seed=42, tenant_id="tenant_alpha").run_experiment(
        manifest=parsed_v2.manifest,
        baseline_ds=ds,
        tenant_id="tenant_alpha",
    )
    # Persist the exact V2 raw 17-key manifest_json + hash (since runner serializes full model JSON by default)
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE experiments SET manifest_json = ?, manifest_hash = ? WHERE experiment_id = ?;",
            (v2_json, v2_hash, "exp_v2_parity"),
        )
        conn.commit()

    try:
        # 1. Standalone replay passes strictly
        assert standalone_replay.replay_experiment(
            experiment_id="exp_v2_parity",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=replay_db_path,
            replay_art_dir=replay_art_dir,
        ) is True

        # 2. Synchronous API replay passes identically
        with TestClient(create_app()) as client:
            sync_ok = client.post("/api/v1/experiments/exp_v2_parity/replay", headers=ALPHA_HEADERS)
            assert sync_ok.status_code == 200
            sync_body = sync_ok.json()
            assert sync_body["replay_status"] == "VERIFIED"
            assert sync_body["manifest_hash_verified"] is True
            assert sync_body["expected_manifest_hash"] == v2_hash

            # 3. Corrupt stored JSON with an added default key -> BOTH API & standalone fail closed!
            bad_v2 = json.loads(v2_json)
            bad_v2["analysis_specification"]["seasonal_diagnostic_seed"] = 99
            bad_json = json.dumps(bad_v2)
            with db.get_connection() as conn:
                conn.execute(
                    "UPDATE experiments SET manifest_json = ? WHERE experiment_id = ?;",
                    (bad_json, "exp_v2_parity"),
                )
                conn.commit()

            sync_fail = client.post("/api/v1/experiments/exp_v2_parity/replay", headers=ALPHA_HEADERS)
            assert sync_fail.status_code == 200
            assert sync_fail.json()["replay_status"] == "FAILED"
            assert sync_fail.json()["manifest_hash_verified"] is False

            with pytest.raises(AssertionError, match="Manifest verification failed"):
                standalone_replay.replay_experiment(
                    experiment_id="exp_v2_parity",
                    tenant_id="tenant_alpha",
                    orig_db_path=orig_db_path,
                    orig_art_dir=orig_art_dir,
                    replay_db_path=tmp_path / "standalone_fail.db",
                    replay_art_dir=tmp_path / "standalone_fail_art",
                )

            # 4. Worker direct invocation also fails closed on invalid raw manifest
            worker_out = run_replay_process_worker(
                {
                    "manifest_json": bad_json,
                    "expected_manifest_hash": v2_hash,
                    "tenant_id": "tenant_alpha",
                    "global_seed": 42,
                    "use_fast_synthetic": True,
                    "replay_db_path": str(tmp_path / "w_fail.db"),
                    "replay_artifact_dir": str(tmp_path / "w_fail_art"),
                    "enforce_test_isolation": True,
                }
            )
            assert worker_out["replay_status"] == "FAILED"
            assert worker_out["manifest_hash_verified"] is False
    finally:
        exp_routes.reset_orchestration_service()


@pytest.mark.parametrize("profile_id", ["v1_core_12", "v2_validity_17", "v3_seasonal_26"])
def test_def028_api_sync_and_async_replay_for_all_profiles(profile_id: str, tmp_path: Path, monkeypatch):
    """Category 10: Historical (V1/V2) & current (V3) experiments replay via sync & async API."""
    db_path = tmp_path / f"api_{profile_id}.db"
    art_dir = tmp_path / f"api_{profile_id}_art"
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    exp_id = f"exp_{profile_id}_api"
    raw_json, stored_hash, _ = _build_historical_manifest_json(
        profile_id,
        experiment_id=exp_id,
        name=f"API Replay {profile_id}",
    )
    parsed = parse_stored_manifest_strict(raw_json)
    ds = create_synthetic_oisst_dataset(num_days=181, start_date="2021-01-01")

    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha").run_experiment(
        manifest=parsed.manifest,
        baseline_ds=ds,
        tenant_id="tenant_alpha",
    )
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE experiments SET manifest_json = ?, manifest_hash = ? WHERE experiment_id = ?;",
            (raw_json, stored_hash, exp_id),
        )
        conn.commit()

    try:
        with TestClient(create_app()) as client:
            # Synchronous API replay
            r_sync = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=ALPHA_HEADERS)
            assert r_sync.status_code == 200
            body_sync = r_sync.json()
            assert body_sync["replay_status"] == "VERIFIED", f"Unexpected sync replay output: {body_sync}"
            assert body_sync["manifest_hash_verified"] is True
            assert body_sync["numerical_parity_verified"] is True
            assert body_sync["classification_parity_verified"] is True
            assert (body_sync["max_numerical_diff"] or 0.0) <= 1e-12

            # Asynchronous API replay job
            r_job = client.post(f"/api/v1/experiments/{exp_id}/replay/jobs", headers=ALPHA_HEADERS)
            assert r_job.status_code == 202
            replay_id = r_job.json()["replay_id"]
            final_job = _wait_replay_terminal(client, exp_id, replay_id)
            assert final_job["status"] == "VERIFIED"
            assert final_job["result"]["manifest_hash_verified"] is True
            assert final_job["result"]["numerical_parity_verified"] is True
    finally:
        exp_routes.reset_orchestration_service()
