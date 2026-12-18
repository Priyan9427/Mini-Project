"""
Unit tests for the source composition pipeline (DEC-04).

Verifies:
1. OISST + ARGO combination is rejected as non-independent.
2. Single-source request is rejected with UNSUPPORTED_SINGLE_SOURCE.
3. Source outside domain is rejected with UNSUPPORTED_DOMAIN_MISMATCH.
4. Sources with insufficient span are rejected with UNSUPPORTED_INSUFFICIENT_DATA.
5. All-supported sources return SUPPORTED verdict.
6. Independence bypass (require_independence=False) allows OISST+ARGO through feasibility.
7. describe_current_archive_composition_status() returns expected structure.
8. check_source_independence() correctly flags known non-independent pairs.
"""

import pytest

from oceanx.oceanx_engine.multisource.composition_pipeline import (
    CompositionFeasibility,
    SourceRecord,
    assess_composition_feasibility,
    check_source_independence,
    describe_current_archive_composition_status,
)


def _rec(
    source_system: str,
    source_id: str,
    span_days: float = 1826.0,
    n_obs: int = 100000,
    domain: str = "bay_of_bengal",
    in_domain: bool = True,
) -> SourceRecord:
    return SourceRecord(
        source_system=source_system,
        source_dataset_id=source_id,
        span_days=span_days,
        n_observations=n_obs,
        domain_name=domain,
        is_in_domain=in_domain,
    )


class TestCheckSourceIndependence:
    def test_oisst_argo_not_independent(self):
        violations = check_source_independence(["noaa_oisst", "argo"])
        assert len(violations) == 1
        assert "OISST" in violations[0] or "oisst" in violations[0].lower()

    def test_oisst_oisst_no_violation(self):
        violations = check_source_independence(["noaa_oisst", "noaa_oisst"])
        assert violations == []

    def test_argo_rama_no_violation(self):
        violations = check_source_independence(["argo", "rama"])
        assert violations == []

    def test_case_insensitive(self):
        violations = check_source_independence(["NOAA_OISST", "ARGO"])
        assert len(violations) == 1


class TestAssessCompositionFeasibility:
    def test_single_source_rejected(self):
        report = assess_composition_feasibility([_rec("noaa_oisst", "oisst_v21")])
        assert report.feasibility == CompositionFeasibility.UNSUPPORTED_SINGLE_SOURCE

    def test_oisst_argo_non_independent(self):
        report = assess_composition_feasibility([
            _rec("noaa_oisst", "oisst_v21"),
            _rec("argo", "argo_jan_2024", span_days=30.4, n_obs=8152),
        ])
        assert report.feasibility == CompositionFeasibility.UNSUPPORTED_NOT_INDEPENDENT
        assert len(report.independence_violations) == 1

    def test_argo_outside_domain_rejected(self):
        report = assess_composition_feasibility([
            _rec("oisst", "oisst_v21"),  # different system name, not in registry
            _rec("argo", "argo_8s_65e", span_days=1826.0, domain="outside_bob", in_domain=False),
        ])
        # Either not independent or domain mismatch — domain check should be first after independence
        assert report.feasibility in (
            CompositionFeasibility.UNSUPPORTED_DOMAIN_MISMATCH,
            CompositionFeasibility.UNSUPPORTED_NOT_INDEPENDENT,
        )

    def test_insufficient_span_rejected(self):
        report = assess_composition_feasibility([
            _rec("source_a", "src_a", span_days=1826.0),
            _rec("source_b", "src_b", span_days=30.0, n_obs=100),
        ])
        assert report.feasibility == CompositionFeasibility.UNSUPPORTED_INSUFFICIENT_DATA
        assert "365" in report.reason

    def test_two_supported_independent_sources(self):
        report = assess_composition_feasibility([
            _rec("source_a", "src_a", span_days=1826.0),
            _rec("source_b", "src_b", span_days=1826.0),
        ])
        assert report.feasibility == CompositionFeasibility.SUPPORTED

    def test_independence_bypass_allows_oisst_argo(self):
        report = assess_composition_feasibility(
            [
                _rec("noaa_oisst", "oisst_v21"),
                _rec("argo", "argo_multiyear", span_days=1826.0),
            ],
            require_independence=False,
        )
        # With independence bypassed, should reach data check
        assert report.feasibility in (
            CompositionFeasibility.SUPPORTED,
            CompositionFeasibility.UNSUPPORTED_INSUFFICIENT_DATA,
        )

    def test_source_verdicts_populated(self):
        report = assess_composition_feasibility([
            _rec("source_a", "src_a", span_days=400.0),
            _rec("source_b", "src_b", span_days=30.0),
        ])
        assert "src_a" in report.source_verdicts
        assert "src_b" in report.source_verdicts


class TestArchiveStatus:
    def test_returns_expected_keys(self):
        status = describe_current_archive_composition_status()
        assert status["status"] == "UNSUPPORTED_INSUFFICIENT_DATA"
        assert "source_status" in status
        assert "independence_constraint" in status
        assert "path_to_support" in status

    def test_oisst_is_supported_in_archive(self):
        status = describe_current_archive_composition_status()
        oisst = status["source_status"]["noaa_oisst_v21"]
        assert oisst["verdict"] == "SUPPORTED"

    def test_argo_is_insufficient_in_archive(self):
        status = describe_current_archive_composition_status()
        argo = status["source_status"]["argo_jan_2024"]
        assert argo["verdict"] == "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
