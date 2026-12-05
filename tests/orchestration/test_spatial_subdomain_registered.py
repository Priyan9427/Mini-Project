"""Registered EvidenceConfigSpec path preserves explicit spatial subdomains.

The request-generated manifest and the registered-config manifest are separate
code paths. Both must recognize ``dimension_role='spatial_subdomain'`` and emit
the same deterministic representation identity and comparison semantics.
"""

from __future__ import annotations

from pathlib import Path

from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.representation.subdomain import format_spatial_subdomain_rep_id

SUBDOMAIN = {"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0}
SUB_ID = format_spatial_subdomain_rep_id(SUBDOMAIN)


def _base_spec() -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        config_id="cfg_subdomain_registered_base",
        name="Registered Subdomain Baseline",
        research_question="Does the Bay of Bengal warming persist under restricted support?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date="2021-01-01",
                end_date="2021-06-30",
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
                mode="full", sampling_density=1.0, sampling_strategy="full"
            ),
        ),
        composition=SourceCompositionSpec(),
    )


def test_registered_subdomain_manifest_uses_explicit_identity(tmp_path: Path):
    service = OrchestrationService(
        db_path=tmp_path / "registered_subdomain.db",
        artifact_dir=tmp_path / "registered_artifacts",
    )
    try:
        context = DatasetCapabilityContext(is_synthetic=True)
        base = _base_spec()
        alt = base.model_copy(
            update={
                "config_id": "cfg_subdomain_registered_alt",
                "name": "Registered Nested Subdomain",
                "dimension_role": "spatial_subdomain",
                "representation": base.representation.model_copy(
                    update={
                        "spatial": base.representation.spatial.model_copy(
                            update={"bounding_box": dict(SUBDOMAIN)}
                        )
                    }
                ),
            }
        )
        baseline_reg = service.evidence_registry.register_configuration(
            base, tenant_id="tenant_subdomain", role="baseline", context=context
        )
        alternative_reg = service.evidence_registry.register_configuration(
            alt,
            tenant_id="tenant_subdomain",
            role="alternative",
            parent_baseline_id=baseline_reg.config_id,
            context=context,
        )
        baseline_reg, alt_regs, val_results = (
            service.evidence_registry.assert_executable_for_experiment(
                baseline_reg.config_id,
                [alternative_reg.config_id],
                tenant_id="tenant_subdomain",
                context=context,
            )
        )

        manifest, links = service._build_manifest_from_registered_configs(
            exp_id="exp_registered_subdomain",
            name="Registered Subdomain Manifest",
            description=None,
            research_question=base.research_question,
            analysis_spec=AnalysisSpecification(),
            baseline_reg=baseline_reg,
            alternative_regs=alt_regs,
            val_results=val_results,
        )

        assert set(manifest.representations) == {"REP_0", SUB_ID}
        emitted = manifest.representations[SUB_ID].representation
        assert emitted.bounding_box == SUBDOMAIN
        assert emitted.dimension_role == "spatial_subdomain"
        assert emitted.spatial_resolution == 0.25
        assert emitted.temporal_resolution == "daily"

        assert len(manifest.comparisons) == 1
        comparison = manifest.comparisons[0]
        assert comparison.comparison_id == f"REP_0_vs_{SUB_ID}"
        assert comparison.changed_dimension == "spatial_subdomain"
        assert comparison.fixed_dimensions["bounding_box"] == {
            "lat_min": 5.0,
            "lat_max": 15.0,
            "lon_min": 80.0,
            "lon_max": 90.0,
        }

        assert [link["rep_id"] for link in links] == ["REP_0", SUB_ID]
    finally:
        service.shutdown(wait=True)
