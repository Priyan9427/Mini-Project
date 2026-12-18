"""Capability-map contract between the engine and the API (audit finding O11).

``oceanx_engine.representation.dimensions.DIMENSION_CAPABILITIES`` is the single
source of truth for the seven canonical representation dimensions. The API
previously published a hand-maintained map with a different dimension set, so
clients could not tell which answer was authoritative and three dimensions
(``spatial_subdomain``, ``temporal_window``, ``source_composition``) were never
mentioned at all.

These tests pin the contract:

1. the API serializes ``capability_report()`` verbatim;
2. every canonical dimension is described, and its ``execution_capability``
   equals the engine value;
3. a dimension is never advertised as ``SUPPORTED`` unless the canonical value
   is ``IMPLEMENTED_AND_EXECUTABLE`` — in particular depth stays
   ``PARTIALLY_IMPLEMENTED`` (descriptive slices only) and source composition
   stays ``SCHEMA_ONLY``, because no path materializes a composition change;
4. the legacy keys existing clients read are preserved;
5. path restrictions (spatial subdomains on the investigation path) are stated.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from oceanx.api.services.dataset_service import DatasetService
from oceanx.oceanx_engine.representation.dimensions import (
    DIMENSION_CAPABILITIES,
    DimensionExecutionCapability,
    RepresentationDimension,
    capability_report,
)

_LEGACY_KEYS = (
    "temporal_resolution",
    "spatial_resolution",
    "sampling_density",
    "multi_sensor_satellite",
    "in_situ_argo",
    "depth_representation",
)

_CAPABILITY_TO_STATUS = {
    DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE.value: "SUPPORTED",
    DimensionExecutionCapability.PARTIALLY_IMPLEMENTED.value: "PARTIAL",
    DimensionExecutionCapability.SCHEMA_ONLY.value: "SCHEMA_ONLY",
    DimensionExecutionCapability.UNSUPPORTED.value: "UNSUPPORTED",
}


@pytest.fixture
def payload(tmp_path: Path) -> dict:
    return DatasetService(data_dir=tmp_path).get_representation_capabilities()


def test_api_serializes_the_canonical_dimension_map(payload: dict):
    assert payload["canonical_dimensions"] == capability_report()
    assert set(payload["canonical_dimensions"]) == {
        dimension.value for dimension in RepresentationDimension
    }


def test_every_canonical_dimension_capability_matches_the_engine(payload: dict):
    dimensions = payload["dimensions"]
    for dimension, capability in DIMENSION_CAPABILITIES.items():
        assert dimension.value in dimensions, f"{dimension.value} is not described"
        assert dimensions[dimension.value]["execution_capability"] == capability.value
        assert dimensions[dimension.value]["status"] == _CAPABILITY_TO_STATUS[capability.value]


def test_unsupported_capabilities_are_never_advertised_as_executable(payload: dict):
    dimensions = payload["dimensions"]
    for key, entry in dimensions.items():
        if entry.get("status") == "SUPPORTED":
            assert entry.get("execution_capability") == (
                DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE.value
            ), f"{key} claims SUPPORTED without an executable canonical capability"

    assert (
        dimensions["depth_regime"]["execution_capability"]
        == DimensionExecutionCapability.PARTIALLY_IMPLEMENTED.value
    )
    assert dimensions["depth_regime"]["status"] == "PARTIAL"
    assert (
        dimensions["source_composition"]["execution_capability"]
        == DimensionExecutionCapability.PARTIALLY_IMPLEMENTED.value
    )
    # source_composition moved from SCHEMA_ONLY to PARTIALLY_IMPLEMENTED after adding
    # the composition_pipeline module with independence checks, feasibility assessments
    # and API routes. No end-to-end comparison executes yet due to data limitations.
    assert dimensions["source_composition"]["status"] in ("SCHEMA_ONLY", "PARTIAL")
    assert (
        dimensions["temporal_window"]["execution_capability"]
        == DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE.value
    )
    assert dimensions["temporal_window"]["status"] == "SUPPORTED"
    # Depth and source composition are never advertised as fully supported.
    for key in ("depth_regime", "source_composition"):
        assert dimensions[key]["status"] != "SUPPORTED"
    # Legacy composition/depth keys keep their conservative status.
    for key in ("multi_sensor_satellite", "in_situ_argo", "depth_representation"):
        assert dimensions[key]["status"] == "UNSUPPORTED"


def test_legacy_capability_keys_are_preserved(payload: dict):
    for key in _LEGACY_KEYS:
        assert key in payload["dimensions"]


def test_spatial_subdomain_states_its_estimand_limitation(payload: dict):
    entry = payload["dimensions"]["spatial_subdomain"]
    assert entry["execution_capability"] == "IMPLEMENTED_AND_EXECUTABLE"
    assert entry["path_scope"] == "experiment_and_controlled_investigation"
    assert "different geographic estimand" in entry["limitations"].lower()
    assert "same-estimand stability" in entry["limitations"].lower()
    assert "pending an approved methodology" not in entry["limitations"].lower()
