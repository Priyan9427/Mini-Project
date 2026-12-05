"""
Unit tests for OceanX orchestration data contracts and capability schemas.
"""

import pytest
from pydantic import ValidationError

from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ArtifactMetadata,
    CapabilityStatus,
    ComparisonSpecification,
    EvidenceComposition,
    EvidenceConfiguration,
    EvidenceRepresentation,
    ExperimentExecutionSummary,
    ExperimentManifestModel,
    LifecycleState,
)


def test_capability_status_and_composition_defaults():
    """Verify default composition is fixed to NOAA AVHRR-only Daily and future dimensions are unsupported."""
    comp = EvidenceComposition()
    assert comp.source_dataset == "NOAA Daily Optimum Interpolation SST (OISST) v2.1"
    assert comp.product_type == "AVHRR-only"
    assert comp.status == CapabilityStatus.SUPPORTED

    # Future extensibility dimensions must be marked UNSUPPORTED in current pilot
    assert comp.multi_sensor_satellite == CapabilityStatus.UNSUPPORTED
    assert comp.in_situ_argo == CapabilityStatus.UNSUPPORTED
    assert comp.depth_representation == CapabilityStatus.UNSUPPORTED
    assert comp.source_removal_experiments == CapabilityStatus.UNSUPPORTED


def test_evidence_representation_validation():
    """Test EvidenceRepresentation parameter validation."""
    rep = EvidenceRepresentation(
        temporal_resolution="daily",
        spatial_resolution=0.25,
        bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        study_period={"start_date": "2021-01-01", "end_date": "2025-12-31"},
        geographic_mask="NOAA official landsea mask",
        min_valid_fraction=0.50,
    )
    assert rep.temporal_resolution == "daily"
    assert rep.spatial_resolution == 0.25
    assert rep.min_valid_fraction == 0.50

    # Invalid temporal resolution raises ValidationError
    with pytest.raises(ValidationError):
        EvidenceRepresentation(
            temporal_resolution="hourly",  # type: ignore[arg-type]
            spatial_resolution=0.25,
            bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
            study_period={"start_date": "2021-01-01", "end_date": "2025-12-31"},
        )


def test_analysis_specification_independence():
    """Verify AnalysisSpecification is independent, explicit, and has no missing defaults."""
    spec = AnalysisSpecification(
        model_name="HarmonicRegression",
        model_version="2.1.0",
        harmonic_period_days=365.25,
        min_observations=30,
        reference_time_origin="2021-01-01T00:00:00Z",
        hac_estimator="Newey-West Bartlett",
        hac_bandwidth_rule="frequency_aware",
        bootstrap_method="Circular Moving Block Bootstrap (MBB)",
        block_length_selection="Politis-White (2004) / Patton et al. (2009)",
        bootstrap_replications=200,
        prot_threshold=0.010,
        operational_phase_cutoff=0.05,
    )
    assert spec.prot_threshold == 0.010
    assert spec.operational_phase_cutoff == 0.05
    assert spec.harmonic_period_days == 365.25


def test_comparison_specification_contracts():
    """Test ComparisonSpecification creation and dimension tracking."""
    comp = ComparisonSpecification(
        comparison_id="REP_0_vs_REP_1",
        baseline_id="REP_0",
        alternative_id="REP_1",
        changed_dimension="temporal_resolution",
        fixed_dimensions={
            "spatial_resolution": 0.25,
            "domain": "Bay of Bengal",
            "source": "NOAA OISST v2.1",
        },
        source_identity="NOAA OISST v2.1 AVHRR-only Daily",
        expected_comparability="Weekly aggregation dampens high-frequency noise while preserving linear trend.",
        statistical_comparison_method="Synchronous Paired MBB + TOST Equivalence",
    )
    assert comp.baseline_id == "REP_0"
    assert comp.alternative_id == "REP_1"
    assert comp.changed_dimension == "temporal_resolution"
    assert "spatial_resolution" in comp.fixed_dimensions


def test_artifact_metadata_contract():
    """Test ArtifactMetadata validation and attribute preservation."""
    artifact = ArtifactMetadata(
        artifact_id="art_123456",
        experiment_id="exp_test_01",
        associated_id="REP_0",
        artifact_type="netcdf_dataset",
        file_path="/tmp/data/REP_0.nc",
        file_size_bytes=1048576,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        created_at_utc="2026-11-16T10:00:00Z",
    )
    assert artifact.artifact_id == "art_123456"
    assert artifact.file_size_bytes == 1048576
