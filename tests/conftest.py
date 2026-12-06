"""
Pytest session initialization and fail-closed data/cache/DB/artifact isolation for OceanX tests.

Guarantees:
1. `OCEANX_DEV_MODE=1` is enabled by default unless a test explicitly tests production mode.
2. `OCEANX_ENFORCE_TEST_ISOLATION=1` is active across parent and spawned worker processes.
3. Ordinary tests resolve `OCEANX_DATA_DIR`, `OCEANX_CACHE_DIR`, `OCEANX_SOURCES_DIR`
   and the official mask (via the data root) inside a pytest-managed session temporary
   root, never the repository's developer `data/` tree. The tracked NOAA land-sea mask
   is copied into that isolated root so application code can load the official mask
   without reading developer caches.
4. All tests receive pytest-managed temporary `OCEANX_DB_PATH` and `OCEANX_ARTIFACT_DIR`
   paths, preventing accidental reads/writes against `data/oceanx_experiments.db` or
   `data/artifacts`.
5. Tests explicitly marked `real_noaa` opt back into the repository `data/` tree for
   genuine cached NOAA observations, but still receive isolated database/artifact paths.
"""

import os
from pathlib import Path
import shutil
import tempfile
import pytest

os.environ.setdefault("OCEANX_DEV_MODE", "1")
os.environ["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SESSION_ISOLATION_ROOT: Path | None = None


def _ensure_session_fallback_env() -> Path:
    """Create (once) and return the isolated session root, redirecting all data paths."""
    global _SESSION_ISOLATION_ROOT
    if _SESSION_ISOLATION_ROOT is None:
        _SESSION_ISOLATION_ROOT = Path(tempfile.mkdtemp(prefix="oceanx_pytest_iso_"))
        data_root = _SESSION_ISOLATION_ROOT / "data"
        for subdir in ("cache", "sources", "ancillary", "raw_sample"):
            (data_root / subdir).mkdir(parents=True, exist_ok=True)
        tracked_mask = _REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc"
        if tracked_mask.is_file():
            shutil.copy2(tracked_mask, data_root / "ancillary" / "lsmask.oisst.nc")

    data_root = _SESSION_ISOLATION_ROOT / "data"
    os.environ["OCEANX_DATA_DIR"] = str(data_root)
    # Cache, sources, and mask intentionally derive from the data root so tests
    # that retarget OCEANX_DATA_DIR keep consistent <data_dir>/cache, /sources,
    # and /ancillary resolution. Ambient overrides must not leak developer paths.
    os.environ.pop("OCEANX_CACHE_DIR", None)
    os.environ.pop("OCEANX_SOURCES_DIR", None)
    os.environ.pop("OCEANX_MASK_PATH", None)
    os.environ["OCEANX_DB_PATH"] = str(_SESSION_ISOLATION_ROOT / "session_oceanx.db")
    os.environ["OCEANX_ARTIFACT_DIR"] = str(_SESSION_ISOLATION_ROOT / "session_artifacts")
    return _SESSION_ISOLATION_ROOT


_ensure_session_fallback_env()


@pytest.fixture(scope="session")
def isolated_session_root() -> Path:
    """Expose the pytest-managed isolated data root used by ordinary tests."""
    return _ensure_session_fallback_env()


def pytest_configure(config: pytest.Config) -> None:  # noqa: ARG001
    os.environ["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    # Functional suites poll background jobs much faster than the production
    # 600 requests/minute budget. Raise the test-only defaults so polling tests
    # are not rejected with 429; the security suite overrides these values with
    # monkeypatch when it exercises the limiter itself.
    os.environ["OCEANX_RATE_LIMIT_PER_MINUTE"] = "1000000"
    os.environ["OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE"] = "1000000"
    _ensure_session_fallback_env()


def pytest_unconfigure(config: pytest.Config) -> None:  # noqa: ARG001
    try:
        from oceanx.api.routes import experiments as exp_routes
        exp_routes.reset_orchestration_service()
    except Exception:
        pass
    if _SESSION_ISOLATION_ROOT is not None and _SESSION_ISOLATION_ROOT.exists():
        shutil.rmtree(_SESSION_ISOLATION_ROOT, ignore_errors=True)


@pytest.fixture
def synthetic_dataset_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Isolated data root with the official NOAA mask and a deterministic synthetic
    OISST cache (2021-01-01 through 2021-01-05 by default).

    Tests that exercise dataset metadata, coverage, or orchestration must not
    depend on ignored production cache files such as data/cache/oisst_bob_*.nc.
    This fixture provides the same 40x40 grid, official ocean/land mask, and
    NetCDF manifest semantics using reproducible synthetic observations.
    """
    from oceanx.oceanx_engine.config.settings import settings
    from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
    from tests.fixtures.synthetic_datasets import populate_synthetic_oisst_cache

    repo_root = Path(__file__).resolve().parents[1]
    data_dir = tmp_path / "data"
    ancillary_dir = data_dir / "ancillary"
    ancillary_dir.mkdir(parents=True, exist_ok=True)
    mask_path = ancillary_dir / "lsmask.oisst.nc"
    shutil.copy(repo_root / "data" / "ancillary" / "lsmask.oisst.nc", mask_path)

    cache_dir = data_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    mask = load_official_noaa_land_sea_mask(mask_path=mask_path, bbox=settings.bbox)
    dates = [f"2021-01-{day:02d}" for day in range(1, 6)]
    populate_synthetic_oisst_cache(cache_dir, dates, mask=mask)

    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "synthetic_oceanx.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "synthetic_artifacts"))

    return {
        "data_dir": data_dir,
        "cache_dir": cache_dir,
        "mask": mask,
        "dates": dates,
    }


@pytest.fixture(scope="module", autouse=True)
def _isolate_module_storage(tmp_path_factory: pytest.TempPathFactory):
    """Isolate database & artifacts per test module (protects module-scoped TestClient fixtures)."""
    from oceanx.api.routes import experiments as exp_routes

    mod_dir = tmp_path_factory.mktemp("oceanx_mod_storage")
    prev_db = os.environ.get("OCEANX_DB_PATH")
    prev_art = os.environ.get("OCEANX_ARTIFACT_DIR")

    exp_routes.reset_orchestration_service()
    os.environ["OCEANX_DB_PATH"] = str(mod_dir / "module_oceanx.db")
    os.environ["OCEANX_ARTIFACT_DIR"] = str(mod_dir / "module_artifacts")
    try:
        yield
    finally:
        exp_routes.reset_orchestration_service()
        if prev_db is not None:
            os.environ["OCEANX_DB_PATH"] = prev_db
        if prev_art is not None:
            os.environ["OCEANX_ARTIFACT_DIR"] = prev_art


@pytest.fixture(autouse=True)
def _isolate_function_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Isolate database & artifacts per individual test function whenever no outer
    module-scoped TestClient lifespan owns the shared OrchestrationService.
    """
    from oceanx.api.routes import experiments as exp_routes

    if exp_routes._service_owned_by_lifespan:
        yield
        return

    exp_routes.reset_orchestration_service()
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "test_oceanx.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "test_artifacts"))
    try:
        yield
    finally:
        exp_routes.reset_orchestration_service()


@pytest.fixture(autouse=True)
def _use_repository_data_for_real_noaa(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_function_storage,
):
    """
    Restore the repository ``data/`` tree only for tests marked ``real_noaa``.

    Genuine NOAA integration tests read the archived cache and tracked ancillary
    mask from the repository. Ordinary tests keep the isolated session root.
    Database and artifact paths remain isolated for every test.
    """
    if request.node.get_closest_marker("real_noaa") is None:
        yield
        return

    repo_data = _REPO_ROOT / "data"
    monkeypatch.setenv("OCEANX_DATA_DIR", str(repo_data))
    monkeypatch.delenv("OCEANX_CACHE_DIR", raising=False)
    monkeypatch.delenv("OCEANX_SOURCES_DIR", raising=False)
    monkeypatch.delenv("OCEANX_MASK_PATH", raising=False)
    yield
