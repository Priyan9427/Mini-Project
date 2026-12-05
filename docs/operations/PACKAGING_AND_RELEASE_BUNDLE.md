# Packaging and Release Bundle Instructions

OceanX has two distribution artifacts. Neither is published by this repository's
tooling.

| Artifact | Contents | Produced by |
|---|---|---|
| Python wheel (`oceanx-0.5.0-py3-none-any.whl`) | `oceanx` package, `oceanx-migrate` entry point, NOAA land-sea mask, compiled SPA (when built before packaging) | `python -m pip wheel` |
| Deployment bundle | wheel + SPA + Docker/compose + pinned requirements + operations docs, with a SHA-256 manifest | `python scripts/build_release_bundle.py` |

---

## 1. Package resource strategy

The Python package must not depend on the process working directory.

| Asset | Declared as | Runtime resolution |
|---|---|---|
| `data/ancillary/lsmask.oisst.nc` (4.0 MB, required) | `[tool.setuptools.data-files]` → `share/oceanx/data/ancillary` | `OCEANX_MASK_PATH` → `<data_dir>/ancillary` → repository `data/ancillary` → `<sys.prefix>/share/oceanx/data/ancillary` → clear `FileNotFoundError` |
| `frontend/dist/` (compiled SPA, ~0.4 MB gzip + lazy chunks) | `[tool.setuptools.data-files]` → `share/oceanx/frontend/dist` | `OCEANX_FRONTEND_DIST` → repository `frontend/dist` → `<sys.prefix>/share/oceanx/frontend/dist` |

The wheel therefore ships the scientific mask (small, versioned, required) and
the SPA **if** `frontend/dist` exists at build time. If the SPA is built
separately, the deployment bundle and Docker image copy it alongside the
installed package; the application still resolves it through the same helper.

`load_official_noaa_land_sea_mask()` raises a `FileNotFoundError` that names the
path it tried, so a missing mask is diagnosed immediately rather than producing a
subtly wrong grid.

---

## 2. Build the wheel

The build must not reach the network in restricted environments.

```bash
# From the repository root.
python -m pip wheel . --no-deps --no-build-isolation -w dist/wheels
```

`--no-build-isolation` requires `setuptools` in the build interpreter. If it is
absent there, either:

- run the build with an interpreter that has `setuptools`, or
- allow build isolation with `--no-deps -w dist/wheels` (downloads build
  requirements — requires network and approval).

Verify:

```bash
python - <<'PY'
import zipfile, glob
wheel = sorted(glob.glob("dist/wheels/oceanx-*.whl"))[-1]
names = zipfile.ZipFile(wheel).namelist()
assert any(n.endswith("share/oceanx/data/ancillary/lsmask.oisst.nc") for n in names)
assert any(n.endswith("oceanx_engine/orchestration/migrate.py") for n in names)
print(wheel, len(names), "entries")
PY
```

Installed resource lookup is exercised by `tests/packaging/test_distribution_assets.py`.
Point `OCEANX_TEST_WHEEL` at a prebuilt wheel to avoid a second build:

```bash
OCEANX_TEST_WHEEL=dist/wheels/oceanx-0.5.0-py3-none-any.whl \
  python -m pytest tests/packaging -q
```

---

## 3. Build the release bundle

```bash
# Plan only (writes nothing):
python scripts/build_release_bundle.py --output build/release-0.5.0 --dry-run

# Build (uses an existing wheel to avoid a second build):
python scripts/build_release_bundle.py \
  --output build/release-0.5.0 \
  --wheel dist/wheels/oceanx-0.5.0-py3-none-any.whl
```

The bundle contains:

- `wheels/oceanx-0.5.0-py3-none-any.whl`
- `Dockerfile`, `docker-compose.yml`, `.dockerignore`
- `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `requirements.lock`
- `data/ancillary/`, `frontend/dist/`, `docs/operations/`
- `release-manifest.json` with size and SHA-256 for every file

The script never publishes, uploads, deploys, or mutates the source tree.

---

## 4. Docker

The image installs `requirements.txt` (exact pins) and then the package with
`--no-deps -e .`, copies the built SPA, and pre-creates
`/app/data/{artifacts,cache,sources,backups}` owned by the unprivileged
`oceanx` user (uid/gid 10001).

```bash
docker compose build
docker compose run --rm oceanx oceanx-migrate --dry-run --json
docker compose up -d
```

TLS is **not** terminated by the container; see
`docs/operations/PRODUCTION_DEPLOYMENT_GUIDE.md`.
