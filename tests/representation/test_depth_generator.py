"""Depth slices describe the in-situ source they come from, not the OISST baseline."""

from __future__ import annotations

import pytest

from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.evidence.validator import ValidationOutcome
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
from oceanx.oceanx_engine.representation.generators.depth import DepthRepresentationGenerator


def _source(
    depths,
    *,
    system=SourceSystem.ARGO,
    geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
    positions=((10.0, 83.0), (14.0, 88.0)),
    times=("2024-01-01T04:00:00Z", "2024-01-31T14:00:00Z"),
    cadence="irregular (~10-day profiling cycle per float)",
):
    """Build a matching (record, observations) pair; every depth is sampled at both positions."""
    variable = SourceVariableSpec(
        name="temp_adjusted", canonical_quantity="temperature", units="degree_Celsius", is_adjusted=True
    )
    obs = [
        PointProfileObservation(
            observation_id=f"o{j}:{d:g}",
            source_system=system,
            platform_or_station_id=f"P{j}",
            cycle_number=1,
            timestamp_utc=times[j],
            latitude=lat,
            longitude=lon,
            depth_m=float(d),
            depth_method="saunders_fofonoff_1976",
            variable_name="temp_adjusted",
            value=28.0 - d / 50.0,
            units="degree_Celsius",
            qc_flag="1",
        )
        for j, (lat, lon) in enumerate(positions)
        for d in depths
    ]
    lats, lons = [p[0] for p in positions], [p[1] for p in positions]
    record = SourceDatasetRecord(
        source_dataset_id=f"{system.value}_test",
        source_system=system,
        dataset_label="Test in-situ source",
        observation_geometry=geometry,
        variables=[variable],
        primary_variable=variable,
        depth_range=DepthRange(
            min_depth_m=min(depths, default=None),
            max_depth_m=max(depths, default=None),
            depth_scope=DepthScope.DEPTH_RESOLVED,
            depth_derivation_method="saunders_fofonoff_1976",
        ),
        spatial_extent=SpatialExtentSummary(
            lat_min=min(lats), lat_max=max(lats), lon_min=min(lons), lon_max=max(lons),
            requested_bbox={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        ),
        temporal_extent=TemporalExtentSummary(
            start_utc=times[0], end_utc=times[-1], unique_dates=2, expected_nominal_cadence=cadence
        ),
        qc_accounting=QCAccounting(
            qc_standard="Argo Reference Table 2", total_raw_measurements=len(obs), accepted_measurements=len(obs)
        ),
        provenance=SourceProvenanceRecord(
            source_system=system, provider="Test provider", dataset_name="Test profiles", combined_sha256="b" * 64
        ),
    )
    return record, obs


@pytest.fixture()
def baseline() -> EvidenceConfigSpec:
    """Default config is the OISST baseline: 0.25 degree, 2021-2025, AVHRR-only."""
    return EvidenceConfigSpec()


def test_slice_config_carries_source_metadata_not_oisst(baseline):
    record, obs = _source([2, 30, 75, 150])
    cfg = DepthRepresentationGenerator().apply(obs, record, baseline, bin_id="BIN_50_100").output_config

    temporal, spatial = cfg.representation.temporal, cfg.representation.spatial
    assert (temporal.start_date, temporal.end_date) == ("2024-01-01", "2024-01-31")
    assert temporal.aggregation == "raw"
    assert temporal.sampling_frequency == record.temporal_extent.expected_nominal_cadence
    assert spatial.grid_resolution_deg is None
    assert spatial.spatial_aggregation == "point_colocation"
    assert spatial.bounding_box == {"lat_min": 10.0, "lat_max": 14.0, "lon_min": 83.0, "lon_max": 88.0}
    assert "land" not in spatial.geographic_mask.lower()

    (source,) = cfg.composition.sources
    assert source.source_system is SourceSystem.ARGO
    assert source.product_type == "Test profiles"
    assert source.source_version is None
    assert "AVHRR" not in cfg.model_dump_json() and "v02r01" not in cfg.model_dump_json()


def test_fixed_mooring_outside_the_study_domain_keeps_its_own_position(baseline):
    record, obs = _source(
        [1, 50, 100],
        system=SourceSystem.RAMA,
        geometry=ObservationGeometry.FIXED_MOORING,
        positions=((-8.0, 65.0), (-8.0, 65.0)),
        cadence="hourly / daily fixed mooring",
    )
    spatial = DepthRepresentationGenerator().apply(
        obs, record, baseline, min_depth_m=40.0, max_depth_m=60.0
    ).output_config.representation.spatial

    assert spatial.spatial_aggregation == "station_series"
    assert "Bay of Bengal" not in spatial.spatial_domain_name
    box = spatial.bounding_box
    assert box["lat_min"] <= -8.0 <= box["lat_max"] and box["lat_max"] - box["lat_min"] < 1e-3
    assert box["lon_min"] <= 65.0 <= box["lon_max"] and box["lon_max"] - box["lon_min"] < 1e-3


def test_provenance_has_the_real_config_id_and_discloses_every_changed_axis(baseline):
    record, obs = _source([2, 30, 75, 150])
    result = DepthRepresentationGenerator().apply(obs, record, baseline, bin_id="BIN_50_100")
    cfg, prov = result.output_config, result.provenance

    assert cfg.config_id == f"evcfg_{cfg.config_hash()[:16]}"
    assert prov.output_config_id == cfg.config_id
    assert prov.output_config_hash == cfg.config_hash()
    # Against an OISST baseline this is not a one-factor depth change.
    assert set(prov.changed_dimensions) == {"spatial", "temporal", "depth", "composition"}
    assert result.summary["source_metadata"]["depth_derivation_method"] == "saunders_fofonoff_1976"


def test_two_depths_of_one_source_differ_only_in_depth(baseline):
    record, obs = _source([2, 30, 75, 150])
    gen = DepthRepresentationGenerator()
    upper = gen.apply(obs, record, baseline, bin_id="BIN_0_5").output_config
    lower = gen.apply(obs, record, upper, bin_id="BIN_50_100")
    assert lower.provenance.changed_dimensions == ["depth"]


def test_build_config_returns_a_config_with_a_real_id(baseline):
    cfg = DepthRepresentationGenerator().build_config(baseline, bin_id="BIN_50_100")
    assert cfg.config_id == f"evcfg_{cfg.config_hash()[:16]}"


def test_short_record_is_still_described_but_never_cleared_for_trends(baseline):
    record, obs = _source([2, 75], times=("2024-01-03T00:00:00Z", "2024-01-03T12:00:00Z"))
    prov = DepthRepresentationGenerator().apply(obs, record, baseline, bin_id="BIN_50_100").provenance
    assert prov.validation_outcome is ValidationOutcome.UNSUPPORTED
    assert any("TOST" in reason for reason in prov.validation_reasons)


@pytest.mark.parametrize("window", [(100.0, 200.0), (10.0, 50.0)])
def test_window_entirely_outside_measured_depths_fails_clearly(baseline, window):
    """Upper edges are exclusive by default, so [10, 50) does not touch a source starting at 50 m."""
    depths = [50, 75] if window[0] == 10.0 else [1, 10]
    record, obs = _source(depths)
    with pytest.raises(ValueError, match=r"outside the depths measured by 'argo_test'"):
        DepthRepresentationGenerator().apply(obs, record, baseline, min_depth_m=window[0], max_depth_m=window[1])


def test_window_touching_the_measured_edge_is_accepted_when_inclusive(baseline):
    record, obs = _source([50, 75])
    result = DepthRepresentationGenerator().apply(
        obs, record, baseline, min_depth_m=10.0, max_depth_m=50.0, inclusive_upper=True
    )
    assert {o.depth_m for o in result.observations} == {50.0}


def test_source_without_measured_depths_fails_clearly(baseline):
    record, _ = _source([1, 10])
    with pytest.raises(ValueError, match="no accepted observations with a finite depth"):
        DepthRepresentationGenerator().apply([], record, baseline, bin_id="BIN_0_5")


def test_gap_inside_the_measured_range_is_reported_as_a_gap(baseline):
    """A hole between sensors is a real property of the source, so it stays an explicit empty bin."""
    record, obs = _source([1, 180, 500])
    result = DepthRepresentationGenerator().apply(obs, record, baseline, bin_id="BIN_200_500")
    assert result.observations == []
    assert result.summary["vertical_bin_summaries"][0]["has_missing_gap"] is True
