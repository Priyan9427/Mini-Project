"""DEF-029A regression coverage for deterministic scientific provenance."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from oceanx.oceanx_engine.ingestion.dataset_assembly import _compute_source_cache_subset_sha256
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentProvenanceRecord,
    SoftwareProvenance,
)
from oceanx.oceanx_engine.orchestration.provenance import (
    build_experiment_provenance,
    compute_execution_lineage_sha256,
    verify_scientific_provenance_identity,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.contracts import LifecycleState
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest


def _build(tmp_path: Path, **overrides):
    params = {
        "experiment_id": "exp_def029a",
        "study_period_start": "2021-01-01",
        "study_period_end": "2021-12-31",
        "lat_min": 5.0,
        "lat_max": 15.0,
        "lon_min": 80.0,
        "lon_max": 90.0,
        "source_checksum": "a" * 64,
        "source_download_timestamp_utc": "2026-01-01T00:00:00+00:00",
        "execution_timestamp_utc": "2026-01-01T00:00:00+00:00",
        "app_version": "0.5.0",
    }
    params.update(overrides)
    return build_experiment_provenance(**params)


def test_scientific_hash_is_stable_across_execution_times(tmp_path: Path) -> None:
    first = _build(
        tmp_path,
        source_download_timestamp_utc="2026-01-01T00:00:00+00:00",
        execution_timestamp_utc="2026-01-01T00:00:00+00:00",
    )
    second = _build(
        tmp_path,
        source_download_timestamp_utc="2026-12-31T23:59:59+00:00",
        execution_timestamp_utc="2026-12-31T23:59:59+00:00",
    )

    assert first.scientific_provenance_sha256 == second.scientific_provenance_sha256
    assert first.canonical_sha256 == first.scientific_provenance_sha256
    assert first.execution_lineage_sha256 != second.execution_lineage_sha256


def test_scientific_hash_tracks_method_and_data_identity(tmp_path: Path) -> None:
    baseline = _build(tmp_path)
    changed_seed = _build(tmp_path, random_seed=99)
    changed_margin = _build(
        tmp_path,
        analysis_spec=AnalysisSpecification(prot_threshold=0.015),
    )
    changed_source = _build(tmp_path, source_checksum="b" * 64)
    changed_region = _build(tmp_path, lat_max=16.0)

    hashes = {
        baseline.scientific_provenance_sha256,
        changed_seed.scientific_provenance_sha256,
        changed_margin.scientific_provenance_sha256,
        changed_source.scientific_provenance_sha256,
        changed_region.scientific_provenance_sha256,
    }
    assert len(hashes) == 5


def test_software_environment_affects_only_execution_lineage(tmp_path: Path) -> None:
    first = _build(tmp_path, app_version="0.5.0")
    second = _build(tmp_path, app_version="0.5.0-dev")

    assert first.scientific_provenance_sha256 == second.scientific_provenance_sha256
    assert first.execution_lineage_sha256 != second.execution_lineage_sha256

    soft_a = SoftwareProvenance(
        git_commit="a" * 40,
        git_dirty=False,
        python_version="3.13.0",
        dependency_versions={"numpy": "2.0.0"},
        os_platform="TestOS",
        app_version="0.5.0",
        captured_at_utc="2026-01-01T00:00:00+00:00",
        hostname="host-a",
    )
    soft_b = soft_a.model_copy(update={"hostname": "host-b"})
    assert compute_execution_lineage_sha256("exp", soft_a, "2026-01-01") != compute_execution_lineage_sha256(
        "exp", soft_b, "2026-01-01"
    )


def test_unavailable_checksum_is_not_a_fake_digest(tmp_path: Path) -> None:
    prov = _build(tmp_path, source_checksum=None)
    assert prov.source_provenance.source_file_checksum == "UNAVAILABLE"
    assert len(prov.scientific_provenance_sha256 or "") == 64


def test_legacy_provenance_json_still_parses(tmp_path: Path) -> None:
    prov = _build(tmp_path)
    payload = json.loads(prov.model_dump_json())
    payload.pop("scientific_provenance_sha256")
    payload.pop("execution_lineage_sha256")
    payload["software_provenance"].pop("captured_at_utc")
    payload["software_provenance"].pop("hostname")

    legacy = ExperimentProvenanceRecord.model_validate(payload)
    assert legacy.scientific_provenance_sha256 is None
    assert legacy.execution_lineage_sha256 is None
    verified, reason = verify_scientific_provenance_identity(legacy, prov)
    assert verified is None
    assert reason is not None


def test_scientific_identity_replay_comparison(tmp_path: Path) -> None:
    first = _build(tmp_path)
    same = _build(
        tmp_path,
        source_download_timestamp_utc="2027-01-01T00:00:00+00:00",
        execution_timestamp_utc="2027-01-01T00:00:00+00:00",
    )
    changed = _build(tmp_path, random_seed=7)

    assert verify_scientific_provenance_identity(first, same) == (True, None)
    verified, reason = verify_scientific_provenance_identity(first, changed)
    assert verified is False
    assert "mismatch" in (reason or "").lower()


def test_scientific_hash_persists_through_database_roundtrip(tmp_path: Path) -> None:
    db = ExperimentDatabase(db_path=str(tmp_path / "prov.db"), artifact_dir=str(tmp_path / "art"))
    manifest = build_experiment_manifest(
        experiment_id="exp_def029a_db",
        name="DEF-029A DB round-trip",
        start_date="2021-01-01",
        end_date="2021-12-31",
    )
    db.save_experiment_init(manifest, initial_state=LifecycleState.RUNNING, tenant_id="tenant_alpha")
    prov = _build(tmp_path, experiment_id="exp_def029a_db")
    db.save_provenance_record("exp_def029a_db", prov)

    loaded = db.get_provenance_record("exp_def029a_db", tenant_id="tenant_alpha")
    assert loaded is not None
    assert loaded.scientific_provenance_sha256 == prov.scientific_provenance_sha256
    assert loaded.execution_lineage_sha256 == prov.execution_lineage_sha256
    assert loaded.canonical_sha256 == loaded.scientific_provenance_sha256


def test_source_cache_subset_digest_binds_dates_and_checksums() -> None:
    class _Cache:
        _manifest = {
            "f1": {"date": "2021-01-01", "sha256": "a" * 64},
            "f2": {"date": "2021-01-02", "sha256": "b" * 64},
        }

    class _Ingestor:
        cache = _Cache()

    dates = pd.date_range("2021-01-01", "2021-01-02", freq="D")
    digest = _compute_source_cache_subset_sha256(_Ingestor(), dates)
    assert digest is not None and len(digest) == 64

    _Cache._manifest["f2"]["sha256"] = "c" * 64
    assert _compute_source_cache_subset_sha256(_Ingestor(), dates) != digest

    missing = pd.date_range("2021-01-01", "2021-01-03", freq="D")
    assert _compute_source_cache_subset_sha256(_Ingestor(), missing) is None
