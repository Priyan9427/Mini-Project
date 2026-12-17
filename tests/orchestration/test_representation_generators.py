"""
Comprehensive tests for OceanX Implementation 02:
Multidimensional Representation Generation Engine, Controlled Generation Protocol,
Transformation Registry & Deterministic Replay, Real Cached NOAA OISST Integration,
Synthetic Ground-Truth Scenarios, and FastAPI Workflow Integration.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    ValidationOutcome,
)
from oceanx.oceanx_engine.evidence.schemas import (
    DepthRepresentationSpec,
    SourceCompositionSpec,
    SourceSelectionSpec,
)
from oceanx.oceanx_engine.config.settings import OceanXSettings
from oceanx.oceanx_engine.ingestion.compatibility import describe_noaa_oisst_source_record
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    DepthScope,
    ObservationGeometry,
    PointProfileObservation,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.representation.builder import FROZEN_REPRESENTATIONS, build_representation
from oceanx.oceanx_engine.representation.contracts import RepresentationConfig
from oceanx.oceanx_engine.representation.generators import (
    ControlledRepresentationGenerator,
    DepthRepresentationGenerator,
    GenerationProtocolRequest,
    SamplingRepresentationGenerator,
    SourceCompositionGenerator,
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
    TransformationRegistry,
    compute_gridded_data_sha256,
    materialize_gridded_configuration,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "evidence" / "benchmark_results.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _make_baseline_config(start_date: str = "2021-01-01", end_date: str = "2021-12-31") -> EvidenceConfigSpec:
    from oceanx.oceanx_engine.evidence.schemas import (
        DepthRepresentationSpec,
        FormalRepresentationSpec,
        SamplingRepresentationSpec,
        SourceCompositionSpec,
        SpatialRepresentationSpec,
        TemporalRepresentationSpec,
    )

    return EvidenceConfigSpec(
        name="BoB Baseline 0.25° Daily",
        research_question="Does BoB warming persist across representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start_date,
                end_date=end_date,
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
            sampling=SamplingRepresentationSpec(mode="full", sampling_density=1.0, sampling_strategy="full"),
        ),
        composition=SourceCompositionSpec(),
    )


def _make_argo_dataset_and_obs() -> tuple[SourceDatasetRecord, list[PointProfileObservation]]:
    var = SourceVariableSpec(
        name="temp_adjusted",
        standard_name="sea_water_temperature",
        canonical_quantity="temperature",
        units="degree_Celsius",
        is_adjusted=True,
    )
    rec = SourceDatasetRecord(
        source_dataset_id="argo_bob_2024",
        source_system=SourceSystem.ARGO,
        dataset_label="ARGO Profiles BoB 2024",
        observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
        variables=[var],
        primary_variable=var,
        depth_range=DepthRange(min_depth_m=2.0, max_depth_m=150.0, depth_scope=DepthScope.DEPTH_RESOLVED),
        spatial_extent=SpatialExtentSummary(lat_min=6.0, lat_max=14.0, lon_min=81.0, lon_max=89.0, inside_requested_domain_count=4),
        temporal_extent=TemporalExtentSummary(start_utc="2024-01-01T00:00:00Z", end_utc="2024-12-31T00:00:00Z", unique_dates=4),
        qc_accounting=QCAccounting(qc_standard="Argo Reference Table 2", accepted_qc_flags=["1", "2"], total_raw_measurements=4, accepted_measurements=4, valid_fraction=1.0),
        provenance=SourceProvenanceRecord(source_system=SourceSystem.ARGO, provider="Ifremer", dataset_name="ArgoFloats", combined_sha256="a" * 64),
    )
    obs = [
        PointProfileObservation(observation_id="p1", source_system=SourceSystem.ARGO, platform_or_station_id="29021", cycle_number=1, timestamp_utc="2024-01-10T00:00:00Z", latitude=10.0, longitude=85.0, pressure_dbar=2.5, depth_m=2.5, variable_name="temp_adjusted", value=28.4, units="degree_Celsius", qc_flag="1", data_mode="D", is_adjusted=True),
        PointProfileObservation(observation_id="p2", source_system=SourceSystem.ARGO, platform_or_station_id="29021", cycle_number=1, timestamp_utc="2024-01-10T00:00:00Z", latitude=10.0, longitude=85.0, pressure_dbar=15.0, depth_m=14.9, variable_name="temp_adjusted", value=27.9, units="degree_Celsius", qc_flag="1", data_mode="D", is_adjusted=True),
        PointProfileObservation(observation_id="p3", source_system=SourceSystem.ARGO, platform_or_station_id="29021", cycle_number=2, timestamp_utc="2024-01-20T00:00:00Z", latitude=10.2, longitude=85.2, pressure_dbar=75.0, depth_m=74.5, variable_name="temp_adjusted", value=22.1, units="degree_Celsius", qc_flag="1", data_mode="R", is_adjusted=False),
        PointProfileObservation(observation_id="p4", source_system=SourceSystem.ARGO, platform_or_station_id="29021", cycle_number=2, timestamp_utc="2024-01-20T00:00:00Z", latitude=10.2, longitude=85.2, pressure_dbar=120.0, depth_m=119.2, variable_name="temp_adjusted", value=18.5, units="degree_Celsius", qc_flag="2", data_mode="D", is_adjusted=True),
    ]
    return rec, obs


def test_spatial_temporal_sampling_generators_preserve_baseline_immutability():
    """Verify spatial coarsening/subdomain, temporal cadence/seasonal slicing, and seeded sampling."""
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=365)
    input_hash_before = compute_gridded_data_sha256(ds)
    base_cfg = _make_baseline_config("2021-01-01", "2021-12-31")

    # 1. Spatial coarsening (0.50°) & valid subdomain
    sp_gen = SpatialRepresentationGenerator()
    r_coarse = sp_gen.apply(ds, base_cfg, grid_resolution_deg=0.50)
    assert r_coarse.dataset is not None
    assert r_coarse.dataset.sizes["lat"] == 20
    assert r_coarse.dataset.sizes["lon"] == 20
    assert r_coarse.provenance.input_observation_count > 0
    assert r_coarse.provenance.output_observation_count > 0
    assert "fractional_ocean_coverage" in r_coarse.dataset

    r_sub = sp_gen.apply(
        ds,
        base_cfg,
        grid_resolution_deg=0.50,
        bounding_box={"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0},
        allow_subdomain_change=True,
    )
    assert r_sub.dataset is not None
    assert r_sub.dataset.sizes["lat"] == 12
    assert r_sub.dataset.sizes["lon"] == 12

    # 2. Temporal weekly, monthly, and JJAS seasonal selection
    tm_gen = TemporalRepresentationGenerator()
    r_weekly = tm_gen.apply(ds, base_cfg, aggregation="weekly")
    assert r_weekly.dataset is not None
    assert 50 <= r_weekly.dataset.sizes["time"] <= 54

    # One synthetic year: only the synthetic demonstration context may go below 365.25 days.
    r_jjas = tm_gen.apply(
        ds,
        base_cfg,
        aggregation="daily",
        seasonal_selections=["JJAS"],
        context=DatasetCapabilityContext(is_synthetic=True),
    )
    assert r_jjas.dataset is not None
    months = set(int(np.datetime64(t, "M").astype(str).split("-")[1]) for t in r_jjas.dataset["time"].values)
    assert months == {6, 7, 8, 9}

    # 3. Deterministic seeded sampling
    sm_gen = SamplingRepresentationGenerator()
    s1 = sm_gen.apply_gridded(ds, base_cfg, sampling_density=0.50, sampling_strategy="stratified_observation", sampling_seed=99)
    s2 = sm_gen.apply_gridded(ds, base_cfg, sampling_density=0.50, sampling_strategy="stratified_observation", sampling_seed=99)
    s3 = sm_gen.apply_gridded(ds, base_cfg, sampling_density=0.50, sampling_strategy="stratified_observation", sampling_seed=100)
    assert s1.provenance.output_coverage.data_sha256 == s2.provenance.output_coverage.data_sha256
    assert s1.provenance.output_coverage.data_sha256 != s3.provenance.output_coverage.data_sha256
    assert abs(s1.summary["realized_retention_fraction"] - 0.50) < 0.02

    # Original baseline dataset must be bit-identical (unmutated)
    assert compute_gridded_data_sha256(ds) == input_hash_before


def test_depth_and_source_composition_generators_enforce_scientific_integrity():
    """Verify depth generator forbids OISST depth synthesis and LOO rejects duplicate-source transforms."""
    base_cfg = _make_baseline_config("2024-01-01", "2024-12-31")
    noaa_rec = describe_noaa_oisst_source_record(start_date="2024-01-01", end_date="2024-12-31", total_valid_dates=366)
    argo_rec, argo_obs = _make_argo_dataset_and_obs()

    dp_gen = DepthRepresentationGenerator()
    # Must NEVER invent depth on surface-only NOAA OISST
    with pytest.raises(ValueError, match="Cannot manufacture depth-resolved observations"):
        dp_gen.apply([], noaa_rec, base_cfg, bin_id="BIN_50_100")

    # Genuine ARGO observations preserve original objects & filter strictly without interpolation
    res_surface = dp_gen.apply(argo_obs, argo_rec, base_cfg, bin_id="BIN_0_5")
    assert res_surface.observations is not None and len(res_surface.observations) == 1
    assert res_surface.observations[0].observation_id == "p1"

    res_deep = dp_gen.apply(argo_obs, argo_rec, base_cfg, min_depth_m=50.0, max_depth_m=150.0, inclusive_upper=True)
    assert res_deep.observations is not None and len(res_deep.observations) == 2
    assert {o.observation_id for o in res_deep.observations} == {"p3", "p4"}
    assert res_deep.provenance.input_observation_count == 4
    assert res_deep.provenance.output_observation_count == 2

    # Observation subset by data_mode='D' (delayed mode only)
    sm_gen = SamplingRepresentationGenerator()
    d_only = sm_gen.apply_point_subset(argo_obs, base_cfg, allowed_data_modes=["D"])
    assert d_only.observations is not None and len(d_only.observations) == 3

    # Source composition & leave-one-source-out
    comp_gen = SourceCompositionGenerator()
    # Must NEVER treat two copies/transforms of one source as independent sources
    with pytest.raises(ValueError, match="Duplicate source_dataset_id"):
        comp_gen.generate_leave_one_source_out(base_cfg, [noaa_rec, noaa_rec])

    loo_results = comp_gen.generate_leave_one_source_out(base_cfg, [noaa_rec, argo_rec])
    assert len(loo_results) == 2
    assert loo_results[0].summary["excluded_source"] == noaa_rec.source_dataset_id
    assert loo_results[1].summary["excluded_source"] == argo_rec.source_dataset_id
    assert loo_results[0].provenance.canonical_sha256


def test_controlled_protocol_2d_execution_and_transformation_replay(tmp_path: Path):
    """Test 1D/2D protocol counts, rejection tracking, workload, builder 2D support, and replay parity."""
    before_hashes = _snapshot_hashes()
    base_cfg = _make_baseline_config("2021-01-01", "2021-12-31")
    db = ExperimentDatabase(db_path=tmp_path / "gen.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    tx_reg = TransformationRegistry(db)

    b_reg = reg.register_configuration(base_cfg, tenant_id="tenant_g", role="baseline")
    proto = ControlledRepresentationGenerator(validator=reg.validator)
    req = GenerationProtocolRequest(
        spatial_resolutions=[0.10, 0.50],  # 0.10° must be REJECTED as INVALID; 0.50° accepted
        temporal_resolutions=["monthly"],
        depth_bins=["BIN_50_100"],  # UNSUPPORTED on NOAA OISST -> REJECTED
        sampling_densities=[0.50],
        sampling_strategy="stratified_observation",
        sampling_seed=7,
        include_2d_combinations=True,
        max_generated=12,
    )
    summary = proto.generate(b_reg.config, req, registry=reg, tenant_id="tenant_g", register_accepted=True)
    assert summary.generated_count <= 12
    assert summary.accepted_count >= 5  # 1D(0.50, monthly, 50%) + 2D(0.50+monthly, 0.50+50%, monthly+50%)
    assert summary.rejected_count >= 2  # 0.10° upsampling, BIN_50_100 depth on OISST (+ 2D with 0.10°)
    assert all(summary.relationships[e.config.config_id] == "SAME_EVIDENCE_NEW_REPRESENTATION" for e in summary.accepted)
    assert summary.total_estimated_workload["total_effective_cell_timesteps"] > 0

    # Find accepted 2D Spatial(0.50°) + Temporal(monthly) and verify materialize + builder 2D + deterministic replay
    entry_2d = next(
        e for e in summary.accepted
        if e.dimension_order == 2 and e.changed_dimensions == ["spatial", "temporal"]
    )
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=365)
    tx_res = materialize_gridded_configuration(ds, b_reg.config, entry_2d.config)
    assert tx_res.dataset is not None
    assert tx_res.dataset.sizes["lat"] == 20
    assert tx_res.dataset.sizes["lon"] == 20
    assert tx_res.dataset.sizes["time"] == 12

    # Also verify legacy builder matches when invoked with 2D RepresentationConfig
    from oceanx.oceanx_engine.config.settings import StudyPeriod

    rep_2d_ds = build_representation(
        ds,
        rep_id="REP_ALT_2D",
        study_period=StudyPeriod(start_date="2021-01-01", end_date="2021-12-31"),
        config=RepresentationConfig(
            id="REP_ALT_2D",
            name="2D Monthly 0.50",
            temporal_resolution="monthly",
            spatial_resolution=0.50,
            description="2D spatial+temporal test",
        ),
    )
    assert compute_gridded_data_sha256(rep_2d_ds) == compute_gridded_data_sha256(tx_res.dataset)

    # Persist transformation provenance & verify deterministic replay
    stored_tx = tx_reg.record(tx_res.provenance, tenant_id="tenant_g")
    replay_rep = tx_reg.replay_gridded_transformation(
        stored_tx.transformation_id,
        ds,
        b_reg.config,
        entry_2d.config,
        tenant_id="tenant_g",
    )
    assert replay_rep.hash_parity_verified is True
    assert replay_rep.observation_count_verified is True
    assert replay_rep.max_abs_diff == 0.0
    assert _snapshot_hashes() == before_hashes


def test_real_cached_noaa_oisst_generation_and_api_replay(tmp_path: Path, monkeypatch):
    """
    Real cached NOAA OISST v2.1 (2024-01-01..2024-12-31, 366 days read-only) integration test
    plus FastAPI /api/v1/representations/generate & /transformations/replay workflow.
    """
    cache_dir = REPO_ROOT / "data" / "cache"
    if not (cache_dir / "oisst_bob_20240101.nc").exists():
        pytest.skip("Real cached NOAA 2024 archive not present.")

    before_hashes = _snapshot_hashes()
    ingestor = OISSTIngestor(config=OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False))
    real_ds = assemble_multi_year_dataset(
        start_date="2024-01-01",
        end_date="2024-12-31",
        ingestor=ingestor,
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    base_cfg = _make_baseline_config("2024-01-01", "2024-12-31")
    target_2d = SpatialRepresentationGenerator().build_config(base_cfg, grid_resolution_deg=0.50)
    target_2d = TemporalRepresentationGenerator().build_config(target_2d, aggregation="monthly")

    # Measure wall-clock transformation runtime on genuine 366-day BoB NOAA archive
    t0 = time.perf_counter()
    res_real = materialize_gridded_configuration(real_ds, base_cfg, target_2d)
    elapsed_real_s = time.perf_counter() - t0
    assert res_real.dataset is not None
    assert res_real.dataset.sizes == {"time": 12, "lat": 20, "lon": 20}
    assert res_real.provenance.output_observation_count > 0
    assert elapsed_real_s < 10.0

    # End-to-end API generation + transformation persistence + deterministic replay
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "gen_api.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "gen_art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "gen_data"))
    monkeypatch.setenv("OCEANX_API_KEYS", "gen-key:tenant_gen:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "gen-key"}

    with TestClient(create_app()) as client:
        gen_resp = client.post(
            "/api/v1/representations/generate",
            headers=headers,
            json={
                "baseline": {
                    "name": "2024 NOAA Generation Baseline",
                    "research_question": "Does 2024 BoB warming remain stable across 2D transforms?",
                    "start_date": "2024-01-01",
                    "end_date": "2024-12-31",
                    "config_id": "cfg_gen_2024_base",
                    "is_synthetic": False,
                },
                "protocol": {
                    "spatial_resolutions": [0.10, 0.50],
                    "temporal_resolutions": ["monthly"],
                    "sampling_densities": [0.50],
                    "include_2d_combinations": True,
                    "max_generated": 10,
                },
                "is_synthetic": False,
                "register_accepted": True,
            },
        )
        assert gen_resp.status_code == 200, gen_resp.text
        body = gen_resp.json()
        assert body["accepted_count"] >= 5
        assert body["rejected_count"] >= 1
        assert body["total_estimated_workload"]["total_effective_cell_timesteps"] > 0

        # Persist real transformation & verify API GET/list/replay (synthetic quick replay over same schema)
        svc = exp_routes.get_orchestration_service()
        target_reg = next(
            e["config"]["config_id"]
            for e in body["accepted"]
            if e["changed_dimensions"] == ["spatial", "temporal"]
        )
        # Re-record transformation under svc DB & replay via HTTP
        b_reg = svc.evidence_registry.get_configuration("cfg_gen_2024_base", tenant_id="tenant_gen")
        t_reg = svc.evidence_registry.get_configuration(target_reg, tenant_id="tenant_gen")
        assert b_reg is not None and t_reg is not None
        syn_ds = create_synthetic_oisst_dataset(start_date="2024-01-01", num_days=366)
        tx_out = materialize_gridded_configuration(syn_ds, b_reg.config, t_reg.config)
        svc.transformation_registry.record(tx_out.provenance, tenant_id="tenant_gen")

        tx_list = client.get("/api/v1/representations/transformations", headers=headers)
        assert tx_list.status_code == 200
        assert any(t["transformation_id"] == tx_out.provenance.transformation_id for t in tx_list.json())

        rep_resp = client.post(
            f"/api/v1/representations/transformations/{tx_out.provenance.transformation_id}/replay",
            headers=headers,
            json={
                "baseline_config_id": "cfg_gen_2024_base",
                "target_config_id": target_reg,
                "use_fast_synthetic": True,
            },
        )
        assert rep_resp.status_code == 200, rep_resp.text
        assert rep_resp.json()["hash_parity_verified"] is True
        assert rep_resp.json()["max_abs_diff"] == 0.0

    exp_routes.reset_orchestration_service()
    assert _snapshot_hashes() == before_hashes


class _AlwaysExecutableValidator:
    """Stub validator that returns VALID so protocol guards are exercised directly."""

    def validate(self, config, *, baseline=None, context=None, research_question=None):
        from oceanx.oceanx_engine.evidence.validator import EvidenceValidationResult

        return EvidenceValidationResult(
            config_id=config.config_id or f"evcfg_{config.config_hash()[:16]}",
            config_hash=config.config_hash(),
            representation_hash=config.representation_hash(),
            composition_hash=config.composition_hash(),
            baseline_config_id=baseline.config_id if baseline else None,
            baseline_config_hash=baseline.config_hash() if baseline else None,
            overall_outcome=ValidationOutcome.VALID,
            is_executable=True,
            is_comparable_to_baseline=True,
            same_evidence_composition=True,
            primary_reason="stub acceptable for guard test",
            reasons=[],
        )


def test_gridded_materializer_guards_reject_composition_and_depth_changes():
    """Gridded materialization must never silently ignore composition or depth changes."""
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=30)
    base_cfg = _make_baseline_config("2021-01-01", "2021-01-30")
    stub = _AlwaysExecutableValidator()

    # 1. Composition change (adding an in-situ source) is rejected.
    comp_target = base_cfg.model_copy(
        update={
            "name": "Composition-changed target",
            "config_id": "cfg_guard_comp",
            "dimension_role": "source_composition",
            "composition": SourceCompositionSpec(
                sources=[
                    SourceSelectionSpec(),
                    SourceSelectionSpec(
                        source_system=SourceSystem.ARGO,
                        source_dataset_id="argo_bob_2024",
                        dataset_label="ARGO Profiles BoB",
                        product_type=None,
                        source_version=None,
                        variables=["temp_adjusted"],
                    ),
                ],
                combination_mode="multi_source_descriptive",
                primary_variable="sst",
            ),
        }
    )
    assert comp_target.composition_hash() != base_cfg.composition_hash()
    with pytest.raises(ValueError, match="cannot change source composition"):
        materialize_gridded_configuration(ds, base_cfg, comp_target, validator=stub)

    # 2. Depth regime change is rejected.
    depth_spec = DepthRepresentationSpec(
        depth_scope=DepthScope.DEPTH_BIN,
        surface_only=False,
        min_depth_m=50.0,
        max_depth_m=100.0,
        vertical_layers=["BIN_50_100"],
    )
    depth_target = base_cfg.model_copy(
        update={
            "name": "Depth-changed target",
            "config_id": "cfg_guard_depth",
            "dimension_role": "depth_layer",
            "representation": base_cfg.representation.model_copy(
                update={"depth": depth_spec}
            ),
        }
    )
    with pytest.raises(ValueError, match="cannot change depth regime"):
        materialize_gridded_configuration(ds, base_cfg, depth_target, validator=stub)

    # 3. Even matched baseline/target non-surface configs are rejected: the
    # gridded materializer only supports surface NOAA OISST configurations.
    non_surface_base = base_cfg.model_copy(
        update={
            "name": "Subsurface baseline",
            "config_id": "cfg_guard_non_surface_base",
            "representation": base_cfg.representation.model_copy(
                update={"depth": depth_spec}
            ),
        }
    )
    non_surface_target = non_surface_base.model_copy(
        update={
            "name": "Subsurface target",
            "config_id": "cfg_guard_non_surface_target",
            "representation": non_surface_base.representation.model_copy(
                update={
                    "temporal": non_surface_base.representation.temporal.model_copy(
                        update={"seasonal_selections": ["JJAS"]}
                    )
                }
            ),
        }
    )
    assert non_surface_target.representation.depth == non_surface_base.representation.depth
    assert non_surface_target.composition_hash() == non_surface_base.composition_hash()
    with pytest.raises(ValueError, match="supports only surface"):
        materialize_gridded_configuration(
            ds, non_surface_base, non_surface_target, validator=stub
        )
