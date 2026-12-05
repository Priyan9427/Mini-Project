"""
Pytest integration and focused regression tests for the 7 synthetic stability benchmark cases.
"""

from types import SimpleNamespace
import pytest
from oceanx.benchmarks import synthetic_benchmarks as sb_mod
from oceanx.benchmarks.synthetic_benchmarks import SyntheticBenchmarkSuite
from oceanx.oceanx_engine.analysis.contracts import StabilityStatus


def test_synthetic_benchmark_suite_all_cases():
    suite = SyntheticBenchmarkSuite(random_seed=42)
    results = suite.run_all_cases()

    assert len(results) == 7

    by_id = {res.case_id: res for res in results}
    assert set(by_id) == {"CASE_A", "CASE_B", "CASE_C", "CASE_D", "CASE_E", "CASE_F", "CASE_G"}
    assert "Status: DIRECTIONAL_REVERSAL, Reversal: True" == by_id["CASE_D"].actual_outcome

    for res in results:
        assert bool(res.detection_accuracy), f"Detection failed for {res.case_id}: {res.case_name}"
        if res.attribution_accuracy is not None:
            assert bool(res.attribution_accuracy), f"Attribution failed for {res.case_id}: {res.case_name}"


@pytest.mark.parametrize(
    ("status", "is_reversal", "expected_pass"),
    [
        (StabilityStatus.DIRECTIONAL_REVERSAL, True, True),
        (StabilityStatus.DIRECTIONAL_REVERSAL, False, False),
        (StabilityStatus.DIRECTIONAL_REVERSAL, 1, False),
        (StabilityStatus.UNSTABLE, False, False),
        (StabilityStatus.UNSTABLE, True, False),
        (StabilityStatus.STABLE, False, False),
        (StabilityStatus.STABLE, True, False),
        (StabilityStatus.INCONCLUSIVE, False, False),
        (StabilityStatus.INCONCLUSIVE, True, False),
        (StabilityStatus.INVALID, False, False),
        (StabilityStatus.INVALID, True, False),
        (SimpleNamespace(value="OTHER_STATUS"), True, False),
    ],
)
def test_case_d_requires_exact_directional_reversal_status(
    monkeypatch,
    status,
    is_reversal,
    expected_pass,
):
    """Case D must pass exclusively for DIRECTIONAL_REVERSAL with is_directional_reversal is True."""
    suite = SyntheticBenchmarkSuite(random_seed=42)
    monkeypatch.setattr(
        sb_mod,
        "classify_finding_stability",
        lambda *args, **kwargs: SimpleNamespace(status=status, is_directional_reversal=is_reversal),
    )

    res = suite.run_case_d_sign_reversal()
    assert res.case_id == "CASE_D"
    assert res.detection_accuracy is expected_pass

