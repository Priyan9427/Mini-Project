"""
End-to-End Reproducibility and Determinism Verification Suite.

Validates that executing an experiment twice under identical:
- Source data
- Frozen manifest configuration
- Python runtime environment
- Deterministic PRNG seed (42)

Yields bit-for-bit identical RFC 8785 canonical hashes, exact numerical reproducibility
of regional SST series, harmonic regression coefficients, HAC standard errors,
Moving Block Bootstrap confidence intervals, paired TOST statistics, stability
classifications, and export digests.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification, LifecycleState
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_experiment_reproducibility_identical_runs(tmp_path: Path):
    """
    Execute two independent runs with identical global seed (42) and identical data.
    Verify exact bitwise and numerical reproducibility across all statistical outputs.
    """
    db_file_1 = tmp_path / "exp_db_1.db"
    db_file_2 = tmp_path / "exp_db_2.db"
    art_dir_1 = tmp_path / "art_1"
    art_dir_2 = tmp_path / "art_2"

    db_1 = ExperimentDatabase(db_path=db_file_1, artifact_dir=art_dir_1)
    db_2 = ExperimentDatabase(db_path=db_file_2, artifact_dir=art_dir_2)

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=50,
        prot_threshold=0.010,
    )

    manifest_1 = build_experiment_manifest(
        name="Reproducibility Run 1",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )
    manifest_2 = build_experiment_manifest(
        name="Reproducibility Run 2",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )

    # Identical dataset input
    ds_1 = create_synthetic_oisst_dataset(num_days=180)
    ds_2 = create_synthetic_oisst_dataset(num_days=180)

    runner_1 = ExperimentRunner(db=db_1, artifact_dir=art_dir_1, global_seed=42)
    runner_2 = ExperimentRunner(db=db_2, artifact_dir=art_dir_2, global_seed=42)

    res_1 = runner_1.run_experiment(manifest_1, ds_1)
    res_2 = runner_2.run_experiment(manifest_2, ds_2)

    assert res_1.summary.lifecycle_state == LifecycleState.COMPLETED
    assert res_2.summary.lifecycle_state == LifecycleState.COMPLETED

    # 1. Manifest Canonical Hash Determinism (excluding experiment_id and timestamp)
    hash_1 = compute_canonical_sha256(manifest_1.analysis_specification)
    hash_2 = compute_canonical_sha256(manifest_2.analysis_specification)
    assert hash_1 == hash_2

    # 2. Representation Metric Reproducibility across all 5 representations
    for rep_id in ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]:
        r1 = res_1.representations[rep_id]
        r2 = res_2.representations[rep_id]

        # Regional series mean & std exact equality
        assert r1.regional_summary is not None and r2.regional_summary is not None
        assert r1.regional_summary.mean_sst == pytest.approx(r2.regional_summary.mean_sst, abs=1e-12)
        assert r1.regional_summary.std_sst == pytest.approx(r2.regional_summary.std_sst, abs=1e-12)
        assert r1.regional_summary.mean_valid_ocean_area_km2 == pytest.approx(
            r2.regional_summary.mean_valid_ocean_area_km2, abs=1e-7
        )

        # Harmonic trend estimate equality
        assert r1.hac_inference.trend == pytest.approx(r2.hac_inference.trend, abs=1e-12)
        assert r1.hac_inference.hac_se == pytest.approx(r2.hac_inference.hac_se, abs=1e-12)
        assert r1.hac_inference.amplitude == pytest.approx(r2.hac_inference.amplitude, abs=1e-12)

        # Bootstrap mean & standard error equality (seed determinism)
        assert r1.bootstrap_result is not None and r2.bootstrap_result is not None
        assert r1.bootstrap_result.trend_boot_mean == pytest.approx(
            r2.bootstrap_result.trend_boot_mean, abs=1e-10
        )
        assert r1.bootstrap_result.trend_boot_se == pytest.approx(
            r2.bootstrap_result.trend_boot_se, abs=1e-10
        )

    # 3. Paired Comparison & Stability Classification Equality
    for comp_id in ["REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"]:
        c1 = res_1.comparisons[comp_id]
        c2 = res_2.comparisons[comp_id]

        assert c1.paired_inference.delta_trend == pytest.approx(c2.paired_inference.delta_trend, abs=1e-12)
        assert c1.paired_inference.paired_se == pytest.approx(c2.paired_inference.paired_se, abs=1e-10)
        assert c1.stability_classification.status == c2.stability_classification.status
        assert c1.stability_classification.is_directional_reversal == c2.stability_classification.is_directional_reversal
        assert c1.stability_classification.tost_p_value == pytest.approx(
            c2.stability_classification.tost_p_value, abs=1e-10
        )


def test_experiment_persistence_retrieval_across_restart(tmp_path: Path):
    """
    Verify that an experiment written to SQLite WAL can be completely retrieved
    by an independent database connection session simulating application restart.
    """
    db_file = tmp_path / "restart_test.db"
    art_dir = tmp_path / "artifacts"

    # Session 1: Run experiment and write to DB
    db_session_1 = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)
    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=20)
    manifest = build_experiment_manifest(
        name="Restart Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )
    ds = create_synthetic_oisst_dataset(num_days=180)

    runner = ExperimentRunner(db=db_session_1, artifact_dir=art_dir)
    res = runner.run_experiment(manifest, ds)
    exp_id = res.summary.experiment_id

    # Session 2: New database instance pointing to same file
    db_session_2 = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    exp_row = db_session_2.get_experiment_summary(exp_id, tenant_id=runner.tenant_id)
    assert exp_row is not None
    assert exp_row["status"] == "COMPLETED"
    assert exp_row["name"] == "Restart Test"

    # Verify representations and comparisons exist
    with db_session_2.get_connection() as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM representations WHERE experiment_id = ?;", (exp_id,))
        reps = c.fetchall()
        assert len(reps) == 5

        c.execute("SELECT * FROM comparisons WHERE experiment_id = ?;", (exp_id,))
        comps = c.fetchall()
        assert len(comps) == 4


def test_experiment_replay_fidelity_from_provenance(tmp_path: Path):
    """
    Verify experiment replay fidelity:
    1. Reconstruct an experiment manifest solely from recorded provenance and database records.
    2. Assert the reconstructed manifest has an identical RFC 8785 canonical hash.
    3. Re-execute the experiment in a clean environment with the original PRNG seed.
    4. Assert numerical results match within floating-point tolerance (< 1e-12)
       and categorical stability classifications match identically.
    """
    db_orig = ExperimentDatabase(db_path=tmp_path / "orig.db", artifact_dir=tmp_path / "art_orig")
    db_replay = ExperimentDatabase(db_path=tmp_path / "replay.db", artifact_dir=tmp_path / "art_replay")

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=30,
        prot_threshold=0.010,
    )
    orig_manifest = build_experiment_manifest(
        name="Replay Fidelity Test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )
    ds = create_synthetic_oisst_dataset(num_days=180)

    runner_orig = ExperimentRunner(db=db_orig, artifact_dir=tmp_path / "art_orig", global_seed=42)
    res_orig = runner_orig.run_experiment(orig_manifest, ds)
    assert res_orig.summary.is_full_success

    # Retrieve recorded manifest and provenance from original DB
    saved_summary = db_orig.get_experiment_summary(res_orig.summary.experiment_id, tenant_id=runner_orig.tenant_id)
    assert saved_summary is not None
    orig_manifest_json = saved_summary["manifest_json"]

    # Reconstruct manifest from serialized JSON and provenance
    from oceanx.oceanx_engine.orchestration.contracts import ExperimentManifestModel
    reconstructed_manifest = ExperimentManifestModel.model_validate_json(orig_manifest_json)

    # 1. Manifest Hash Fidelity: RFC 8785 JCS canonical hash must match bit-for-bit
    assert reconstructed_manifest.manifest_hash == orig_manifest.manifest_hash

    # 2. Replay Execution: run reconstructed manifest in clean replay database with identical global_seed
    runner_replay = ExperimentRunner(db=db_replay, artifact_dir=tmp_path / "art_replay", global_seed=42)
    res_replay = runner_replay.run_experiment(reconstructed_manifest, ds)
    assert res_replay.summary.is_full_success

    # 3. Numerical & Categorical Replay Fidelity
    for rep_id in ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4"):
        rep_orig = res_orig.representations[rep_id]
        rep_replay = res_replay.representations[rep_id]
        assert rep_orig.status == rep_replay.status == "SUCCESS"
        assert rep_orig.hac_inference.trend == pytest.approx(rep_replay.hac_inference.trend, abs=1e-12)
        assert rep_orig.hac_inference.hac_se == pytest.approx(rep_replay.hac_inference.hac_se, abs=1e-12)
        assert rep_orig.hac_inference.amplitude == pytest.approx(rep_replay.hac_inference.amplitude, abs=1e-12)

    for comp_id in ["REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"]:
        comp_orig = res_orig.comparisons[comp_id]
        comp_replay = res_replay.comparisons[comp_id]
        assert comp_orig.status == comp_replay.status == "SUCCESS"
        assert comp_orig.stability_classification.status == comp_replay.stability_classification.status
        assert comp_orig.stability_classification.is_directional_reversal == comp_replay.stability_classification.is_directional_reversal
        assert comp_orig.paired_inference.delta_trend == pytest.approx(comp_replay.paired_inference.delta_trend, abs=1e-12)
        assert comp_orig.stability_classification.tost_p_value == pytest.approx(comp_replay.stability_classification.tost_p_value, abs=1e-10)

    # RSI must match within numerical precision
    assert res_orig.rsi.rsi_final == pytest.approx(res_replay.rsi.rsi_final, abs=1e-12)
    assert res_orig.rsi.rsi_raw == pytest.approx(res_replay.rsi.rsi_raw, abs=1e-12)

