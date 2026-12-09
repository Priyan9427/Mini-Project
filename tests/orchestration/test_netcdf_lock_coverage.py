"""Regression guard: every native NetCDF/HDF5 call must hold NETCDF_IO_LOCK.

libnetcdf/libhdf5 are not thread-safe. OceanX runs representation experiments
in a ThreadPoolExecutor (investigation_engine), background orchestration
threads, and FastAPI worker threads, so any unlocked xr.open_dataset(),
netCDF4.Dataset(), or Dataset.to_netcdf() can race another thread's native I/O
and corrupt state or segfault the process (observed as exit 139 in CI before
the multi-year ingestion fix).

This module enforces two things:

1. Static: every native NetCDF call in ``oceanx/`` and ``scripts/`` is lexically
   inside ``with NETCDF_IO_LOCK`` (the single process-wide lock), apart from an
   explicit allowlist whose callers are verified to hold the lock.
2. Behavioral: representative call paths really hold the lock at call time.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterator, List, Set, Tuple

import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK

REPO_ROOT = Path(__file__).resolve().parents[2]
SCANNED_DIRS = ("oceanx", "scripts")
LOCK_NAME = "NETCDF_IO_LOCK"

# (relative path, enclosing function) pairs whose native call is not lexically
# inside the lock but whose every caller holds it. Keep this list minimal and
# justify each entry.
ALLOWLIST: Set[Tuple[str, str]] = {
    # Nested helper; both call sites in assemble_dataset_from_cache are inside
    # ``with NETCDF_IO_LOCK`` and the returned handle is closed under the lock.
    ("oceanx/oceanx_engine/ingestion/dataset_assembly.py", "_verify_and_open"),
}

_XR_OPENERS = {"open_dataset", "open_mfdataset", "load_dataset", "open_dataarray"}


def _is_native_netcdf_call(node: ast.Call) -> bool:
    func = node.func
    if not isinstance(func, ast.Attribute):
        return False
    receiver = func.value
    if func.attr in _XR_OPENERS:
        return isinstance(receiver, ast.Name) and receiver.id in {"xr", "xarray"}
    if func.attr == "Dataset":
        return isinstance(receiver, ast.Name) and receiver.id == "netCDF4"
    if func.attr == "to_netcdf":
        return True
    return False


def _with_holds_lock(node: ast.AST) -> bool:
    if not isinstance(node, (ast.With, ast.AsyncWith)):
        return False
    for item in node.items:
        expr = item.context_expr
        if isinstance(expr, ast.Name) and expr.id == LOCK_NAME:
            return True
        if isinstance(expr, ast.Attribute) and expr.attr == LOCK_NAME:
            return True
    return False


def _iter_unlocked_calls(tree: ast.AST) -> Iterator[Tuple[ast.Call, str]]:
    """Yield (call, enclosing function name) for native calls outside the lock."""

    def visit(node: ast.AST, locked: bool, func_name: str) -> Iterator[Tuple[ast.Call, str]]:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # A function body runs when called, not where it is defined, so the
            # lexical lock state of the definition site does not carry over.
            for child in node.body:
                yield from visit(child, False, node.name)
            return
        if isinstance(node, ast.Lambda):
            yield from visit(node.body, False, f"{func_name}.<lambda>")
            return
        if _with_holds_lock(node):
            for item in node.items:  # type: ignore[attr-defined]
                yield from visit(item.context_expr, True, func_name)
                if item.optional_vars is not None:
                    yield from visit(item.optional_vars, True, func_name)
            for child in node.body:  # type: ignore[attr-defined]
                yield from visit(child, True, func_name)
            return
        if isinstance(node, ast.Call) and _is_native_netcdf_call(node) and not locked:
            yield node, func_name
        for child in ast.iter_child_nodes(node):
            yield from visit(child, locked, func_name)

    yield from visit(tree, False, "<module>")


def _scanned_files() -> List[Path]:
    files: List[Path] = []
    for d in SCANNED_DIRS:
        files.extend(sorted((REPO_ROOT / d).rglob("*.py")))
    return files


def test_every_native_netcdf_call_holds_the_shared_lock():
    violations: List[str] = []
    for path in _scanned_files():
        rel = path.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for call, func_name in _iter_unlocked_calls(tree):
            if (rel, func_name) in ALLOWLIST:
                continue
            violations.append(f"{rel}:{call.lineno} in {func_name}()")
    assert not violations, (
        "Native NetCDF I/O outside `with NETCDF_IO_LOCK` (not thread-safe):\n  "
        + "\n  ".join(violations)
    )


def test_guard_detects_unlocked_and_accepts_locked_calls():
    """Self-test so the guard cannot silently pass by matching nothing."""
    src = (
        "import xarray as xr, netCDF4\n"
        "def bad(p, ds):\n"
        "    xr.open_dataset(p)\n"
        "    netCDF4.Dataset(p)\n"
        "    ds.to_netcdf(p)\n"
        "    f = lambda q: ds.to_netcdf(q)\n"
        "def good(p, ds):\n"
        "    with NETCDF_IO_LOCK, xr.open_dataset(p) as d:\n"
        "        d.to_netcdf(p)\n"
        "    with NETCDF_IO_LOCK:\n"
        "        netCDF4.Dataset(p)\n"
        "        def inner():\n"
        "            xr.open_dataset(p)\n"
    )
    found = [(c.lineno, f) for c, f in _iter_unlocked_calls(ast.parse(src))]
    assert found == [
        (3, "bad"),
        (4, "bad"),
        (5, "bad"),
        (6, "bad.<lambda>"),
        (13, "inner"),
    ]


def test_allowlisted_helpers_are_only_called_under_the_lock():
    for rel, func_name in ALLOWLIST:
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        calls = [
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == func_name
        ]
        assert calls, f"allowlisted helper {func_name} in {rel} is never called; remove it"

        locked_calls: Set[int] = set()
        for node in ast.walk(tree):
            if _with_holds_lock(node):
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Call) and inner in calls:
                        locked_calls.add(id(inner))
        unlocked = [c.lineno for c in calls if id(c) not in locked_calls]
        assert not unlocked, f"{rel}: {func_name}() called outside NETCDF_IO_LOCK at lines {unlocked}"


def test_load_oisst_days_holds_lock_while_reading(tmp_path: Path, monkeypatch):
    from oceanx.oceanx_engine.multisource import experiment as exp_mod

    ds = xr.Dataset(
        {"sst": (("lat", "lon"), np.full((2, 2), 28.5))},
        coords={"lat": [10.0, 10.25], "lon": [85.0, 85.25]},
    )
    ds["sst"].attrs["units"] = "degC"
    with NETCDF_IO_LOCK:
        ds.to_netcdf(tmp_path / "oisst_bob_20240101.nc")

    real_open = xr.open_dataset
    observed: List[bool] = []

    def asserting_open(*args, **kwargs):
        observed.append(NETCDF_IO_LOCK._is_owned())
        return real_open(*args, **kwargs)

    monkeypatch.setattr(xr, "open_dataset", asserting_open)

    grids = exp_mod.load_oisst_days(tmp_path, ["2024-01-01"])

    assert observed == [True], "load_oisst_days opened NetCDF without NETCDF_IO_LOCK"
    assert grids["2024-01-01"].sst.shape == (2, 2)
    assert grids["2024-01-01"].units == "degC"


def test_cache_open_dataset_returns_fully_loaded_data(tmp_path: Path):
    """A lazily file-backed dataset would perform native HDF5 reads later,
    outside the lock (e.g. ``.values`` / ``.load()`` in callers). The cache must
    materialize data while holding the lock and release the file handle."""
    from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
    from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset

    cache = NetCDFCache(cache_dir=tmp_path / "cache")
    key = "oisst_lazy_probe.nc"
    original = create_synthetic_oisst_dataset(num_days=2)
    cache.atomic_save_dataset(key, original)

    loaded = cache.open_dataset(key, verify_checksum=True)
    try:
        for name, var in loaded.variables.items():
            assert var._in_memory, f"variable {name!r} is still lazily backed by the NetCDF file"
        assert "sst" in loaded.data_vars
        np.testing.assert_allclose(
            loaded["sst"].values, original["sst"].values, rtol=0, atol=0.01, equal_nan=True
        )
        # CF encoding must survive eager loading; oisst.py re-uses it when
        # writing the Bay of Bengal subset.
        assert loaded["sst"].encoding.get("dtype") is not None
    finally:
        loaded.close()


@pytest.mark.parametrize(
    "module_path",
    [
        "oceanx.oceanx_engine.ingestion.argo",
        "oceanx.oceanx_engine.ingestion.rama",
        "oceanx.oceanx_engine.orchestration.runner",
        "oceanx.api.services.multisource_service",
    ],
)
def test_production_modules_import_the_shared_lock(module_path: str):
    """No module may define a private lock that bypasses the process-wide one."""
    import importlib

    mod = importlib.import_module(module_path)
    assert getattr(mod, LOCK_NAME) is NETCDF_IO_LOCK
