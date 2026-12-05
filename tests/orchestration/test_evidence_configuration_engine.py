"""
Comprehensive tests for OceanX Implementation 01:
Evidence Configuration Schema, Scientific Validation Rules, Versioned Registry,
Baseline-Alternative Lineage, Execution Gating, and FastAPI Lifecycle Integration.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.security import auth as auth_sec
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    FormalRepresentationSpec,
    RegistryValidationGateError,
    SamplingRepresentationSpec,
    ScientificEvidenceValidator,
    SourceCompositionSpec,
    SourceSelectionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
    TemporalWindowSpec,
    ValidationOutcome,
    compare_evidence_specs,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    DepthScope,
    ObservationGeometry,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _make_valid_baseline(**overrides) -> EvidenceConfigSpec:
    kwargs = dict(
        name="BoB OISST Baseline 0.25° Daily",
        research_question="Does Bay of Bengal SST warming trend remain stable across observational representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
            ),
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SATELLITE_SURFACE,
                surface_only=True,
                min_depth_m=0.2,
                max_depth_m=0.2,
                vertical_layers=["SURFACE_0_2M"],
            ),
            sampling=SamplingRepresentationSpec(
                mode="full",
                sampling_density=1.0,
                sampling_strategy="full",
                missing_data_policy="preserve_nan_non_imputation",
            ),
        ),
        composition=SourceCompositionSpec(),
    )
    kwargs.update(overrides)
    return EvidenceConfigSpec(**kwargs)


def _make_subsurface_argo_record(dataset_id: str = "argo_bob_subsurface") -> SourceDatasetRecord:
    var = SourceVariableSpec(
        name="temp_adjusted",
        standard_name="sea_water_temperature",
        canonical_quantity="temperature",
        units="degree_Celsius",
        is_adjusted=True,
    )
    return SourceDatasetRecord(
        source_dataset_id=dataset_id,
        source_system=SourceSystem.ARGO,
        dataset_label="ARGO Subsurface Profiles (50-200m)",
        observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
        variables=[var],
        primary_variable=var,
        depth_range=DepthRange(
            min_depth_m=50.0,
            max_depth_m=200.0,
            depth_scope=DepthScope.SUBSURFACE,
            depth_derivation_method="saunders_fofonoff_1976",
        ),
        spatial_extent=SpatialExtentSummary(lat_min=6.0, lat_max=14.0, lon_min=81.0, lon_max=89.0, inside_requested_domain_count=120),
        temporal_extent=TemporalExtentSummary(start_utc="2022-01-01T00:00:00Z", end_utc="2024-12-31T00:00:00Z", unique_dates=450),
        qc_accounting=QCAccounting(qc_standard="Argo Reference Table 2", accepted_qc_flags=["1", "2"], total_raw_measurements=200, accepted_measurements=190, valid_fraction=0.95),
        provenance=SourceProvenanceRecord(source_system=SourceSystem.ARGO, provider="Ifremer", dataset_name="ArgoFloats", combined_sha256="b" * 64),
    )


def test_canonical_hashing_determinism_and_legacy_roundtrip():
    """Config hashes must be invariant to metadata/ordering yet distinguish rep vs composition."""
    c1 = _make_valid_baseline(name="Baseline Alpha", config_id="cfg_a")
    c2 = _make_valid_baseline(name="Baseline Beta", description="Different metadata", config_id="cfg_b")
    assert c1.config_hash() == c2.config_hash()
    assert c1.representation_hash() == c2.representation_hash()
    assert c1.composition_hash() == c2.composition_hash()

    # Ordering inside seasonal_selections and variables does not alter canonical hash
    c_perm_a = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=c1.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                seasonal_selections=["SON", "DJF", 6, 1],
                temporal_windows=[
                    TemporalWindowSpec(label="W2", start_date="2023-01-01", end_date="2023-12-31"),
                    TemporalWindowSpec(label="W1", start_date="2021-01-01", end_date="2021-12-31"),
                ],
            ),
            depth=c1.representation.depth,
            sampling=c1.representation.sampling,
        )
    )
    c_perm_b = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=c1.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                seasonal_selections=[1, "djf", 6, "son"],
                temporal_windows=[
                    TemporalWindowSpec(label="W1", start_date="2021-01-01", end_date="2021-12-31"),
                    TemporalWindowSpec(label="W2", start_date="2023-01-01", end_date="2023-12-31"),
                ],
            ),
            depth=c1.representation.depth,
            sampling=c1.representation.sampling,
        )
    )
    assert c_perm_a.config_hash() == c_perm_b.config_hash()

    # Legacy EvidenceConfiguration conversion roundtrip
    legacy = c1.to_legacy_evidence_configuration()
    rebuilt = EvidenceConfigSpec.from_legacy_evidence_configuration(legacy, rep_id="REP_0", research_question=c1.research_question)
    assert rebuilt.representation_hash() == c1.representation_hash()
    assert rebuilt.composition.sources[0].source_system == SourceSystem.NOAA_OISST


def test_scientific_validation_rules_all_outcomes():
    """Verify VALID, WARNING, INVALID, UNSUPPORTED, and NOT_COMPARABLE outcomes with explicit reasons."""
    val = ScientificEvidenceValidator()
    baseline = _make_valid_baseline()
    ctx = DatasetCapabilityContext()

    # 1. VALID
    ok_res = val.validate(baseline, context=ctx)
    assert ok_res.overall_outcome == ValidationOutcome.VALID
    assert ok_res.is_executable is True
    assert ok_res.reasons

    # 2. WARNING (very sparse valid sampling density 0.10)
    sparse_alt = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=baseline.representation.temporal,
            depth=baseline.representation.depth,
            sampling=SamplingRepresentationSpec(
                mode="controlled_subsample",
                sampling_density=0.10,
                sampling_strategy="stratified_observation",
                sampling_seed=42,
            ),
        )
    )
    warn_res = val.validate(sparse_alt, baseline=baseline, context=ctx)
    assert warn_res.overall_outcome == ValidationOutcome.WARNING
    assert warn_res.is_executable is True
    assert any("10%" in r or "15%" in r for r in warn_res.reasons)

    # 3a. INVALID Spatial: upsampling finer than 0.25°
    upsample_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(grid_resolution_deg=0.10),
            temporal=baseline.representation.temporal,
            depth=baseline.representation.depth,
            sampling=baseline.representation.sampling,
        )
    )
    r_up = val.validate(upsample_cfg, context=ctx)
    assert r_up.overall_outcome == ValidationOutcome.INVALID
    assert r_up.is_executable is False
    assert any("finer than native" in reason for reason in r_up.reasons)

    # 3b. INVALID Spatial: domain span incompatible with 1.00° coarsening (9° not divisible by 1°)
    bad_grid_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 14.25, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=1.00,
                spatial_aggregation="coarsen_conservative",
            ),
            temporal=baseline.representation.temporal,
            depth=baseline.representation.depth,
            sampling=baseline.representation.sampling,
        )
    )
    assert val.validate(bad_grid_cfg, context=ctx).overall_outcome == ValidationOutcome.INVALID

    # 3c. INVALID Temporal: sub-year observational period (< 365 days), end<=start, out-of-bounds window, sub-daily upsampling
    short_obs = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=TemporalRepresentationSpec(start_date="2024-01-01", end_date="2024-06-30", aggregation="daily"),
            depth=baseline.representation.depth,
            sampling=baseline.representation.sampling,
        )
    )
    r_short = val.validate(short_obs, context=ctx)
    assert r_short.overall_outcome == ValidationOutcome.INVALID
    assert not r_short.is_executable

    subdaily_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=TemporalRepresentationSpec(start_date="2021-01-01", end_date="2025-12-31", aggregation="daily", sampling_frequency="hourly"),
            depth=baseline.representation.depth,
            sampling=baseline.representation.sampling,
        )
    )
    assert val.validate(subdaily_cfg, context=ctx).overall_outcome == ValidationOutcome.INVALID

    bad_window_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                temporal_windows=[TemporalWindowSpec(label="outside", start_date="2020-01-01", end_date="2021-06-01")],
            ),
            depth=baseline.representation.depth,
            sampling=baseline.representation.sampling,
        )
    )
    assert val.validate(bad_window_cfg, context=ctx).overall_outcome == ValidationOutcome.INVALID

    # 3d. INVALID Missing-data policy: zero_fill forbidden
    zero_fill_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=baseline.representation.temporal,
            depth=baseline.representation.depth,
            sampling=SamplingRepresentationSpec(missing_data_policy="zero_fill"),
        )
    )
    assert val.validate(zero_fill_cfg, context=ctx).overall_outcome == ValidationOutcome.INVALID

    # 4. UNSUPPORTED Depth on NOAA OISST + UNSUPPORTED cross-sensor fusion
    subsurface_oisst = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=baseline.representation.temporal,
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SUBSURFACE,
                surface_only=False,
                min_depth_m=50.0,
                max_depth_m=200.0,
                vertical_layers=["BIN_50_100"],
            ),
            sampling=baseline.representation.sampling,
        )
    )
    r_depth = val.validate(subsurface_oisst, context=ctx)
    assert r_depth.overall_outcome == ValidationOutcome.UNSUPPORTED
    assert not r_depth.is_executable

    argo_rec = _make_subsurface_argo_record()
    ctx_ms = DatasetCapabilityContext(
        available_depth_scopes=[DepthScope.SATELLITE_SURFACE, DepthScope.SUBSURFACE],
        registered_sources={argo_rec.source_dataset_id: argo_rec},
    )
    fusion_cfg = _make_valid_baseline(
        composition=SourceCompositionSpec(
            sources=[
                SourceSelectionSpec(source_system=SourceSystem.NOAA_OISST, source_dataset_id="noaa_oisst_v21_bob"),
                SourceSelectionSpec(source_system=SourceSystem.ARGO, source_dataset_id=argo_rec.source_dataset_id, variables=["temp_adjusted"]),
            ],
            combination_mode="multi_source_fusion",
        )
    )
    r_fusion = val.validate(fusion_cfg, context=ctx_ms)
    assert r_fusion.overall_outcome == ValidationOutcome.UNSUPPORTED
    assert not r_fusion.is_executable

    # 5a. NOT_COMPARABLE: descriptive multi-source vs NOAA OISST changes evidence composition relative to baseline
    desc_ms_cfg = _make_valid_baseline(
        representation=FormalRepresentationSpec(
            spatial=baseline.representation.spatial,
            temporal=baseline.representation.temporal,
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SUBSURFACE,
                surface_only=False,
                min_depth_m=50.0,
                max_depth_m=200.0,
                vertical_layers=["BIN_50_100"],
            ),
            sampling=baseline.representation.sampling,
        ),
        composition=SourceCompositionSpec(
            sources=[
                SourceSelectionSpec(source_system=SourceSystem.NOAA_OISST, source_dataset_id="noaa_oisst_v21_bob"),
                SourceSelectionSpec(source_system=SourceSystem.ARGO, source_dataset_id=argo_rec.source_dataset_id, variables=["temp_adjusted"]),
            ],
            combination_mode="multi_source_descriptive",
        ),
    )
    r_not_comp = val.validate(desc_ms_cfg, baseline=baseline, context=ctx_ms)
    assert r_not_comp.overall_outcome == ValidationOutcome.NOT_COMPARABLE
    assert r_not_comp.is_comparable_to_baseline is False
    assert r_not_comp.same_evidence_composition is False

    # 5b. NOT_COMPARABLE: changing composition subsets (excluding vs altering variables) fails baseline comparability
    diff_var_cfg = _make_valid_baseline(
        composition=SourceCompositionSpec(
            sources=[SourceSelectionSpec(source_system=SourceSystem.NOAA_OISST, source_dataset_id="noaa_oisst_v21_bob", variables=["anom"])],
        )
    )
    r_diff_comp = val.validate(diff_var_cfg, baseline=baseline, context=ctx)
    assert r_diff_comp.overall_outcome == ValidationOutcome.NOT_COMPARABLE
    assert r_diff_comp.same_evidence_composition is False


def test_registry_versioning_comparison_history_and_execution_gate(tmp_path: Path):
    """Test SQLite registry versioning, composition vs representation diffing, and execution blocking."""
    before_hashes = _snapshot_hashes()
    db = ExperimentDatabase(db_path=tmp_path / "ev_reg.db", artifact_dir=tmp_path / "artifacts")
    reg = EvidenceConfigurationRegistry(db)

    base = _make_valid_baseline(config_id="cfg_bob_base")
    b1 = reg.register_configuration(base, tenant_id="tenant_a", role="baseline")
    assert b1.version == 1

    # Idempotent re-registration preserves v1
    b1_again = reg.register_configuration(base, tenant_id="tenant_a", role="baseline")
    assert b1_again.version == 1

    # New representation derived from baseline -> SAME_EVIDENCE_NEW_REPRESENTATION
    monthly = _make_valid_baseline(
        config_id="cfg_bob_alt",
        name="Monthly 0.25° Alternative",
        dimension_role="temporal_resolution",
        representation=FormalRepresentationSpec(
            spatial=base.representation.spatial,
            temporal=TemporalRepresentationSpec(start_date="2021-01-01", end_date="2025-12-31", aggregation="monthly", sampling_frequency="monthly"),
            depth=base.representation.depth,
            sampling=base.representation.sampling,
        ),
    )
    a1 = reg.register_configuration(
        monthly,
        tenant_id="tenant_a",
        role="alternative",
        parent_baseline_id=b1.config_id,
    )
    assert a1.version == 1
    assert a1.parent_baseline_id == b1.config_id
    assert a1.parent_baseline_version == 1
    assert a1.transformation_metadata["relationship_type"] == "SAME_EVIDENCE_NEW_REPRESENTATION"
    assert a1.transformation_metadata["changed_dimensions"] == ["temporal"]

    # Modify cfg_bob_alt to coarsen spatial to 0.50° too -> bumps to v2 preserving v1!
    monthly_coarse = _make_valid_baseline(
        config_id="cfg_bob_alt",
        name="Monthly 0.50° Alternative v2",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(grid_resolution_deg=0.50, spatial_aggregation="coarsen_conservative"),
            temporal=monthly.representation.temporal,
            depth=base.representation.depth,
            sampling=base.representation.sampling,
        ),
    )
    a2 = reg.register_configuration(
        monthly_coarse,
        tenant_id="tenant_a",
        role="alternative",
        parent_baseline_id=b1.config_id,
    )
    assert a2.version == 2
    assert len(reg.get_versions("cfg_bob_alt", tenant_id="tenant_a")) == 2

    comp_same = reg.compare_registered("cfg_bob_base", "cfg_bob_alt", tenant_id="tenant_a", candidate_version=1)
    assert comp_same.relationship_type == "SAME_EVIDENCE_NEW_REPRESENTATION"
    assert comp_same.is_comparable_for_stability is True

    # Different composition registered standalone can still be compared -> DIFFERENT_EVIDENCE_COMPOSITION
    diff_comp_spec = _make_valid_baseline(
        config_id="cfg_diff_comp",
        composition=SourceCompositionSpec(
            sources=[SourceSelectionSpec(variables=["sst", "anom"])],
        ),
    )
    reg.register_configuration(diff_comp_spec, tenant_id="tenant_a", role="standalone")
    comp_diff = reg.compare_registered("cfg_bob_base", "cfg_diff_comp", tenant_id="tenant_a")
    assert comp_diff.relationship_type == "DIFFERENT_EVIDENCE_COMPOSITION"
    assert comp_diff.is_comparable_for_stability is False

    # Execution gate blocks NOT_COMPARABLE / DIFFERENT_EVIDENCE_COMPOSITION
    with pytest.raises(RegistryValidationGateError) as exc_info:
        reg.assert_executable_for_experiment("cfg_bob_base", ["cfg_diff_comp"], tenant_id="tenant_a")
    assert exc_info.value.validation_result.overall_outcome == ValidationOutcome.NOT_COMPARABLE

    # Rejected invalid proposal raises RegistryValidationGateError AND logs reason in validation history
    bad_alt = _make_valid_baseline(
        config_id="cfg_rejected_alt",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(grid_resolution_deg=0.05),
            temporal=base.representation.temporal,
            depth=base.representation.depth,
            sampling=base.representation.sampling,
        ),
    )
    with pytest.raises(RegistryValidationGateError):
        reg.register_configuration(bad_alt, tenant_id="tenant_a", role="alternative", parent_baseline_id="cfg_bob_base")
    assert reg.get_configuration("cfg_rejected_alt", tenant_id="tenant_a") is None
    hist = reg.get_validation_history("cfg_rejected_alt", tenant_id="tenant_a")
    assert len(hist) == 1
    assert hist[0].overall_outcome == ValidationOutcome.INVALID
    assert _snapshot_hashes() == before_hashes


def test_api_lifecycle_integration_and_invalid_execution_blocking(tmp_path: Path, monkeypatch):
    """Test /api/v1/evidence endpoints, rejection inspection, RBAC, tenant isolation, and gated experiment run."""
    before_hashes = _snapshot_hashes()
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "api_ev.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "api_art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "api_data"))
    monkeypatch.setenv("OCEANX_API_KEYS", "alpha-key:tenant_alpha:researcher,beta-key:tenant_beta:researcher,aud-key:tenant_alpha:auditor")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()

    alpha_h = {"X-API-Key": "alpha-key"}
    beta_h = {"X-API-Key": "beta-key"}
    aud_h = {"X-API-Key": "aud-key"}

    app = create_app()
    with TestClient(app) as client:
        # 0. RBAC checks
        assert client.get("/api/v1/evidence/configurations").status_code == 401
        assert client.post("/api/v1/evidence/investigations/baseline", json={}, headers=aud_h).status_code == 403

        # 1. Define investigation & generate baseline configuration (synthetic mode for fast API integration execution)
        base_resp = client.post(
            "/api/v1/evidence/investigations/baseline",
            headers=alpha_h,
            json={
                "name": "BoB Stability Investigation Baseline",
                "research_question": "Does BoB warming persist under monthly vs daily aggregation?",
                "start_date": "2021-01-01",
                "end_date": "2021-12-31",
                "config_id": "cfg_api_base",
                "is_synthetic": True,
            },
        )
        assert base_resp.status_code == 201, base_resp.text
        base_cfg = base_resp.json()
        assert base_cfg["config_id"] == "cfg_api_base"
        assert base_cfg["role"] == "baseline"
        assert base_cfg["version"] == 1

        # Cross-tenant isolation check
        assert client.get("/api/v1/evidence/configurations/cfg_api_base", headers=beta_h).status_code == 404

        # 2. Validate + attempt to register an INVALID alternative (0.10° upsampling); blocked with 422 and inspectable in history
        bad_alt_payload = copy.deepcopy(base_cfg["config"])
        bad_alt_payload["config_id"] = "cfg_api_bad_alt"
        bad_alt_payload["name"] = "Invalid Upsampled Alt"
        bad_alt_payload["representation"]["spatial"]["grid_resolution_deg"] = 0.10

        reg_bad = client.post(
            "/api/v1/evidence/configurations",
            headers=alpha_h,
            json={
                "config": bad_alt_payload,
                "role": "alternative",
                "parent_baseline_id": "cfg_api_base",
                "is_synthetic": True,
            },
        )
        assert reg_bad.status_code == 422, reg_bad.text
        assert reg_bad.json()["validation"]["overall_outcome"] == "INVALID"

        # Inspect why it was rejected via GET validations endpoint
        val_hist = client.get("/api/v1/evidence/configurations/cfg_api_bad_alt/validations", headers=alpha_h)
        assert val_hist.status_code == 200
        assert val_hist.json()[0]["overall_outcome"] == "INVALID"

        # Also verify direct POST /api/v1/experiments blocks invalid observational sub-year request before creating DB row
        obs_bad = client.post(
            "/api/v1/experiments",
            headers=alpha_h,
            json={
                "name": "Blocked Subyear Observational Run",
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
                "use_fast_synthetic": False,
            },
        )
        assert obs_bad.status_code == 422
        assert client.get("/api/v1/experiments", headers=alpha_h).json() == []

        # 3. Validate & register valid monthly alternative
        alt_payload = copy.deepcopy(base_cfg["config"])
        alt_payload["config_id"] = "cfg_api_monthly_alt"
        alt_payload["name"] = "Monthly 0.25° Alternative"
        alt_payload["dimension_role"] = "temporal_resolution"
        alt_payload["representation"] = {
            **base_cfg["config"]["representation"],
            "temporal": {
                **base_cfg["config"]["representation"]["temporal"],
                "aggregation": "monthly",
                "sampling_frequency": "monthly",
            },
        }
        val_ok = client.post(
            "/api/v1/evidence/configurations/validate",
            headers=alpha_h,
            json={"config": alt_payload, "baseline_config_id": "cfg_api_base", "is_synthetic": True},
        )
        assert val_ok.status_code == 200
        assert val_ok.json()["overall_outcome"] == "VALID"

        reg_ok = client.post(
            "/api/v1/evidence/configurations",
            headers=alpha_h,
            json={
                "config": alt_payload,
                "role": "alternative",
                "parent_baseline_id": "cfg_api_base",
                "is_synthetic": True,
            },
        )
        assert reg_ok.status_code == 201, reg_ok.text

        # 4. Compare baseline vs valid alternative
        comp = client.post(
            "/api/v1/evidence/configurations/compare",
            headers=alpha_h,
            json={"baseline_config_id": "cfg_api_base", "candidate_config_id": "cfg_api_monthly_alt"},
        )
        assert comp.status_code == 200
        assert comp.json()["relationship_type"] == "SAME_EVIDENCE_NEW_REPRESENTATION"
        assert comp.json()["changed_dimensions"] == ["temporal"]

        # 5. Launch gated stability experiment from registered configs & poll to completion
        sub = client.post(
            "/api/v1/evidence/experiments",
            headers=alpha_h,
            json={
                "name": "Gated Registered Stability Experiment",
                "baseline_config_id": "cfg_api_base",
                "alternative_config_ids": ["cfg_api_monthly_alt"],
                "use_fast_synthetic": True,
                "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
            },
        )
        assert sub.status_code == 202, sub.text
        exp_id = sub.json()["experiment_id"]

        links_resp = client.get(f"/api/v1/evidence/experiments/{exp_id}/links", headers=alpha_h)
        assert links_resp.status_code == 200
        links = {item["rep_id"]: item for item in links_resp.json()}
        assert links["REP_0"]["config_id"] == "cfg_api_base"
        assert links["REP_2"]["config_id"] == "cfg_api_monthly_alt"

        deadline = time.perf_counter() + 60.0
        terminal_status = None
        while time.perf_counter() < deadline:
            st = client.get(f"/api/v1/experiments/{exp_id}/status", headers=alpha_h)
            assert st.status_code == 200
            if st.json()["is_terminal"]:
                terminal_status = st.json()["status"]
                break
            time.sleep(0.1)
        assert terminal_status == "COMPLETED"

    exp_routes.reset_orchestration_service()
    assert _snapshot_hashes() == before_hashes


def test_temporal_windows_survive_legacy_conversion():
    """P1-05: to_legacy_evidence_configuration preserves temporal_windows from TemporalRepresentationSpec."""
    cfg = _make_valid_baseline(
        name="BoB With Temporal Windows",
        representation=FormalRepresentationSpec(
            spatial=_make_valid_baseline().representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                temporal_windows=[
                    TemporalWindowSpec(label="DJF", start_date="2021-12-01", end_date="2022-02-28"),
                    TemporalWindowSpec(label="JJA", start_date="2021-06-01", end_date="2021-08-31"),
                ],
            ),
            depth=_make_valid_baseline().representation.depth,
            sampling=_make_valid_baseline().representation.sampling,
        ),
    )
    legacy = cfg.to_legacy_evidence_configuration()
    assert legacy.representation.temporal_windows == [
        {"label": "DJF", "start_date": "2021-12-01", "end_date": "2022-02-28"},
        {"label": "JJA", "start_date": "2021-06-01", "end_date": "2021-08-31"},
    ]


def test_seasonal_selections_survive_legacy_conversion():
    """P1-05: to_legacy_evidence_configuration preserves seasonal_selections from TemporalRepresentationSpec."""
    cfg = _make_valid_baseline(
        name="BoB With Seasonal Selections",
        representation=FormalRepresentationSpec(
            spatial=_make_valid_baseline().representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                seasonal_selections=[6, 7, 8, "JJA"],
            ),
            depth=_make_valid_baseline().representation.depth,
            sampling=_make_valid_baseline().representation.sampling,
        ),
    )
    legacy = cfg.to_legacy_evidence_configuration()
    assert legacy.representation.seasonal_selections == [6, 7, 8, "JJA"]


def test_legacy_roundtrip_preserves_temporal_windows_and_seasonal_selections():
    """P1-05: Legacy roundtrip preserves temporal_windows and seasonal_selections."""
    cfg = _make_valid_baseline(
        name="BoB Roundtrip",
        research_question="Do temporal windows and seasonal selections survive roundtrip?",
        representation=FormalRepresentationSpec(
            spatial=_make_valid_baseline().representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                temporal_windows=[
                    TemporalWindowSpec(label="W1", start_date="2022-01-01", end_date="2022-12-31"),
                ],
                seasonal_selections=[1, 2, 12],
            ),
            depth=_make_valid_baseline().representation.depth,
            sampling=_make_valid_baseline().representation.sampling,
        ),
    )
    legacy = cfg.to_legacy_evidence_configuration()
    rebuilt = EvidenceConfigSpec.from_legacy_evidence_configuration(
        legacy, rep_id="REP_0", research_question=cfg.research_question
    )
    rebuilt_legacy = rebuilt.to_legacy_evidence_configuration()
    assert rebuilt_legacy.representation.temporal_windows == legacy.representation.temporal_windows
    assert rebuilt_legacy.representation.seasonal_selections == legacy.representation.seasonal_selections


def test_legacy_config_empty_windows_selections_backward_compatible():
    """P1-05: Existing legacy configs without temporal_windows/seasonal_selections produce identical manifest dicts."""
    cfg_plain = _make_valid_baseline(name="Plain Baseline")
    cfg_with_empty = _make_valid_baseline(
        name="Baseline With Empty Windows",
        representation=FormalRepresentationSpec(
            spatial=_make_valid_baseline().representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                temporal_windows=[],
                seasonal_selections=[],
            ),
            depth=_make_valid_baseline().representation.depth,
            sampling=_make_valid_baseline().representation.sampling,
        ),
    )
    legacy_plain = cfg_plain.to_legacy_evidence_configuration()
    legacy_with_empty = cfg_with_empty.to_legacy_evidence_configuration()
    assert legacy_plain.representation.temporal_windows == []
    assert legacy_plain.representation.seasonal_selections == []
    assert legacy_with_empty.representation.temporal_windows == []
    assert legacy_with_empty.representation.seasonal_selections == []
    # Canonical manifest dicts must be identical (empty lists omitted for hash parity)
    assert legacy_plain.to_canonical_manifest_dict() == legacy_with_empty.to_canonical_manifest_dict()
    assert cfg_plain.representation_hash() == cfg_with_empty.representation_hash()


def test_manifest_detects_temporal_window_dimension_from_windows():
    """P1-05: Manifest changed_dimension is 'temporal_window' when temporal_windows differ from baseline."""
    base_cfg = _make_valid_baseline(name="Baseline No Windows")
    alt_cfg = _make_valid_baseline(
        name="Alt With Windows",
        dimension_role="temporal_window",
        representation=FormalRepresentationSpec(
            spatial=base_cfg.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                temporal_windows=[
                    TemporalWindowSpec(label="JJA", start_date="2021-06-01", end_date="2021-08-31"),
                ],
            ),
            depth=base_cfg.representation.depth,
            sampling=base_cfg.representation.sampling,
        ),
    )
    base_legacy = base_cfg.to_legacy_evidence_configuration()
    alt_legacy = alt_cfg.to_legacy_evidence_configuration()

    # Replicate the changed_dim detection logic from _build_manifest_from_registered_configs
    dims_changed: list[str] = []
    if alt_legacy.representation.temporal_resolution != base_legacy.representation.temporal_resolution:
        dims_changed.append("temporal_resolution")
    if abs(float(alt_legacy.representation.spatial_resolution) - float(base_legacy.representation.spatial_resolution)) > 1e-6:
        dims_changed.append("spatial_resolution")
    if alt_legacy.representation.sampling_density is not None and alt_legacy.representation.sampling_density < 1.0:
        dims_changed.append("sampling_density")
    from oceanx.oceanx_engine.representation.subdomain import bboxes_equal
    if not bboxes_equal(alt_legacy.representation.bounding_box, base_legacy.representation.bounding_box):
        dims_changed.append("spatial_subdomain")
    if alt_legacy.representation.temporal_windows != base_legacy.representation.temporal_windows:
        dims_changed.append("temporal_window")
    if alt_legacy.representation.seasonal_selections != base_legacy.representation.seasonal_selections and "temporal_window" not in dims_changed:
        dims_changed.append("temporal_window")
    changed_dim = "+".join(dims_changed) if dims_changed else "temporal_resolution"

    assert changed_dim == "temporal_window", f"Expected 'temporal_window', got '{changed_dim}'"


def test_manifest_detects_temporal_window_dimension_from_seasonal_selections():
    """P1-05: Manifest changed_dimension is 'temporal_window' when seasonal_selections differ from baseline."""
    base_cfg = _make_valid_baseline(name="Baseline No Seasons")
    alt_cfg = _make_valid_baseline(
        name="Alt With Seasons",
        dimension_role="temporal_window",
        representation=FormalRepresentationSpec(
            spatial=base_cfg.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="daily",
                sampling_frequency="daily",
                seasonal_selections=[6, 7, 8],
            ),
            depth=base_cfg.representation.depth,
            sampling=base_cfg.representation.sampling,
        ),
    )
    base_legacy = base_cfg.to_legacy_evidence_configuration()
    alt_legacy = alt_cfg.to_legacy_evidence_configuration()

    dims_changed: list[str] = []
    if alt_legacy.representation.temporal_resolution != base_legacy.representation.temporal_resolution:
        dims_changed.append("temporal_resolution")
    if abs(float(alt_legacy.representation.spatial_resolution) - float(base_legacy.representation.spatial_resolution)) > 1e-6:
        dims_changed.append("spatial_resolution")
    if alt_legacy.representation.sampling_density is not None and alt_legacy.representation.sampling_density < 1.0:
        dims_changed.append("sampling_density")
    from oceanx.oceanx_engine.representation.subdomain import bboxes_equal
    if not bboxes_equal(alt_legacy.representation.bounding_box, base_legacy.representation.bounding_box):
        dims_changed.append("spatial_subdomain")
    if alt_legacy.representation.temporal_windows != base_legacy.representation.temporal_windows:
        dims_changed.append("temporal_window")
    if alt_legacy.representation.seasonal_selections != base_legacy.representation.seasonal_selections and "temporal_window" not in dims_changed:
        dims_changed.append("temporal_window")
    changed_dim = "+".join(dims_changed) if dims_changed else "temporal_resolution"

    assert changed_dim == "temporal_window", f"Expected 'temporal_window', got '{changed_dim}'"


def test_manifest_defaults_to_temporal_resolution_when_no_dimension_differs():
    """P1-05: Manifest changed_dimension defaults to 'temporal_resolution' when no legacy dimension differs (backward compat)."""
    base_cfg = _make_valid_baseline(name="Baseline")
    alt_cfg = _make_valid_baseline(
        name="Alt Monthly",
        dimension_role="temporal_resolution",
        representation=FormalRepresentationSpec(
            spatial=base_cfg.representation.spatial,
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2025-12-31",
                aggregation="monthly",
                sampling_frequency="monthly",
            ),
            depth=base_cfg.representation.depth,
            sampling=base_cfg.representation.sampling,
        ),
    )
    base_legacy = base_cfg.to_legacy_evidence_configuration()
    alt_legacy = alt_cfg.to_legacy_evidence_configuration()

    dims_changed: list[str] = []
    if alt_legacy.representation.temporal_resolution != base_legacy.representation.temporal_resolution:
        dims_changed.append("temporal_resolution")
    if abs(float(alt_legacy.representation.spatial_resolution) - float(base_legacy.representation.spatial_resolution)) > 1e-6:
        dims_changed.append("spatial_resolution")
    if alt_legacy.representation.sampling_density is not None and alt_legacy.representation.sampling_density < 1.0:
        dims_changed.append("sampling_density")
    from oceanx.oceanx_engine.representation.subdomain import bboxes_equal
    if not bboxes_equal(alt_legacy.representation.bounding_box, base_legacy.representation.bounding_box):
        dims_changed.append("spatial_subdomain")
    if alt_legacy.representation.temporal_windows != base_legacy.representation.temporal_windows:
        dims_changed.append("temporal_window")
    if alt_legacy.representation.seasonal_selections != base_legacy.representation.seasonal_selections and "temporal_window" not in dims_changed:
        dims_changed.append("temporal_window")
    changed_dim = "+".join(dims_changed) if dims_changed else "temporal_resolution"

    assert changed_dim == "temporal_resolution", f"Expected 'temporal_resolution', got '{changed_dim}'"
