"""
Centralised application settings for the OceanX FastAPI layer.

All environment-variable reads for the API process are consolidated here.
Callers import the module-level ``settings`` singleton::

    from oceanx.api.config import settings

    if settings.dev_mode:
        ...

Storage-path settings (OCEANX_DB_PATH, OCEANX_DATA_DIR, OCEANX_CACHE_DIR,
OCEANX_ARTIFACT_DIR, OCEANX_SOURCES_DIR) are owned by the engine settings
module (``oceanx.oceanx_engine.config.settings``) and not duplicated here.
"""

import logging
import os
from dataclasses import dataclass, field
from typing import FrozenSet

logger = logging.getLogger(__name__)


def _bool_env(name: str, default: bool = False) -> bool:
    """Read an env var as a boolean; truthy values: 1, true, yes, on."""
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int) -> int:
    """Read an env var as a positive integer, falling back to *default*."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"Environment variable '{name}' must be an integer; got {raw!r}."
        ) from exc
    if value < 1:
        raise ValueError(
            f"Environment variable '{name}' must be >= 1; got {value}."
        )
    return value


def _float_env(name: str, default: float) -> float:
    """Read an env var as a float."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(
            f"Environment variable '{name}' must be a float; got {raw!r}."
        ) from exc


def _str_env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class ApiSettings:
    """
    Immutable settings snapshot for the OceanX API process.

    Loaded once from environment variables at import time and shared as a
    module-level singleton.  Using a frozen dataclass ensures settings cannot
    be mutated after startup.
    """

    # ------------------------------------------------------------------ #
    # Server / runtime                                                     #
    # ------------------------------------------------------------------ #
    log_level: str = field(
        default_factory=lambda: os.environ.get("OCEANX_LOG_LEVEL", "INFO").strip().upper()
    )
    """Logging verbosity.  Corresponds to Python ``logging`` level names."""

    env: str = field(
        default_factory=lambda: _str_env("OCEANX_ENV", "development").lower()
    )
    """Deployment environment name: ``development`` (default) or ``production``."""

    dev_mode: bool = field(
        default_factory=lambda: _bool_env("OCEANX_DEV_MODE")
    )
    """
    When ``True``, development-only API keys are accepted and interactive
    docs are always exposed.  Must never be enabled in production.
    """

    # ------------------------------------------------------------------ #
    # Security                                                             #
    # ------------------------------------------------------------------ #
    admin_token: str = field(
        default_factory=lambda: _str_env("OCEANX_ADMIN_TOKEN")
    )
    """
    Bearer token for administrative endpoints.  Empty string means no
    admin token is configured; administrative calls will fail closed.
    """

    cors_origins_raw: str = field(
        default_factory=lambda: _str_env("OCEANX_CORS_ORIGINS")
    )
    """
    Comma-separated list of allowed CORS origins (raw string from env).
    Empty means only the local-development default allow-list is active.
    """

    api_keys_env: str = field(
        default_factory=lambda: _str_env("OCEANX_API_KEYS")
    )
    """
    JSON blob of API key definitions (populated by ``OCEANX_API_KEYS`` env var).
    Intentionally kept as a raw string here — parsing is done by
    ``oceanx.api.security.auth``.
    """

    # ------------------------------------------------------------------ #
    # Rate limiting                                                        #
    # ------------------------------------------------------------------ #
    rate_limit_per_minute: int = field(
        default_factory=lambda: _int_env("OCEANX_RATE_LIMIT_PER_MINUTE", 600)
    )
    """Maximum general requests per minute per client IP."""

    rate_limit_expensive_per_minute: int = field(
        default_factory=lambda: _int_env("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", 30)
    )
    """Maximum compute-intensive requests per minute per client IP."""

    # ------------------------------------------------------------------ #
    # Analysis defaults (scientific constants, never override governance)  #
    # ------------------------------------------------------------------ #
    default_prot_threshold: float = field(
        default_factory=lambda: _float_env("OCEANX_PROT_THRESHOLD", 0.010)
    )
    """
    Default PROT threshold (±°C/yr).  Source: SDR-011.  Exploratory margin only.
    """

    default_bootstrap_b: int = field(
        default_factory=lambda: _int_env("OCEANX_BOOTSTRAP_B", 200)
    )
    """Default number of bootstrap replications."""

    def __post_init__(self) -> None:
        """Validate settings at construction time; raise on hard errors."""
        valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.log_level not in valid_log_levels:
            logger.warning(
                "Unrecognised OCEANX_LOG_LEVEL %r — falling back to INFO. "
                "Valid values: %s",
                self.log_level,
                ", ".join(sorted(valid_log_levels)),
            )
            # Frozen dataclass: bypass immutability to fix the value safely.
            object.__setattr__(self, "log_level", "INFO")

        if self.rate_limit_per_minute < 1:
            raise ValueError("OCEANX_RATE_LIMIT_PER_MINUTE must be >= 1.")
        if self.rate_limit_expensive_per_minute < 1:
            raise ValueError("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE must be >= 1.")
        if self.default_prot_threshold <= 0:
            raise ValueError("OCEANX_PROT_THRESHOLD must be > 0.")
        if self.default_bootstrap_b < 1:
            raise ValueError("OCEANX_BOOTSTRAP_B must be >= 1.")

    @property
    def is_production(self) -> bool:
        """Return ``True`` when the deployment declares a production environment."""
        return self.env in ("production", "prod")

    @property
    def cors_origins(self) -> tuple[str, ...]:
        """Return parsed, stripped CORS origins (empty tuple if unset)."""
        if not self.cors_origins_raw:
            return ()
        return tuple(o.strip() for o in self.cors_origins_raw.split(",") if o.strip())

    def public_config(self) -> dict:
        """
        Return a dict of non-sensitive settings safe to expose in API responses.

        Intentionally excludes secrets (admin_token, api_keys_env) and
        per-deployment values (env, cors_origins_raw).
        """
        return {
            "dev_mode": self.dev_mode,
            "default_prot_threshold": self.default_prot_threshold,
            "default_bootstrap_b": self.default_bootstrap_b,
            "rate_limit_per_minute": self.rate_limit_per_minute,
            "rate_limit_expensive_per_minute": self.rate_limit_expensive_per_minute,
        }


# ---------------------------------------------------------------------------
# Module-level singleton — the only instance used throughout the API process.
# ---------------------------------------------------------------------------
settings = ApiSettings()
