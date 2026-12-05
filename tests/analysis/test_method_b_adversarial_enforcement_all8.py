"""
OceanX V2 — Exhaustive Production Fail-Closed Enforcement Verification.

Tests the complete production path across all 8 adversarial comparisons:
1. Same source name, different physical datasets.
2. Different source checksums.
3. Independent satellite observations.
4. Satellite versus ARGO observations.
5. Independent sensor noise.
6. Negative covariance.
7. Missing or forged transformation lineage.
8. Incompatible missing-data policies.

For each scenario, verifies:
- Method B eligibility decision (is_permitted == False).
- Contract clauses passed and failed.
- Actual uncertainty method executed (independent / Method A).
- Fallback reason documented with transparent diagnostic accounting.
- SQLite persistence of provenance and method selection.
- Bit-for-bit identical replayed method selection.
- Production default se_choice="auto" strictly selects Method A under Phase 2.1 Audit Rule 9.
"""

import json
from pathlib import Path
from typing import Any, Dict
import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.method_b_contract import (
    MethodBApplicabilityClause,
    MethodBApplicabilityEvaluation,
    evaluate_method_b_applicability,
)
from oceanx.oceanx_engine.analysis.stability import (
    classify_finding_stability,
    resolve_comparison_uncertainty,
)
from oceanx.oceanx_engine.orchestration.contracts import ComparisonExecutionResult
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


@pytest.fixture
def mock_paired_result():
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.0245,
        trend_alternative=0.0248,
        delta_trend=0.0003,
        se_baseline=0.0050,
        se_alternative=0.0051,
        paired_se=0.00085,
        independent_se_diff=0.00714,
        covariance=0.000025,
        correlation=0.985,
        paired_ci_90_lower=0.0003 - 1.64485 * 0.00085,
        paired_ci_90_upper=0.0003 + 1.64485 * 0.00085,
        paired_ci_95_lower=0.0003 - 1.95996 * 0.00085,
        paired_ci_95_upper=0.0003 + 1.95996 * 0.00085,
        method="Multi-scale Cadence MBB (Common-Calendar)",
        p_value_raw=0.85,
    )


def verify_persistence_and_replay(
    tmp_path: Path,
    exp_id: str,
    comp_id: str,
    stability_res: StabilityClassificationResult,
    paired_result: PairedInferenceResult,
):
    """Helper to verify SQLite persistence of ComparisonExecutionResult and method replay."""
    db_path = tmp_path / f"{exp_id}.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO experiments (
                experiment_id, tenant_id, name, manifest_hash, status,
                is_full_success, is_partial_scientific_failure, created_at_utc,
                global_seed, manifest_json
            ) VALUES (?, 'default_tenant', 'Test Exp', 'hash123', 'RUNNING', 0, 0, '2026-11-21T00:00:00Z', 42, '{}');
            """,
            (exp_id,),
        )
        conn.commit()

    comp_res = ComparisonExecutionResult(
        comparison_id=comp_id,
        baseline_id=paired_result.baseline_id,
        alternative_id=paired_result.alternative_id,
        changed_dimension="temporal_resolution",
        fixed_dimensions={},
        status="SUCCESS",
        paired_inference=paired_result,
        stability_classification=stability_res,
        uncertainty_method_selected=stability_res.uncertainty_method_selected,
        method_b_evaluation=stability_res.method_b_evaluation,
    )

    db.save_comparison_result(exp_id, comp_res)

    # Read back from database
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT details_json FROM comparisons WHERE experiment_id = ? AND comparison_id = ?",
            (exp_id, comp_id),
        ).fetchone()

    assert row is not None, "Comparison not persisted in SQLite!"
    details = json.loads(row[0])
    
    # Verify persisted provenance
    assert details["uncertainty_method_selected"] == stability_res.uncertainty_method_selected
    assert details["method_b_evaluation"]["is_permitted"] == stability_res.method_b_evaluation["is_permitted"]
    assert details["method_b_evaluation"]["selected_uncertainty_method"] == stability_res.uncertainty_method_selected
    
    # Replay verification: reconstruct from details_json
    replayed_comp = ComparisonExecutionResult.model_validate_json(row[0])
    assert replayed_comp.uncertainty_method_selected == stability_res.uncertainty_method_selected
    assert replayed_comp.stability_classification.status == stability_res.status
    assert replayed_comp.stability_classification.tost_result.se == stability_res.tost_result.se
    return replayed_comp


# -----------------------------------------------------------------------------
# Scenario 1: Same Source Name, Different Physical Datasets
# -----------------------------------------------------------------------------
def test_scenario_1_same_name_different_physical_datasets(mock_paired_result, tmp_path):
    """
    Metadata specifies identical name 'NOAA Daily OISST v2.1', but physical checksums
    diverge because the underlying raw files are physically distinct.
    Must fail Clause 1 and Clause 2, routing to Method A.
    """
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        source_file_checksum_baseline="1111" * 16,
        source_file_checksum_alternative="2222" * 16,  # Different physical files
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "identical_source_provenance" in res.method_b_evaluation["clauses_failed"]
    assert "identical_daily_observations" in res.method_b_evaluation["clauses_failed"]
    assert res.tost_result.se == mock_paired_result.independent_se_diff
    assert "Audit Rule 9" in str(res.tost_result.inference_limitations)

    verify_persistence_and_replay(tmp_path, "exp_sc1", "comp_01", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 2: Different Source Checksums
# -----------------------------------------------------------------------------
def test_scenario_2_different_source_checksums(mock_paired_result, tmp_path):
    """
    Explicitly different source file SHA-256 digests.
    Must fail Clause 1 and Clause 2.
    """
    chk_a = "a" * 64
    chk_b = "b" * 64
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        source_file_checksum_baseline=chk_a,
        source_file_checksum_alternative=chk_b,
    )

    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value in eval_res.clauses_failed
    assert MethodBApplicabilityClause.CLAUSE_2_IDENTICAL_DAILY_OBSERVATIONS.value in eval_res.clauses_failed
    assert "Cryptographic source checksum mismatch" in "; ".join(eval_res.rejection_reasons)

    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        method_b_eval=eval_res,
    )
    assert res.uncertainty_method_selected == "independent"
    verify_persistence_and_replay(tmp_path, "exp_sc2", "comp_02", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 3: Independent Satellite Observations
# -----------------------------------------------------------------------------
def test_scenario_3_independent_satellite_observations(mock_paired_result, tmp_path):
    """
    Alternative dataset is an independent satellite product (e.g. Sentinel-3 SLSTR).
    Must fail Clause 1 and Clause 2.
    """
    base_cfg = {
        "composition": {
            "source_dataset": "NOAA Daily OISST v2.1",
            "product_type": "AVHRR-only",
            "source_version": "v02r01",
        }
    }
    alt_cfg = {
        "composition": {
            "source_dataset": "ESA Sentinel-3 SLSTR SST",
            "product_type": "L3C",
            "source_version": "v1.0",
        }
    }

    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        base_evidence_cfg=base_cfg,
        alt_evidence_cfg=alt_cfg,
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "identical_source_provenance" in res.method_b_evaluation["clauses_failed"]
    assert "identical_daily_observations" in res.method_b_evaluation["clauses_failed"]
    assert "Source provenance differs" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc3", "comp_03", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 4: Satellite versus ARGO Observations
# -----------------------------------------------------------------------------
def test_scenario_4_satellite_versus_argo_observations(mock_paired_result, tmp_path):
    """
    Alternative dataset incorporates in-situ ARGO profiling floats.
    Must fail Clause 1 and Clause 2.
    """
    base_cfg = {"composition": {"in_situ_argo": "UNSUPPORTED"}}
    alt_cfg = {"composition": {"in_situ_argo": "SUPPORTED"}}

    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        base_evidence_cfg=base_cfg,
        alt_evidence_cfg=alt_cfg,
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "identical_source_provenance" in res.method_b_evaluation["clauses_failed"]
    assert "identical_daily_observations" in res.method_b_evaluation["clauses_failed"]
    verify_persistence_and_replay(tmp_path, "exp_sc4", "comp_04", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 5: Independent Sensor Noise
# -----------------------------------------------------------------------------
def test_scenario_5_independent_sensor_noise(mock_paired_result, tmp_path):
    """
    Alternative series includes independent sensor noise or instrument error.
    Must fail Clause 4 (zero_independent_sensor_noise).
    """
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        has_independent_sensor_noise=True,
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "zero_independent_sensor_noise" in res.method_b_evaluation["clauses_failed"]
    assert "contains independent sensor noise" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc5", "comp_05", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 6: Negative Covariance
# -----------------------------------------------------------------------------
def test_scenario_6_negative_covariance(mock_paired_result, tmp_path):
    """
    Estimator covariance between baseline and alternative is negative.
    Violates physical shared-source aggregation principle.
    Must fail Clause 4 and Clause 7.
    """
    neg_cov_paired = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.0245,
        trend_alternative=0.0248,
        delta_trend=0.0003,
        se_baseline=0.0050,
        se_alternative=0.0051,
        paired_se=0.00085,
        independent_se_diff=0.00714,
        covariance=-0.000015,  # NEGATIVE COVARIANCE
        correlation=-0.588,
        paired_ci_90_lower=-0.001,
        paired_ci_90_upper=0.001,
        paired_ci_95_lower=-0.0015,
        paired_ci_95_upper=0.0015,
        method="Multi-scale Cadence MBB (Common-Calendar)",
        p_value_raw=0.85,
    )

    res = classify_finding_stability(
        paired_result=neg_cov_paired,
        se_choice="method_b",
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "zero_independent_sensor_noise" in res.method_b_evaluation["clauses_failed"]
    assert "valid_bootstrap_support" in res.method_b_evaluation["clauses_failed"]
    assert "negative" in "; ".join(res.method_b_evaluation["rejection_reasons"]).lower()
    verify_persistence_and_replay(tmp_path, "exp_sc6", "comp_06", res, neg_cov_paired)


# -----------------------------------------------------------------------------
# Scenario 7: Missing or Forged Transformation Lineage
# -----------------------------------------------------------------------------
def test_scenario_7a_missing_lineage_when_required(mock_paired_result, tmp_path):
    """Missing lineage when verified lineage is mandatory fails Clause 4."""
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        require_verified_lineage=True,
        lineage_provenance=None,
        is_lineage_verified=False,
    )
    assert res.uncertainty_method_selected == "independent"
    assert "zero_independent_sensor_noise" in res.method_b_evaluation["clauses_failed"]
    assert "Verified deterministic lineage required" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc7a", "comp_07a", res, mock_paired_result)


def test_scenario_7b_forged_parent_in_lineage(mock_paired_result, tmp_path):
    """Lineage declaring a forged external parent fails Clause 4."""
    forged_lineage = {
        "parent_representation_id": "EXTERNAL_FORGED_DATASET",
        "transformation": "aggregate_temporal_resolution",
        "is_deterministic": True,
    }
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        lineage_provenance=forged_lineage,
    )
    assert res.uncertainty_method_selected == "independent"
    assert "zero_independent_sensor_noise" in res.method_b_evaluation["clauses_failed"]
    assert "EXTERNAL_FORGED_DATASET" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc7b", "comp_07b", res, mock_paired_result)


def test_scenario_7c_stochastic_transformation_in_lineage(mock_paired_result, tmp_path):
    """Lineage declaring non-deterministic or stochastic processing fails Clause 4."""
    stochastic_lineage = {
        "parent_representation_id": "REP_0",
        "transformation": "stochastic_perturbation",
        "is_deterministic": False,
    }
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        lineage_provenance=stochastic_lineage,
    )
    assert res.uncertainty_method_selected == "independent"
    assert "zero_independent_sensor_noise" in res.method_b_evaluation["clauses_failed"]
    assert "non-deterministic or stochastic processing" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc7c", "comp_07c", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Scenario 8: Incompatible Missing-Data Policies
# -----------------------------------------------------------------------------
def test_scenario_8_incompatible_missing_data_policies(mock_paired_result, tmp_path):
    """
    Baseline uses 'strict_complete' missing-data policy while alternative uses 'linear_interpolation'.
    Must fail Clause 6 (compatible_missing_data_rules).
    """
    base_cfg = {"composition": {"missing_data_policy": "strict_complete"}}
    alt_cfg = {"composition": {"missing_data_policy": "linear_interpolation"}}

    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        base_evidence_cfg=base_cfg,
        alt_evidence_cfg=alt_cfg,
    )

    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert "compatible_missing_data_rules" in res.method_b_evaluation["clauses_failed"]
    assert "Missing-data handling policies" in "; ".join(res.method_b_evaluation["rejection_reasons"])
    verify_persistence_and_replay(tmp_path, "exp_sc8", "comp_08", res, mock_paired_result)


# -----------------------------------------------------------------------------
# Audit Rule 9 Invariant Check: se_choice='auto'
# -----------------------------------------------------------------------------
def test_production_default_auto_strictly_preserves_method_a(mock_paired_result, tmp_path):
    """
    Even when ALL 7 contract clauses are 100% verified and pass, se_choice='auto'
    MUST strictly select Method A (independent SE) under Phase 2.1 Audit Rule 9.
    """
    legit_checksum = "e" * 64
    legit_lineage = {
        "parent_representation_id": "REP_0",
        "transformation": "aggregate_temporal_resolution",
        "is_deterministic": True,
    }

    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="auto",  # Default operational setting
        source_file_checksum_baseline=legit_checksum,
        source_file_checksum_alternative=legit_checksum,
        lineage_provenance=legit_lineage,
        is_lineage_verified=True,
    )

    # Must preserve Method A
    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert res.method_b_evaluation["is_permitted"] is True  # Statistically eligible
    assert res.method_b_evaluation["fallback_method"] == "independent"
    assert "Audit Rule 9" in res.method_b_evaluation["fallback_reason"]
    assert res.tost_result.se == mock_paired_result.independent_se_diff
    verify_persistence_and_replay(tmp_path, "exp_auto", "comp_auto", res, mock_paired_result)
