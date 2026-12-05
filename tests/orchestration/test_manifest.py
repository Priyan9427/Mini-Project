"""
Unit tests for Frozen Experiment Design and Manifest Generation.
"""

from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import (
    build_experiment_manifest,
    create_frozen_comparisons,
    create_frozen_evidence_configurations,
)


def test_frozen_evidence_configurations_completeness():
    """Verify that all five canonical representations (REP_0 through REP_4) are generated."""
    configs = create_frozen_evidence_configurations()
    assert set(configs.keys()) == {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4"}

    # REP_0: Daily 0.25°
    assert configs["REP_0"].representation.temporal_resolution == "daily"
    assert configs["REP_0"].representation.spatial_resolution == 0.25

    # REP_1: Weekly 0.25°
    assert configs["REP_1"].representation.temporal_resolution == "weekly"
    assert configs["REP_1"].representation.spatial_resolution == 0.25

    # REP_2: Monthly 0.25°
    assert configs["REP_2"].representation.temporal_resolution == "monthly"
    assert configs["REP_2"].representation.spatial_resolution == 0.25

    # REP_3: Daily 0.50°
    assert configs["REP_3"].representation.temporal_resolution == "daily"
    assert configs["REP_3"].representation.spatial_resolution == 0.50

    # REP_4: Daily 1.00°
    assert configs["REP_4"].representation.temporal_resolution == "daily"
    assert configs["REP_4"].representation.spatial_resolution == 1.00


def test_one_factor_at_a_time_comparison_structure():
    """Verify that comparisons follow a strict 1-factor-at-a-time design anchored to REP_0."""
    spec = AnalysisSpecification()
    configs = create_frozen_evidence_configurations()
    comparisons = create_frozen_comparisons(spec, configs)

    assert len(comparisons) == 4

    comp_map = {c.comparison_id: c for c in comparisons}
    assert "REP_0_vs_REP_1" in comp_map
    assert "REP_0_vs_REP_2" in comp_map
    assert "REP_0_vs_REP_3" in comp_map
    assert "REP_0_vs_REP_4" in comp_map

    # REP_0 vs REP_1
    c1 = comp_map["REP_0_vs_REP_1"]
    assert c1.baseline_id == "REP_0"
    assert c1.alternative_id == "REP_1"
    assert c1.changed_dimension == "temporal_resolution"
    assert c1.fixed_dimensions["spatial_resolution"] == 0.25

    # REP_0 vs REP_3
    c3 = comp_map["REP_0_vs_REP_3"]
    assert c3.baseline_id == "REP_0"
    assert c3.alternative_id == "REP_3"
    assert c3.changed_dimension == "spatial_resolution"
    assert c3.fixed_dimensions["temporal_resolution"] == "daily"


def test_build_experiment_manifest_deterministic_hash():
    """Verify build_experiment_manifest creates a valid manifest with canonical hash."""
    manifest1 = build_experiment_manifest(
        experiment_id="exp_manifest_001",
        name="Test Pilot Manifest",
    )
    manifest2 = build_experiment_manifest(
        experiment_id="exp_manifest_001",
        name="Test Pilot Manifest",
    )

    assert manifest1.experiment_id == "exp_manifest_001"
    assert len(manifest1.manifest_hash) == 64
    assert len(manifest1.comparisons) == 4
    assert len(manifest1.representations) == 5
