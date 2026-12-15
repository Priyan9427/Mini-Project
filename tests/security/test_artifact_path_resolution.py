"""Portable artifact path resolution and containment regression tests.

Covers canonical root-relative references, validated legacy absolute mapping,
container paths, traversal/tenant/experiment containment, symlink/junction
rejection, integrity verification, and portable path storage for new records.

Every fixture lives under ``tmp_path``; no production path is opened.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import pytest

from oceanx.oceanx_engine.orchestration.contracts import ArtifactMetadata
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import (
    ArtifactIntegrityError,
    ExperimentDatabase,
)

TENANT = "tenant_alpha"
EXPERIMENT = "exp-art-resolve"
PAYLOAD = b"portable-artifact-payload"


@pytest.fixture
def db(tmp_path: Path) -> ExperimentDatabase:
    database = ExperimentDatabase(
        db_path=tmp_path / "resolve.db",
        artifact_dir=tmp_path / "artifacts",
    )
    database.save_experiment_init(
        build_experiment_manifest(experiment_id=EXPERIMENT),
        tenant_id=TENANT,
    )
    return database


def _write_artifact(db: ExperimentDatabase, name: str = "file.nc", payload: bytes = PAYLOAD) -> Path:
    directory = db.get_tenant_artifact_dir(TENANT, EXPERIMENT)
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _insert_reference(
    db: ExperimentDatabase,
    stored_path: str,
    *,
    artifact_id: str = "art_resolve_1",
    payload: bytes = PAYLOAD,
    sha256: str | None = None,
) -> None:
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type,
                file_path, file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                artifact_id,
                EXPERIMENT,
                "REP_0",
                "portable_test",
                stored_path,
                len(payload),
                sha256 or hashlib.sha256(payload).hexdigest(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()


def _resolve(db: ExperimentDatabase, artifact_id: str = "art_resolve_1") -> Path:
    _meta, resolved = db.resolve_artifact_file(EXPERIMENT, artifact_id, TENANT)
    return resolved


def test_relative_reference_resolves_inside_tenant_scope(db: ExperimentDatabase):
    path = _write_artifact(db, "relative.bin")
    _insert_reference(db, f"{TENANT}/{EXPERIMENT}/relative.bin", artifact_id="art_relative")
    assert _resolve(db, "art_relative") == path.resolve()


def test_legacy_windows_absolute_reference_maps_to_active_root(db: ExperimentDatabase):
    path = _write_artifact(db, "legacy.bin")
    legacy = (
        r"C:\Users\someone\Desktop\Mini-Project\data\artifacts"
        f"\\{TENANT}\\{EXPERIMENT}\\legacy.bin"
    )
    _insert_reference(db, legacy, artifact_id="art_legacy")
    assert _resolve(db, "art_legacy") == path.resolve()


def test_explicit_legacy_root_mapping(db: ExperimentDatabase, monkeypatch: pytest.MonkeyPatch):
    path = _write_artifact(db, "archive.bin")
    monkeypatch.setenv("OCEANX_LEGACY_ARTIFACT_ROOTS", r"D:\archive\artifacts")
    stored = rf"D:\archive\artifacts\{TENANT}\{EXPERIMENT}\archive.bin"
    _insert_reference(db, stored, artifact_id="art_archive")
    assert _resolve(db, "art_archive") == path.resolve()


def test_container_absolute_reference_maps_to_active_root(db: ExperimentDatabase):
    path = _write_artifact(db, "container.bin")
    stored = f"/app/data/artifacts/{TENANT}/{EXPERIMENT}/container.bin"
    _insert_reference(db, stored, artifact_id="art_container")
    assert _resolve(db, "art_container") == path.resolve()


def test_relative_traversal_is_rejected(db: ExperimentDatabase):
    _insert_reference(
        db,
        f"{TENANT}/{EXPERIMENT}/../../../outside.bin",
        artifact_id="art_traversal",
    )
    with pytest.raises(ValueError):
        _resolve(db, "art_traversal")


def test_tenant_mismatch_is_rejected(db: ExperimentDatabase):
    _insert_reference(
        db,
        f"tenant_beta/{EXPERIMENT}/file.nc",
        artifact_id="art_wrong_tenant",
    )
    with pytest.raises(PermissionError):
        _resolve(db, "art_wrong_tenant")


def test_experiment_mismatch_is_rejected(db: ExperimentDatabase):
    _insert_reference(
        db,
        f"{TENANT}/exp-other/file.nc",
        artifact_id="art_wrong_experiment",
    )
    with pytest.raises(PermissionError):
        _resolve(db, "art_wrong_experiment")


def test_missing_file_raises_file_not_found(db: ExperimentDatabase):
    _insert_reference(db, f"{TENANT}/{EXPERIMENT}/missing.nc", artifact_id="art_missing")
    with pytest.raises(FileNotFoundError):
        _resolve(db, "art_missing")


def test_checksum_mismatch_raises_integrity_error(db: ExperimentDatabase):
    _write_artifact(db, "corrupt.bin")
    _insert_reference(
        db,
        f"{TENANT}/{EXPERIMENT}/corrupt.bin",
        artifact_id="art_corrupt",
        sha256="0" * 64,
    )
    with pytest.raises(ArtifactIntegrityError):
        _resolve(db, "art_corrupt")


def test_symlink_file_escape_is_rejected(db: ExperimentDatabase, tmp_path: Path):
    outside = tmp_path / "outside-secret.bin"
    outside.write_bytes(PAYLOAD)
    link = db.get_tenant_artifact_dir(TENANT, EXPERIMENT) / "escape.bin"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this host")
    _insert_reference(
        db,
        f"{TENANT}/{EXPERIMENT}/escape.bin",
        artifact_id="art_symlink",
    )
    with pytest.raises(PermissionError):
        _resolve(db, "art_symlink")


@pytest.mark.skipif(os.name != "nt", reason="NTFS junction test requires Windows")
def test_directory_junction_escape_is_rejected(db: ExperimentDatabase, tmp_path: Path):
    outside_dir = tmp_path / "outside-dir"
    outside_dir.mkdir()
    secret = outside_dir / "secret.bin"
    secret.write_bytes(PAYLOAD)
    junction = db.get_tenant_artifact_dir(TENANT, EXPERIMENT) / "escape_junction"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside_dir)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip("junction creation is not permitted on this host")
    _insert_reference(
        db,
        f"{TENANT}/{EXPERIMENT}/escape_junction/secret.bin",
        artifact_id="art_junction",
    )
    with pytest.raises(PermissionError):
        _resolve(db, "art_junction")


def test_new_metadata_records_store_portable_relative_path(db: ExperimentDatabase):
    path = _write_artifact(db, "portable.bin")
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    db.save_artifact_metadata(
        ArtifactMetadata(
            artifact_id="art_portable",
            experiment_id=EXPERIMENT,
            associated_id="REP_0",
            artifact_type="portable_test",
            file_path=str(path),
            file_size_bytes=len(PAYLOAD),
            sha256_checksum=digest,
            created_at_utc=datetime.now(timezone.utc).isoformat(),
        )
    )
    stored = db.get_experiment_artifacts(EXPERIMENT, tenant_id=TENANT)[0]
    assert stored.file_path == f"{TENANT}/{EXPERIMENT}/portable.bin"
    assert not Path(stored.file_path).is_absolute()
    assert _resolve(db, "art_portable") == path.resolve()


def test_save_refuses_cross_tenant_path(db: ExperimentDatabase):
    other_dir = db.get_tenant_artifact_dir("tenant_beta", EXPERIMENT)
    other_file = other_dir / "stolen.bin"
    other_file.write_bytes(PAYLOAD)
    with pytest.raises(PermissionError):
        db.save_artifact_metadata(
            ArtifactMetadata(
                artifact_id="art_cross_tenant",
                experiment_id=EXPERIMENT,
                associated_id="REP_0",
                artifact_type="portable_test",
                file_path=str(other_file),
                file_size_bytes=len(PAYLOAD),
                sha256_checksum=hashlib.sha256(PAYLOAD).hexdigest(),
                created_at_utc=datetime.now(timezone.utc).isoformat(),
            )
        )
    assert db.get_experiment_artifacts(EXPERIMENT, tenant_id=TENANT) == []


def test_inventory_reports_all_statuses(db: ExperimentDatabase, tmp_path: Path):
    _write_artifact(db, "ok.bin")
    _insert_reference(db, f"{TENANT}/{EXPERIMENT}/ok.bin", artifact_id="art_ok")
    _insert_reference(db, f"{TENANT}/{EXPERIMENT}/missing.bin", artifact_id="art_missing")
    report = db.verify_artifact_inventory(check_hashes=True)
    assert report["rows"] == 2
    assert report["verified"] == 1
    assert report["status_counts"]["missing"] == 1
    assert {failure["artifact_id"] for failure in report["failures"]} == {"art_missing"}


def test_listing_legacy_windows_reference_returns_basename_on_posix(
    db: ExperimentDatabase,
    monkeypatch: pytest.MonkeyPatch,
):
    """The Linux deployment must not expose a legacy Windows path as the filename.

    The release database stores absolute Windows references while the Docker
    image runs on POSIX, where ``pathlib.Path`` does not split on backslashes.
    ``list_artifacts`` must normalize separators before extracting the display
    filename, independently of the host platform.
    """
    _write_artifact(db, "REP_0_dataset.nc")
    legacy = (
        r"C:\Users\someone\Desktop\Mini-Project\data\artifacts"
        f"\\{TENANT}\\{EXPERIMENT}\\REP_0_dataset.nc"
    )
    _insert_reference(db, legacy, artifact_id="art_legacy_listing")

    from oceanx.api.services import orchestration_service as service_module
    from oceanx.api.services.orchestration_service import OrchestrationService

    service = OrchestrationService(
        db_path=db.db_path,
        artifact_dir=db.artifact_dir,
        max_workers=1,
    )
    try:
        # Simulate the POSIX path semantics used by the Linux container runtime
        # for the listing call only; shutdown needs the host path implementation.
        with monkeypatch.context() as posix_semantics:
            posix_semantics.setattr(service_module, "Path", PurePosixPath)
            listed = service.list_artifacts(EXPERIMENT, tenant_id=TENANT)
    finally:
        service.shutdown(wait=False)

    assert [item.filename for item in listed] == ["REP_0_dataset.nc"]
    assert listed[0].content_type == "application/x-netcdf"
