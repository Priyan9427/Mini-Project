# ==============================================================================
# Multi-Stage Dockerfile for OceanX Scientific Research Platform
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build React/Vite Research Interface (Node >= 22.12 required by Vite 8)
# ------------------------------------------------------------------------------
FROM node:22-alpine3.21 AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ------------------------------------------------------------------------------
# Stage 2: Production Python 3.13 Scientific Runtime (Non-Root)
# ------------------------------------------------------------------------------
FROM python:3.13-slim-bookworm AS runner

WORKDIR /app

# Create dedicated unprivileged system user and group
RUN groupadd --system --gid 10001 oceanx \
    && useradd --system --uid 10001 --gid oceanx --home-dir /app --shell /usr/sbin/nologin oceanx

# System dependencies for scientific geospatial NetCDF / HDF5 processing and healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libnetcdf-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install the reproducible, pinned production dependency set, then the package itself.
COPY --chown=oceanx:oceanx pyproject.toml README.md requirements.txt ./
COPY --chown=oceanx:oceanx oceanx/ ./oceanx/
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
    && pip install --no-cache-dir --no-deps -e .

# Copy ancillary spatial masks and compiled frontend distribution (no tests/, dev DBs, or caches)
COPY --chown=oceanx:oceanx data/ancillary/ ./data/ancillary/
COPY --from=frontend-builder --chown=oceanx:oceanx /app/frontend/dist ./frontend/dist

# Ensure persistence, cache, multisource, and durable backup directories exist with non-root ownership
RUN mkdir -p /app/data/artifacts /app/data/cache /app/data/sources /app/data/backups \
    && chown -R oceanx:oceanx /app

# Runtime environment configuration. Production defaults:
# - migration policy `manual` (startup never rewrites an existing database)
# - backups inside the persistent /app/data volume
ENV PYTHONUNBUFFERED=1 \
    OCEANX_HOST=0.0.0.0 \
    OCEANX_PORT=8000 \
    OCEANX_ENV=production \
    OCEANX_DB_MIGRATION_POLICY=manual \
    OCEANX_MIGRATION_BACKUP_DIR=/app/data/backups \
    OCEANX_DATA_DIR=/app/data \
    OCEANX_DB_PATH=/app/data/oceanx_experiments.db \
    OCEANX_ARTIFACT_DIR=/app/data/artifacts \
    OCEANX_CACHE_DIR=/app/data/cache \
    OCEANX_SOURCES_DIR=/app/data/sources

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

VOLUME ["/app/data"]

USER oceanx

CMD ["uvicorn", "oceanx.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
