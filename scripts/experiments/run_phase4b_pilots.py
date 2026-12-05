"""Phase 4B Genuine Empirical Pilot Execution (Stages A-E) in isolated scratch storage."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oceanx.api.services.multisource_service import MultisourceService, NOAA_BASELINE_ID


def main() -> None:
    emp_dir = Path("scratch/phase4b_empirical")
    emp_dir.mkdir(parents=True, exist_ok=True)

    # Point read-only NOAA cache to genuine data/cache without touching production DB or data/cache
    svc = MultisourceService(data_dir=emp_dir)
    svc.cache_dir = Path("data/cache")

    out = {"stage_a": {}, "stage_b": {}, "stage_c": {}, "stage_d": {}, "stage_e": {}}

    # Stage A: Genuine NOAA OISST baseline check
    noaa_rec = svc.get_dataset(NOAA_BASELINE_ID, tenant_id="empirical_pilot")
    out["stage_a"] = {
        "source_dataset_id": noaa_rec.source_dataset_id,
        "unique_dates": noaa_rec.temporal_extent.unique_dates,
        "start_utc": noaa_rec.temporal_extent.start_utc,
        "end_utc": noaa_rec.temporal_extent.end_utc,
        "depth_scope": noaa_rec.depth_range.depth_scope.value,
    }

    # Stage B: Genuine Bay of Bengal ARGO Pilot (2024-01-01..2024-01-31)
    argo_full = svc.ingest_argo(
        mode="ifremer",
        start_date="2024-01-01",
        end_date="2024-01-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        dataset_label="BoB Genuine ARGO Full (Jan 2024)",
        tenant_id="empirical_pilot",
    )
    argo_surf = svc.ingest_argo(
        mode="ifremer",
        start_date="2024-01-01",
        end_date="2024-01-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        depth_min_m=0.0,
        depth_max_m=5.0,
        dataset_label="BoB Genuine ARGO Surface 0-5m (Jan 2024)",
        tenant_id="empirical_pilot",
    )
    argo_sub = svc.ingest_argo(
        mode="ifremer",
        start_date="2024-01-01",
        end_date="2024-01-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        depth_min_m=50.0,
        depth_max_m=200.0,
        dataset_label="BoB Genuine ARGO Subsurface 50-200m (Jan 2024)",
        tenant_id="empirical_pilot",
    )
    out["stage_b"] = {
        "argo_full": {
            "id": argo_full.source_dataset_id,
            "profiles": argo_full.profile_count,
            "platforms": argo_full.platform_or_station_count,
            "accepted": argo_full.qc_accounting.accepted_measurements,
            "raw_total": argo_full.qc_accounting.total_raw_measurements,
            "rejected_qc": argo_full.qc_accounting.rejected_qc_measurements,
            "rejected_nan": argo_full.qc_accounting.rejected_missing_or_nan,
            "data_modes": argo_full.qc_accounting.data_mode_counts,
            "depth_min_m": argo_full.depth_range.min_depth_m,
            "depth_max_m": argo_full.depth_range.max_depth_m,
            "vertical_bins": [
                {"label": b.label, "n": b.valid_measurement_count, "mean": b.mean_value}
                for b in argo_full.vertical_bins
            ],
        },
        "argo_surface_0_5m": {
            "id": argo_surf.source_dataset_id,
            "accepted": argo_surf.qc_accounting.accepted_measurements,
            "scope": argo_surf.depth_range.depth_scope.value,
        },
        "argo_subsurface_50_200m": {
            "id": argo_sub.source_dataset_id,
            "accepted": argo_sub.qc_accounting.accepted_measurements,
            "scope": argo_sub.depth_range.depth_scope.value,
        },
    }

    # Stage C: Genuine RAMA / BOBOA Mooring Pilot
    boboa = svc.ingest_rama(
        feed="pmel_boboa",
        start_date="2021-01-01",
        end_date="2021-04-04",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        dataset_label="BoB Genuine PMEL BOBOA (Jan-Apr 2021)",
        tenant_id="empirical_pilot",
    )
    rama_hr = svc.ingest_rama(
        feed="pmel_rama_hourly",
        start_date="2024-01-01",
        end_date="2024-01-03",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        dataset_label="Genuine PMEL RAMA Hourly (Indian Ocean)",
        tenant_id="empirical_pilot",
    )
    out["stage_c"] = {
        "boboa_inside_bob": {
            "id": boboa.source_dataset_id,
            "stations": [s.model_dump() for s in boboa.station_summaries],
            "accepted": boboa.qc_accounting.accepted_measurements,
            "rejected_nan": boboa.qc_accounting.rejected_missing_or_nan,
            "inside_bob": boboa.spatial_extent.inside_requested_domain_count,
            "warnings": boboa.warnings,
        },
        "rama_hourly_pmel": {
            "id": rama_hr.source_dataset_id,
            "stations": [s.model_dump() for s in rama_hr.station_summaries],
            "accepted": rama_hr.qc_accounting.accepted_measurements,
            "inside_bob": rama_hr.spatial_extent.inside_requested_domain_count,
            "outside_bob": rama_hr.spatial_extent.outside_requested_domain_count,
            "warnings": rama_hr.warnings,
        },
    }

    # Stage D & E: Compatibility evaluations, colocated diagnostics, & experiment plan
    for tag, ds_id in [
        ("noaa_vs_argo_full", argo_full.source_dataset_id),
        ("noaa_vs_argo_surface", argo_surf.source_dataset_id),
        ("noaa_vs_argo_subsurface", argo_sub.source_dataset_id),
        ("noaa_vs_boboa", boboa.source_dataset_id),
        ("noaa_vs_rama_hourly", rama_hr.source_dataset_id),
    ]:
        res = svc.evaluate_compatibility(
            baseline_dataset_id=NOAA_BASELINE_ID,
            comparison_dataset_id=ds_id,
            tenant_id="empirical_pilot",
        )
        out["stage_d"][tag] = {
            "overall_status": res["report"]["overall_status"],
            "inference_policy_status": res["report"]["inference_policy_status"],
            "overlap_metrics": res["report"]["overlap_metrics"],
            "colocated_diagnostic": res["colocated_diagnostic"],
        }

    plan = svc.preview_multisource_experiment(
        baseline_dataset_id=NOAA_BASELINE_ID,
        candidate_dataset_ids=[
            argo_surf.source_dataset_id,
            argo_sub.source_dataset_id,
            boboa.source_dataset_id,
            rama_hr.source_dataset_id,
        ],
        tenant_id="empirical_pilot",
    )
    out["stage_e"] = {
        "baseline_execution_status": plan["baseline_execution_status"],
        "candidate_count": plan["candidate_count"],
        "multisource_inference_policy": plan["multisource_inference_policy"],
    }

    summary_path = emp_dir / "pilot_summary.json"
    summary_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
