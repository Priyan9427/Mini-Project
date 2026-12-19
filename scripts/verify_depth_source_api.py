"""
Verify depth and source-composition feasibility endpoints through the actual API.

This exercises the full backend path:
1. GET /api/v1/sources/depth/feasibility
2. GET /api/v1/sources/composition/status
3. POST /api/v1/sources/composition/assess (with OISST+ARGO combination)
4. POST /api/v1/sources/composition/assess (with same-cadence sources)

Run with:
    python scripts/verify_depth_source_api.py
"""
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

os.environ.setdefault("OCEANX_DEV_MODE", "1")

# Use a fresh temp DB for this test
_tmp = tempfile.mkdtemp()
os.environ["OCEANX_DB_PATH"] = str(Path(_tmp) / "verify_api.db")
os.environ["OCEANX_ARTIFACT_DIR"] = str(Path(_tmp) / "verify_art")


def run_api_verification():
    from fastapi.testclient import TestClient
    from oceanx.api.main import create_app

    app = create_app()
    headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}

    with TestClient(app) as client:
        print("\n1. GET /api/v1/sources/depth/feasibility")
        resp = client.get("/api/v1/sources/depth/feasibility", headers=headers)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert "estimand_requirement_days" in data
        assert abs(data["estimand_requirement_days"] - 365.25) < 0.01
        assert "available_depth_bins" in data
        assert "BIN_0_5" in data["available_depth_bins"]
        assert "current_archive_status" in data
        assert "argo_jan_2024" in data["current_archive_status"]
        assert data["current_archive_status"]["argo_jan_2024"]["verdict"] == "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
        print(f"   PASS: depth feasibility endpoint working (requires {data['estimand_requirement_days']:.1f} days)")

        print("\n2. GET /api/v1/sources/depth/feasibility with specific bins")
        resp2 = client.get(
            "/api/v1/sources/depth/feasibility",
            params={"source_id": "argo_jan_2024", "depth_bin_a": "BIN_0_5", "depth_bin_b": "BIN_50_100"},
            headers=headers,
        )
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert "requested_comparison" in data2
        assert data2["requested_comparison"]["verdict"] == "UNSUPPORTED_INSUFFICIENT_DATA"
        print(f"   PASS: specific bin comparison returns UNSUPPORTED_INSUFFICIENT_DATA")

        print("\n3. GET /api/v1/sources/composition/status")
        resp3 = client.get("/api/v1/sources/composition/status", headers=headers)
        assert resp3.status_code == 200
        data3 = resp3.json()
        assert data3["status"] == "UNSUPPORTED_INSUFFICIENT_DATA"
        assert "source_status" in data3
        assert "noaa_oisst_v21" in data3["source_status"]
        assert data3["source_status"]["noaa_oisst_v21"]["verdict"] == "SUPPORTED"
        assert data3["source_status"]["argo_jan_2024"]["verdict"] == "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
        print(f"   PASS: composition status endpoint working")

        print("\n4. POST /api/v1/sources/composition/assess (OISST + ARGO — non-independent)")
        resp4 = client.post(
            "/api/v1/sources/composition/assess",
            json={
                "sources": [
                    {
                        "source_system": "noaa_oisst",
                        "source_dataset_id": "oisst_v21",
                        "span_days": 1826.0,
                        "n_observations": 100000,
                        "domain_name": "bay_of_bengal",
                        "is_in_domain": True,
                    },
                    {
                        "source_system": "argo",
                        "source_dataset_id": "argo_jan_2024",
                        "span_days": 30.4,
                        "n_observations": 8152,
                        "domain_name": "bay_of_bengal",
                        "is_in_domain": True,
                    },
                ],
                "require_independence": True,
            },
            headers=headers,
        )
        assert resp4.status_code == 200
        data4 = resp4.json()
        assert data4["feasibility"] == "UNSUPPORTED_NOT_INDEPENDENT"
        assert len(data4["independence_violations"]) > 0
        print(f"   PASS: OISST+ARGO combination correctly rejected as non-independent")

        print("\n5. POST /api/v1/sources/composition/assess (single source — rejected)")
        resp5 = client.post(
            "/api/v1/sources/composition/assess",
            json={
                "sources": [
                    {
                        "source_system": "noaa_oisst",
                        "source_dataset_id": "oisst_v21",
                        "span_days": 1826.0,
                        "n_observations": 100000,
                        "domain_name": "bay_of_bengal",
                        "is_in_domain": True,
                    }
                ],
            },
            headers=headers,
        )
        assert resp5.status_code == 200
        data5 = resp5.json()
        assert data5["feasibility"] == "UNSUPPORTED_SINGLE_SOURCE"
        print(f"   PASS: single source correctly rejected")

        print("\n6. GET /api/v1/sources/depth/feasibility (invalid bin name)")
        resp6 = client.get(
            "/api/v1/sources/depth/feasibility",
            params={"depth_bin_a": "INVALID_BIN"},
            headers=headers,
        )
        assert resp6.status_code == 422
        print(f"   PASS: invalid bin name returns 422")


if __name__ == "__main__":
    print("=" * 60)
    print("Depth & Source Composition API Verification")
    print("=" * 60)

    try:
        run_api_verification()
        print("\nALL API ENDPOINT TESTS PASSED")
    except Exception as e:
        print(f"\nFAILED: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        # Cleanup temp files
        import shutil
        shutil.rmtree(_tmp, ignore_errors=True)
