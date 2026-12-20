"""
Configuration and settings for OceanX V2 scientific engine.
"""

import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, field_validator

from oceanx._version import __version__

_REPO_ROOT = Path(__file__).resolve().parents[3]


def get_production_storage_paths() -> Tuple[Path, Path]:
    """Return canonical resolved production DB path and artifact directory."""
    return (
        (_REPO_ROOT / "data" / "oceanx_experiments.db").resolve(),
        (_REPO_ROOT / "data" / "artifacts").resolve(),
    )


def is_test_isolation_enforced() -> bool:
    """Return True when running under pytest or explicit test-isolation enforcement."""
    if "PYTEST_CURRENT_TEST" in os.environ:
        return True
    return os.environ.get("OCEANX_ENFORCE_TEST_ISOLATION", "").strip().lower() in ("1", "true", "yes", "on")


def _norm_resolved_path(path: Path) -> Path:
    return Path(os.path.normcase(str(Path(path).resolve())))


def assert_test_paths_isolated(db_path: Path, artifact_dir: Path, read_only: bool = False) -> None:
    """Fail closed if test execution attempts to open production database or artifact paths."""
    if not is_test_isolation_enforced():
        return

    prod_db, prod_art = get_production_storage_paths()
    prod_sources_db = (_REPO_ROOT / "data" / "sources" / "multisource_catalog.db").resolve()
    prod_sources_records = (_REPO_ROOT / "data" / "sources" / "records").resolve()
    norm_db = _norm_resolved_path(db_path)
    norm_art = _norm_resolved_path(artifact_dir)
    norm_prod_db = _norm_resolved_path(prod_db)
    norm_legacy_db = _norm_resolved_path(_REPO_ROOT / "oceanx.db")
    norm_prod_art = _norm_resolved_path(prod_art)
    norm_prod_sources_db = _norm_resolved_path(prod_sources_db)
    norm_prod_sources_records = _norm_resolved_path(prod_sources_records)

    if norm_db in (norm_prod_db, norm_legacy_db):
        raise RuntimeError(
            f"Fail-closed test isolation violation: resolved db_path '{Path(db_path).resolve()}' "
            f"targets the production research database '{prod_db}'. "
            "Tests must use an isolated temporary OCEANX_DB_PATH or explicit tmp_path."
        )
    if norm_art == norm_prod_art or norm_art.is_relative_to(norm_prod_art):
        raise RuntimeError(
            f"Fail-closed test isolation violation: resolved artifact_dir '{Path(artifact_dir).resolve()}' "
            f"targets the production artifact directory '{prod_art}'. "
            "Tests must use an isolated temporary OCEANX_ARTIFACT_DIR or explicit tmp_path."
        )
    if not read_only:
        if norm_db == norm_prod_sources_db:
            raise RuntimeError(
                f"Fail-closed test isolation violation: writable multisource db_path '{Path(db_path).resolve()}' "
                f"targets production '{prod_sources_db}'. Use isolated OCEANX_DATA_DIR/OCEANX_SOURCES_DIR or tmp_path."
            )
        if norm_art == norm_prod_sources_records or norm_art.is_relative_to(norm_prod_sources_records):
            raise RuntimeError(
                f"Fail-closed test isolation violation: writable multisource records_dir '{Path(artifact_dir).resolve()}' "
                f"targets production '{prod_sources_records}'."
            )


def assert_sources_cache_isolated(cache_dir: Path) -> None:
    """Fail closed if writable multisource file cache targets production data/sources under test isolation."""
    if not is_test_isolation_enforced():
        return
    prod_sources_dir = (_REPO_ROOT / "data" / "sources").resolve()
    norm_cache = _norm_resolved_path(cache_dir)
    norm_prod_sources = _norm_resolved_path(prod_sources_dir)
    if norm_cache == norm_prod_sources or norm_cache.is_relative_to(norm_prod_sources):
        raise RuntimeError(
            f"Fail-closed test isolation violation: writable multisource cache_dir '{Path(cache_dir).resolve()}' "
            f"targets production '{prod_sources_dir}'. Use isolated OCEANX_DATA_DIR/OCEANX_SOURCES_DIR or explicit cache_dir in tmp_path."
        )


def _validated_env_path(env_var: str) -> Optional[Path]:
    """Read and validate an optional filesystem path from environment variables."""
    if env_var not in os.environ:
        return None
    raw = os.environ[env_var].strip()
    if not raw or "\x00" in raw:
        raise ValueError(f"Environment variable '{env_var}' must be a non-empty valid path when set.")
    return Path(raw)


def get_data_dir() -> Path:
    """Return authoritative OceanX data root directory (`OCEANX_DATA_DIR`, default `data`)."""
    return _validated_env_path("OCEANX_DATA_DIR") or Path("data")


def get_sources_dir() -> Path:
    """Return multisource evidence directory (`OCEANX_SOURCES_DIR` or `<data_dir>/sources`)."""
    explicit = _validated_env_path("OCEANX_SOURCES_DIR")
    if explicit is not None:
        return explicit
    return get_data_dir() / "sources"


def resolve_sources_dir(
    sources_dir: Optional[Path] = None,
    data_dir: Optional[Path] = None,
) -> Path:
    """Resolve multisource directory: explicit `sources_dir` -> `OCEANX_SOURCES_DIR` -> `data_dir / 'sources'` -> `get_sources_dir()`."""
    if sources_dir is not None:
        return Path(sources_dir)
    explicit = _validated_env_path("OCEANX_SOURCES_DIR")
    if explicit is not None:
        return explicit
    if data_dir is not None:
        return Path(data_dir) / "sources"
    return get_sources_dir()


def get_cache_dir() -> Path:
    """Return authoritative NetCDF cache directory (`OCEANX_CACHE_DIR` or `<data_dir>/cache`)."""
    explicit = _validated_env_path("OCEANX_CACHE_DIR")
    if explicit is not None:
        return explicit
    return get_data_dir() / "cache"


def get_db_path() -> Path:
    """Return authoritative SQLite database path (`OCEANX_DB_PATH` or `<data_dir>/oceanx_experiments.db`)."""
    explicit = _validated_env_path("OCEANX_DB_PATH")
    if explicit is not None:
        return explicit
    return get_data_dir() / "oceanx_experiments.db"


def get_artifact_dir() -> Path:
    """Return authoritative artifact directory (`OCEANX_ARTIFACT_DIR` or `<data_dir>/artifacts`)."""
    explicit = _validated_env_path("OCEANX_ARTIFACT_DIR")
    if explicit is not None:
        return explicit
    return get_data_dir() / "artifacts"


def get_legacy_artifact_roots() -> Tuple[Path, ...]:
    """Return explicitly configured legacy artifact roots for path compatibility.

    ``OCEANX_LEGACY_ARTIFACT_ROOTS`` is a semicolon-separated list of roots recorded
    by older checkouts or deployments. Stored absolute paths beneath a listed root
    are deterministically mapped to the configured artifact root. Tenant and
    experiment identity is always re-validated after mapping.

    The separator is always ``;`` (not ``os.pathsep``) because this variable may
    contain Windows absolute paths (e.g. ``D:\\archive\\artifacts``) even when the
    current host is Linux — using ``:`` as the separator on Linux would split the
    Windows drive letter from the rest of the path.
    """
    raw = os.environ.get("OCEANX_LEGACY_ARTIFACT_ROOTS", "")
    if "\x00" in raw:
        raise ValueError("OCEANX_LEGACY_ARTIFACT_ROOTS contains a NUL character.")
    roots: list[Path] = []
    for part in raw.split(";"):
        cleaned = part.strip()
        if cleaned:
            roots.append(Path(cleaned))
    return tuple(roots)


def get_mask_path(data_dir: Optional[Path] = None) -> Path:
    """
    Return the NOAA land-sea mask path using install-safe resource discovery.

    Precedence: ``OCEANX_MASK_PATH`` → ``<data_dir>/ancillary/lsmask.oisst.nc`` →
    repository ``data/ancillary`` → installed ``share/oceanx/data/ancillary``.
    The returned path is never relative to an arbitrary current working directory
    once the repository or installed layout is found.

    Args:
        data_dir: Explicit data root to use in place of ``get_data_dir()``. When
            omitted, ``get_data_dir()`` (``OCEANX_DATA_DIR`` or ``data``) is used.
    """
    explicit = _validated_env_path("OCEANX_MASK_PATH")
    if explicit is not None:
        return explicit
    root = data_dir if data_dir is not None else get_data_dir()
    candidate = root / "ancillary" / "lsmask.oisst.nc"
    if candidate.exists() or "OCEANX_DATA_DIR" in os.environ:
        return candidate
    repo_candidate = _REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc"
    if repo_candidate.exists():
        return repo_candidate
    installed_candidate = (
        Path(sys.prefix) / "share" / "oceanx" / "data" / "ancillary" / "lsmask.oisst.nc"
    )
    if installed_candidate.exists():
        return installed_candidate
    return candidate


def get_frontend_dist_dir() -> Optional[Path]:
    """
    Locate the compiled SPA distribution without relying on the working directory.

    Precedence: ``OCEANX_FRONTEND_DIST`` → repository ``frontend/dist`` → installed
    ``share/oceanx/frontend/dist``. Returns ``None`` when no distribution with an
    ``index.html`` is present.
    """
    explicit = _validated_env_path("OCEANX_FRONTEND_DIST")
    candidates = [
        explicit,
        _REPO_ROOT / "frontend" / "dist",
        Path(sys.prefix) / "share" / "oceanx" / "frontend" / "dist",
    ]
    for candidate in candidates:
        if candidate is not None and (candidate / "index.html").is_file():
            return candidate
    return None


def validate_runtime_environment() -> Dict[str, Path]:
    """Validate and return all active runtime storage paths from environment configuration."""
    paths = {
        "data_dir": get_data_dir(),
        "cache_dir": get_cache_dir(),
        "db_path": get_db_path(),
        "artifact_dir": get_artifact_dir(),
    }
    assert_test_paths_isolated(paths["db_path"], paths["artifact_dir"])
    return paths


class BoundingBox(BaseModel):
    """Geographical bounding box definition."""
    lat_min: float = Field(default=5.0, description="Minimum latitude in degrees North")
    lat_max: float = Field(default=15.0, description="Maximum latitude in degrees North")
    lon_min: float = Field(default=80.0, description="Minimum longitude in degrees East")
    lon_max: float = Field(default=90.0, description="Maximum longitude in degrees East")

    def contains(self, lat: float, lon: float) -> bool:
        """Check if a coordinate point falls inside bounds."""
        return (self.lat_min <= lat <= self.lat_max) and (self.lon_min <= lon <= self.lon_max)


class StudyPeriod(BaseModel):
    """Temporal range for study period."""
    start_date: str = Field(default="2021-01-01", description="Study start date (YYYY-MM-DD)")
    end_date: str = Field(default="2025-12-31", description="Study end date (YYYY-MM-DD)")


class OceanXSettings(BaseModel):
    """Global configuration settings for OceanX scientific ingestion and processing."""

    # Suppress pydantic's false-positive warning about fields that begin with
    # "model_" (e.g. model_specification in AnalysisSpecificationInput).
    model_config = ConfigDict(protected_namespaces=())

    # Scientific Specification
    dataset_name: str = "NOAA Daily Optimum Interpolation SST (OISST) v2.1"
    dataset_version: str = "v02r01"
    product_type: str = "AVHRR-only"
    
    # Bay of Bengal frozen domain bounds
    bbox: BoundingBox = Field(default_factory=BoundingBox)
    
    # Frozen study period
    study_period: StudyPeriod = Field(default_factory=StudyPeriod)
    
    # Coordinate and variable specifications
    expected_spatial_res: float = 0.25
    expected_coords: Tuple[str, ...] = ("lat", "lon", "time")
    required_variables: Tuple[str, ...] = ("sst", "anom", "err", "ice")
    optional_variables: Tuple[str, ...] = ()
    
    # Official NOAA NCEI Endpoint
    base_url: str = "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr"
    
    # Local Storage and Cache Paths
    cache_dir: Path = Field(default=Path("data/cache"))
    
    # Network & Ingestion Parameters
    request_timeout: int = 45
    max_retries: int = 3
    retry_backoff_factor: float = 1.5
    user_agent: str = f"OceanX-V2/{__version__} (Oceanographic Stability Research)"
    allow_remote_downloads: bool = Field(default=True, description="Whether to allow remote HTTP downloads from NOAA NCEI")

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        """Reject obviously invalid endpoint URLs caught early at configuration time."""
        stripped = v.strip()
        if not (stripped.startswith("https://") or stripped.startswith("http://")):
            raise ValueError(
                f"base_url must start with 'https://' or 'http://', got: {stripped!r}. "
                "NOAA NCEI endpoints use HTTPS; check OCEANX_BASE_URL if you have overridden it."
            )
        return stripped


# Default singleton instance
settings = OceanXSettings()
