"""End-to-end multisource orchestration, scientific correctness, persistence/replay.

The pipeline is executed on bounded synthetic fixtures that are explicitly
labelled synthetic. Its job here is to prove the *routing and refusal* logic:
real observations reach the ratified comparability gate, and when that gate says
``UNSUPPORTED`` no stability result is fabricated.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.multisource.experiment import (
    EXPERIMENT_ID,
    run_real_evidence_experiment,
)
from oceanx.oceanx_engine.orchestration.multisource_store import MultisourceStore


@pytest.fixture
def pipeline_outputs(synthetic_sources):
    tmp = synthetic_sources["tmp"]
    out = tmp / "evidence"
    payload = run_real_evidence_experiment(
        out,
        sources_dir=synthetic_sources["sources"],
        cache_dir=synthetic_sources["cache"],
        work_dir=tmp / "work",
    )
    return payload, out


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def test_pipeline_executes_end_to_end_and_writes_evidence(pipeline_outputs):
    payload, out = pipeline_outputs
    evidence = out / f"{EXPERIMENT_ID}.evidence.json"
    assert evidence.exists()
    on_disk = json.loads(evidence.read_text(encoding="utf-8"))
    assert on_disk["experiment_id"] == EXPERIMENT_ID
    assert on_disk["deterministic_payload_sha256"] == payload["deterministic_payload_sha256"]


def test_source_inclusion_and_removal_are_identifiable(pipeline_outputs):
    payload, _ = pipeline_outputs
    snapshot = payload["source_catalogue_snapshot"]
    dataset_ids = {snapshot["argo"]["source_dataset_id"]}
    dataset_ids.update(r["source_dataset_id"] for r in snapshot["rama"])
    assert len(dataset_ids) == 2  # ARGO surface + one RAMA file

    manifest = payload["harmonization_manifest"]
    assert manifest["candidate_observations"] > 0
    assert manifest["matched_pairs"] > 0
    # The exact source composition is recorded, not implied.
    assert snapshot["noaa_oisst"]["source_dataset_id"] == "noaa_oisst_v21_bob"


def test_source_composition_identity_changes_with_depth_window(tmp_path, synthetic_sources):
    """Changing the depth window produces a different, auditable dataset identity."""
    from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
    from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache

    argo_dir = synthetic_sources["sources"] / "argo"
    files = sorted(argo_dir.glob("argo_*_0.0_5.0.nc"))
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    bbox = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
    surface, _ = ingestor.ingest_netcdf_files(
        files, requested_bbox=bbox, depth_min_m=0.0, depth_max_m=5.0, allowed_roots=[argo_dir]
    )
    deep, _ = ingestor.ingest_netcdf_files(
        files, requested_bbox=bbox, depth_min_m=50.0, depth_max_m=200.0, allowed_roots=[argo_dir]
    )
    assert surface.source_dataset_id != deep.source_dataset_id


# --------------------------------------------------------------------------
# Scientific correctness
# --------------------------------------------------------------------------
def test_ratified_gate_declares_cross_source_inference_unsupported(pipeline_outputs):
    payload, _ = pipeline_outputs
    gate = payload["ratified_compatibility_gate"]["argo_surface_vs_oisst"]
    assert gate["statistical_inference_supported"] is False
    assert gate["inference_policy_status"] == "UNSUPPORTED"
    assert "Colocated Descriptive Point-vs-Grid Summary (Non-Inferential)" in gate["supported_analysis_modes"]
    assert "must not be misapplied" in gate["unsupported_reason"]


def test_short_support_is_declared_not_round_up(pipeline_outputs):
    payload, _ = pipeline_outputs
    feasibility = payload["trend_estimand_feasibility"]["argo_surface"]
    assert feasibility["trend_estimand_verdict"].startswith("UNSUPPORTED")
    assert feasibility["annual_cycle_coverage_fraction"] < 0.1
    assert payload["comparability_contract"]["equivalence_claimed"] is False


def test_unsupported_analysis_does_not_fabricate_stability(pipeline_outputs):
    payload, _ = pipeline_outputs
    stats = payload["statistical_outputs"]
    assert stats["inference_performed"] is False
    assert stats["tost"] is None
    assert stats["stability_classification"] is None
    assert stats["rsi"] is None
    assert stats["instability_attribution"] is None
    assert stats["descriptive_agreement"]["equivalence_claimed"] is False


def test_incompatible_depth_regimes_are_not_silently_combined():
    oisst = describe_noaa_oisst_source_record()
    from oceanx.oceanx_engine.ingestion.sources_contracts import (
        DepthRange,
        DepthScope,
        ObservationGeometry,
        QCAccounting,
        SourceDatasetRecord,
        SourceProvenanceRecord,
        SourceSystem,
        SourceVariableSpec,
    )

    spec = SourceVariableSpec(
        name="TEMP",
        standard_name="sea_water_temperature",
        canonical_quantity="temperature",
        units="degree_Celsius",
    )
    subsurface = SourceDatasetRecord(
        source_dataset_id="argo_subsurface_test",
        source_system=SourceSystem.ARGO,
        dataset_label="synthetic subsurface",
        observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
        variables=[spec],
        primary_variable=spec,
        depth_range=DepthRange(
            min_depth_m=50.0,
            max_depth_m=200.0,
            depth_scope=DepthScope.SUBSURFACE,
            depth_derivation_method="test",
        ),
        qc_accounting=QCAccounting(
            qc_standard="Argo Reference Table 2",
            accepted_qc_flags=["1", "2"],
            total_raw_measurements=10,
            accepted_measurements=10,
            valid_fraction=1.0,
            qc_state_counts={"ACCEPTED_DOCUMENTED": 10},
        ),
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.ARGO,
            provider="test",
            dataset_name="synthetic subsurface",
            combined_sha256="d" * 64,
        ),
    )
    report = evaluate_source_compatibility(oisst, subsurface)
    depth_dim = next(d for d in report.dimensions if d.dimension == "depth_vertical_scope")
    assert depth_dim.status.value == "NOT_COMPATIBLE"
    assert report.statistical_inference_supported is False


def test_synthetic_observations_stay_labelled_synthetic(pipeline_outputs):
    payload, _ = pipeline_outputs
    # The pipeline itself is driven by fixtures; the fixture provenance must not
    # contain any claim of a real ARGO/RAMA archive checksum.
    for entry in payload["source_checksums"]["argo_surface_files"]:
        assert entry["filename"].startswith("argo_TEST")


# --------------------------------------------------------------------------
# Persistence and replay
# --------------------------------------------------------------------------
def test_provenance_survives_persistence_and_replay(tmp_path, synthetic_sources):
    from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
    from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache

    argo_dir = synthetic_sources["sources"] / "argo"
    files = sorted(argo_dir.glob("argo_*_0.0_5.0.nc"))
    ingestor = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=tmp_path / "cache"))
    record, obs = ingestor.ingest_netcdf_files(
        files,
        requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        depth_min_m=0.0,
        depth_max_m=5.0,
        allowed_roots=[argo_dir],
    )

    store = MultisourceStore(data_dir=tmp_path / "store")
    store.save_source_dataset(record, obs, tenant_id="default_tenant")

    reloaded_record = store.get_source_dataset(record.source_dataset_id)
    reloaded_obs = store.load_observations(record.source_dataset_id)

    assert reloaded_record.source_dataset_id == record.source_dataset_id
    assert reloaded_record.provenance.combined_sha256 == record.provenance.combined_sha256
    assert {o.observation_id for o in reloaded_obs} == {o.observation_id for o in obs}
    assert [o.source_sha256 for o in reloaded_obs] == [o.source_sha256 for o in obs]
    assert [o.source_file for o in reloaded_obs] == [o.source_file for o in obs]
    assert {o.qc_state for o in reloaded_obs} == {"ACCEPTED_DOCUMENTED"}


def test_evidence_replay_is_byte_stable(tmp_path, synthetic_sources):
    """Re-running the pipeline reproduces the deterministic payload hash."""
    hashes = []
    for run in ("run1", "run2"):
        payload = run_real_evidence_experiment(
            tmp_path / run / "evidence",
            sources_dir=synthetic_sources["sources"],
            cache_dir=synthetic_sources["cache"],
            work_dir=tmp_path / run / "work",
        )
        hashes.append(payload["deterministic_payload_sha256"])
    assert hashes[0] == hashes[1]
    assert len(hashes[0]) == 64


def test_harmonization_manifest_survives_replay(tmp_path, synthetic_sources):
    payloads = []
    for run in ("a", "b"):
        payloads.append(
            run_real_evidence_experiment(
                tmp_path / run / "evidence",
                sources_dir=synthetic_sources["sources"],
                cache_dir=synthetic_sources["cache"],
                work_dir=tmp_path / run / "work",
            )
        )
    assert payloads[0]["harmonization_manifest"] == payloads[1]["harmonization_manifest"]
    assert payloads[0]["source_catalogue_snapshot"] == payloads[1]["source_catalogue_snapshot"]
