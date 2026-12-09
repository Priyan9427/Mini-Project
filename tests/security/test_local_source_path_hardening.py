"""Local-source path validation must not touch the filesystem for disallowed paths.

Before the fix, caller-supplied ``local_files`` were resolved and checked for
existence *before* the allowed-root check:

- a missing file raised ``FileNotFoundError`` (surfacing as HTTP 500), while an
  existing file outside the roots raised a security error (HTTP 422). That gave
  any researcher an oracle for whether an arbitrary server path exists;
- on Windows, resolving ``\\\\host\\share\\x.nc`` makes the server open an SMB
  connection to a caller-chosen host, which can leak NTLM credentials.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from oceanx.oceanx_engine.ingestion import multisource_cache as mc
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    MultisourceSecurityError,
    validate_local_source_path,
)

NETWORK_AND_DEVICE_PATHS = [
    r"\\attacker.example\share\x.nc",
    "//attacker.example/share/x.nc",
    r"\\?\UNC\attacker.example\share\x.nc",
    r"\\?\C:\data\x.nc",
    r"\\.\pipe\x.nc",
]


def _block_network_resolution(monkeypatch):
    """Fail the test if a network/device path is ever resolved (roots may resolve)."""
    real_resolve = mc.Path.resolve

    def guarded(self, *a, **k):
        if str(self).startswith(("\\\\", "//")):
            raise AssertionError(f"network/device path resolved: {self}")
        return real_resolve(self, *a, **k)

    monkeypatch.setattr(mc.Path, "resolve", guarded)


@pytest.mark.parametrize("raw", NETWORK_AND_DEVICE_PATHS)
def test_boundary_screen_rejects_network_and_device_paths(raw):
    with pytest.raises(MultisourceSecurityError, match="[Nn]etwork|device"):
        mc.reject_network_or_device_path(raw)


@pytest.mark.parametrize("raw", NETWORK_AND_DEVICE_PATHS)
def test_caller_network_path_outside_roots_rejected_without_resolution(raw, tmp_path: Path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    _block_network_resolution(monkeypatch)
    with pytest.raises(MultisourceSecurityError, match="outside allowed roots"):
        validate_local_source_path(Path(raw), allowed_roots=[allowed])


@pytest.mark.parametrize("raw", NETWORK_AND_DEVICE_PATHS)
def test_service_screens_caller_paths_before_resolution(raw, tmp_path: Path, monkeypatch):
    from oceanx.api.services.multisource_service import MultisourceService

    svc = MultisourceService(data_dir=tmp_path / "data", sources_dir=tmp_path / "sources")
    _block_network_resolution(monkeypatch)
    with pytest.raises(MultisourceSecurityError, match="[Nn]etwork|device"):
        svc._local_allowed_roots_for_tenant("tenant_alpha", "argo", [raw])


def test_server_generated_path_without_roots_is_not_screened(tmp_path: Path):
    """Download paths under a configured sources dir (which may be a share) must keep working."""
    f = tmp_path / "argo_dl.nc"
    f.write_bytes(b"CDF")
    assert validate_local_source_path(f, allowed_roots=None) == f.resolve()


def test_outside_roots_gives_same_error_whether_or_not_file_exists(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    existing = outside / "real.nc"
    existing.write_bytes(b"CDF")
    missing = outside / "ghost.nc"

    errors = []
    for candidate in (existing, missing):
        with pytest.raises(MultisourceSecurityError) as exc:
            validate_local_source_path(candidate, allowed_roots=[allowed])
        errors.append(str(exc.value).replace(candidate.name, "<f>"))
    assert errors[0] == errors[1], "error must not reveal whether the path exists"


def test_allowed_existing_file_still_accepted_and_missing_allowed_file_reported(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    good = allowed / "argo.nc"
    good.write_bytes(b"CDF")
    assert validate_local_source_path(good, allowed_roots=[allowed]) == good.resolve()
    with pytest.raises(FileNotFoundError):
        validate_local_source_path(allowed / "absent.nc", allowed_roots=[allowed])


def test_symlink_escape_from_allowed_root_still_rejected(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    secret = tmp_path / "secret.nc"
    secret.write_bytes(b"CDF")
    link = allowed / "link.nc"
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("Symlink creation not permitted in this environment.")
    with pytest.raises(MultisourceSecurityError):
        validate_local_source_path(link, allowed_roots=[allowed])


def test_symlink_named_nc_to_non_netcdf_target_rejected(tmp_path: Path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    target = allowed / "catalog.db"
    target.write_bytes(b"SQLite format 3\x00")
    link = allowed / "disguised.nc"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation not permitted in this environment.")
    with pytest.raises(MultisourceSecurityError, match="extension"):
        validate_local_source_path(link, allowed_roots=[allowed])
