"""Regression tests for DEF-008: OCEANX_SOURCES_DIR isolation across store, ingestors, service, and routes."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.routes import sources as src_routes
from oceanx.api.services.multisource_service import MultisourceService
from oceanx.oceanx_engine.config.settings import resolve_sources_dir
from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.orchestration.multisource_store import MultisourceStore


def _write_argo_nc(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2908888"])),
            "cycle_number": (("profile",), np.array([3])),
            "time": (("profile",), np.array(["2024-02-10T06:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.125])),
            "longitude": (("profile",), np.array([85.125])),
            "position_qc": (("profile",), np.array(["1"])),
            "data_mode": (("profile",), np.array(["D"])),
            "rowSize": (("profile",), np.array([2])),
            "pres": (("obs",), np.array([3.0, 60.0])),
            "temp": (("obs",), np.array([28.4, 24.0])),
            "temp_qc": (("obs",), np.array(["1", "1"])),
            "pres_adjusted": (("obs",), np.array([3.0, 60.0])),
            "temp_adjusted": (("obs",), np.array([28.45, 24.05])),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1"])),
        }
    )
    ds.to_netcdf(path)
    return path


def _write_rama_nc(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ds = xr.Dataset(
        data_vars={
            "TEMP": (("obs",), np.array([28.1, 28.2])),
            "TEMP_QC": (("obs",), np.array(["1", "1"])),
            "depth": (("obs",), np.array([1.0, 1.0])),
            "time": (("obs",), pd.date_range("2024-02-10", periods=2, freq="D").to_numpy()),
            "site_code": ((), "boboa_def008"),
            "latitude": ((), 15.0),
            "longitude": ((), 90.0),
        },
        coords={"obs": [0, 1]},
    )
    ds.to_netcdf(path)
    return path


def test_def008_data_dir_and_sources_dir_independent_under_test_isolation(tmp_path: Path, monkeypatch):
    """OCEANX_DATA_DIR='data' with OCEANX_SOURCES_DIR=<tmp> must never touch data/sources/."""
    custom_sources = tmp_path / "isolated_sources"
    monkeypatch.setenv("OCEANX_DATA_DIR", "data")
    monkeypatch.setenv("OCEANX_SOURCES_DIR", str(custom_sources))
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    src_routes._shared_multisource_service = None
    try:
        svc = src_routes.get_multisource_service()
        assert svc.data_dir == Path("data")
        assert svc.sources_dir.resolve() == custom_sources.resolve()
        assert svc.store.sources_dir.resolve() == custom_sources.resolve()
        assert svc.store.db_path.resolve() == (custom_sources / "multisource_catalog.db").resolve()
        assert svc.argo_ingestor.cache.cache_dir.resolve() == (custom_sources / "argo").resolve()
        assert svc.rama_ingestor.cache.cache_dir.resolve() == (custom_sources / "rama").resolve()

        # Direct default ingestors and caches also honor OCEANX_SOURCES_DIR
        assert ArgoIngestor().cache.cache_dir.resolve() == (custom_sources / "argo").resolve()
        assert RamaIngestor().cache.cache_dir.resolve() == (custom_sources / "rama").resolve()
        assert MultisourceCache("argo").cache_dir.resolve() == (custom_sources / "argo").resolve()
        assert MultisourceCache("rama").cache_dir.resolve() == (custom_sources / "rama").resolve()
        assert MultisourceStore().sources_dir.resolve() == custom_sources.resolve()

        # Writes go strictly into custom_sources
        argo_nc = _write_argo_nc(custom_sources / "argo" / "argo_local.nc")
        rama_nc = _write_rama_nc(custom_sources / "rama" / "rama_local.nc")
        argo_rec = svc.ingest_argo(mode="local", local_files=[str(argo_nc)], tenant_id="tenant_a")
        rama_rec = svc.ingest_rama(feed="local", local_files=[str(rama_nc)], tenant_id="tenant_a")
        assert argo_rec.qc_accounting.accepted_measurements == 2
        assert rama_rec.qc_accounting.accepted_measurements == 2
        assert (custom_sources / "multisource_catalog.db").exists()
        assert list((custom_sources / "records" / "tenant_a").glob("*.observations.json"))
    finally:
        src_routes._shared_multisource_service = None


def test_def008_zero_leakage_into_app_data_sources_and_route_singleton_refresh(tmp_path: Path, monkeypatch):
    """Changing OCEANX_SOURCES_DIR invalidates routes/sources singleton and leaves <app_data>/sources untouched."""
    app_data = tmp_path / "app_data"
    app_data.mkdir(parents=True, exist_ok=True)
    sources_a = tmp_path / "sources_a"
    sources_b = tmp_path / "sources_b"
    db_path = tmp_path / "exp.db"
    art_dir = tmp_path / "art"

    monkeypatch.setenv("OCEANX_DATA_DIR", str(app_data))
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    monkeypatch.setenv("OCEANX_SOURCES_DIR", str(sources_a))
    monkeypatch.setenv("OCEANX_API_KEYS", "key-r:tenant_alpha:RESEARCHER")
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None

    try:
        with TestClient(create_app()) as client:
            argo_nc = _write_argo_nc(sources_a / "argo" / "a.nc")
            resp = client.post(
                "/api/v1/sources/ingest/argo",
                json={"mode": "local", "local_files": [str(argo_nc)], "dataset_label": "Sources A"},
                headers={"X-API-Key": "key-r", "X-Tenant-ID": "tenant_alpha"},
            )
            assert resp.status_code == 200
            assert (sources_a / "multisource_catalog.db").exists()
            assert not (app_data / "sources").exists()

            # Switch OCEANX_SOURCES_DIR dynamically; singleton must refresh without touching sources_a or app_data/sources
            monkeypatch.setenv("OCEANX_SOURCES_DIR", str(sources_b))
            svc_b = src_routes.get_multisource_service()
            direct_b = MultisourceService()
            assert svc_b.sources_dir.resolve() == sources_b.resolve()
            assert svc_b.sources_dir.resolve() == direct_b.sources_dir.resolve()
            assert svc_b.store.db_path.resolve() == direct_b.store.db_path.resolve()
            assert svc_b.argo_ingestor.cache.cache_dir.resolve() == direct_b.argo_ingestor.cache.cache_dir.resolve()
            assert svc_b.rama_ingestor.cache.cache_dir.resolve() == direct_b.rama_ingestor.cache.cache_dir.resolve()

            rama_nc_b = _write_rama_nc(sources_b / "rama" / "b.nc")
            rama_resp = client.post(
                "/api/v1/sources/ingest/rama",
                json={"feed": "local", "local_files": [str(rama_nc_b)], "dataset_label": "Sources B RAMA"},
                headers={"X-API-Key": "key-r", "X-Tenant-ID": "tenant_alpha"},
            )
            assert rama_resp.status_code == 200

            ds_resp = client.get(
                "/api/v1/sources/datasets",
                headers={"X-API-Key": "key-r", "X-Tenant-ID": "tenant_alpha"},
            )
            assert ds_resp.status_code == 200
            ids = [d["source_dataset_id"] for d in ds_resp.json()["datasets"]]
            assert "noaa_oisst_v21_bob" in ids
            assert rama_resp.json()["source_dataset_id"] in ids
            assert not any("Sources A" in (d.get("dataset_label") or "") for d in ds_resp.json()["datasets"])
            assert (sources_b / "multisource_catalog.db").exists()
            assert not (app_data / "sources").exists()
    finally:
        exp_routes.reset_orchestration_service()
        src_routes._shared_multisource_service = None


def test_def008_default_and_explicit_directory_configurations_preserved(tmp_path: Path, monkeypatch):
    """Default <data_dir>/sources and explicit data_dir/sources_dir/cache_dir arguments remain backward-compatible."""
    default_data = tmp_path / "default_data"
    monkeypatch.delenv("OCEANX_SOURCES_DIR", raising=False)
    monkeypatch.setenv("OCEANX_DATA_DIR", str(default_data))
    src_routes._shared_multisource_service = None

    try:
        svc_default = src_routes.get_multisource_service()
        assert svc_default.sources_dir.resolve() == (default_data / "sources").resolve()
        assert svc_default.store.sources_dir.resolve() == (default_data / "sources").resolve()
        assert svc_default.argo_ingestor.cache.cache_dir.resolve() == (default_data / "sources" / "argo").resolve()
        assert svc_default.rama_ingestor.cache.cache_dir.resolve() == (default_data / "sources" / "rama").resolve()

        # Explicit data_dir retains <data_dir>/sources when sources_dir is omitted and OCEANX_SOURCES_DIR is unset
        explicit_data = tmp_path / "explicit_data"
        svc_exp_data = MultisourceService(data_dir=explicit_data)
        assert svc_exp_data.sources_dir.resolve() == (explicit_data / "sources").resolve()
        assert svc_exp_data.store.sources_dir.resolve() == (explicit_data / "sources").resolve()
        assert svc_exp_data.store.db_path.resolve() == (explicit_data / "sources" / "multisource_catalog.db").resolve()
        assert svc_exp_data.store.records_dir.resolve() == (explicit_data / "sources" / "records").resolve()
        assert svc_exp_data.argo_ingestor.cache.cache_dir.resolve() == (explicit_data / "sources" / "argo").resolve()
        assert svc_exp_data.rama_ingestor.cache.cache_dir.resolve() == (explicit_data / "sources" / "rama").resolve()

        store_exp_data = MultisourceStore(data_dir=explicit_data)
        assert store_exp_data.sources_dir.resolve() == (explicit_data / "sources").resolve()
        assert store_exp_data.db_path.resolve() == (explicit_data / "sources" / "multisource_catalog.db").resolve()
        assert store_exp_data.records_dir.resolve() == (explicit_data / "sources" / "records").resolve()

        # Default resolver behavior when neither OCEANX_SOURCES_DIR nor OCEANX_DATA_DIR nor args are provided
        monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
        assert resolve_sources_dir() == Path("data/sources")

        # Explicit sources_dir overrides env and data_dir
        monkeypatch.setenv("OCEANX_SOURCES_DIR", str(tmp_path / "env_sources"))
        explicit_sources = tmp_path / "explicit_sources"
        svc_exp_src = MultisourceService(data_dir=explicit_data, sources_dir=explicit_sources)
        assert svc_exp_src.sources_dir.resolve() == explicit_sources.resolve()
        assert svc_exp_src.store.sources_dir.resolve() == explicit_sources.resolve()
        assert svc_exp_src.store.db_path.resolve() == (explicit_sources / "multisource_catalog.db").resolve()
        assert svc_exp_src.store.records_dir.resolve() == (explicit_sources / "records").resolve()
        assert svc_exp_src.argo_ingestor.cache.cache_dir.resolve() == (explicit_sources / "argo").resolve()
        assert svc_exp_src.rama_ingestor.cache.cache_dir.resolve() == (explicit_sources / "rama").resolve()

        store_exp_src = MultisourceStore(data_dir=explicit_data, sources_dir=explicit_sources)
        assert store_exp_src.sources_dir.resolve() == explicit_sources.resolve()
        assert store_exp_src.db_path.resolve() == (explicit_sources / "multisource_catalog.db").resolve()
        assert store_exp_src.records_dir.resolve() == (explicit_sources / "records").resolve()

        explicit_cache = tmp_path / "explicit_cache_only"
        assert MultisourceCache("argo", cache_dir=explicit_cache).cache_dir.resolve() == explicit_cache.resolve()
        assert MultisourceStore(sources_dir=explicit_sources).sources_dir.resolve() == explicit_sources.resolve()
    finally:
        src_routes._shared_multisource_service = None


def test_def008_env_sources_dir_overrides_explicit_data_dir_when_sources_dir_omitted(tmp_path: Path, monkeypatch):
    """When OCEANX_SOURCES_DIR is configured, explicit data_dir without sources_dir still uses OCEANX_SOURCES_DIR."""
    env_sources = tmp_path / "env_override_sources"
    monkeypatch.setenv("OCEANX_DATA_DIR", "data")
    monkeypatch.setenv("OCEANX_SOURCES_DIR", str(env_sources))
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")

    svc = MultisourceService(data_dir=Path("data"))
    assert svc.data_dir == Path("data")
    assert svc.sources_dir.resolve() == env_sources.resolve()
    assert svc.store.sources_dir.resolve() == env_sources.resolve()
    assert svc.store.db_path.resolve() == (env_sources / "multisource_catalog.db").resolve()
    assert svc.store.records_dir.resolve() == (env_sources / "records").resolve()
    assert svc.argo_ingestor.cache.cache_dir.resolve() == (env_sources / "argo").resolve()
    assert svc.rama_ingestor.cache.cache_dir.resolve() == (env_sources / "rama").resolve()

    store = MultisourceStore(data_dir=Path("data"))
    assert store.sources_dir.resolve() == env_sources.resolve()
    assert store.db_path.resolve() == (env_sources / "multisource_catalog.db").resolve()
    assert store.records_dir.resolve() == (env_sources / "records").resolve()

    # Persisted ARGO/RAMA ingests write only into env_sources, never data/sources/
    argo_nc = _write_argo_nc(env_sources / "argo" / "argo_explicit_data_dir.nc")
    rama_nc = _write_rama_nc(env_sources / "rama" / "rama_explicit_data_dir.nc")
    argo_rec = svc.ingest_argo(mode="local", local_files=[str(argo_nc)], tenant_id="tenant_b")
    rama_rec = svc.ingest_rama(feed="local", local_files=[str(rama_nc)], tenant_id="tenant_b")
    assert argo_rec.qc_accounting.accepted_measurements == 2
    assert rama_rec.qc_accounting.accepted_measurements == 2
    assert (env_sources / "multisource_catalog.db").exists()
    assert list((env_sources / "records" / "tenant_b").glob("*.observations.json"))


def test_def008_test_a_separate_temp_data_and_sources_directories(tmp_path: Path, monkeypatch):
    """Test A: Separate temporary data and sources dirs isolate catalog DB and ARGO/RAMA caches."""
    temp_data = tmp_path / "temp_data"
    temp_sources = tmp_path / "temp_sources"
    temp_data.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("OCEANX_DATA_DIR", str(temp_data))
    monkeypatch.setenv("OCEANX_SOURCES_DIR", str(temp_sources))
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    src_routes._shared_multisource_service = None

    try:
        svc = MultisourceService()
        store = MultisourceStore()
        assert svc.data_dir.resolve() == temp_data.resolve()
        assert svc.sources_dir.resolve() == temp_sources.resolve()
        assert store.sources_dir.resolve() == temp_sources.resolve()
        assert svc.store.db_path.resolve() == (temp_sources / "multisource_catalog.db").resolve()
        assert svc.argo_ingestor.cache.cache_dir.resolve() == (temp_sources / "argo").resolve()
        assert svc.rama_ingestor.cache.cache_dir.resolve() == (temp_sources / "rama").resolve()
        assert not (temp_data / "sources").exists()
    finally:
        src_routes._shared_multisource_service = None


def test_def008_test_d_isolation_rejects_production_sources_paths(tmp_path: Path, monkeypatch):
    """Test D: Test-isolation enforcement rejects writable stores, services, and caches targeting data/sources."""
    monkeypatch.delenv("OCEANX_SOURCES_DIR", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    src_routes._shared_multisource_service = None

    with pytest.raises(RuntimeError, match="production"):
        MultisourceStore()

    with pytest.raises(RuntimeError, match="production"):
        MultisourceService()

    with pytest.raises(RuntimeError, match="production"):
        MultisourceCache("argo")

    with pytest.raises(RuntimeError, match="production"):
        MultisourceCache("rama")

    with pytest.raises(RuntimeError, match="production"):
        ArgoIngestor()

    with pytest.raises(RuntimeError, match="production"):
        RamaIngestor()

    # Even with OCEANX_DATA_DIR='data', explicit OCEANX_SOURCES_DIR unset must still fail closed on data/sources
    monkeypatch.setenv("OCEANX_DATA_DIR", "data")
    with pytest.raises(RuntimeError, match="production"):
        MultisourceCache("argo")

    # Explicit temporary cache_dir or sources_dir remains allowed
    isolated_cache = MultisourceCache("argo", cache_dir=tmp_path / "safe_argo_cache")
    assert isolated_cache.cache_dir.resolve() == (tmp_path / "safe_argo_cache").resolve()
