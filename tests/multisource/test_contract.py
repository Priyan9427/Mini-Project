"""Comparability contract and annual-cycle feasibility tests."""

from __future__ import annotations

import pytest

from oceanx.oceanx_engine.multisource.contract import (
    MIN_ANNUAL_CYCLE_DAYS,
    RATIFIED_BASELINE_DAYS,
    EstimandVerdict,
    assess_trend_estimand_feasibility,
    build_descriptive_contract,
    observed_span_days,
)


def test_one_day_of_support_cannot_identify_the_annual_harmonic():
    result = assess_trend_estimand_feasibility(1.0, 500)
    assert result["trend_estimand_verdict"] is EstimandVerdict.UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE
    assert result["annual_cycle_coverage_fraction"] == pytest.approx(1.0 / 365.25, abs=1e-6)
    # The verdict carries a quantified reason, not a vague one.
    assert "not separable" in result["blocking_requirements"][0]


def test_exactly_one_cycle_is_supported():
    result = assess_trend_estimand_feasibility(MIN_ANNUAL_CYCLE_DAYS, 500)
    assert result["trend_estimand_verdict"] is EstimandVerdict.SUPPORTED
    assert result["annual_cycle_coverage_fraction"] == pytest.approx(1.0)


def test_one_day_short_of_a_cycle_is_not_supported():
    result = assess_trend_estimand_feasibility(MIN_ANNUAL_CYCLE_DAYS - 0.01, 500)
    assert result["trend_estimand_verdict"] is EstimandVerdict.UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE


def test_too_few_observations_is_its_own_verdict():
    result = assess_trend_estimand_feasibility(400.0, 3)
    assert result["trend_estimand_verdict"] is EstimandVerdict.UNSUPPORTED_INSUFFICIENT_OBSERVATIONS


def test_unknown_extent_is_not_supported():
    result = assess_trend_estimand_feasibility(None, 5000)
    assert result["trend_estimand_verdict"] is EstimandVerdict.UNSUPPORTED_INSUFFICIENT_OBSERVATIONS


def test_ratified_baseline_spans_five_cycles():
    assert RATIFIED_BASELINE_DAYS == 1826
    result = assess_trend_estimand_feasibility(1826.0, 1_152_651)
    assert result["trend_estimand_verdict"] is EstimandVerdict.SUPPORTED
    assert result["annual_cycle_coverage_fraction"] == pytest.approx(1826 / 365.25, rel=1e-6)


def test_observed_span_parsing_and_reversal():
    assert observed_span_days("2024-01-01T00:00:00Z", "2024-01-31T00:00:00Z") == pytest.approx(30.0)
    assert observed_span_days("2024-02-01T00:00:00Z", "2024-01-01T00:00:00Z") is None
    assert observed_span_days(None, "2024-01-01T00:00:00Z") is None


def test_descriptive_contract_never_claims_equivalence():
    contract = build_descriptive_contract(
        contract_id="c1",
        baseline_dataset_id="noaa_oisst_v21_bob",
        comparison_dataset_id="argo_surface",
        baseline_depth_regime="0.2 m foundation SST",
        comparison_depth_regime="0-5 m in-situ",
        span_days=30.4,
        unique_dates=23,
        accepted_measurements=294,
    )
    assert contract.equivalence_claimed is False
    assert contract.trend_estimand_verdict is EstimandVerdict.UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE
    assert contract.permitted_modes == ["Colocated Descriptive Point-vs-Grid Summary (Non-Inferential)"]
    assert contract.qc_inclusion_policy == "ACCEPTED_DOCUMENTED only"
    assert contract.missing_data_policy.startswith("no gap filling")
    assert contract.observed_span_days == pytest.approx(30.4)
