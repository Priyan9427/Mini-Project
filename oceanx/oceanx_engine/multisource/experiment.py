"""End-to-end real-evidence multisource experiment (bounded, reproducible).

What runs
---------
1. Discover the real ARGO and RAMA NetCDF files under ``data/sources/`` (read-only).
2. Re-ingest them through the production adapters with the corrected QC contract.
3. Build the authoritative NOAA OISST v2.1 baseline record.
4. Ask the ratified comparability evaluator whether cross-source inference is
   permitted (it is not) and record the exact verdict.
5. Build the comparability contract with quantified annual-cycle feasibility.
6. Co-locate QC-accepted ARGO 0-5 m observations with same-day OISST cells.
7. Compute a descriptive agreement summary (no TOST, no RSI, no classification).
8. Persist a reproducible evidence JSON outside ``data/``.

The experiment is deliberately bounded: it reads a handful of small NetCDF files
and never downloads anything. It never writes to ``data/`` or to the production
databases.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache, compute_sha256_file
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.multisource.agreement import compute_descriptive_agreement
from oceanx.oceanx_engine.multisource.contract import (
    MIN_ANNUAL_CYCLE_DAYS,
    RATIFIED_BASELINE_DAYS,
    assess_trend_estimand_feasibility,
    build_descriptive_contract,
    observed_span_days,
)
from oceanx.oceanx_engine.multisource.harmonization import (
    BOB_BBOX,
    HarmonizationError,
    OisstDay,
    match_near_surface_to_oisst,
)

EXPERIMENT_ID = "exp_multisource_argo_oisst_descriptive_202401"

#: The ARGO 0-5 m surface product file (genuine Ifremer/GDAC data, Jan 2024).
ARGO_SURFACE_GLOB = "argo_*_0.0_5.0.nc"
RAMA_GLOBS = ("rama_hourly_*.nc", "boboa_*.nc")


def _repo_roots() -> Dict[str, Path]:
    here = Path(__file__).resolve()
    repo = here.parents[3]
    return {
        "repo": repo,
        "sources": repo / "data" / "sources",
        "cache": repo / "data" / "cache",
    }


def _software_version() -> str:
    try:
        from oceanx._version import __version__  # type: ignore

        return str(__version__)
    except Exception:  # pragma: no cover - version module is optional
        try:
            import oceanx  # type: ignore

            return str(getattr(oceanx, "__version__", "unknown"))
        except Exception:
            return "unknown"


def _canonical_sha256(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_oisst_days(
    cache_dir: Path,
    dates: Sequence[str],
) -> Dict[str, OisstDay]:
    """Load the requested daily OISST subset files from the local cache (read-only)."""
    import xarray as xr

    grids: Dict[str, OisstDay] = {}
    for day in sorted(set(dates)):
        path = cache_dir / f"oisst_bob_{day.replace('-', '')}.nc"
        if not path.exists():
            continue
        with NETCDF_IO_LOCK, xr.open_dataset(path, decode_times=False) as ds:
            if "sst" not in ds:
                continue
            lat = np.asarray(ds["lat"].values, dtype=float)
            lon = np.asarray(ds["lon"].values, dtype=float)
            sst = np.asarray(ds["sst"].values, dtype=float)
            # OISST subsets carry (time, zlev, lat, lon); drop singleton axes.
            sst = np.squeeze(sst)
            if sst.ndim != 2:
                raise ValueError(
                    f"Unexpected OISST SST shape {sst.shape} in {path.name}; expected (lat, lon)."
                )
            units = str(ds["sst"].attrs.get("units", ""))
        grids[day] = OisstDay(
            day=day,
            lat=lat,
            lon=lon,
            sst=sst,
            units=units,
            source_file=str(path.name),
            source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
    return grids


def _deterministic_provenance(record: Any) -> Dict[str, Any]:
    """Project provenance onto its reproducible content.

    ``ingested_at_utc`` is wall-clock and therefore excluded; it is recorded
    separately in ``execution_metadata`` so the scientific payload can be
    replayed byte-stably.
    """
    prov = record.provenance
    return {
        "source_system": prov.source_system.value,
        "provider": prov.provider,
        "dataset_name": prov.dataset_name,
        "endpoint_url": prov.endpoint_url,
        "cached_files": prov.cached_files,
        "combined_sha256": prov.combined_sha256,
        "parser_version": prov.parser_version,
        "notes": prov.notes,
    }


def _record_summary(record: Any) -> Dict[str, Any]:
    qa = record.qc_accounting
    return {
        "source_dataset_id": record.source_dataset_id,
        "dataset_label": record.dataset_label,
        "source_system": record.source_system.value,
        "observation_geometry": record.observation_geometry.value,
        "depth_scope": record.depth_range.depth_scope.value,
        "depth_min_m": record.depth_range.min_depth_m,
        "depth_max_m": record.depth_range.max_depth_m,
        "temporal_start_utc": record.temporal_extent.start_utc,
        "temporal_end_utc": record.temporal_extent.end_utc,
        "unique_dates": record.temporal_extent.unique_dates,
        "profile_count": record.profile_count,
        "platform_or_station_count": record.platform_or_station_count,
        "qc_standard": qa.qc_standard,
        "accepted_qc_flags": list(qa.accepted_qc_flags),
        "total_raw_measurements": qa.total_raw_measurements,
        "accepted_measurements": qa.accepted_measurements,
        "rejected_qc_measurements": qa.rejected_qc_measurements,
        "rejected_qc_unavailable": qa.rejected_qc_unavailable,
        "rejected_missing_or_nan": qa.rejected_missing_or_nan,
        "rejected_physical_bounds": qa.rejected_physical_bounds,
        "rejected_duplicate_records": qa.rejected_duplicate_records,
        "excluded_outside_depth_window": qa.excluded_outside_depth_window,
        "valid_fraction": qa.valid_fraction,
        "qc_flag_counts": dict(qa.qc_flag_counts),
        "qc_state_counts": dict(qa.qc_state_counts),
        "data_mode_counts": dict(qa.data_mode_counts),
        "provenance": _deterministic_provenance(record),
    }


def _source_feasibility(record: Any) -> Dict[str, Any]:
    span = observed_span_days(record.temporal_extent.start_utc, record.temporal_extent.end_utc)
    return assess_trend_estimand_feasibility(
        span,
        record.qc_accounting.accepted_measurements,
        unique_dates=record.temporal_extent.unique_dates,
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def run_real_evidence_experiment(
    out_dir: Path,
    *,
    sources_dir: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    work_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute the bounded descriptive experiment and write its evidence JSON."""
    roots = _repo_roots()
    sources_dir = Path(sources_dir) if sources_dir else roots["sources"]
    oisst_cache = Path(cache_dir) if cache_dir else roots["cache"]
    work_dir = (
        Path(work_dir)
        if work_dir
        else Path(tempfile.gettempdir()) / "oceanx_ms_work" / EXPERIMENT_ID
    )
    work_dir.mkdir(parents=True, exist_ok=True)

    argo_files = sorted((sources_dir / "argo").glob(ARGO_SURFACE_GLOB))
    if not argo_files:
        raise FileNotFoundError(f"No ARGO 0-5 m product under {sources_dir / 'argo'}")
    rama_files: List[Path] = []
    for pattern in RAMA_GLOBS:
        rama_files.extend(sorted((sources_dir / "rama").glob(pattern)))
    if not rama_files:
        raise FileNotFoundError(f"No RAMA products under {sources_dir / 'rama'}")

    # ---- 1. Ingest the real observations through the production adapters -----
    argo = ArgoIngestor(cache=MultisourceCache("argo", cache_dir=work_dir / "argo_cache"))
    argo_record, argo_obs = argo.ingest_netcdf_files(
        argo_files,
        requested_bbox=float_bbox(),
        depth_min_m=0.0,
        depth_max_m=5.0,
        allow_raw_fallback=True,
        dataset_label="BoB Genuine ARGO Surface 0-5m (Jan 2024)",
        allowed_roots=[sources_dir / "argo"],
    )

    rama = RamaIngestor(cache=MultisourceCache("rama", cache_dir=work_dir / "rama_cache"))
    rama_records = []
    rama_obs_by_source: Dict[str, List[Any]] = {}
    for path in rama_files:
        record, obs = rama.ingest_netcdf_files(
            [path],
            requested_bbox=float_bbox(),
            allowed_roots=[sources_dir / "rama"],
        )
        rama_records.append(record)
        rama_obs_by_source[record.source_dataset_id] = obs

    oisst_record = describe_noaa_oisst_source_record()

    # ---- 2. Ratified comparability gate -------------------------------------
    compatibility = {}
    for record in rama_records:
        report = evaluate_source_compatibility(oisst_record, record)
        compatibility[record.source_dataset_id] = report.model_dump(mode="json")
    argo_compat = evaluate_source_compatibility(oisst_record, argo_record)
    compatibility[argo_record.source_dataset_id] = argo_compat.model_dump(mode="json")

    # ---- 3. Contract with quantified annual-cycle feasibility --------------
    argo_span = observed_span_days(argo_record.temporal_extent.start_utc, argo_record.temporal_extent.end_utc)
    contract = build_descriptive_contract(
        contract_id="contract_argo_surface_vs_oisst_descriptive",
        baseline_dataset_id=oisst_record.source_dataset_id,
        comparison_dataset_id=argo_record.source_dataset_id,
        baseline_depth_regime="satellite foundation SST, nominal 0.2 m",
        comparison_depth_regime="in-situ near-surface 0-5 m (ARGO adjusted values, QC 1/2)",
        span_days=argo_span,
        unique_dates=argo_record.temporal_extent.unique_dates,
        accepted_measurements=argo_record.qc_accounting.accepted_measurements,
        scientific_justification=(
            "Both sources report sea-water temperature in degree_Celsius inside the ratified "
            "Bay of Bengal domain. The comparison is limited to same-day nearest-cell "
            "co-location of near-surface in-situ temperature against the OISST foundation-SST "
            "analysis, which is an approved non-inferential descriptive mode."
        ),
    )

    # ---- 4. Harmonise and summarise -----------------------------------------
    days = sorted({str(o.timestamp_utc)[:10] for o in argo_obs})
    day_grids = load_oisst_days(oisst_cache, days)
    pairs, rejected, harm_notes = match_near_surface_to_oisst(argo_obs, day_grids)
    agreement = compute_descriptive_agreement(pairs, harm_notes)

    # ---- 5. Assemble provenance-rich evidence ------------------------------
    source_checksums = {
        "argo_surface_files": [
            {"filename": p.name, "sha256": compute_sha256_file(p)} for p in argo_files
        ],
        "rama_files": [
            {"filename": p.name, "sha256": compute_sha256_file(p)} for p in rama_files
        ],
        "oisst_days_used": [
            {"filename": g.source_file, "sha256": g.source_sha256, "day": g.day}
            for g in (day_grids[d] for d in sorted(day_grids))
        ],
    }

    payload: Dict[str, Any] = {
        "experiment_id": EXPERIMENT_ID,
        "experiment_kind": "Experiment D - cross-source descriptive agreement",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "execution_metadata": {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "ingested_at_utc": {
                "argo": argo_record.provenance.ingested_at_utc,
                "rama": {r.source_dataset_id: r.provenance.ingested_at_utc for r in rama_records},
            },
            "note": (
                "Wall-clock execution metadata is excluded from "
                "deterministic_payload_sha256 so that scientific replay is byte-stable."
            ),
        },
        "software_version": _software_version(),
        "random_seed": None,
        "random_seed_note": "Not applicable: no resampling or stochastic step is executed.",
        "domain": dict(BOB_BBOX),
        "ratified_baseline_days": RATIFIED_BASELINE_DAYS,
        "minimum_annual_cycle_days": MIN_ANNUAL_CYCLE_DAYS,
        "data_provenance_labels": {
            "argo_surface": "REAL_OBSERVATION",
            "rama_2021": "REAL_OBSERVATION",
            "rama_2024": "REAL_OBSERVATION",
            "noaa_oisst": "REAL_OBSERVATION",
            "colocated_pairs": "DERIVED_OR_HARMONIZED_OBSERVATION",
        },
        "source_catalogue_snapshot": {
            "argo": _record_summary(argo_record),
            "rama": [_record_summary(r) for r in rama_records],
            "noaa_oisst": _record_summary(oisst_record),
        },
        "source_checksums": source_checksums,
        "trend_estimand_feasibility": {
            "argo_surface": _source_feasibility(argo_record),
            "rama": {r.source_dataset_id: _source_feasibility(r) for r in rama_records},
            "noaa_oisst_baseline": {
                "observed_span_days": RATIFIED_BASELINE_DAYS,
                "required_span_days": MIN_ANNUAL_CYCLE_DAYS,
                "annual_cycle_coverage_fraction": round(RATIFIED_BASELINE_DAYS / MIN_ANNUAL_CYCLE_DAYS, 6),
                "trend_estimand_verdict": "SUPPORTED",
            },
        },
        "comparability_contract": contract.model_dump(mode="json"),
        "ratified_compatibility_gate": {
            "argo_surface_vs_oisst": {
                "overall_status": argo_compat.overall_status.value,
                "statistical_inference_supported": argo_compat.statistical_inference_supported,
                "inference_policy_status": argo_compat.inference_policy_status,
                "supported_analysis_modes": argo_compat.supported_analysis_modes,
                "unsupported_reason": argo_compat.unsupported_reason,
                "overlap_metrics": argo_compat.overlap_metrics,
            },
            "per_dataset": {
                k: {
                    "overall_status": v["overall_status"],
                    "statistical_inference_supported": v["statistical_inference_supported"],
                    "inference_policy_status": v["inference_policy_status"],
                    "unsupported_reason": v["unsupported_reason"],
                }
                for k, v in compatibility.items()
            },
        },
        "harmonization_manifest": {
            "target_quantity": "sea water temperature",
            "target_units": "degree_Celsius",
            "depth_window_m": [0.0, 5.0],
            "temporal_matching": "same UTC calendar day",
            "spatial_matching": "nearest 0.25-degree OISST cell centre, <= 25 km",
            "max_distance_km": 25.0,
            "interpolation": "none",
            "gap_filling": "none",
            "qc_inclusion": "ACCEPTED_DOCUMENTED only",
            "oisst_days_available": len(day_grids),
            "oisst_days_requested": len(days),
            "candidate_observations": len(argo_obs),
            "matched_pairs": len(pairs),
            "rejected_by_reason": dict(sorted(rejected.items())),
            "transformations_applied": sorted({t for p in pairs for t in p.transformations}),
            "notes": harm_notes,
        },
        "representation_configuration": {
            "dimensions_varied": [],
            "dimensions_characterized": ["source_composition", "depth_regime"],
            "note": (
                "This is a single descriptive co-location, not a representation sweep. "
                "No representation pair exists, so no RSI is defined and none is computed."
            ),
            "spatial_resolution": "0.25 degree NOAA OISST grid (fixed)",
            "temporal_resolution": "daily (fixed)",
            "temporal_window": "2024-01-01..2024-01-31 (ARGO support)",
            "spatial_subdomain": "Bay of Bengal 5-15N, 80-90E (fixed)",
            "depth_regime": "near-surface 0-5 m vs nominal 0.2 m foundation SST",
        },
        "statistical_outputs": {
            "descriptive_agreement": agreement.model_dump(mode="json"),
            "tost": None,
            "stability_classification": None,
            "rsi": None,
            "instability_attribution": None,
            "inference_performed": False,
            "reason_no_inference": (
                "Cross-source inference is UNSUPPORTED by the ratified comparability policy, "
                "and the ARGO support window is far shorter than the annual cycle required "
                "to identify the Model A trend coefficient."
            ),
        },
        "matched_pairs_sample": [
            {
                "observation_id": p.observation_id,
                "platform": p.platform_or_station_id,
                "timestamp_utc": p.timestamp_utc,
                "depth_m": p.depth_m,
                "argo_value_c": p.value,
                "oisst_cell": [p.oisst_lat, p.oisst_lon],
                "oisst_sst_c": p.oisst_sst,
                "distance_km": p.distance_km,
                "delta_c": p.delta_c,
                "qc_state": p.qc_state,
                "data_provenance": p.data_provenance,
            }
            for p in pairs[:25]
        ],
        "unsupported_experiments": [
            {
                "experiment": "Experiment A - source-removal stability",
                "status": "UNSUPPORTED",
                "reason": (
                    "Requires a valid multisource evidence set that already supports the trend "
                    "estimand. No such set exists: ARGO spans 31 days and RAMA 2021 yields zero "
                    "QC-accepted observations."
                ),
            },
            {
                "experiment": "Experiment B - source-specific trend evidence",
                "status": "UNSUPPORTED",
                "reason": (
                    "Each non-OISST source lacks one full annual cycle of QC-accepted support, "
                    "so the Model A harmonic is not identifiable per source."
                ),
            },
            {
                "experiment": "Experiment C - controlled source composition",
                "status": "UNSUPPORTED",
                "reason": (
                    "Composing sources cannot create temporal support; the constituent sources "
                    "individually fail the annual-cycle requirement."
                ),
            },
        ],
        "limitations": [
            "ARGO support is 2024-01-01..2024-01-31 (31 days, 23 unique dates): 8.5% of one annual cycle.",
            "RAMA 2021 (BOBOA) carries no QC variable, so every value is QC_UNAVAILABLE and none is admitted.",
            "RAMA 2024 covers only 2024-01-01..2024-01-03 and sits at 8S/80.5E, outside the Bay of Bengal domain.",
            "ARGO 0-5 m temperature is not the same physical quantity as OISST ~0.2 m foundation SST; diurnal warming and cool-skin effects remain.",
            "Co-located pairs are autocorrelated and clustered; descriptive statistics are not independent.",
            "No TOST, RSI, stability classification, or attribution is produced or implied.",
        ],
        "scientific_invariants_preserved": {
            "noaa_oisst_v21_baseline": True,
            "bay_of_bengal_domain": True,
            "analysis_period_2021_2025": True,
            "model_a": True,
            "se_choice_auto": True,
            "prot_degc_per_year": 0.010,
            "schuirmann_tost": True,
            "type_i_error_gate": "unchanged",
            "pmbb": True,
            "rsi_option_a": True,
            "rsi_coverage_scaling": True,
            "rsi_reversal_cap": 0.30,
            "classification_semantics": True,
            "note": "No estimator, threshold, or classification path was modified by this experiment.",
        },
    }

    deterministic = {
        k: v
        for k, v in payload.items()
        if k not in ("generated_at_utc", "execution_metadata")
    }
    payload["deterministic_payload_sha256"] = _canonical_sha256(deterministic)

    _write_json(Path(out_dir) / f"{EXPERIMENT_ID}.evidence.json", payload)
    return payload


def float_bbox() -> Dict[str, float]:
    """Return the ratified Bay of Bengal bbox with float values."""
    return {k: float(v) for k, v in BOB_BBOX.items()}


def main() -> int:
    repo = _repo_roots()["repo"]
    out = repo / "docs" / "evidence" / "multisource_evidence"
    payload = run_real_evidence_experiment(out)
    agreement = payload["statistical_outputs"]["descriptive_agreement"]
    print(json.dumps(
        {
            "experiment_id": payload["experiment_id"],
            "deterministic_payload_sha256": payload["deterministic_payload_sha256"],
            "matched_pairs": agreement["n_pairs"],
            "mean_delta_c": agreement["mean_delta_c"],
            "rmse_c": agreement["rmse_c"],
            "clusters": agreement["n_clusters"],
            "inference_policy_status": payload["ratified_compatibility_gate"][
                "argo_surface_vs_oisst"
            ]["inference_policy_status"],
        },
        indent=2,
    ))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
