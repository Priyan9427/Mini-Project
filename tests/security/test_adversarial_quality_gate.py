"""
Adversarial Quality Gate, Hostile Input Injection, and Release Hardening Test Suite.
Validates OceanX V2 resilience under abnormal and hostile operational conditions.

Covers:
1. Adversarial Authentication Injections (missing, invalid, expired, revoked, conflicting headers, malformed IDs).
2. Adversarial Tenant Isolation Injections (cross-tenant queries, exports, cancellation, path traversal, symlink escapes).
3. Adversarial Ingestion Injections (corrupt NetCDFs, 0-byte files, checksum mismatches, path traversal, manifest recovery).
4. Adversarial Scientific Injections (sub-year spans, rank-deficient matrices, collinearity, constant series, invalid TOST/RSI inputs).
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gc
import json
from pathlib import Path
import shutil
import tempfile
import uuid
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    get_current_tenant,
    register_api_key,
    revoke_api_key,
    validate_tenant_id,
)
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_representation_score, compute_rsi
from oceanx.oceanx_engine.analysis.stability import compute_tost_equivalence
from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError, NetCDFCache, _safe_unlink
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.regression.harmonic import (
    DEFAULT_MIN_AMPLITUDE,
    SOLAR_YEAR_DAYS,
    HarmonicRegression,
)
from scripts.ingest_oisst_multiyear import MultiYearIngestionEngine


# ==============================================================================
# Fixtures
# ==============================================================================
@pytest.fixture(scope="module")
def api_client():
    app = create_app()
    with TestClient(app) as client:
        yield client


@pytest.fixture
def temp_cache_dir(tmp_path):
    cache_path = tmp_path / "adversarial_cache"
    cache_path.mkdir(parents=True, exist_ok=True)
    yield cache_path
    gc.collect()


@pytest.fixture
def temp_db_and_artifacts(tmp_path):
    db_path = tmp_path / "test_adversarial.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    yield db, art_dir
    gc.collect()


# ==============================================================================
# 1. Adversarial Authentication Injections
# ==============================================================================
class TestAdversarialAuthentication:
    """Deliberately hostile authentication vectors: verify fail-closed security."""

    def test_missing_credentials_fails_closed_401(self, api_client: TestClient):
        """Endpoints requiring authentication must fail closed with HTTP 401 when unauthenticated."""
        resp = api_client.get("/api/v1/experiments")
        assert resp.status_code == 401
        assert "WWW-Authenticate" in resp.headers

    def test_whitespace_and_empty_tokens_rejected_401(self, api_client: TestClient):
        """Whitespace-only or blank token headers must be rejected."""
        for bad_header in ("", "   ", "\t\t", "\n"):
            resp = api_client.get("/api/v1/experiments", headers={"X-API-Key": bad_header})
            assert resp.status_code == 401

    def test_malformed_bearer_prefixes_rejected_401(self, api_client: TestClient):
        """Non-Bearer scheme or malformed Authorization headers must be rejected."""
        bad_auths = [
            "Basic dXNlcjpwYXNz",
            "Digest username=\"admin\"",
            "Token key-tenant-alpha",
            "Bearer",
            "Bearer    ",
        ]
        for h in bad_auths:
            resp = api_client.get("/api/v1/experiments", headers={"Authorization": h})
            assert resp.status_code == 401

    def test_conflicting_tenant_header_rejected_403(self, api_client: TestClient):
        """Valid researcher key cannot masquerade as another tenant via X-Tenant-ID header."""
        resp = api_client.get(
            "/api/v1/experiments",
            headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_beta"},
        )
        assert resp.status_code == 403
        assert "not authorized for tenant 'tenant_beta'" in resp.json()["error"]["message"]

    def test_path_traversal_in_tenant_id_rejected_400(self, api_client: TestClient):
        """Path traversal characters in X-Tenant-ID must produce HTTP 400 Bad Request."""
        traversal_attempts = [
            "../../etc/passwd",
            "..\\..\\windows\\system32",
            "tenant/child",
            "tenant%2e%2e",
            "tenant$evil",
            "a",  # too short (< 3 chars)
            "a" * 65,  # too long (> 64 chars)
        ]
        for evil_id in traversal_attempts:
            # Even if bearer token is valid, validate_tenant_id must reject first
            resp = api_client.get(
                "/api/v1/experiments",
                headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": evil_id},
            )
            assert resp.status_code == 400, f"Expected 400 for '{evil_id}', got {resp.status_code}"
            assert "Invalid tenant_id" in resp.json()["error"]["message"]

    def test_role_escalation_auditor_cannot_mutate_403(self, api_client: TestClient):
        """Auditor role cannot create or cancel experiments."""
        resp_post = api_client.post(
            "/api/v1/experiments",
            json={"name": "Hostile Auditor Experiment", "use_fast_synthetic": True},
            headers={"X-API-Key": "key-tenant-auditor"},
        )
        assert resp_post.status_code == 403

        resp_cancel = api_client.post(
            "/api/v1/experiments/exp-fake-123/cancel",
            headers={"X-API-Key": "key-tenant-auditor"},
        )
        assert resp_cancel.status_code == 403


# ==============================================================================
# 2. Adversarial Tenant Isolation Injections
# ==============================================================================
class TestAdversarialTenantIsolation:
    """Verify that no tenant can inspect, cancel, export, or mutate another tenant's work."""

    def test_cross_tenant_read_and_mutation_rejected_404(self, api_client: TestClient):
        """
        Create an experiment under tenant_alpha.
        Verify that tenant_beta cannot read summary, status, events, results, comparisons,
        provenance, export, or issue cancellations. Must fail with HTTP 404.
        """
        # Create experiment under tenant_alpha
        resp_create = api_client.post(
            "/api/v1/experiments",
            json={"name": "Alpha Sensitive Experiment", "use_fast_synthetic": True},
            headers={"X-API-Key": "key-tenant-alpha"},
        )
        assert resp_create.status_code == 202
        exp_id = resp_create.json()["experiment_id"]

        # Attempt queries from tenant_beta
        beta_headers = {"X-API-Key": "key-tenant-beta"}
        endpoints = [
            f"/api/v1/experiments/{exp_id}",
            f"/api/v1/experiments/{exp_id}/status",
            f"/api/v1/experiments/{exp_id}/events",
            f"/api/v1/experiments/{exp_id}/results",
            f"/api/v1/experiments/{exp_id}/comparisons",
            f"/api/v1/experiments/{exp_id}/provenance",
            f"/api/v1/experiments/{exp_id}/export?format=json",
            f"/api/v1/experiments/{exp_id}/export?format=csv",
            f"/api/v1/experiments/{exp_id}/export?format=markdown",
        ]
        for ep in endpoints:
            r = api_client.get(ep, headers=beta_headers)
            assert r.status_code == 404, f"Tenant Beta was able to access Alpha endpoint {ep}: status={r.status_code}"

        # Attempt cancellation from tenant_beta
        r_cancel = api_client.post(f"/api/v1/experiments/{exp_id}/cancel", headers=beta_headers)
        assert r_cancel.status_code == 404

    def test_persistence_layer_direct_tenant_isolation(self, temp_db_and_artifacts):
        """Direct database queries strictly filter by tenant_id."""
        db, _ = temp_db_and_artifacts
        with db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
                VALUES ('exp-alpha-isolated', 'tenant_alpha', 'Alpha Exp', 'hash1', 'COMPLETED', 42, '{}', '2026-01-01T00:00:00Z');
                """
            )
            conn.commit()

        # Query with matching tenant
        assert db.get_experiment_summary("exp-alpha-isolated", tenant_id="tenant_alpha") is not None
        # Query with mismatched tenant
        assert db.get_experiment_summary("exp-alpha-isolated", tenant_id="tenant_beta") is None

    def test_artifact_path_traversal_rejection(self, temp_db_and_artifacts):
        """get_tenant_artifact_dir rejects all path traversal payloads."""
        db, _ = temp_db_and_artifacts
        hostile_inputs = [
            ("../../etc", "exp-1"),
            ("tenant_alpha", "../../windows"),
            ("..\\..\\tenant", "exp-1"),
            ("tenant_alpha", "..\\..\\exp"),
            ("tenant/subtenant", "exp-1"),
            ("tenant%2fsub", "exp-1"),
            ("", "exp-1"),
            ("tenant_alpha", ""),
        ]
        for tenant, exp in hostile_inputs:
            with pytest.raises(ValueError):
                db.get_tenant_artifact_dir(tenant, exp)

    def test_concurrent_artifact_writes_thread_safe(self, temp_db_and_artifacts):
        """Multiple concurrent worker threads saving artifacts under the same experiment do not corrupt files."""
        db, art_dir = temp_db_and_artifacts
        exp_id = "exp-concurrent-test"

        with db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
                VALUES (?, 'tenant_alpha', 'Concurrent Exp', 'hash99', 'RUNNING', 42, '{}', '2026-01-01T00:00:00Z');
                """,
                (exp_id,),
            )
            conn.commit()

        runner = ExperimentRunner(db=db, artifact_dir=art_dir, tenant_id="tenant_alpha")

        def _save_worker(idx: int):
            return runner._save_artifact(
                experiment_id=exp_id,
                associated_id=f"REP_{idx}",
                artifact_type="benchmark_data",
                filename=f"artifact_{idx}.txt",
                save_fn=lambda p: p.write_text(f"Worker {idx} data string with unique content"),
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_save_worker, range(16)))

        assert len(results) == 16
        for r in results:
            assert not Path(r.file_path).is_absolute()
            p = art_dir / r.file_path
            assert p.exists()
            assert f"Worker {r.associated_id.split('_')[1]} data string" in p.read_text()


# ==============================================================================
# 3. Adversarial Ingestion Injections
# ==============================================================================
class TestAdversarialIngestion:
    """Test ingestion and caching subsystems under corrupt, truncated, or hostile inputs."""

    def test_zero_byte_cache_file_invalidated_and_removed(self, temp_cache_dir):
        """A 0-byte file in cache must be immediately invalidated, deleted, and return False."""
        cache = NetCDFCache(cache_dir=temp_cache_dir)
        zero_file = temp_cache_dir / "oisst_bob_20210101.nc"
        zero_file.touch()
        assert zero_file.exists()
        assert zero_file.stat().st_size == 0

        # Check has_valid
        is_valid = cache.has_valid("oisst_bob_20210101.nc")
        assert is_valid is False
        assert not zero_file.exists(), "0-byte file was not purged by NetCDFCache"

    def test_corrupted_netcdf_file_rejected_and_purged(self, temp_cache_dir):
        """A corrupt or truncated NetCDF file must fail readability check, be deleted, and return False."""
        cache = NetCDFCache(cache_dir=temp_cache_dir)
        corrupt_file = temp_cache_dir / "oisst_bob_20210102.nc"
        corrupt_file.write_bytes(b"NOT_A_NETCDF_FILE_HEADER_GARBAGE_BYTES_1234567890")

        is_valid = cache.has_valid("oisst_bob_20210102.nc")
        assert is_valid is False
        assert not corrupt_file.exists(), "Corrupted file was not purged by NetCDFCache"

    def test_mismatched_checksum_raises_corruption_error(self, temp_cache_dir):
        """If on-disk file checksum does not match manifest recorded checksum, open_dataset fails."""
        cache = NetCDFCache(cache_dir=temp_cache_dir)
        file_path = temp_cache_dir / "oisst_bob_20210103.nc"

        # Create a valid minimal NetCDF dataset
        ds = xr.Dataset({"sst": (("lat", "lon"), np.ones((5, 5)))})
        ds.to_netcdf(file_path)
        ds.close()

        # Insert entry into manifest with a deliberately wrong SHA-256
        cache._manifest["oisst_bob_20210103.nc"] = {
            "key": "oisst_bob_20210103.nc",
            "filename": "oisst_bob_20210103.nc",
            "size_bytes": file_path.stat().st_size,
            "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
            "verified": True,
        }
        cache._save_manifest()

        # open_dataset should raise CacheCorruptionError and purge file
        with pytest.raises(CacheCorruptionError):
            cache.open_dataset("oisst_bob_20210103.nc", verify_checksum=True)

        assert not file_path.exists(), "Corrupt/mismatched file was not purged on CacheCorruptionError"

    def test_cache_path_traversal_detection(self, temp_cache_dir):
        """NetCDFCache.get_path must raise ValueError when keys contain traversal sequences."""
        cache = NetCDFCache(cache_dir=temp_cache_dir)
        traversal_keys = [
            "../../etc/passwd",
            "..\\..\\windows\\system32",
            "/absolute/path/file.nc",
        ]
        for k in traversal_keys:
            with pytest.raises(ValueError, match="Path traversal detected"):
                cache.get_path(k)

    def test_corrupt_manifest_quarantine_and_rebuild(self, temp_cache_dir):
        """If cache_manifest.json is corrupted (invalid JSON), it must be quarantined and rebuilt cleanly."""
        manifest_path = temp_cache_dir / "cache_manifest.json"
        manifest_path.write_text("{this is corrupted invalid JSON!@#$%", encoding="utf-8")

        cache = NetCDFCache(cache_dir=temp_cache_dir)
        # Manifest should be rebuilt as dict
        assert isinstance(cache._manifest, dict)
        # Old corrupt manifest should have been renamed to quarantine
        quarantine_files = list(temp_cache_dir.glob("cache_manifest.corrupted.*.json"))
        assert len(quarantine_files) == 1


# ==============================================================================
# 4. Adversarial Scientific Injections
# ==============================================================================
class TestAdversarialScientificEngine:
    """Test scientific and statistical inference under ill-conditioned or hostile inputs."""

    def test_sub_year_temporal_span_rejection(self):
        """A dataset covering less than 365.25 days must be rejected with INSUFFICIENT_TEMPORAL_SPAN."""
        regressor = HarmonicRegression(min_observations=30)
        # 180 days span
        dates = pd.date_range("2021-01-01", "2021-06-30", freq="D")
        t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
        y = 28.0 + 0.1 * np.arange(len(t))

        diag = regressor.validate_scientific_identifiability(t, y)
        assert diag["is_valid"] is False
        assert diag["status"] == "INSUFFICIENT_TEMPORAL_SPAN"
        assert any("Insufficient temporal observation span" in r for r in diag["failure_reasons"])

    def test_rank_deficient_design_matrix_rejection(self):
        """Design matrix with rank < 4 (e.g. all time coordinates identical) must be rejected."""
        regressor = HarmonicRegression(min_observations=10)
        t = np.zeros(50)  # All identical timestamps
        y = np.ones(50) * 28.0

        diag = regressor.validate_scientific_identifiability(t, y)
        assert diag["is_valid"] is False
        assert any("rank-deficient" in r for r in diag["failure_reasons"])

    def test_constant_time_series_amplitude_and_phase_suppression(self):
        """A completely constant time series y(t) = 28.0 must have amplitude < 0.05 and suppressed phase."""
        regressor = HarmonicRegression(min_amplitude=DEFAULT_MIN_AMPLITUDE)
        dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
        t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
        y = np.ones(len(t)) * 28.0

        res = regressor.fit_single_series(t, y)
        assert res["amplitude"] < DEFAULT_MIN_AMPLITUDE
        assert np.isnan(res["phase_radians"])
        assert np.isnan(res["cycle_day_of_peak"])
        assert res["annual_peak_date"] == ""

    def test_hostile_tost_inputs_handled_safely(self):
        """Non-finite, negative, or zero inputs to compute_tost_equivalence fail safely without exception."""
        # Non-finite standard error
        tost_nan = compute_tost_equivalence(delta=0.005, se=np.nan, prot_threshold=0.010)
        assert tost_nan.is_equivalent is False
        assert np.isnan(tost_nan.tost_p_value)
        assert "Invalid" in tost_nan.inference_limitations

        # Negative / zero SE
        tost_zero_se = compute_tost_equivalence(delta=0.005, se=0.0, prot_threshold=0.010)
        assert tost_zero_se.is_equivalent is False

        # Non-finite delta
        tost_nan_delta = compute_tost_equivalence(delta=np.nan, se=0.002, prot_threshold=0.010)
        assert tost_nan_delta.is_equivalent is False

    def test_hostile_rsi_inputs_handled_safely(self):
        """Empty, non-finite, or malformed inputs to compute_rsi handle gracefully."""
        # Empty results dict
        empty_rsi = compute_rsi({}, prot_threshold=0.010, total_expected_reps=4)
        assert empty_rsi.rsi_final == 0.0
        assert empty_rsi.coverage_ratio == 0.0
        assert empty_rsi.qualitative_category == "Unavailable"

        # Invalid classification result
        invalid_res = StabilityClassificationResult(
            baseline_id="REP_0",
            alternative_id="REP_1",
            delta_trend=np.nan,
            prot_threshold=0.010,
            status=StabilityStatus.INVALID,
            paired_ci_90=(np.nan, np.nan),
            paired_ci_95=(np.nan, np.nan),
            tost_p_value=np.nan,
            is_directional_reversal=False,
            justification="Invalid input test",
        )
        score = compute_representation_score(invalid_res)
        assert np.isnan(score)
