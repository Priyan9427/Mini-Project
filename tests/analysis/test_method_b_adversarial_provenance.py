"""
Adversarial Cryptographic Provenance and Zero-Independent-Noise Enforcement Tests (Fix 2).

Verifies:
1. Cryptographic source checksum mismatch between representations strictly rejects Method B.
2. Missing or unverified checksum when baseline is verified strictly rejects Method B.
3. Unverified caller flags (has_independent_sensor_noise=False) without verified lineage fail closed.
4. Forged parent representation or external dataset in lineage strictly rejects Method B.
5. Non-deterministic or stochastic processing indicated in lineage strictly rejects Method B.
6. Unsupported transformation (e.g. spatial coarsening) in lineage strictly rejects Method B.
7. Legitimate matching cryptographic checksums and verified deterministic lineage pass all clauses.
8. Full end-to-end fail-closed routing through classify_finding_stability to Method A fallback.
"""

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


def test_adversarial_checksum_mismatch_rejects_method_b():
    """Identical metadata strings but differing raw byte checksums MUST reject Method B."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        source_provenance_baseline="NOAA OISST v2.1:AVHRR-only:v02r01",
        source_provenance_alternative="NOAA OISST v2.1:AVHRR-only:v02r01",
        source_file_checksum_baseline="a" * 64,
        source_file_checksum_alternative="b" * 64,  # Cryptographically distinct raw bytes
    )

    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value in eval_res.clauses_failed
    assert MethodBApplicabilityClause.CLAUSE_2_IDENTICAL_DAILY_OBSERVATIONS.value in eval_res.clauses_failed
    assert "Cryptographic source checksum mismatch" in "; ".join(eval_res.rejection_reasons)
    assert not eval_res.details["checksum_verified"]


def test_adversarial_missing_checksum_when_one_provided_rejects_method_b():
    """If baseline has a verified checksum but alternative provides an empty or None checksum, reject Method B."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        source_file_checksum_baseline="c" * 64,
        source_file_checksum_alternative="",  # Missing / unverified digest
    )

    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value in eval_res.clauses_failed
    assert not eval_res.details["checksum_verified"]


def test_adversarial_untrusted_flag_rejected_without_lineage():
    """Blind caller assertion has_independent_sensor_noise=False fails closed if require_verified_lineage is True."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        has_independent_sensor_noise=False,
        is_lineage_verified=False,
        require_verified_lineage=True,
    )

    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed
    assert "Verified deterministic lineage required" in "; ".join(eval_res.rejection_reasons)


def test_adversarial_forged_parent_in_lineage_rejects_method_b():
    """Lineage declaring an external or non-baseline parent must strictly fail Clause 4."""
    forged_lineage = {
        "parent_representation_id": "EXTERNAL_SENSOR_GRID",
        "transformation": "aggregate_temporal_resolution",
        "is_deterministic": True,
    }

    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        lineage_provenance=forged_lineage,
    )

    assert not eval_res.is_permitted
    assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed
    assert "Lineage parent 'EXTERNAL_SENSOR_GRID' does not match baseline representation 'REP_0'" in "; ".join(eval_res.rejection_reasons)


def test_adversarial_stochastic_lineage_flag_rejects_method_b():
    """Lineage indicating non-deterministic stochastic processing must fail Clause 4."""
    stochastic_lineage = {
        "parent_representation_id": "REP_0",
        "transformation": "stochastic_perturbation_aggregation",
        "is_deterministic": False,
    }

    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        lineage_provenance=stochastic_lineage,
    )

    assert not eval_res.is_permitted
    assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed
    assert "non-deterministic or stochastic processing" in "; ".join(eval_res.rejection_reasons)


def test_adversarial_spatial_transformation_in_lineage_rejects_method_b():
    """Lineage specifying spatial transformation instead of temporal binning must fail Clause 4."""
    spatial_lineage = {
        "parent_representation_id": "REP_0",
        "transformation": "spatial_quadrangle_coarsening",
        "is_deterministic": True,
    }

    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        lineage_provenance=spatial_lineage,
    )

    assert not eval_res.is_permitted
    assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed
    assert "not supported linear temporal aggregation" in "; ".join(eval_res.rejection_reasons)


def test_legitimate_cryptographic_checksum_and_verified_lineage_passes():
    """Legitimate matching SHA-256 byte digests and verified deterministic lineage pass all 7 clauses."""
    legit_checksum = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    legit_lineage = {
        "parent_representation_id": "REP_0",
        "transformation": "aggregate_temporal_resolution",
        "is_deterministic": True,
    }

    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        source_file_checksum_baseline=legit_checksum,
        source_file_checksum_alternative=legit_checksum,
        lineage_provenance=legit_lineage,
        is_lineage_verified=True,
    )

    assert eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "method_b"
    assert len(eval_res.clauses_failed) == 0
    assert len(eval_res.clauses_passed) == 7
    assert eval_res.details["checksum_verified"]
    assert eval_res.details["is_lineage_verified"]


def test_adversarial_runner_integration_fails_closed(mock_paired_result):
    """End-to-end fail-closed verification through classify_finding_stability when se_choice='method_b'."""
    # Adversary passes forged checksums through stability classification
    res = classify_finding_stability(
        paired_result=mock_paired_result,
        se_choice="method_b",
        source_file_checksum_baseline="1111" * 16,
        source_file_checksum_alternative="2222" * 16,  # Mismatched!
    )

    # Must fail closed to Method A independent standard error
    assert res.uncertainty_method_selected == "independent"
    assert res.method_b_evaluation is not None
    assert not res.method_b_evaluation["is_permitted"]
    assert res.tost_result.se == mock_paired_result.independent_se_diff
    assert "Audit Rule 9" in str(res.tost_result.inference_limitations)


def test_def032_clause4_rejects_null_and_empty_parent_representation_id():
    """
    DEF-032: Clause 4 must reject `parent_representation_id=None` or empty string
    when `lineage_provenance` is provided, while preserving valid `REP_0` and
    matching `base_rep_id` values.
    """
    legit_checksum = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    for bad_parent in (None, "", "   "):
        eval_res = evaluate_method_b_applicability(
            base_rep_id="REP_0",
            alt_rep_id="REP_1",
            changed_dimension="temporal_resolution",
            se_choice_requested="method_b",
            source_file_checksum_baseline=legit_checksum,
            source_file_checksum_alternative=legit_checksum,
            lineage_provenance={
                "parent_representation_id": bad_parent,
                "transformation": "aggregate_temporal_resolution",
                "is_deterministic": True,
            },
            is_lineage_verified=True,
            require_verified_lineage=True,
        )
        assert not eval_res.is_permitted
        assert eval_res.selected_uncertainty_method == "independent"
        assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed
        assert any("null or empty" in r for r in eval_res.rejection_reasons)

    # Valid non-REP_0 base_rep_id matching parent_representation_id still passes
    valid_eval = evaluate_method_b_applicability(
        base_rep_id="REP_BASE_CUSTOM",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        se_choice_requested="method_b",
        source_file_checksum_baseline=legit_checksum,
        source_file_checksum_alternative=legit_checksum,
        lineage_provenance={
            "parent_representation_id": "REP_BASE_CUSTOM",
            "transformation": "aggregate_temporal_resolution",
            "is_deterministic": True,
        },
        is_lineage_verified=True,
        require_verified_lineage=True,
    )
    assert valid_eval.is_permitted
    assert valid_eval.selected_uncertainty_method == "method_b"
