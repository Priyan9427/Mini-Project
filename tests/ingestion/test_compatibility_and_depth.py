"""Unit tests for depth-resolved representation, Saunders depth conversion, and source compatibility rules."""

from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityStatus,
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
from oceanx.oceanx_engine.representation.depth import (
    DEFAULT_DEPTH_BINS,
    build_depth_bin_specs,
    pressure_dbar_to_depth_m,
    summarize_vertical_bins,
)


def _dummy_insitu_record(
    dataset_id: str,
    source_system: SourceSystem,
    geometry: ObservationGeometry,
    depth_scope: DepthScope,
    min_depth: float,
    max_depth: float,
    lat_min: float = 6.0,
    lat_max: float = 14.0,
    lon_min: float = 82.0,
    lon_max: float = 89.0,
    start_utc: str = "2022-01-01T00:00:00Z",
    end_utc: str = "2023-06-01T00:00:00Z",
    canonical_quantity: str = "temperature",
    units: str = "degree_Celsius",
) -> SourceDatasetRecord:
    return SourceDatasetRecord(
        source_dataset_id=dataset_id,
        source_system=source_system,
        dataset_label=dataset_id,
        observation_geometry=geometry,
        primary_variable=SourceVariableSpec(
            name="temp",
            standard_name="sea_water_temperature",
            canonical_quantity=canonical_quantity,  # type: ignore[arg-type]
            units=units,
        ),
        depth_range=DepthRange(min_depth_m=min_depth, max_depth_m=max_depth, depth_scope=depth_scope),
        spatial_extent=SpatialExtentSummary(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max),
        temporal_extent=TemporalExtentSummary(start_utc=start_utc, end_utc=end_utc, unique_dates=120),
        qc_accounting=QCAccounting(
            qc_standard="Argo Reference Table 2",
            accepted_qc_flags=["1", "2"],
            total_raw_measurements=100,
            accepted_measurements=95,
            valid_fraction=0.95,
        ),
        provenance=SourceProvenanceRecord(
            source_system=source_system,
            provider="test",
            dataset_name=dataset_id,
            combined_sha256="abc123",
        ),
    )


def test_saunders_pressure_to_depth_and_non_imputing_bins():
    depth_m, method = pressure_dbar_to_depth_m(1000.0, 10.0)
    assert 991.0 < depth_m < 993.0
    assert "saunders_fofonoff_1976" in method

    obs = [
        PointProfileObservation(
            observation_id="o1",
            source_system=SourceSystem.ARGO,
            platform_or_station_id="2902768",
            timestamp_utc="2024-01-01T00:00:00Z",
            latitude=10.0,
            longitude=85.0,
            pressure_dbar=2.5,
            depth_m=2.48,
            variable_name="temp_adjusted",
            value=28.5,
            units="degree_Celsius",
        ),
        PointProfileObservation(
            observation_id="o2",
            source_system=SourceSystem.ARGO,
            platform_or_station_id="2902768",
            timestamp_utc="2024-01-01T00:00:00Z",
            latitude=10.0,
            longitude=85.0,
            pressure_dbar=150.0,
            depth_m=149.1,
            variable_name="temp_adjusted",
            value=18.2,
            units="degree_Celsius",
        ),
    ]
    bins = summarize_vertical_bins(obs, bins=DEFAULT_DEPTH_BINS)
    assert bins[0].valid_measurement_count == 1 and bins[0].mean_value == 28.5
    # Intermediate bins with zero observations remain missing/gap without interpolation
    assert bins[1].valid_measurement_count == 0 and bins[1].has_missing_gap is True and bins[1].mean_value is None
    assert len(build_depth_bin_specs([0, 10, 100])) == 2


def test_compatibility_engine_distinguishes_surface_subsurface_and_disjoint_domains():
    noaa = describe_noaa_oisst_source_record()
    argo_surf = _dummy_insitu_record(
        "argo_surf", SourceSystem.ARGO, ObservationGeometry.LAGRANGIAN_PROFILE, DepthScope.NEAR_SURFACE, 0.5, 4.5
    )
    argo_sub = _dummy_insitu_record(
        "argo_sub", SourceSystem.ARGO, ObservationGeometry.LAGRANGIAN_PROFILE, DepthScope.SUBSURFACE, 50.0, 200.0
    )
    rama_out = _dummy_insitu_record(
        "rama_out", SourceSystem.RAMA, ObservationGeometry.FIXED_MOORING, DepthScope.DEPTH_RESOLVED,
        1.0, 500.0, lat_min=-8.0, lat_max=-4.0, lon_min=65.0, lon_max=80.5
    )

    rep_noaa = evaluate_source_compatibility(noaa, noaa)
    assert rep_noaa.overall_status == CompatibilityStatus.COMPATIBLE
    assert rep_noaa.statistical_inference_supported is True

    rep_surf = evaluate_source_compatibility(noaa, argo_surf)
    assert rep_surf.overall_status == CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
    assert rep_surf.statistical_inference_supported is False
    assert rep_surf.inference_policy_status == "UNSUPPORTED"

    rep_sub = evaluate_source_compatibility(noaa, argo_sub)
    assert rep_sub.overall_status == CompatibilityStatus.NOT_COMPATIBLE
    assert rep_sub.inference_policy_status == "UNSUPPORTED"

    rep_rama = evaluate_source_compatibility(noaa, rama_out)
    assert rep_rama.overall_status == CompatibilityStatus.NOT_COMPATIBLE
    assert rep_rama.overlap_metrics["overlap_bbox"] is None
