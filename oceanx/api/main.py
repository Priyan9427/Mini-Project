"""
OceanX FastAPI Application Factory and Root Gateway.
Hardened with Security Headers, Multi-Tenant Authentication, and Error Sanitization.
"""

from contextlib import asynccontextmanager
import logging
import os
from typing import AsyncGenerator
import uuid
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from oceanx._version import __version__
from oceanx.api.routes import admin, dataset, evidence, experiments, export, health, investigations, metrics, representations, results, sources, websocket_progress
from oceanx.api.security import auth as auth_sec
from oceanx.api.security.rate_limit import (
    build_default_limiters,
    client_identity,
    is_expensive_request,
)
from oceanx.oceanx_engine.config.settings import (
    get_frontend_dist_dir,
    validate_runtime_environment,
)
from oceanx.oceanx_engine.orchestration.persistence import (
    MigrationValidationError,
    SchemaMigrationRequiredError,
)

def _resolve_log_level() -> int:
    """
    Resolve the root log level from the ``OCEANX_LOG_LEVEL`` environment variable.

    Accepts any ``logging`` level name (DEBUG, INFO, WARNING, ERROR, CRITICAL) or a
    numeric value.  Defaults to INFO.  An unrecognised value logs a warning and falls
    back to INFO so a misconfigured variable never silences the application.
    """
    raw = os.environ.get("OCEANX_LOG_LEVEL", "INFO").strip().upper()
    level = logging.getLevelName(raw)
    if not isinstance(level, int):
        # Fallback when the name is unrecognised
        level = logging.INFO
    return level


logging.basicConfig(
    level=_resolve_log_level(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("oceanx.api")


def _is_production_environment() -> bool:
    """Return True when the deployment explicitly declares a production environment."""
    return os.environ.get("OCEANX_ENV", "").strip().lower() in ("production", "prod")


def _validate_production_configuration() -> None:
    """
    Reject unsafe development configuration at startup.

    Only enforced when ``OCEANX_ENV`` explicitly declares production; local
    development and test runs are unaffected.
    """
    if not _is_production_environment():
        return

    if auth_sec.is_dev_mode_enabled():
        raise RuntimeError(
            "Refusing to start: OCEANX_DEV_MODE is enabled while OCEANX_ENV declares production. "
            "Development credentials and default admin tokens must never be active in production."
        )
    if not os.environ.get("OCEANX_ADMIN_TOKEN", "").strip():
        logger.warning(
            "OCEANX_ENV=production without OCEANX_ADMIN_TOKEN: administrative endpoints will fail closed."
        )
    if not os.environ.get("OCEANX_CORS_ORIGINS", "").strip():
        logger.warning(
            "OCEANX_ENV=production without OCEANX_CORS_ORIGINS: the local-development CORS "
            "allowlist is in use. Set OCEANX_CORS_ORIGINS to the public SPA origin(s)."
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager handling resource initialization, recovery, and cleanup."""
    import platform as _platform
    import sys as _sys
    env_name = os.environ.get("OCEANX_ENV", "development").strip().lower()
    logger.info(
        "OceanX V2 Scientific API starting up | version=%s | python=%s | platform=%s | env=%s",
        __version__,
        _sys.version.split()[0],
        _platform.system(),
        env_name,
    )
    _validate_production_configuration()
    paths = validate_runtime_environment()
    paths["data_dir"].mkdir(parents=True, exist_ok=True)
    paths["db_path"].parent.mkdir(parents=True, exist_ok=True)
    paths["artifact_dir"].mkdir(parents=True, exist_ok=True)
    paths["cache_dir"].mkdir(parents=True, exist_ok=True)

    with auth_sec._KEY_REGISTRY_LOCK:
        prior_keys_snapshot = dict(auth_sec._KEY_REGISTRY)
    auth_sec.initialize_auth_registry()

    created_here = experiments._shared_orchestration_service is None
    try:
        service = experiments.get_orchestration_service()
    except SchemaMigrationRequiredError as exc:
        logger.critical(
            "Startup blocked: pending database migration requires explicit operator action. %s",
            exc,
        )
        raise
    experiments._service_owned_by_lifespan = created_here
    app.state.orchestration_service = service

    try:
        integrity = service.db.verify_database_integrity()
        logger.info(
            "Database integrity verified: %s (foreign_key_violations=%s)",
            integrity["integrity_check"],
            integrity["foreign_key_violations"],
        )
    except MigrationValidationError as exc:
        logger.critical(
            "Startup blocked: database integrity is uncertain; refusing to serve. %s",
            exc,
        )
        raise

    try:
        recovery = service.recover_interrupted_experiments()
        if recovery.get("recovered_count", 0) > 0:
            logger.warning(f"Startup recovery marked {recovery['recovered_count']} stale experiment(s) FAILED.")
        if recovery.get("recovered_investigation_count", 0) > 0:
            logger.warning(
                f"Startup recovery reconciled {recovery['recovered_investigation_count']} stale controlled investigation(s)."
            )
    except Exception as exc:
        logger.critical(
            "Startup interrupted-job recovery failed; refusing to serve with uncertain state. %s",
            exc,
            exc_info=True,
        )
        raise

    # Startup self-check: log key configuration values
    cors_origins = _resolve_cors_origins()
    dev_mode = auth_sec.is_dev_mode_enabled()
    logger.info(
        "OceanX startup complete | db_path=%s | artifact_dir=%s | cors_origins_count=%d | dev_mode=%s",
        str(paths["db_path"]),
        str(paths["artifact_dir"]),
        len(cors_origins),
        dev_mode,
    )
    if dev_mode:
        logger.warning(
            "OCEANX_DEV_MODE is enabled — authentication is bypassed. "
            "Never deploy this configuration to production."
        )

    try:
        yield
    finally:
        logger.info("Shutting down OceanX V2 Scientific API cleanly...")
        if experiments._service_owned_by_lifespan:
            experiments.reset_orchestration_service()
        else:
            service.shutdown(wait=True)
        if prior_keys_snapshot is not None:
            with auth_sec._KEY_REGISTRY_LOCK:
                auth_sec._KEY_REGISTRY.clear()
                auth_sec._KEY_REGISTRY.update(prior_keys_snapshot)
        # Clear all in-memory TTL caches so no stale entries linger if the
        # process is reused (e.g. hot-reload) or forked after shutdown.
        try:
            from oceanx.api.cache import results_cache, power_cache, catalog_cache, health_cache
            results_cache.clear()
            power_cache.clear()
            catalog_cache.clear()
            health_cache.clear()
            logger.info("All in-memory caches cleared. Shutdown complete.")
        except Exception as _exc:  # pragma: no cover
            logger.warning("Cache cleanup during shutdown raised an error (non-fatal): %s", _exc)


def _resolve_cors_origins() -> list[str]:
    """
    Resolve the CORS allowlist.

    Defaults to the documented local-development origins so existing behaviour is
    unchanged. Production deployments that host the SPA on a different origin can
    set ``OCEANX_CORS_ORIGINS`` to a comma-separated list. Wildcards are rejected
    because credentialed CORS requests must never be opened to every origin.
    """
    default_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    raw = os.environ.get("OCEANX_CORS_ORIGINS", "").strip()
    if not raw:
        return default_origins
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if not origins:
        raise ValueError("OCEANX_CORS_ORIGINS must contain at least one origin when set.")
    if "*" in origins:
        raise ValueError(
            "OCEANX_CORS_ORIGINS must not contain '*' because credentialed CORS requests are enabled."
        )
    return origins


def create_app() -> FastAPI:
    """Construct, configure, and return the hardened FastAPI application instance."""
    expose_interactive_docs = auth_sec.is_dev_mode_enabled() or os.environ.get(
        "OCEANX_ENABLE_DOCS", ""
    ).strip().lower() in ("1", "true", "yes", "on")
    app = FastAPI(
        title="OceanX Research API",
        description=(
            "## OceanX: Representation-Aware SST Stability Testing Platform\n\n"
            "OceanX is a scientific platform for testing the stability of sea-surface temperature (SST) "
            "trend claims across multiple observational representations. It systematically evaluates "
            "whether a reported warming trend (+0.08074 °C/yr over the Bay of Bengal, 2021–2025) "
            "is robust to changes in temporal resolution, spatial resolution, and sampling density.\n\n"
            "### Dataset\n"
            "- **Source**: NOAA OISST v2.1 AVHRR-only Daily (gridded L4 satellite SST)\n"
            "- **Domain**: Bay of Bengal (5°N–15°N, 80°E–90°E)\n"
            "- **Period**: 2021-01-01 to 2025-12-31 (five years)\n\n"
            "### Representations\n"
            "Five canonical representations are evaluated per experiment:\n"
            "- **REP_0**: Baseline (daily, 0.25°)\n"
            "- **REP_1**: Temporal coarsening (weekly or monthly)\n"
            "- **REP_2**: Spatial coarsening (0.50° or 1.00°)\n"
            "- **REP_3**: Observational sampling density reduction\n"
            "- **REP_4**: Spatial subdomain\n\n"
            "### Scientific Status\n"
            "Overall: **INCONCLUSIVE** | Calibration: **CALIBRATION_NOT_ACCEPTED** | "
            "RSI: **PROVISIONAL** (0.5996, near design ceiling ~0.60)\n\n"
            "### Authentication\n"
            "Most endpoints require a valid `Authorization: Bearer <token>` header or `X-API-Key` header. "
            "Development mode (`OCEANX_DEV_MODE=1`) accepts any token. "
            "Role levels: `admin` > `researcher` > `auditor`.\n\n"
            "### Rate Limits\n"
            "General: 120 requests/minute. Expensive (experiment create/replay): 20 requests/minute. "
            "Exceeded requests receive HTTP 429 with `Retry-After` and `X-RateLimit-*` headers.\n\n"
            "### Request Tracing\n"
            "Every response carries `X-Request-ID`. Supply your own `X-Request-ID` header "
            "(alphanumeric + hyphens, max 64 chars) for end-to-end correlation."
        ),
        version=__version__,
        contact={
            "name": "OceanX Research Platform",
            "url": "https://github.com/oceanx-research/oceanx",
        },
        license_info={
            "name": "Research Use",
        },
        docs_url="/docs" if expose_interactive_docs else None,
        redoc_url="/redoc" if expose_interactive_docs else None,
        openapi_url="/openapi.json" if expose_interactive_docs else None,
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Health", "description": "Liveness and readiness probes, version metadata."},
            {"name": "Dataset", "description": "NOAA OISST v2.1 Bay of Bengal dataset metadata, coverage, and spatial grid."},
            {"name": "Representations", "description": "Representation catalog, capability matrix, multidimensional generation, and transformation provenance."},
            {"name": "Experiments", "description": "Create, monitor, cancel, and replay stability experiments across five representations."},
            {"name": "Results & Comparisons", "description": "Retrieve full scientific results, paired comparisons, RSI, attribution, and provenance."},
            {"name": "Export", "description": "Export experiments as JSON, CSV, or Markdown research packages."},
            {"name": "Multisource Evidence", "description": "ARGO float and RAMA mooring ingestion, source catalog, and compatibility evaluation."},
            {"name": "Evidence Configuration", "description": "Define, validate, and register immutable EvidenceConfigSpec objects for formal investigations."},
            {"name": "Controlled Investigations", "description": "Launch and monitor controlled multidimensional stability investigations with replay verification."},
            {"name": "Admin", "description": "Admin-only endpoints for cache management, cross-tenant experiment summary, and system runtime info."},
        ],
    )

    # Allowed CORS Origins (local-development defaults; override with OCEANX_CORS_ORIGINS)
    allowed_origins = _resolve_cors_origins()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD"],
        allow_headers=["Authorization", "Content-Type", "X-Tenant-ID", "X-API-Key"],
        expose_headers=[
            "Content-Disposition",
            "X-Request-ID",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Reset",
            "X-Total-Count",
            "Retry-After",
        ],
    )

    general_limiter, expensive_limiter = build_default_limiters()

    # Path-traversal rejection middleware.
    # Rejects any request whose decoded path contains '..' segments, preventing
    # path-traversal attacks where the SPA static fallback would otherwise serve
    # index.html with HTTP 200 for normalized traversal paths like /etc/passwd.
    @app.middleware("http")
    async def reject_path_traversal(request: Request, call_next):
        from urllib.parse import unquote
        decoded_path = unquote(request.url.path)
        if ".." in decoded_path.split("/"):
            from fastapi.responses import JSONResponse as _JR
            rid = getattr(request.state, "request_id", "")
            return _JR(
                status_code=400,
                content={"error": {"code": "BAD_REQUEST",
                                   "message": "Path traversal sequences are not permitted.",
                                   "request_id": rid}},
            )
        return await call_next(request)

    # X-Request-ID propagation middleware.
    # Accepts a client-supplied X-Request-ID and echoes it back, or generates a
    # fresh UUID when the header is absent.  The ID is attached to request.state
    # so downstream handlers can include it in log messages and response bodies.
    @app.middleware("http")
    async def propagate_request_id(request: Request, call_next):
        supplied = (request.headers.get("X-Request-ID") or "").strip()
        # Accept client-supplied IDs only when they look safe (alphanumeric + hyphens,
        # max 64 chars) to prevent header injection.
        import re as _re
        if supplied and _re.fullmatch(r"[A-Za-z0-9\-]{1,64}", supplied):
            request_id = supplied
        else:
            request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    # Request throttling middleware. Health checks stay unthrottled so liveness
    # probes cannot be locked out by a busy API.
    @app.middleware("http")
    async def enforce_rate_limits(request: Request, call_next):
        import math as _math, time as _time
        path = request.url.path
        if (
            request.method.upper() == "OPTIONS"
            or not path.startswith("/api/")
            or path == "/api/v1/health"
        ):
            return await call_next(request)

        key = client_identity(request.client.host if request.client else None)
        expensive = is_expensive_request(request.method, path)
        limiter = expensive_limiter if expensive else general_limiter
        decision = limiter.check(key)
        # Compute the Unix epoch at which the current window expires so callers
        # can schedule retries without polling.
        reset_epoch = str(int(_math.ceil(_time.time() + limiter.window_seconds)))
        if not decision.allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "Rate limit exceeded. Retry after the indicated delay.",
                        "request_id": request.headers.get("x-request-id"),
                        "field": "scope:" + ("expensive" if expensive else "general"),
                    }
                },
                headers={
                    "Retry-After": str(decision.retry_after_seconds),
                    "X-RateLimit-Limit": str(limiter.max_requests),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": reset_epoch,
                },
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limiter.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
        response.headers["X-RateLimit-Reset"] = reset_epoch
        return response

    # Security Headers Middleware
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "no-referrer"
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        if is_https or request.url.path.startswith("/api/"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self' blob:; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        return response

    # Metrics counter middleware — increments module-level counters in metrics_store.
    # Registered after the security-headers middleware so every request (including
    # OPTIONS pre-flights and health checks) is counted.
    from oceanx.api import metrics_store as _metrics_store

    @app.middleware("http")
    async def collect_metrics(request: Request, call_next):
        _metrics_store.inc_request()
        response = await call_next(request)
        if 400 <= response.status_code < 500:
            _metrics_store.inc_4xx()
        elif response.status_code >= 500:
            _metrics_store.inc_5xx()
        return response

    # Global Exception Handlers
    # ------------------------------------------------------------------
    # Helper: map HTTP status code → machine-readable error code string
    # ------------------------------------------------------------------
    def _status_to_code(http_status: int) -> str:
        return {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
            500: "INTERNAL_ERROR",
            503: "SERVICE_UNAVAILABLE",
        }.get(http_status, f"HTTP_{http_status}")

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        """Convert FastAPI / Starlette HTTPException to canonical error envelope."""
        request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": _status_to_code(exc.status_code),
                    "message": str(exc.detail),
                    "request_id": request_id,
                }
            },
            headers=getattr(exc, "headers", None) or {},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Convert Pydantic / FastAPI request validation errors to canonical error envelope."""
        request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        errors = exc.errors()
        first = errors[0] if errors else {}
        field_path = ".".join(str(x) for x in first.get("loc", [])) if first else None
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": first.get("msg", "Validation failed"),
                    "request_id": request_id,
                    "field": field_path,
                }
            },
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        msg = str(exc)
        if "MultisourceSecurityError" in type(exc).__name__ or "outside allowed roots" in msg.lower():
            msg = "Requested source resource or path is outside authorized bounds."
        request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": msg,
                    "request_id": request_id,
                },
            },
        )

    @app.exception_handler(KeyError)
    async def key_error_handler(request: Request, exc: KeyError):
        msg = str(exc).strip("'")
        request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "error": {
                    "code": "NOT_FOUND",
                    "message": msg,
                    "request_id": request_id,
                },
            },
        )

    @app.exception_handler(PermissionError)
    async def permission_error_handler(request: Request, exc: PermissionError):
        request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "error": {
                    "code": "FORBIDDEN",
                    "message": "Access denied.",
                    "request_id": request_id,
                },
            },
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        # Prefer the propagated X-Request-ID so server logs and client logs share
        # the same identifier. Fall back to a fresh short ID when not set.
        correlation_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
        logger.error(
            "Unhandled internal server error [request_id=%s]: %s",
            correlation_id,
            exc,
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An internal server error occurred. Please contact the system administrator.",
                    "request_id": correlation_id,
                },
            },
        )

    # Include Versioned API Routers
    api_v1_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_v1_prefix)
    app.include_router(metrics.router, prefix=api_v1_prefix)
    app.include_router(dataset.router, prefix=api_v1_prefix)
    app.include_router(representations.router, prefix=api_v1_prefix)
    app.include_router(experiments.router, prefix=api_v1_prefix)
    app.include_router(results.router, prefix=api_v1_prefix)
    app.include_router(export.router, prefix=api_v1_prefix)
    app.include_router(sources.router, prefix=api_v1_prefix)
    app.include_router(evidence.router, prefix=api_v1_prefix)
    app.include_router(investigations.router, prefix=api_v1_prefix)
    app.include_router(websocket_progress.router, prefix=api_v1_prefix)
    app.include_router(admin.router, prefix=api_v1_prefix)

    # Optional Static Frontend Mounting resolved through install-safe resource discovery
    frontend_dist = get_frontend_dist_dir()
    if frontend_dist is not None:
        class _SPAStaticFiles(StaticFiles):
            async def get_response(self, path: str, scope):
                norm_path = path.replace("\\", "/").lstrip("/")
                scope_path = str(scope.get("path") or "")
                is_api_route = scope_path == "/api" or scope_path.startswith("/api/") or norm_path == "api" or norm_path.startswith("api/")
                if is_api_route:
                    from starlette.exceptions import HTTPException as StarletteHTTPException
                    raise StarletteHTTPException(status_code=404)
                try:
                    return await super().get_response(path, scope)
                except Exception as exc:
                    if getattr(exc, "status_code", None) == 404 and not is_api_route:
                        return await super().get_response("index.html", scope)
                    raise

        app.mount("/", _SPAStaticFiles(directory=str(frontend_dist), html=True), name="frontend")
        logger.info(f"Mounted static frontend from {frontend_dist}")

    return app


# Module-level instance for uvicorn runner
app = create_app()
