"""
Integration tests for End-to-End Experiment Execution and Deterministic Reproducibility.
"""

from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def synthetic_baseline_180d():
    """180-day synthetic OISST baseline dataset (2021-01-01 to 2021-06-30)."""
    return create_synthetic_oisst_dataset(
        start_date="2021-01-01",
        num_days=180,
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
        mean_sst=28.0,
    )


def test_full_experiment_execution_pipeline(tmp_path: Path, synthetic_baseline_180d):
    """
    Execute complete end-to-end scientific pipeline:
    - 5 representations (REP_0 .. REP_4)
    - 4 comparisons (REP_0 vs REP_1..4)
    - Regional SST, HAC inference, MBB, Spatial maps, Paired MBB, TOST equivalence, Attribution
    - Artifact preservation and SQLite WAL recording
    """
    db_file = tmp_path / "test_runner.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    # Use min_observations=4 for test speed on 180-day dataset
    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=20,
        prot_threshold=0.010,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_run_test_01",
        name="Test Pilot Run",
        start_date="2021-01-01",
        end_date="2021-06-30",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        analysis_spec=spec,
    )

    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    # 1. Lifecycle verification
    assert result.summary.lifecycle_state == LifecycleState.COMPLETED
    assert result.summary.is_full_success is True
    assert result.summary.is_partial_scientific_failure is False
    assert len(result.lifecycle_history) >= 4  # CREATED, VALIDATING, QUEUED, RUNNING, COMPLETED

    # 2. Representations verification
    assert len(result.representations) == 5
    for rep_id in ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]:
        rep_res = result.representations[rep_id]
        assert rep_res.status == "SUCCESS"
        assert rep_res.validation_passed is True
        assert rep_res.regional_summary is not None
        assert rep_res.hac_inference is not None
        assert rep_res.bootstrap_result is not None
        assert np.isfinite(rep_res.hac_inference.trend)

    # 3. Comparisons verification
    assert len(result.comparisons) == 4
    for comp_id in ["REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"]:
        comp_res = result.comparisons[comp_id]
        assert comp_res.status == "SUCCESS"
        assert comp_res.paired_inference is not None
        assert comp_res.spatial_comparison is not None
        assert comp_res.stability_classification is not None
        assert comp_res.attribution is not None

    # 4. Artifact verification
    assert len(result.artifacts) >= 15  # At least 3 artifacts per representation
    for art in result.artifacts:
        assert not Path(art.file_path).is_absolute()
        assert (art_dir / art.file_path).exists()
        assert art.file_size_bytes > 0
        assert len(art.sha256_checksum) == 64

    # 5. Provenance verification
    assert result.provenance is not None
    assert len(result.provenance.canonical_sha256) == 64


def test_deterministic_reproducibility(tmp_path: Path, synthetic_baseline_180d):
    """
    Verify that executing the exact same experiment twice with identical seeds
    yields numerically reproducible outputs within float tolerance (< 1e-6).
    """
    db_file1 = tmp_path / "run1.db"
    art_dir1 = tmp_path / "art1"
    db1 = ExperimentDatabase(db_path=db_file1, artifact_dir=art_dir1)

    db_file2 = tmp_path / "run2.db"
    art_dir2 = tmp_path / "art2"
    db2 = ExperimentDatabase(db_path=db_file2, artifact_dir=art_dir2)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_repro_test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    runner1 = ExperimentRunner(db=db1, artifact_dir=art_dir1, global_seed=99)
    res1 = runner1.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    runner2 = ExperimentRunner(db=db2, artifact_dir=art_dir2, global_seed=99)
    res2 = runner2.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    # Compare REP_0 outputs
    trend1 = res1.representations["REP_0"].hac_inference.trend
    trend2 = res2.representations["REP_0"].hac_inference.trend
    assert abs(trend1 - trend2) < 1e-7

    boot1 = res1.representations["REP_0"].bootstrap_result.trend_boot_mean
    boot2 = res2.representations["REP_0"].bootstrap_result.trend_boot_mean
    assert abs(boot1 - boot2) < 1e-7

    # Compare comparison delta trend
    delta1 = res1.comparisons["REP_0_vs_REP_1"].paired_inference.delta_trend
    delta2 = res2.comparisons["REP_0_vs_REP_1"].paired_inference.delta_trend
    assert abs(delta1 - delta2) < 1e-7

    # Stability status invariant
    status1 = res1.comparisons["REP_0_vs_REP_1"].stability_classification.status
    status2 = res2.comparisons["REP_0_vs_REP_1"].stability_classification.status
    assert status1 == status2


def test_invalid_individual_comparison_not_recorded_as_success(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: A comparison whose stability classification is INVALID must have status FAILED, never SUCCESS."""
    db_file = tmp_path / "test_p104_invalid.db"
    art_dir = tmp_path / "p104_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_invalid",
        name="P1-04 Invalid Comparison Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    invalid_stability = StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        delta_trend=0.0,
        prot_threshold=0.010,
        status=StabilityStatus.INVALID,
        paired_ci_90=(np.nan, np.nan),
        paired_ci_95=(np.nan, np.nan),
        tost_p_value=np.nan,
        is_directional_reversal=False,
        justification="Non-finite standard error or trend difference.",
        tost_result=None,
        uncertainty_method_selected="independent",
        method_b_evaluation=None,
    )

    with patch(
        "oceanx.oceanx_engine.orchestration.runner.classify_finding_stability",
        return_value=invalid_stability,
    ):
        runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
        result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    comp = result.comparisons["REP_0_vs_REP_1"]
    assert comp.status == "FAILED", f"Expected FAILED for INVALID stability, got {comp.status}"
    assert comp.stability_classification is not None
    assert comp.stability_classification.status == StabilityStatus.INVALID


def test_experiment_with_invalid_comparison_reflects_invalid_overall(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: An experiment containing an invalid comparison must have overall_stability INVALID."""
    db_file = tmp_path / "test_p104_exp_invalid.db"
    art_dir = tmp_path / "p104_exp_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_exp_invalid",
        name="P1-04 Experiment With Invalid Comparison",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    invalid_stability = StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        delta_trend=0.0,
        prot_threshold=0.010,
        status=StabilityStatus.INVALID,
        paired_ci_90=(np.nan, np.nan),
        paired_ci_95=(np.nan, np.nan),
        tost_p_value=np.nan,
        is_directional_reversal=False,
        justification="Non-finite standard error or trend difference.",
        tost_result=None,
        uncertainty_method_selected="independent",
        method_b_evaluation=None,
    )

    with patch(
        "oceanx.oceanx_engine.orchestration.runner.classify_finding_stability",
        return_value=invalid_stability,
    ):
        runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
        result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    assert result.summary.overall_stability == "INVALID", (
        f"Expected overall_stability INVALID, got {result.summary.overall_stability}"
    )
    assert result.summary.is_full_success is False


def test_valid_classifications_remain_unchanged(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: Valid stability classifications remain SUCCESS with correct overall stability."""
    db_file = tmp_path / "test_p104_valid.db"
    art_dir = tmp_path / "p104_valid_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_valid",
        name="P1-04 Valid Classifications Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    assert result.summary.lifecycle_state == LifecycleState.COMPLETED
    assert result.summary.is_full_success is True
    assert result.summary.overall_stability == "STABLE"

    for comp_id in ["REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"]:
        comp_res = result.comparisons[comp_id]
        assert comp_res.status == "SUCCESS"
        assert comp_res.stability_classification is not None
        assert comp_res.stability_classification.status in (
            StabilityStatus.STABLE,
            StabilityStatus.UNSTABLE,
            StabilityStatus.INCONCLUSIVE,
            StabilityStatus.DIRECTIONAL_REVERSAL,
        )
        assert comp_res.stability_classification.status != StabilityStatus.INVALID


def _make_invalid_stability(alt_id: str = "REP_1") -> StabilityClassificationResult:
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=0.0,
        prot_threshold=0.010,
        status=StabilityStatus.INVALID,
        paired_ci_90=(np.nan, np.nan),
        paired_ci_95=(np.nan, np.nan),
        tost_p_value=np.nan,
        is_directional_reversal=False,
        justification="Non-finite standard error or trend difference.",
        tost_result=None,
        uncertainty_method_selected="independent",
        method_b_evaluation=None,
    )


def test_p104_invalid_plus_unstable_reports_unstable(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: One INVALID + one UNSTABLE -> overall UNSTABLE (INVALID not hidden as STABLE/INCONCLUSIVE)."""
    db_file = tmp_path / "test_p104_inv_unstable.db"
    art_dir = tmp_path / "p104_inv_unstable_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_inv_unstable",
        name="P1-04 Invalid + Unstable",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    statuses = [
        StabilityStatus.INVALID,
        StabilityStatus.UNSTABLE,
        StabilityStatus.STABLE,
        StabilityStatus.STABLE,
    ]

    def side_effect(*args, **kwargs):
        return _make_invalid_stability() if False else None

    results = []
    for i, st in enumerate(statuses):
        alt_id = f"REP_{i + 1}"
        if st == StabilityStatus.INVALID:
            results.append(_make_invalid_stability(alt_id))
        elif st == StabilityStatus.UNSTABLE:
            results.append(StabilityClassificationResult(
                baseline_id="REP_0", alternative_id=alt_id, delta_trend=0.05,
                prot_threshold=0.010, status=StabilityStatus.UNSTABLE,
                paired_ci_90=(0.02, 0.08), paired_ci_95=(0.01, 0.09),
                tost_p_value=0.50, is_directional_reversal=False,
                justification="Unstable.", tost_result=None,
                uncertainty_method_selected="independent", method_b_evaluation=None,
            ))
        else:
            results.append(StabilityClassificationResult(
                baseline_id="REP_0", alternative_id=alt_id, delta_trend=0.002,
                prot_threshold=0.010, status=StabilityStatus.STABLE,
                paired_ci_90=(-0.004, 0.004), paired_ci_95=(-0.006, 0.006),
                tost_p_value=0.01, is_directional_reversal=False,
                justification="Stable.", tost_result=None,
                uncertainty_method_selected="independent", method_b_evaluation=None,
            ))

    with patch(
        "oceanx.oceanx_engine.orchestration.runner.classify_finding_stability",
        side_effect=results,
    ):
        runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
        result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    assert result.summary.overall_stability == "UNSTABLE", (
        f"Expected UNSTABLE, got {result.summary.overall_stability}"
    )
    # The INVALID comparison is still recorded as FAILED, not SUCCESS
    invalid_comp = result.comparisons["REP_0_vs_REP_1"]
    assert invalid_comp.status == "FAILED"
    assert invalid_comp.stability_classification.status == StabilityStatus.INVALID


def test_p104_invalid_plus_directional_reversal_reports_reversal(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: One INVALID + one DIRECTIONAL_REVERSAL -> overall DIRECTIONAL_REVERSAL."""
    db_file = tmp_path / "test_p104_inv_reversal.db"
    art_dir = tmp_path / "p104_inv_reversal_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_inv_reversal",
        name="P1-04 Invalid + Directional Reversal",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    results = [
        _make_invalid_stability("REP_1"),
        StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_2", delta_trend=-0.05,
            prot_threshold=0.010, status=StabilityStatus.DIRECTIONAL_REVERSAL,
            paired_ci_90=(-0.08, -0.02), paired_ci_95=(-0.09, -0.01),
            tost_p_value=0.50, is_directional_reversal=True,
            justification="Directional reversal.", tost_result=None,
            uncertainty_method_selected="independent", method_b_evaluation=None,
        ),
        StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_3", delta_trend=0.002,
            prot_threshold=0.010, status=StabilityStatus.STABLE,
            paired_ci_90=(-0.004, 0.004), paired_ci_95=(-0.006, 0.006),
            tost_p_value=0.01, is_directional_reversal=False,
            justification="Stable.", tost_result=None,
            uncertainty_method_selected="independent", method_b_evaluation=None,
        ),
        StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_4", delta_trend=0.002,
            prot_threshold=0.010, status=StabilityStatus.STABLE,
            paired_ci_90=(-0.004, 0.004), paired_ci_95=(-0.006, 0.006),
            tost_p_value=0.01, is_directional_reversal=False,
            justification="Stable.", tost_result=None,
            uncertainty_method_selected="independent", method_b_evaluation=None,
        ),
    ]

    with patch(
        "oceanx.oceanx_engine.orchestration.runner.classify_finding_stability",
        side_effect=results,
    ):
        runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
        result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    assert result.summary.overall_stability == "DIRECTIONAL_REVERSAL", (
        f"Expected DIRECTIONAL_REVERSAL, got {result.summary.overall_stability}"
    )
    invalid_comp = result.comparisons["REP_0_vs_REP_1"]
    assert invalid_comp.status == "FAILED"
    assert invalid_comp.stability_classification.status == StabilityStatus.INVALID


def test_p104_all_invalid_reports_invalid(tmp_path: Path, synthetic_baseline_180d):
    """P1-04: All comparisons INVALID -> overall INVALID."""
    db_file = tmp_path / "test_p104_all_invalid.db"
    art_dir = tmp_path / "p104_all_invalid_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        experiment_id="exp_p104_all_invalid",
        name="P1-04 All Invalid",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    results = [_make_invalid_stability(f"REP_{i + 1}") for i in range(4)]

    with patch(
        "oceanx.oceanx_engine.orchestration.runner.classify_finding_stability",
        side_effect=results,
    ):
        runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
        result = runner.run_experiment(manifest=manifest, baseline_ds=synthetic_baseline_180d)

    assert result.summary.overall_stability == "INVALID", (
        f"Expected INVALID, got {result.summary.overall_stability}"
    )
    assert result.summary.is_full_success is False
    for comp_id in ["REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"]:
        comp = result.comparisons[comp_id]
        assert comp.status == "FAILED"
        assert comp.stability_classification.status == StabilityStatus.INVALID
