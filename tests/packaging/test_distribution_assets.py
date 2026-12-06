"""Packaging regression tests (Task 11).

Verifies that a built wheel contains the required runtime assets, that resource
discovery works from both the repository and an installed ``share/oceanx`` layout,
and that missing assets fail with a clear error.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

# NOTE: ``oceanx.oceanx_engine.config`` re-exports a *settings instance* under the
# name ``settings``, shadowing the submodule attribute. Import the module through
# importlib so the resource-discovery helpers and module globals are reachable.
settings = importlib.import_module("oceanx.oceanx_engine.config.settings")
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask

REPO_ROOT = Path(__file__).resolve().parents[2]
WHEEL_ENV = "OCEANX_TEST_WHEEL"


def _resolve_wheel(tmp_path) -> Path:
    configured = os.environ.get(WHEEL_ENV, "").strip()
    if configured:
        wheel = Path(configured)
        if not wheel.is_file():
            pytest.skip(f"{WHEEL_ENV} points to a missing file: {wheel}")
        return wheel

    wheel_dir = tmp_path / "wheelhouse"
    wheel_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            ".",
            "--no-deps",
            "--no-build-isolation",
            "-w",
            str(wheel_dir),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    wheels = sorted(wheel_dir.glob("oceanx-*.whl"))
    if result.returncode != 0 or not wheels:
        pytest.skip(
            "Wheel build unavailable in this interpreter (set "
            f"{WHEEL_ENV} to a prebuilt wheel or install the packaging toolchain): "
            f"{(result.stderr or result.stdout).strip().splitlines()[-1] if (result.stderr or result.stdout).strip() else 'no output'}"
        )
    return wheels[0]


def test_wheel_contains_required_assets(tmp_path):
    wheel = _resolve_wheel(tmp_path)
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()

    assert any(name.endswith("oceanx_engine/orchestration/migrate.py") for name in names)
    assert any(
        name.endswith("share/oceanx/data/ancillary/lsmask.oisst.nc") for name in names
    ), "wheel is missing the NOAA land-sea mask data-file"
    assert any(
        name.endswith("share/oceanx/frontend/dist/index.html") for name in names
    ), "wheel is missing the compiled SPA"

    entry_points = [name for name in names if name.endswith("entry_points.txt")]
    assert entry_points, "wheel has no entry_points.txt"
    with zipfile.ZipFile(wheel) as archive:
        contents = archive.read(entry_points[0]).decode("utf-8")
    assert "oceanx-migrate" in contents


def test_mask_resource_resolves_from_repository():
    mask_path = settings.get_mask_path()
    assert mask_path.name == "lsmask.oisst.nc"
    if not mask_path.exists():
        pytest.skip(f"land-sea mask not present at {mask_path}")
    assert mask_path.is_file()


def test_mask_resource_resolves_from_installed_share(tmp_path, monkeypatch):
    fake_repo = tmp_path / "fake_repo"
    fake_repo.mkdir()
    installed = tmp_path / "share" / "oceanx" / "data" / "ancillary" / "lsmask.oisst.nc"
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"fake-mask")

    monkeypatch.setattr(settings, "_REPO_ROOT", fake_repo)
    # Simulate a non-repository data root so the repository/working-directory
    # candidates cannot match, then point the interpreter prefix at the fake
    # installation tree.
    monkeypatch.setattr(settings, "get_data_dir", lambda: tmp_path / "no_data")
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    monkeypatch.delenv("OCEANX_MASK_PATH", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    assert settings.get_mask_path() == installed


def test_frontend_dist_resolves_from_installed_share(tmp_path, monkeypatch):
    fake_repo = tmp_path / "fake_repo"
    fake_repo.mkdir()
    installed = tmp_path / "share" / "oceanx" / "frontend" / "dist"
    installed.mkdir(parents=True)
    (installed / "index.html").write_text("<html></html>", encoding="utf-8")

    monkeypatch.setattr(settings, "_REPO_ROOT", fake_repo)
    monkeypatch.delenv("OCEANX_FRONTEND_DIST", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    assert settings.get_frontend_dist_dir() == installed


def test_missing_mask_fails_with_clear_error(tmp_path):
    missing = tmp_path / "missing" / "lsmask.oisst.nc"
    with pytest.raises(FileNotFoundError, match="land-sea mask file not found"):
        load_official_noaa_land_sea_mask(mask_path=missing)


def test_release_bundle_dry_run_does_not_write(tmp_path):
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    try:
        from build_release_bundle import build_bundle  # noqa: PLC0415
    finally:
        sys.path.pop(0)

    output = tmp_path / "bundle"
    plan = build_bundle(output, dry_run=True)
    assert plan["dry_run"] is True
    assert plan["version"]
    assert not output.exists()


def test_dataset_service_mask_from_configured_data_dir(tmp_path):
    from oceanx.api.services.dataset_service import DatasetService

    mask = tmp_path / "ancillary" / "lsmask.oisst.nc"
    mask.parent.mkdir(parents=True)
    mask.write_bytes(b"fake-mask")
    svc = DatasetService(data_dir=tmp_path)
    assert svc._mask_path == mask
    assert svc._mask_path.exists()


def test_dataset_service_mask_respects_oceanx_mask_path(tmp_path, monkeypatch):
    from oceanx.api.services.dataset_service import DatasetService

    custom = tmp_path / "custom" / "lsmask.oisst.nc"
    custom.parent.mkdir(parents=True)
    custom.write_bytes(b"custom-mask")
    monkeypatch.setenv("OCEANX_MASK_PATH", str(custom))
    svc = DatasetService()
    assert svc._mask_path == custom


def test_dataset_service_mask_installed_share_fallback(tmp_path, monkeypatch):
    from oceanx.api.services.dataset_service import DatasetService
    import importlib

    settings_mod = importlib.import_module("oceanx.oceanx_engine.config.settings")

    fake_repo = tmp_path / "fake_repo"
    fake_repo.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    installed = tmp_path / "share" / "oceanx" / "data" / "ancillary" / "lsmask.oisst.nc"
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"installed-mask")

    monkeypatch.setattr(settings_mod, "_REPO_ROOT", fake_repo)
    monkeypatch.delenv("OCEANX_MASK_PATH", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    svc = DatasetService(data_dir=data_dir)
    assert svc._mask_path == installed


def test_dataset_service_mask_missing_clear_error(tmp_path, monkeypatch):
    from oceanx.api.services.dataset_service import DatasetService
    import importlib

    settings_mod = importlib.import_module("oceanx.oceanx_engine.config.settings")

    fake_repo = tmp_path / "fake_repo"
    fake_repo.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    monkeypatch.setattr(settings_mod, "_REPO_ROOT", fake_repo)
    monkeypatch.delenv("OCEANX_MASK_PATH", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    # Neutralize the installed-prefix fallback so the test remains valid when
    # the wheel under test is already installed in the active interpreter.
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "empty_prefix"))

    svc = DatasetService(data_dir=data_dir)
    with pytest.raises(FileNotFoundError, match="land-sea mask not found"):
        svc._ensure_mask_and_areas()


def test_dataset_service_mask_development_repo(monkeypatch):
    from oceanx.api.services.dataset_service import DatasetService

    monkeypatch.delenv("OCEANX_MASK_PATH", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    svc = DatasetService()
    expected = Path("data") / "ancillary" / "lsmask.oisst.nc"
    if not expected.exists():
        pytest.skip(f"development mask not present at {expected}")
    assert svc._mask_path == expected
