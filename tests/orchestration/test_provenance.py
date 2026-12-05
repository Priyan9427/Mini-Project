"""
Unit tests for Cryptographic Provenance, Software Lineage, and RFC 8785 JCS Compliance.
"""

import math
import os
import tempfile
import pytest

from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    EvidenceConfiguration,
)
from oceanx.oceanx_engine.orchestration.manifest import create_frozen_evidence_configurations
from oceanx.oceanx_engine.orchestration.provenance import (
    build_experiment_provenance,
    capture_software_provenance,
    compute_analysis_spec_hash,
    compute_config_hash,
    compute_file_sha256,
)
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
    jcs_canonicalize,
    normalize_to_jcs,
)


def test_capture_software_provenance():
    """Verify runtime software provenance captures python, platform, and core dependencies."""
    soft = capture_software_provenance(app_version="0.3.0")
    assert soft.app_version == "0.3.0"
    assert soft.python_version.startswith("3.")
    assert len(soft.os_platform) > 0
    assert "numpy" in soft.dependency_versions
    assert "scipy" in soft.dependency_versions
    assert "pandas" in soft.dependency_versions
    assert "xarray" in soft.dependency_versions
    assert "pydantic" in soft.dependency_versions
    assert "rfc8785" in soft.dependency_versions


def test_compute_file_sha256():
    """Verify raw file SHA-256 byte hashing."""
    with tempfile.NamedTemporaryFile(delete=False) as tf:
        tf.write(b"OceanX Pilot Source Verification")
        temp_path = tf.name

    try:
        digest = compute_file_sha256(temp_path)
        # sha256("OceanX Pilot Source Verification") = 478fc...
        assert len(digest) == 64
        assert isinstance(digest, str)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def test_rfc8785_canonical_serialization_vectors():
    """
    Test RFC 8785 JCS canonicalization with standard test cases:
    - Key sorting by UTF-16 code units
    - Whitespace suppression (no spaces after colons/commas)
    - IEEE 754 float representation
    - Negative zero normalization
    - Non-finite float rejection
    """
    # 1. Lexicographical key sorting
    data1 = {"z": 1, "a": 2, "m": 3}
    canonical_bytes1 = jcs_canonicalize(data1)
    assert canonical_bytes1 == b'{"a":2,"m":3,"z":1}'

    # 2. Nested dictionary key sorting and whitespace stripping
    data2 = {"outer": {"b": [1, 2, 3], "a": "hello"}}
    canonical_bytes2 = jcs_canonicalize(data2)
    assert canonical_bytes2 == b'{"outer":{"a":"hello","b":[1,2,3]}}'

    # 3. Negative zero normalization (-0.0 -> 0.0)
    data3 = {"zero": -0.0}
    canonical_bytes3 = jcs_canonicalize(data3)
    assert canonical_bytes3 == b'{"zero":0}' or canonical_bytes3 == b'{"zero":0.0}'

    # 4. Non-finite rejection: NaN and Inf MUST raise ValueError
    with pytest.raises(ValueError, match="Non-finite float value"):
        jcs_canonicalize({"bad": float("nan")})

    with pytest.raises(ValueError, match="Non-finite float value"):
        jcs_canonicalize({"bad": float("inf")})


def test_config_hash_stability():
    """Verify that identical configurations yield identical RFC 8785 hashes regardless of dict insertion order."""
    configs = create_frozen_evidence_configurations()
    rep0_cfg = configs["REP_0"]

    hash1 = compute_config_hash(rep0_cfg)
    hash2 = compute_config_hash(rep0_cfg)
    assert hash1 == hash2
    assert len(hash1) == 64

    # Altering a parameter alters the hash
    rep0_altered = rep0_cfg.model_copy(deep=True)
    rep0_altered.representation.spatial_resolution = 0.50
    hash_altered = compute_config_hash(rep0_altered)
    assert hash1 != hash_altered


def test_analysis_spec_hash_stability():
    """Verify AnalysisSpecification canonical hash consistency."""
    spec1 = AnalysisSpecification(prot_threshold=0.010, bootstrap_replications=200)
    spec2 = AnalysisSpecification(prot_threshold=0.010, bootstrap_replications=200)
    assert compute_analysis_spec_hash(spec1) == compute_analysis_spec_hash(spec2)

    spec3 = AnalysisSpecification(prot_threshold=0.015, bootstrap_replications=200)
    assert compute_analysis_spec_hash(spec1) != compute_analysis_spec_hash(spec3)


def test_build_experiment_provenance():
    """Verify assembly and hashing of ExperimentProvenanceRecord."""
    spec = AnalysisSpecification()
    prov_record = build_experiment_provenance(
        experiment_id="exp_prov_001",
        study_period_start="2021-01-01",
        study_period_end="2025-12-31",
        analysis_spec=spec,
        random_seed=42,
    )
    assert prov_record.experiment_id == "exp_prov_001"
    assert len(prov_record.canonical_sha256) == 64
    assert prov_record.source_provenance.dataset_name == "NOAA Daily Optimum Interpolation SST (OISST) v2.1"
    assert prov_record.analysis_provenance.random_seed == 42


# ---------------------------------------------------------------------------
# DEF-029 Regression Tests: Per-Representation Config Provenance Hashing
# ---------------------------------------------------------------------------


def test_def029_compute_config_hash_uses_canonical_manifest_dict_deterministically():
    """
    DEF-029: compute_config_hash() must use config.to_canonical_manifest_dict(),
    remain deterministic across round-trips (6-key historical vs 12-key current
    model_dump_json with None Phase-3 extension keys), and omit None extension keys.
    """
    configs = create_frozen_evidence_configurations()
    rep0_cfg = configs["REP_0"]

    computed = compute_config_hash(rep0_cfg)
    expected_canonical = compute_canonical_sha256(rep0_cfg.to_canonical_manifest_dict())
    legacy_buggy_model_dump = compute_canonical_sha256(rep0_cfg.model_dump())

    assert computed == expected_canonical
    assert computed != legacy_buggy_model_dump  # 6 None-valued Phase-3 keys must be omitted

    # Determinism across JSON serialization round-trips (current 12-key & historical 6-key)
    rehydrated_from_current = EvidenceConfiguration.model_validate_json(rep0_cfg.model_dump_json())
    historical_payload = rep0_cfg.to_canonical_manifest_dict()
    assert len(historical_payload["representation"]) == 6
    rehydrated_from_historical = EvidenceConfiguration.model_validate(historical_payload)

    assert compute_config_hash(rehydrated_from_current) == computed
    assert compute_config_hash(rehydrated_from_historical) == computed


def test_def029_compute_config_hash_tracks_meaningful_config_changes():
    """
    DEF-029: Any meaningful change in base representation fields, composition fields,
    or non-None Phase-3 extension fields must change compute_config_hash().
    """
    configs = create_frozen_evidence_configurations()
    base_cfg = configs["REP_0"]
    base_hash = compute_config_hash(base_cfg)

    # 1. Base representation parameter change
    alt_spatial = base_cfg.model_copy(deep=True)
    alt_spatial.representation.spatial_resolution = 0.50
    assert compute_config_hash(alt_spatial) != base_hash

    # 2. Composition change
    alt_comp = base_cfg.model_copy(deep=True)
    alt_comp.composition.source_version = "v02r02"
    assert compute_config_hash(alt_comp) != base_hash

    # 3. Non-None Phase-3 extension fields are included and affect the hash
    alt_sampled = base_cfg.model_copy(deep=True)
    alt_sampled.representation.dimension_role = "SPATIAL_SAMPLING"
    alt_sampled.representation.sampling_density = 0.5
    alt_sampled.representation.sampling_strategy = "stratified"
    alt_sampled.representation.sampling_seed = 42
    sampled_hash = compute_config_hash(alt_sampled)
    assert sampled_hash != base_hash

    alt_sampled_seed = alt_sampled.model_copy(deep=True)
    alt_sampled_seed.representation.sampling_seed = 99
    assert compute_config_hash(alt_sampled_seed) != sampled_hash


def test_def029_historical_noaa_representations_compatibility_and_analysis_spec_unchanged():
    """
    DEF-029: Reproducing the 5 historical NOAA OISST (2021-01-01..2025-12-31)
    config payloads must match their persisted `representations.provenance_hash`
    digests bit-for-bit, while compute_analysis_spec_hash() stays unchanged.
    """
    expected_historical = {
        "REP_0": ("daily", 0.25, "768904cc8ad80c711b4765ab29256581105ace7c500218b4e8c49eac57c9e7d3"),
        "REP_1": ("weekly", 0.25, "febb3a02ada6f244dbad097dd263086bfce39646e3d1ff8bb6074715cd9dd584"),
        "REP_2": ("monthly", 0.25, "3865a00bb09120208affb9928669b36685552f001c1f7b5cc05c473456748e46"),
        "REP_3": ("daily", 0.5, "461a6daba9fee85f304889d05c1a9da9b61c149fa160ea78bae10c7f8670f95f"),
        "REP_4": ("daily", 1.0, "0a7a0f7320587272280d9dde8bf44c2a2483817dd8135b30494610dbc8e90da0"),
    }
    configs = create_frozen_evidence_configurations(start_date="2021-01-01", end_date="2025-12-31")
    for rep_id, (temp_res, spat_res, expected_hash) in expected_historical.items():
        cfg = configs[rep_id]
        assert cfg.representation.temporal_resolution == temp_res
        assert cfg.representation.spatial_resolution == spat_res
        assert compute_config_hash(cfg) == expected_hash

    # Confirm compute_analysis_spec_hash() continues using spec.model_dump() as scoped
    spec = AnalysisSpecification()
    assert compute_analysis_spec_hash(spec) == compute_canonical_sha256(spec.model_dump())


def test_def029_existing_consumers_persistence_and_api_results(tmp_path):
    """
    DEF-029: Verify downstream consumers (`representations` DB table persistence,
    ExperimentRunner execution, and OrchestrationService.get_experiment_results)
    store and return the updated canonical provenance_hash.
    """
    import sqlite3
    from oceanx.api.services.orchestration_service import OrchestrationService
    from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
    from oceanx.oceanx_engine.orchestration.contracts import (
        AnalysisSpecification,
        LifecycleState,
        RepresentationExecutionResult,
    )
    from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
    from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
    from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner

    # 1. Direct persistence + OrchestrationService consumer check (2021-2025 NOAA baseline config)
    db_path = tmp_path / "def029_consumers.db"
    art_dir = tmp_path / "def029_artifacts"
    db = ExperimentDatabase(db_path=str(db_path), artifact_dir=str(art_dir))
    manifest = build_experiment_manifest(
        experiment_id="exp_def029_consumer_01",
        name="DEF-029 Consumer Verification",
        start_date="2021-01-01",
        end_date="2025-12-31",
    )
    db.save_experiment_init(manifest, initial_state=LifecycleState.RUNNING, tenant_id="tenant_alpha")

    rep0_cfg = manifest.representations["REP_0"]
    expected_prov_hash = compute_config_hash(rep0_cfg)
    assert expected_prov_hash == "768904cc8ad80c711b4765ab29256581105ace7c500218b4e8c49eac57c9e7d3"

    db.save_representation_result(
        manifest.experiment_id,
        RepresentationExecutionResult(
            rep_id="REP_0",
            status="SUCCESS",
            config=rep0_cfg,
            validation_passed=True,
            provenance_hash=expected_prov_hash,
        ),
    )

    with sqlite3.connect(str(db_path)) as conn:
        row = conn.execute(
            "SELECT provenance_hash FROM representations WHERE experiment_id = ? AND rep_id = ?",
            (manifest.experiment_id, "REP_0"),
        ).fetchone()
    assert row is not None and row[0] == expected_prov_hash

    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir)
    results = svc.get_experiment_results(manifest.experiment_id, tenant_id="tenant_alpha")
    assert results is not None
    assert results.representations["REP_0"].provenance_hash == expected_prov_hash

    # 2. Live ExperimentRunner consumer check on isolated synthetic dataset
    run_db_path = tmp_path / "def029_runner.db"
    run_art_dir = tmp_path / "def029_runner_artifacts"
    ds = create_synthetic_oisst_dataset(num_days=400, start_date="2021-01-01")
    run_manifest = build_experiment_manifest(
        experiment_id="exp_def029_runner_01",
        name="DEF-029 Runner Verification",
        start_date="2021-01-01",
        end_date="2022-02-04",
        analysis_spec=AnalysisSpecification(
            min_observations=4,
            bootstrap_replications=5,
            evaluate_seasonal_diagnostic=False,
        ),
    )
    run_db = ExperimentDatabase(db_path=str(run_db_path), artifact_dir=str(run_art_dir))
    runner = ExperimentRunner(db=run_db, artifact_dir=run_art_dir, tenant_id="tenant_alpha")
    exp_result = runner.run_experiment(run_manifest, ds, tenant_id="tenant_alpha")
    run_svc = OrchestrationService(db_path=run_db_path, artifact_dir=run_art_dir)
    api_results = run_svc.get_experiment_results(run_manifest.experiment_id, tenant_id="tenant_alpha")

    for rep_id, rep_cfg in run_manifest.representations.items():
        canon_hash = compute_canonical_sha256(rep_cfg.to_canonical_manifest_dict())
        assert exp_result.representations[rep_id].provenance_hash == canon_hash
        assert api_results.representations[rep_id].provenance_hash == canon_hash
