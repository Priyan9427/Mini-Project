"""
Pytest session initialization and fail-closed DB/artifact isolation for OceanX tests.

Guarantees:
1. `OCEANX_DEV_MODE=1` is enabled by default unless a test explicitly tests production mode.
2. `OCEANX_ENFORCE_TEST_ISOLATION=1` is active across parent and spawned worker processes.
3. All tests receive pytest-managed temporary `OCEANX_DB_PATH` and `OCEANX_ARTIFACT_DIR`
   paths, preventing accidental reads/writes against `data/oceanx_experiments.db` or
   `data/artifacts`.
"""

import os
from pathlib import Path
import shutil
import tempfile
import pytest

os.environ.setdefault("OCEANX_DEV_MODE", "1")
os.environ["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"

from oceanx.oceanx_engine.config.settings import (  # noqa: E402
    get_production_storage_paths,
)

_SESSION_ISOLATION_ROOT: Path | None = None


def _is_prod_db_or_art(path_str: str | None, prod_target: Path, inside_ok: bool = False) -> bool:
    if not path_str:
        return True
    try:
        norm_cand = Path(os.path.normcase(str(Path(path_str).resolve())))
        norm_prod = Path(os.path.normcase(str(prod_target.resolve())))
        if inside_ok:
            return norm_cand == norm_prod or norm_cand.is_relative_to(norm_prod)
        return norm_cand == norm_prod
    except Exception:
        return True


def _ensure_session_fallback_env() -> Path:
    global _SESSION_ISOLATION_ROOT
    if _SESSION_ISOLATION_ROOT is None:
        _SESSION_ISOLATION_ROOT = Path(tempfile.mkdtemp(prefix="oceanx_pytest_iso_"))
    prod_db, prod_art = get_production_storage_paths()
    if _is_prod_db_or_art(os.environ.get("OCEANX_DB_PATH"), prod_db, inside_ok=False):
        os.environ["OCEANX_DB_PATH"] = str(_SESSION_ISOLATION_ROOT / "session_oceanx.db")
    if _is_prod_db_or_art(os.environ.get("OCEANX_ARTIFACT_DIR"), prod_art, inside_ok=True):
        os.environ["OCEANX_ARTIFACT_DIR"] = str(_SESSION_ISOLATION_ROOT / "session_artifacts")
    return _SESSION_ISOLATION_ROOT


_ensure_session_fallback_env()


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
