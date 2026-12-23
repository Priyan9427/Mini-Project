"""Focused regression tests for additive CSV traceability in the investigation export.

These tests call the route function directly with a fake orchestration service so
that the CSV contract can be verified without executing a full investigation.
"""

from __future__ import annotations

import csv
from io import StringIO
from typing import Any, Dict

from oceanx.api.routes.investigations import export_controlled_investigation
from oceanx.api.security.auth import Role, TenantContext

ORIGINAL_COLUMNS = [
    "investigation_id",
    "evidence_origin",
    "is_synthetic",
    "rep_id",
    "config_id",
    "changed_dimensions",
    "outcome_status",
    "stability_status",
    "conclusion_category",
    "effect_estimate",
    "delta_trend",
    "uncertainty_se",
    "sample_size",
    "duration_ms",
]

TRACEABILITY_COLUMNS = [
    "run_id",
    "baseline_config_id",
    "baseline_config_hash",
    "config_version",
    "config_hash",
    "transformation_id",
    "transformation_hash",
    "dataset_sha256",
    "lineage_sha256",
    "analysis_version",
    "global_seed",
    "replay_id",
    "replay_tier",
    "replay_verified",
    "comparison_eligibility",
    "comparison_ineligibility_reason",
    "tost_p_value",
    "ci90_lower",
    "ci90_upper",
    "ci95_lower",
    "ci95_upper",
]

TENANT = TenantContext(tenant_id="tenant_alpha", user_id="user_1", role=Role.RESEARCHER)


class _FakeService:
    def __init__(self, package: Dict[str, Any]) -> None:
        self.package = package
        self.calls: list[tuple[str, str]] = []

    def get_controlled_investigation_report(
        self, investigation_id: str, *, tenant_id: str
    ) -> Dict[str, Any]:
        self.calls.append((investigation_id, tenant_id))
        return self.package


def _report_package() -> Dict[str, Any]:
    return {
        "report": {
            "investigation_id": "inv_csv",
            "evidence_origin": "REAL_NOAA_OISST_EMPIRICAL",
            "is_synthetic": False,
            "3_dataset_and_source_info": {
                "source_dataset_ids": ["noaa_oisst_v21_bob"],
                "dataset_sha256": "dataset-sha-report",
            },
            "4_baseline_configuration": {
                "config_id": "cfg_base",
                "config_hash": "baseline-config-hash",
            },
            "6_repeated_analysis_results": [
                {
                    "run_id": "run_base",
                    "rep_id": "REP_0",
                    "config_id": "cfg_base",
                    "config_version": 1,
                    "config_hash": "baseline-config-hash",
                    "changed_dimensions": [],
                    "outcome_status": "SUCCESS",
                    "stability_status": "BASELINE_REFERENCE",
                    "effect_estimate": -0.0042,
                    "delta_trend": 0.0,
                    "uncertainty_se": 0.0011,
                    "sample_size": 730,
                    "duration_ms": 12.5,
                    "transformation_id": None,
                    "transformation_hash": None,
                    "lineage": {
                        "dataset_sha256": None,
                        "lineage_sha256": "lineage-base-sha",
                        "analysis_version": "HarmonicRegression v2.1.0",
                        "global_seed": 42,
                    },
                },
                {
                    "run_id": "run_alt",
                    "rep_id": "REP_ALT_1",
                    "config_id": "cfg_alt",
                    "config_version": 2,
                    "config_hash": "alt-config-hash",
                    "changed_dimensions": ["spatial_resolution"],
                    "outcome_status": "SUCCESS",
                    "stability_status": "STABLE",
                    "effect_estimate": -0.0038,
                    "delta_trend": 0.0004,
                    "uncertainty_se": 0.0012,
                    "sample_size": 730,
                    "duration_ms": 18.0,
                    "transformation_id": "tx_coarsen",
                    "transformation_hash": "tx-hash",
                    "lineage": {
                        "dataset_sha256": "dataset-sha-lineage",
                        "lineage_sha256": "lineage-alt-sha",
                        "analysis_version": "HarmonicRegression v2.1.0",
                        "global_seed": 42,
                    },
                },
            ],
            "7_stability_classification": {
                "comparisons": [
                    {
                        "comparison_id": "cmp_alt",
                        "rep_id": "REP_ALT_1",
                        "alternative_config_id": "cfg_alt",
                        "eligibility": "INELIGIBLE",
                        "ineligibility_reason": "SPATIAL_SUPPORT_MISMATCH",
                        "conclusion_category": "UNSUPPORTED",
                    }
                ]
            },
            "11_provenance_and_replay": {
                "investigation_lineage_sha256": "investigation-lineage-sha",
                "replay_verification": {
                    "replay_id": "creplay_inv_csv_1",
                    "replay_tier": "EXACT_REPLAY",
                    "replay_verified": True,
                    "max_abs_diff": 0.0,
                },
            },
        },
        "markdown": "# OceanX Scientific Stability Report\n",
    }


def _export_rows() -> tuple[Dict[str, str], list[Dict[str, str]]]:
    service = _FakeService(_report_package())
    response = export_controlled_investigation(
        investigation_id="inv_csv",
        format="csv",
        tenant=TENANT,
        service=service,
    )
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert service.calls == [("inv_csv", "tenant_alpha")]

    parsed = list(csv.DictReader(StringIO(response.body.decode("utf-8"))))
    assert parsed, "CSV export must contain at least one per-run row"
    return parsed[0], parsed


def test_csv_export_keeps_original_columns_and_adds_traceability() -> None:
    _, rows = _export_rows()
    header = list(rows[0].keys())

    assert header[: len(ORIGINAL_COLUMNS)] == ORIGINAL_COLUMNS
    assert header[len(ORIGINAL_COLUMNS) :] == TRACEABILITY_COLUMNS


def test_csv_export_maps_run_transformation_and_analysis_provenance() -> None:
    _, rows = _export_rows()
    baseline, alternative = rows

    assert baseline["run_id"] == "run_base"
    assert baseline["baseline_config_id"] == "cfg_base"
    assert baseline["baseline_config_hash"] == "baseline-config-hash"
    assert baseline["config_version"] == "1"
    assert baseline["config_hash"] == "baseline-config-hash"
    assert baseline["transformation_id"] == ""
    assert baseline["transformation_hash"] == ""
    # Baseline lineage has no data digest, so the report-level digest is used.
    assert baseline["dataset_sha256"] == "dataset-sha-report"
    assert baseline["lineage_sha256"] == "lineage-base-sha"
    assert baseline["analysis_version"] == "HarmonicRegression v2.1.0"
    assert baseline["global_seed"] == "42"

    assert alternative["run_id"] == "run_alt"
    assert alternative["config_version"] == "2"
    assert alternative["config_hash"] == "alt-config-hash"
    assert alternative["transformation_id"] == "tx_coarsen"
    assert alternative["transformation_hash"] == "tx-hash"
    # A run-specific lineage digest takes precedence over the report-level digest.
    assert alternative["dataset_sha256"] == "dataset-sha-lineage"
    assert alternative["lineage_sha256"] == "lineage-alt-sha"


def test_csv_export_maps_replay_and_comparison_eligibility() -> None:
    _, rows = _export_rows()
    baseline, alternative = rows

    for row in (baseline, alternative):
        assert row["replay_id"] == "creplay_inv_csv_1"
        assert row["replay_tier"] == "EXACT_REPLAY"
        assert row["replay_verified"] == "True"

    assert baseline["comparison_eligibility"] == ""
    assert baseline["comparison_ineligibility_reason"] == ""
    assert alternative["comparison_eligibility"] == "INELIGIBLE"
    assert (
        alternative["comparison_ineligibility_reason"] == "SPATIAL_SUPPORT_MISMATCH"
    )
    assert alternative["conclusion_category"] == "UNSUPPORTED"
