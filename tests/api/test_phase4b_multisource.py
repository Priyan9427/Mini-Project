"""API integration, security, and RBAC tests for Phase 4B `/api/v1/sources` endpoints."""

from pathlib import Path
from fastapi.testclient import TestClient
import numpy as np
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.routes import sources as src_routes


def _write_noaa_day_nc(cache_dir: Path, ymd: str, sst_val: float = 28.0) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)
    data = np.full((1, len(lats), len(lons)), sst_val, dtype=np.float32)
    ds = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), data)},
        coords={
            "time": np.array([f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}T12:00:00"], dtype="datetime64[s]"),
            "lat": lats,
            "lon": lons,
        },
    )
    ds.to_netcdf(cache_dir / f"oisst_bob_{ymd}.nc")


def _write_local_argo_nc(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ds = xr.Dataset(
        data_vars={
            "platform_number": (("profile",), np.array(["2909999"])),
            "cycle_number": (("profile",), np.array([7])),
            "time": (("profile",), np.array(["2023-06-15T06:00:00"], dtype="datetime64[s]")),
            "latitude": (("profile",), np.array([10.125])),
            "longitude": (("profile",), np.array([85.125])),
            "position_qc": (("profile",), np.array(["1"])),
            "data_mode": (("profile",), np.array(["D"])),
            "rowSize": (("profile",), np.array([2])),
            "pres": (("obs",), np.array([2.0, 100.0])),
            "temp": (("obs",), np.array([28.3, 21.0])),
            "temp_qc": (("obs",), np.array(["1", "1"])),
            "pres_adjusted": (("obs",), np.array([2.0, 100.0])),
            "temp_adjusted": (("obs",), np.array([28.35, 21.05])),
            "temp_adjusted_qc": (("obs",), np.array(["1", "1"])),
        }
    )
    ds.to_netcdf(path)
    return path


@pytest.fixture
def isolated_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    (data_dir / "sources").mkdir(parents=True, exist_ok=True)
    (data_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    _write_noaa_day_nc(data_dir / "cache", "20230615", sst_val=28.0)
    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_DB_PATH", str(data_dir / "test_exp.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(data_dir / "artifacts"))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(data_dir / "cache"))
    monkeypatch.setenv("OCEANX_API_KEYS", "key-researcher-a:tenant_a:RESEARCHER,key-researcher-b:tenant_b:RESEARCHER,key-auditor-a:tenant_a:AUDITOR")
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None
    app = create_app()
    with TestClient(app) as client:
        yield client, data_dir
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None


def test_sources_catalog_ingestion_compatibility_rbac_and_tenant_isolation(isolated_client):
    client, data_dir = isolated_client
    headers_a = {"X-API-Key": "key-researcher-a", "X-Tenant-ID": "tenant_a"}
    headers_b = {"X-API-Key": "key-researcher-b", "X-Tenant-ID": "tenant_b"}
    headers_auditor = {"X-API-Key": "key-auditor-a", "X-Tenant-ID": "tenant_a"}

    # 1. Catalog requires authentication, then works & reports NOAA/ARGO/RAMA statuses
    unauth = client.get("/api/v1/sources/catalog")
    assert unauth.status_code in (401, 403), "source catalogue must not be publicly readable"
    cat = client.get("/api/v1/sources/catalog", headers=headers_a)
    assert cat.status_code == 200
    systems = {s["source_system"] for s in cat.json()["sources"]}
    assert {"noaa_oisst", "argo", "rama"}.issubset(systems)

    # 2. Auditor RBAC blocked on ingest
    argo_nc = _write_local_argo_nc(data_dir / "sources" / "argo" / "pilot.nc")
    denied = client.post(
        "/api/v1/sources/ingest/argo",
        json={"mode": "local", "local_files": [str(argo_nc)]},
        headers=headers_auditor,
    )
    assert denied.status_code == 403

    # 3. Path traversal / external path rejected
    traversal = client.post(
        "/api/v1/sources/ingest/argo",
        json={"mode": "local", "local_files": [str(data_dir / "cache" / "oisst_bob_20230615.nc")]},
        headers=headers_a,
    )
    assert traversal.status_code == 422

    # 4. Researcher A ingests local ARGO fixture cleanly
    ing = client.post(
        "/api/v1/sources/ingest/argo",
        json={"mode": "local", "local_files": [str(argo_nc)], "dataset_label": "BoB ARGO Pilot"},
        headers=headers_a,
    )
    assert ing.status_code == 200
    ds_id = ing.json()["source_dataset_id"]

    # 5. Tenant B cannot access Tenant A's ingested dataset
    other = client.get(f"/api/v1/sources/datasets/{ds_id}", headers=headers_b)
    assert other.status_code == 404

    # 6. Observations depth filter works
    obs = client.get(f"/api/v1/sources/datasets/{ds_id}/observations?min_depth_m=0&max_depth_m=5", headers=headers_a)
    assert obs.status_code == 200
    assert obs.json()["total_matching"] == 1
    assert obs.json()["observations"][0]["value"] == 28.35

    # 7. Compatibility & Colocated diagnostic works and enforces UNSUPPORTED inference
    comp = client.post(
        "/api/v1/sources/compatibility/evaluate",
        json={"baseline_dataset_id": "noaa_oisst_v21_bob", "comparison_dataset_id": ds_id},
        headers=headers_a,
    )
    assert comp.status_code == 200
    payload = comp.json()
    assert payload["report"]["inference_policy_status"] == "UNSUPPORTED"
    assert payload["colocated_diagnostic"]["colocated_pairs"] == 1
    assert abs(payload["colocated_diagnostic"]["mean_diff_insitu_minus_noaa_degC"] - 0.35) < 1e-3

    # 8. Experiment plan distinguishes SUPPORTED baseline vs UNSUPPORTED cross-sensor
    plan = client.post(
        "/api/v1/sources/experiment-plan",
        json={"baseline_dataset_id": "noaa_oisst_v21_bob", "candidate_dataset_ids": [ds_id]},
        headers=headers_a,
    )
    assert plan.status_code == 200
    assert plan.json()["baseline_execution_status"] == "SUPPORTED"
    assert "UNSUPPORTED" in plan.json()["multisource_inference_policy"]["cross_sensor_stability_inference"]
