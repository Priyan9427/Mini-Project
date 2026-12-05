import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from oceanx.oceanx_engine.ingestion.oisst import get_cache_dir
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import (
    build_baseline_dataset_for_manifest,
    run_replay_process_worker,
)
from oceanx.reporting.stability_report import StabilityReportGenerator


def _prod_db_fingerprint(db_path: Path) -> dict:
    st = db_path.stat()
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT COUNT(*) FROM experiments;").fetchone()[0]
    finally:
        conn.close()
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "rows": int(rows)}


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    prod_db = repo_root / "data" / "oceanx_experiments.db"
    before = _prod_db_fingerprint(prod_db)

    out_dir = repo_root / "scratch" / "exp_p3_noaa_empirical_v1"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_file = out_dir / "oceanx_p3.db"
    art_dir = out_dir / "artifacts"
    if db_file.exists():
        db_file.unlink()

    cache_dir = get_cache_dir()
    spec = AnalysisSpecification(
        min_observations=30,
        bootstrap_replications=200,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=True,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_p3_noaa_empirical_v1",
        start_date="2021-01-01",
        end_date="2025-12-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        analysis_spec=spec,
        temporal_resolutions=["weekly", "monthly"],
        spatial_resolutions=[0.50, 1.00],
        sampling_densities=[0.75, 0.50, 0.25],
        sampling_strategy="stratified_observation",
        sampling_seed=42,
    )
    baseline_ds = build_baseline_dataset_for_manifest(
        manifest=manifest,
        use_fast_synthetic=False,
        cache_dir=cache_dir,
        allow_remote_downloads=False,
    )

    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    res = runner.run_experiment(manifest=manifest, baseline_ds=baseline_ds)

    with tempfile.TemporaryDirectory(prefix="p3_persist_replay_", ignore_cleanup_errors=True) as tmp_r:
        replay_dir = Path(tmp_r)
        replay_out = run_replay_process_worker(
            {
                "manifest_json": manifest.model_dump_json(),
                "expected_manifest_hash": res.summary.manifest_hash,
                "tenant_id": "default",
                "global_seed": 42,
                "use_fast_synthetic": False,
                "replay_db_path": str(replay_dir / "replay.db"),
                "replay_artifact_dir": str(replay_dir / "artifacts"),
                "cache_dir": str(cache_dir),
                "allow_remote_downloads": False,
            }
        )

    max_trend_diff = max(
        abs(float(res.representations[rid].hac_inference.trend) - float(replay_out["representations"][rid]["regional_trend"]))
        for rid in res.representations
    )
    max_delta_diff = max(
        abs(float(res.comparisons[cid].stability_classification.delta_trend) - float(replay_out["comparisons"][cid]["delta_trend"]))
        for cid in res.comparisons
    )
    rsi_diff = abs(float(res.rsi.rsi_final) - float(replay_out["rsi"]["rsi_final"]))
    rsi_dim_eq_diff = abs(float(res.rsi.rsi_dimension_equal) - float(replay_out["rsi"]["rsi_dimension_equal"]))

    report_md = StabilityReportGenerator(res.model_dump(mode="json")).generate_markdown_report()
    (out_dir / "stability_report.md").write_text(report_md, encoding="utf-8")

    summary = {
        "experiment_id": "exp_p3_noaa_empirical_v1",
        "db_path": str(db_file),
        "artifact_dir": str(art_dir),
        "manifest_hash": res.summary.manifest_hash,
        "baseline_timesteps": int(len(baseline_ds.time)),
        "rsi": res.rsi.model_dump(mode="json"),
        "multidimensional_attribution": {
            k: v
            for k, v in res.multidimensional_attribution.model_dump(mode="json").items()
            if k != "single_attributions"
        },
        "representations": {
            rid: {
                "trend": float(rep.hac_inference.trend),
                "daily_spatial_coverage": rep.coverage_diagnostics.get("daily_spatial_coverage"),
                "pixel_union_spatial_coverage": rep.coverage_diagnostics.get("pixel_union_spatial_coverage"),
                "spatial_coverage": rep.coverage_diagnostics.get("spatial_coverage"),
                "retained_observation_count": rep.coverage_diagnostics.get("retained_observation_count"),
                "warnings": rep.warnings,
            }
            for rid, rep in res.representations.items()
        },
        "comparisons": {
            cid: {
                "delta_trend": float(c.stability_classification.delta_trend),
                "status": c.stability_classification.status.value,
                "paired_support_summary": c.paired_support_summary,
            }
            for cid, c in res.comparisons.items()
        },
        "replay_verification": {
            "manifest_hash_verified": replay_out["manifest_hash_verified"],
            "max_trend_diff": max_trend_diff,
            "max_delta_diff": max_delta_diff,
            "rsi_diff": rsi_diff,
            "rsi_dimension_equal_diff": rsi_dim_eq_diff,
        },
        "production_db_before": before,
        "production_db_after": _prod_db_fingerprint(prod_db),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
