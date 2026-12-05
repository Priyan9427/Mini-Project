"""Regression tests for DEF-042 engineering safety, DB isolation, output collision fixes, and provenance replay."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from scripts import execute_real_observational_study as obs_study
from scripts import generate_phase7_synthetic_benchmarks as gen_bench
from scripts import run_phase7_2_comprehensive_benchmark as comp_bench
from scripts import verify_real_provenance_replay as prov_replay


REPO_ROOT = Path(__file__).resolve().parents[2]
HIST_BENCHMARK_JSON = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json"


def test_def042_observational_study_blocks_production_db_under_isolation(tmp_path: Path, monkeypatch):
    """Under OCEANX_ENFORCE_TEST_ISOLATION=1, production DB/artifact targets must fail closed before dataset assembly."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    assemble_calls = []
    monkeypatch.setattr(
        obs_study,
        "assemble_multi_year_dataset",
        lambda *args, **kwargs: assemble_calls.append(kwargs),
    )

    with pytest.raises(RuntimeError, match="production research database"):
        obs_study.run_observational_study(
            start_date="2021-01-01",
            end_date="2021-01-10",
            db_path=Path("data/oceanx_experiments.db"),
            artifact_dir=tmp_path / "safe_art",
        )
    assert assemble_calls == []

    with pytest.raises(RuntimeError, match="production artifact directory"):
        obs_study.run_observational_study(
            start_date="2021-01-01",
            end_date="2021-01-10",
            db_path=tmp_path / "safe.db",
            artifact_dir=Path("data/artifacts"),
        )
    assert assemble_calls == []

    monkeypatch.setenv("OCEANX_DB_PATH", str((REPO_ROOT / "data" / "oceanx_experiments.db").resolve()))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "safe_art2"))
    with pytest.raises(RuntimeError, match="production research database"):
        obs_study.resolve_study_storage_paths()


def test_def042_observational_study_auto_isolates_temp_db_and_preserves_prod_when_disabled(tmp_path: Path, monkeypatch):
    """Omitted paths use an isolated temp DB under isolation, and default data/ paths when isolation is disabled."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.delenv("OCEANX_DB_PATH", raising=False)
    monkeypatch.delenv("OCEANX_ARTIFACT_DIR", raising=False)

    resolved_db, resolved_art, _, tmp_obj = obs_study.resolve_study_storage_paths()
    try:
        assert tmp_obj is not None
        prod_db = (REPO_ROOT / "data" / "oceanx_experiments.db").resolve()
        prod_art = (REPO_ROOT / "data" / "artifacts").resolve()
        assert resolved_db.resolve() != prod_db
        assert not resolved_art.resolve().is_relative_to(prod_art)
    finally:
        if tmp_obj is not None:
            tmp_obj.cleanup()

    # Subprocess CLI verification with explicit production --db-path fails closed cleanly
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/execute_real_observational_study.py",
            "--start-date",
            "2021-01-01",
            "--end-date",
            "2021-01-10",
            "--db-path",
            "data/oceanx_experiments.db",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "Fail-closed test isolation violation" in (proc.stderr + proc.stdout)

    # Outside test isolation: omitted DB/artifact paths still default to safe temp dir (never production data/)
    monkeypatch.setattr(obs_study, "is_test_isolation_enforced", lambda: False)
    monkeypatch.delenv("OCEANX_ALLOW_PRODUCTION_DB", raising=False)
    monkeypatch.delenv("OCEANX_DB_PATH", raising=False)
    monkeypatch.delenv("OCEANX_ARTIFACT_DIR", raising=False)
    monkeypatch.delenv("OCEANX_CACHE_DIR", raising=False)
    monkeypatch.delenv("OCEANX_DATA_DIR", raising=False)
    safe_db_no_opt, safe_art_no_opt, _, safe_tmp_obj = obs_study.resolve_study_storage_paths()
    try:
        assert safe_tmp_obj is not None
        prod_db = (REPO_ROOT / "data" / "oceanx_experiments.db").resolve()
        prod_art = (REPO_ROOT / "data" / "artifacts").resolve()
        assert safe_db_no_opt.resolve() != prod_db
        assert not safe_art_no_opt.resolve().is_relative_to(prod_art)
    finally:
        if safe_tmp_obj is not None:
            safe_tmp_obj.cleanup()

    # Explicit production path WITHOUT opt-in fails clearly even outside test isolation
    with pytest.raises(RuntimeError, match="without explicit production authorization"):
        obs_study.resolve_study_storage_paths(
            db_path=Path("data/oceanx_experiments.db"),
            artifact_dir=tmp_path / "safe_art_opt",
        )

    # CLI subprocess WITHOUT PYTEST_CURRENT_TEST / OCEANX_ENFORCE_TEST_ISOLATION refuses production DB when opt-in is omitted
    cli_env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PYTEST_CURRENT_TEST", "OCEANX_ENFORCE_TEST_ISOLATION", "OCEANX_ALLOW_PRODUCTION_DB")
    }
    cli_env["PYTHONPATH"] = str(REPO_ROOT)
    cli_proc = subprocess.run(
        [
            sys.executable,
            "scripts/execute_real_observational_study.py",
            "--start-date",
            "2021-01-01",
            "--end-date",
            "2021-01-10",
            "--db-path",
            "data/oceanx_experiments.db",
        ],
        cwd=str(REPO_ROOT),
        env=cli_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode != 0
    assert "without explicit production authorization" in (cli_proc.stderr + cli_proc.stdout)

    # Intentional production mode with explicit authorization preserves data/ paths outside isolation
    p_db, p_art, p_cache, p_tmp = obs_study.resolve_study_storage_paths(allow_production_db=True)
    assert p_tmp is None
    assert p_db == Path("data/oceanx_experiments.db")
    assert p_art == Path("data/artifacts")
    assert p_cache == Path("data/cache")

    monkeypatch.setenv("OCEANX_ALLOW_PRODUCTION_DB", "1")
    e_db, e_art, _, e_tmp = obs_study.resolve_study_storage_paths()
    assert e_tmp is None
    assert e_db == Path("data/oceanx_experiments.db")
    assert e_art == Path("data/artifacts")

    # Test isolation still overrides allow_production_db=True fail-closed
    monkeypatch.setattr(obs_study, "is_test_isolation_enforced", lambda: True)
    with pytest.raises(RuntimeError, match="production research database"):
        obs_study.resolve_study_storage_paths(
            db_path=Path("data/oceanx_experiments.db"),
            artifact_dir=tmp_path / "safe_art_still_blocked",
            allow_production_db=True,
        )

    # Full run with explicit safe DB/artifacts uses synthetic mock safely without touching production
    monkeypatch.setattr(obs_study, "is_test_isolation_enforced", lambda: True)
    safe_cache = tmp_path / "empty_cache"
    safe_cache.mkdir()
    monkeypatch.setattr(
        obs_study,
        "assemble_multi_year_dataset",
        lambda *args, **kwargs: create_synthetic_oisst_dataset(num_days=400, start_date="2021-01-01"),
    )
    safe_db = tmp_path / "isolated_study.db"
    safe_art = tmp_path / "isolated_study_art"
    res = obs_study.run_observational_study(
        start_date="2021-01-01",
        end_date="2022-02-04",
        experiment_id="exp_def042_safe_study",
        bootstrap_reps=10,
        min_observations=10,
        db_path=safe_db,
        artifact_dir=safe_art,
        cache_dir=safe_cache,
    )
    assert res.summary.experiment_id == "exp_def042_safe_study"
    assert safe_db.exists()


def test_def042_distinct_benchmark_outputs_preserve_historical_file(tmp_path: Path, monkeypatch):
    """Benchmark scripts must use distinct non-colliding default outputs and protect PHASE_7_2_BENCHMARK_RESULTS.json."""
    hist_path = Path("docs/remediation/PHASE_7_2_BENCHMARK_RESULTS.json")
    assert comp_bench.DEFAULT_OUTPUT_PATH != gen_bench.DEFAULT_OUTPUT_PATH
    assert comp_bench.DEFAULT_OUTPUT_PATH != hist_path
    assert gen_bench.DEFAULT_OUTPUT_PATH != hist_path

    assert HIST_BENCHMARK_JSON.exists()
    before_bytes = HIST_BENCHMARK_JSON.read_bytes()
    before_sha = hashlib.sha256(before_bytes).hexdigest()

    # Refuses overwriting preserved historical artifact even when passed explicitly
    with pytest.raises(RuntimeError, match="preserved historical benchmark artifact"):
        comp_bench.run_comprehensive_benchmark(seed=42, replications=1, output_path=HIST_BENCHMARK_JSON)
    with pytest.raises(RuntimeError, match="preserved historical benchmark artifact"):
        gen_bench.run_benchmark_simulation(seed=42, replications=1, output_path=HIST_BENCHMARK_JSON)

    # Running both with default output_path=None under isolated CWD writes disjoint files without collisions
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs" / "remediation").mkdir(parents=True, exist_ok=True)
    local_hist = tmp_path / hist_path
    local_hist.write_bytes(before_bytes)

    rep_comp = comp_bench.run_comprehensive_benchmark(seed=42, replications=1, output_path=None)
    comp_default_file = tmp_path / comp_bench.DEFAULT_OUTPUT_PATH
    gt_default_file = tmp_path / gen_bench.DEFAULT_OUTPUT_PATH
    assert comp_default_file.exists()
    assert not gt_default_file.exists()
    comp_default_sha = hashlib.sha256(comp_default_file.read_bytes()).hexdigest()

    rep_gt = gen_bench.run_benchmark_simulation(seed=42, replications=1, output_path=None)
    assert gt_default_file.exists()
    assert hashlib.sha256(comp_default_file.read_bytes()).hexdigest() == comp_default_sha
    assert hashlib.sha256(local_hist.read_bytes()).hexdigest() == before_sha

    assert rep_comp["benchmark_metadata"]["total_scenarios"] == 14
    assert rep_gt["benchmark_metadata"]["total_scenarios"] == 11

    after_sha = hashlib.sha256(HIST_BENCHMARK_JSON.read_bytes()).hexdigest()
    assert after_sha == before_sha


def test_def042_synthetic_oisst_static_map_contract():
    """Verify synthetic_oisst intentionally broadcasts deterministic static spatial SST across days and marks is_synthetic=1."""
    import numpy as np

    ds1 = create_synthetic_oisst_dataset(num_days=10, start_date="2021-01-01")
    ds2 = create_synthetic_oisst_dataset(num_days=10, start_date="2021-01-01")

    assert ds1.attrs.get("is_synthetic") == 1
    assert "Synthetic" in str(ds1.attrs.get("data_source", ""))
    assert len(ds1.time) == 10

    sst = ds1["sst"].values
    assert np.array_equal(sst, ds2["sst"].values, equal_nan=True)
    # Spatial variation across latitudes/longitudes exists, while daily slices remain identical across time
    day0 = sst[0]
    assert float(np.nanstd(day0)) > 0.1
    for t_idx in range(1, sst.shape[0]):
        assert np.array_equal(sst[t_idx], day0, equal_nan=True)


def _seed_isolated_experiment(
    tmp_path: Path,
    monkeypatch,
    exp_id: str = "exp_def042_replay",
    num_days: int = 400,
) -> tuple[Path, Path, Path, Path]:
    orig_db_path = tmp_path / f"{exp_id}_orig.db"
    orig_art_dir = tmp_path / f"{exp_id}_orig_art"
    replay_db_path = tmp_path / f"{exp_id}_replay.db"
    replay_art_dir = tmp_path / f"{exp_id}_replay_art"

    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(orig_db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(orig_art_dir))

    spec = AnalysisSpecification(
        min_observations=10,
        bootstrap_replications=20,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        experiment_id=exp_id,
        name="DEF-042 Replay Check",
        start_date="2021-01-01",
        end_date="2022-02-04",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        analysis_spec=spec,
    )
    ds = create_synthetic_oisst_dataset(num_days=num_days, start_date="2021-01-01")
    db = ExperimentDatabase(db_path=orig_db_path, artifact_dir=orig_art_dir)
    ExperimentRunner(db=db, artifact_dir=orig_art_dir, global_seed=42, tenant_id="tenant_alpha").run_experiment(
        manifest=manifest,
        baseline_ds=ds,
        tenant_id="tenant_alpha",
    )
    return orig_db_path, orig_art_dir, replay_db_path, replay_art_dir


def test_def042_provenance_replay_verifies_bbox_effective_se_and_se_method(tmp_path: Path, monkeypatch):
    """verify_real_provenance_replay enforces bbox bounds/parity, effective_se, and se_method without breaking valid replays."""
    orig_db_path, orig_art_dir, replay_db_path, replay_art_dir = _seed_isolated_experiment(tmp_path, monkeypatch)

    seen_spatial_domains = []

    def _assemble_mock(*args, **kwargs):
        seen_spatial_domains.append(kwargs.get("spatial_domain"))
        return create_synthetic_oisst_dataset(num_days=400, start_date="2021-01-01")

    monkeypatch.setattr(prov_replay, "assemble_multi_year_dataset", _assemble_mock)

    # 1. Valid replay passes and passes exact manifest BoundingBox into dataset assembly
    assert (
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=replay_db_path,
            replay_art_dir=replay_art_dir,
        )
        is True
    )
    assert len(seen_spatial_domains) == 1
    assert seen_spatial_domains[0] is not None
    assert (seen_spatial_domains[0].lat_min, seen_spatial_domains[0].lat_max) == (5.0, 15.0)
    assert (seen_spatial_domains[0].lon_min, seen_spatial_domains[0].lon_max) == (80.0, 90.0)

    # 2. Tamper effective_se in stored comparison details -> replay must fail
    db = ExperimentDatabase(db_path=orig_db_path, artifact_dir=orig_art_dir)
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT comparison_id, details_json FROM comparisons WHERE experiment_id = ? AND comparison_id = ?;",
            ("exp_def042_replay", "REP_0_vs_REP_1"),
        ).fetchone()
        assert row is not None
        orig_details_str = row["details_json"]
        tampered_se = json.loads(orig_details_str)
        tampered_se["stability_classification"]["tost_result"]["se"] += 1e-4
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (json.dumps(tampered_se), "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()

    with pytest.raises(AssertionError, match="Effective SE difference"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_se.db",
            replay_art_dir=tmp_path / "r_se_art",
        )

    # 3. Tamper se_method in stored comparison details -> replay must fail
    tampered_method = json.loads(orig_details_str)
    orig_method = tampered_method["stability_classification"]["tost_result"]["se_method"]
    bad_method = "upper_bound" if orig_method != "upper_bound" else "independent"
    tampered_method["stability_classification"]["tost_result"]["se_method"] = bad_method
    tampered_method["stability_classification"]["uncertainty_method_selected"] = bad_method
    tampered_method["uncertainty_method_selected"] = bad_method
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (json.dumps(tampered_method), "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()

    with pytest.raises(AssertionError, match="se_method mismatch"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_method.db",
            replay_art_dir=tmp_path / "r_method_art",
        )

    # 3b. Contradictory internal se_method fields must be rejected
    contradictory = json.loads(orig_details_str)
    contradictory["stability_classification"]["tost_result"]["se_method"] = "independent"
    contradictory["uncertainty_method_selected"] = "paired"
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (json.dumps(contradictory), "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()
    with pytest.raises(AssertionError, match="Contradictory se_method metadata"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_contra_m.db",
            replay_art_dir=tmp_path / "r_contra_m_art",
        )

    # 3c. Missing se_method metadata on original comparison must be rejected
    missing_method = json.loads(orig_details_str)
    missing_method["stability_classification"]["tost_result"]["se_method"] = ""
    missing_method["stability_classification"]["uncertainty_method_selected"] = ""
    missing_method["uncertainty_method_selected"] = ""
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (json.dumps(missing_method), "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()
    with pytest.raises(AssertionError, match="Missing se_method metadata"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_miss_m.db",
            replay_art_dir=tmp_path / "r_miss_m_art",
        )

    # 3d. Missing effective_se on valid comparison must be rejected
    missing_eff = json.loads(orig_details_str)
    missing_eff["stability_classification"]["tost_result"]["se"] = None
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (json.dumps(missing_eff), "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()
    with pytest.raises(AssertionError, match="effective_se"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_miss_se.db",
            replay_art_dir=tmp_path / "r_miss_se_art",
        )

    # Restore valid details_json and test out-of-bounds dataset rejection
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE comparisons SET details_json = ? WHERE experiment_id = ? AND comparison_id = ?;",
            (orig_details_str, "exp_def042_replay", "REP_0_vs_REP_1"),
        )
        conn.commit()

    monkeypatch.setattr(
        prov_replay,
        "assemble_multi_year_dataset",
        lambda *args, **kwargs: create_synthetic_oisst_dataset(
            num_days=400,
            start_date="2021-01-01",
            lat_range=(-10.0, -5.0),
            lon_range=(80.125, 89.875),
        ),
    )
    with pytest.raises(AssertionError, match="outside manifest bounding_box"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_bbox.db",
            replay_art_dir=tmp_path / "r_bbox_art",
        )

    # 4b. Contradictory bounding_box across manifest representations must fail even if manifest_hash is validly re-signed
    from oceanx.oceanx_engine.orchestration.worker import compute_manifest_canonical_hash, verify_stored_manifest

    with db.get_connection() as conn:
        exp_row = conn.execute(
            "SELECT manifest_json FROM experiments WHERE experiment_id = ?;",
            ("exp_def042_replay",),
        ).fetchone()
        assert exp_row is not None
        parsed_m = verify_stored_manifest(exp_row["manifest_json"]).parsed_manifest
        assert parsed_m is not None
        parsed_m.representations["REP_1"].representation.bounding_box["lat_max"] = 14.0
        new_hash = compute_manifest_canonical_hash(parsed_m)
        parsed_m.manifest_hash = new_hash
        conn.execute(
            "UPDATE experiments SET manifest_json = ?, manifest_hash = ? WHERE experiment_id = ?;",
            (parsed_m.model_dump_json(), new_hash, "exp_def042_replay"),
        )
        conn.commit()

    with pytest.raises(AssertionError, match="Manifest bounding_box mismatch against REP_0"):
        prov_replay.replay_experiment(
            experiment_id="exp_def042_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=tmp_path / "r_bbox_rep.db",
            replay_art_dir=tmp_path / "r_bbox_rep_art",
        )
