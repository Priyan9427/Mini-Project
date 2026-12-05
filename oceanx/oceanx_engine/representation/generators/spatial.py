"""
Modular Spatial Representation Generator (Implementation 02, Phase 2A).

Supports:
- Native 0.25° resolution (baseline)
- Area-weighted conservative spatial coarsening (0.50°, 1.00°) via `coarsen_spatial_representation`
- Geographic subdomain slicing while preserving the official NOAA land-sea mask and
  recomputing exact spherical grid-cell areas and dynamic ocean coverage fields.

Never mutates input datasets or fabricates observations.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    SpatialRepresentationSpec,
)
from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
from oceanx.oceanx_engine.representation.builder import (
    attach_baseline_area_accounting,
    slice_spatial_subdomain,
)
from oceanx.oceanx_engine.representation.coarsening import coarsen_spatial_representation
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_gridded_coverage_snapshot,
    make_transformation_id,
)
from oceanx.oceanx_engine.representation.subdomain import bboxes_equal

# Backward-compatible private alias used by the generation protocol and
# investigation engine. The implementation lives in the canonical builder.
_slice_spatial_subdomain = slice_spatial_subdomain


class SpatialRepresentationGenerator:
    """Generates validated spatial alternatives (coarsening & subdomains) from gridded datasets."""

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def build_config(
        self,
        baseline: EvidenceConfigSpec,
        *,
        grid_resolution_deg: Optional[float] = None,
        bounding_box: Optional[Dict[str, float]] = None,
        spatial_domain_name: Optional[str] = None,
        min_valid_fraction: Optional[float] = None,
        name: Optional[str] = None,
    ) -> EvidenceConfigSpec:
        """Create an updated spatial `EvidenceConfigSpec` anchored to `baseline`."""
        b_sp = baseline.representation.spatial
        target_res = round(float(b_sp.grid_resolution_deg if grid_resolution_deg is None else grid_resolution_deg), 4)
        target_bbox = dict(b_sp.bounding_box if bounding_box is None else bounding_box)
        target_agg = "native_grid" if abs(target_res - 0.25) < 1e-6 else "coarsen_conservative"
        target_frac = float(b_sp.min_valid_fraction if min_valid_fraction is None else min_valid_fraction)

        new_sp = SpatialRepresentationSpec(
            bounding_box=target_bbox,
            grid_resolution_deg=target_res,
            spatial_aggregation=target_agg,
            spatial_domain_name=spatial_domain_name or b_sp.spatial_domain_name,
            geographic_mask=b_sp.geographic_mask,
            min_valid_fraction=target_frac,
        )
        new_rep = baseline.representation.model_copy(update={"spatial": new_sp})
        bbox_changed = not bboxes_equal(target_bbox, b_sp.bounding_box)
        resolution_changed = abs(target_res - round(float(b_sp.grid_resolution_deg or 0.25), 4)) > 1e-6
        dimension_role = (
            "spatial_subdomain"
            if bbox_changed and not resolution_changed
            else "spatial_resolution"
        )
        default_name = (
            "Spatial Subdomain "
            f"{target_bbox['lat_min']:g}-{target_bbox['lat_max']:g}°N, "
            f"{target_bbox['lon_min']:g}-{target_bbox['lon_max']:g}°E"
            if dimension_role == "spatial_subdomain"
            else f"Spatial {target_res:.2f}° ({new_sp.spatial_domain_name})"
        )
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": name or default_name,
                "dimension_role": dimension_role,
                "representation": new_rep,
            }
        )

    def apply(
        self,
        baseline_ds: xr.Dataset,
        baseline_config: EvidenceConfigSpec,
        *,
        grid_resolution_deg: Optional[float] = None,
        bounding_box: Optional[Dict[str, float]] = None,
        spatial_domain_name: Optional[str] = None,
        min_valid_fraction: Optional[float] = None,
        context: Optional[DatasetCapabilityContext] = None,
        allow_subdomain_change: bool = False,
    ) -> TransformationExecutionResult:
        """
        Generate a transformed spatial dataset and provenance record after validation.

        When `bounding_box` intentionally explores an alternative subdomain (vs baseline
        stability comparison), set `allow_subdomain_change=True` so standalone domain validation
        checks geographic containment while preserving parent reference metadata.
        """
        out_cfg = self.build_config(
            baseline_config,
            grid_resolution_deg=grid_resolution_deg,
            bounding_box=bounding_box,
            spatial_domain_name=spatial_domain_name,
            min_valid_fraction=min_valid_fraction,
        )
        val_res = self.validator.validate(
            out_cfg,
            baseline=None if allow_subdomain_change else baseline_config,
            context=context,
        )
        if not val_res.is_executable:
            raise ValueError(
                f"Spatial transformation rejected ({val_res.overall_outcome.value}): {val_res.primary_reason}"
            )

        in_snap = compute_gridded_coverage_snapshot(baseline_ds)
        work = baseline_ds.copy(deep=True)
        b_bbox = baseline_config.representation.spatial.bounding_box
        t_bbox = out_cfg.representation.spatial.bounding_box
        if t_bbox != b_bbox:
            work = _slice_spatial_subdomain(work, t_bbox)
        else:
            work = attach_baseline_area_accounting(work)

        target_res = float(out_cfg.representation.spatial.grid_resolution_deg or 0.25)
        if target_res > 0.25 + 1e-6:
            work = coarsen_spatial_representation(
                work,
                target_res=target_res,
                min_valid_fraction=float(out_cfg.representation.spatial.min_valid_fraction),
            )

        work.attrs["representation_id"] = out_cfg.config_id
        work.attrs["dimension_role"] = out_cfg.dimension_role
        work.attrs["spatial_res_deg"] = target_res
        out_snap = compute_gridded_coverage_snapshot(work)

        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(baseline_config, out_cfg, "spatial"),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or "",
            output_config_hash=out_cfg.config_hash(),
            dimension="spatial",
            changed_dimensions=["spatial"],
            original_parameters=baseline_config.representation.spatial.model_dump(),
            new_parameters=out_cfg.representation.spatial.model_dump(),
            source_dataset_ids=[s.source_dataset_id for s in baseline_config.composition.sources if s.included],
            input_coverage=in_snap,
            output_coverage=out_snap,
            input_observation_count=in_snap.valid_observations,
            output_observation_count=out_snap.valid_observations,
            validation_outcome=val_res.overall_outcome,
            validation_reasons=val_res.reasons,
        ).finalize_hash()

        return TransformationExecutionResult(
            output_config=out_cfg,
            provenance=prov,
            dataset=work,
        )
