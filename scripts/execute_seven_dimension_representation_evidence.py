#!/usr/bin/env python3
"""Execute and persist the deterministic seven-dimension representation evidence package.

This script runs the genuine observational experiments for OceanX's seven canonical
representation dimensions and writes a byte-stable evidence package:

- NOAA OISST v2.1 5-year baseline (2021-01-01..2025-12-31): fully executable
  representation sweep across five dimensions (spatial resolution, temporal
  resolution, sampling density, temporal window/season, spatial subdomain).
- Genuine ARGO/RAMA in-situ ingestion, QC, pressure->depth conversion, explicit
  vertical bins, and descriptive depth slicing for depth_regime.
- Genuine source-composition validation, leave-one-source-out generation,
  compatibility reporting, and the bounded descriptive ARGO-OISST colocation
  experiment for source_composition.

Statistical trend/TOST/stability inference for depth_regime and source_composition
is honestly recorded as blocked/unsupported. No synthetic observations, no depth
fabrication from OISST, no silent imputation, and no relaxed thresholds are used.

Determinism contract: JSON files are UTF-8, LF, sorted keys, no non-finite floats
(serialized as null), repository-relative POSIX paths, and no wall-clock or random
fields (see EXCLUDED_WALL_CLOCK_KEYS). Genuine observation timestamps are preserved.
"""

from __future__ import annotations

import platform

# Local host workaround only: on this Windows authoring host, stdlib platform's
# `cmd /c ver` probe can hang during pandas/xarray import discovery. The shim is
# applied before pandas/oceanx imports and does not alter scientific computation.
platform._syscmd_ver = lambda *a, **k: ("", "", "")  # type: ignore[attr-defined]
platform.win32_ver = lambda *a, **k: ("10", "", "", "")  # type: ignore[attr-defined]

import argparse
import hashlib
import importlib.metadata
import json
import math
import sys
import tempfile
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import xarray as xr

from oceanx._version import __version__ as OCEANX_VERSION
from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
    compute_multidimensional_attribution,
)
from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.calibration import METHOD_STATUS_CALIBRATION_NOT_ACCEPTED
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
from oceanx.oceanx_engine.config.settings import OceanXSettings
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
    TemporalWindowSpec,
)
from oceanx.oceanx_engine.evidence.validator import (
    ScientificEvidenceValidator,
    ValidationOutcome,
)
from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceCache
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.multisource.contract import (
    MIN_ANNUAL_CYCLE_DAYS,
    assess_trend_estimand_feasibility,
    observed_span_days,
)
from oceanx.oceanx_engine.multisource.experiment import (
    EXPERIMENT_ID,
    run_real_evidence_experiment,
)
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.runner import derive_deterministic_seed
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from oceanx.oceanx_engine.representation.depth import DEFAULT_DEPTH_BINS, summarize_vertical_bins
from oceanx.oceanx_engine.representation.dimensions import (
    RepresentationDimension,
    capability_report,
)
from oceanx.oceanx_engine.representation.generators.base import (
    compute_gridded_coverage_snapshot,
)
from oceanx.oceanx_engine.representation.generators.composition import SourceCompositionGenerator
from oceanx.oceanx_engine.representation.generators.depth import DepthRepresentationGenerator
from oceanx.oceanx_engine.representation.generators.protocol import (
    materialize_gridded_configuration,
)
from oceanx.oceanx_engine.representation.temporal_selection import (
    MIN_OBSERVATIONAL_SPAN_DAYS,
    build_paired_support_summary,
    sampling_identity,
)

PACKAGE_SCHEMA_VERSION = "1.0.0"
PACKAGE_ID = "seven_dimension_representation_evidence_v1"
REPO_BASE_COMMIT = "a7328db1da4cfaa78dfc37b3f7204a4bda5da9b5"
EXPECTED_OISST_SUBSET_SHA256 = (
    "92dc35b3c0a96d75509c0ac6534a347d9a69c3bb7c78974992d68fab23e1e673"
)
EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256 = (
    "0196203173e3e5a4e189137a1ebfc1c1d5ee13439f4cea3423b7e743617a5d2c"
)
# Payload committed under docs/evidence/multisource_evidence/. It predates the
# ARGO pressure-QC note; everything else must still be identical.
COMMITTED_MULTISOURCE_PAYLOAD_SHA256 = (
    "c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3"
)

DOMAIN_BBOX = {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
STUDY_START = "2021-01-01"
STUDY_END = "2025-12-31"
STUDY_DAYS = 1826
GLOBAL_SEED = 42

EXCLUDED_WALL_CLOCK_KEYS = frozenset(
    {
        "validated_at_utc",
        "evaluated_at_utc",
        "ingested_at_utc",
        "generated_at_utc",
        "execution_metadata",
        "assembly_timestamp",
        "cached_at_utc",
        "updated_at_utc",
        "created_at",
        "validation_id",
    }
)

PROT_THRESHOLD = 0.010
BOOTSTRAP_REPLICATIONS = 200
SEASONAL_DIAGNOSTIC_BOOTSTRAPS = 4999
SEASONAL_DIAGNOSTIC_SEED = 42

EXPECTED_CONFIG_IDS = {
    "baseline": "evcfg_89d9be73e9ffeba4",
    "ALT_SPATIAL_0P50": "evcfg_47651c9bfbf6084c",
    "ALT_SPATIAL_1P00": "evcfg_e3420f73ec8e7dc8",
    "ALT_TEMPORAL_WEEKLY": "evcfg_a909b5637a8bfae5",
    "ALT_TEMPORAL_MONTHLY": "evcfg_f8f868808304c89c",
    "ALT_SAMPLING_0P50": "evcfg_40ba45bbb145447b",
    "ALT_SUBDOMAIN_6N14N_82E88E": "evcfg_50d6c10f9d60beb2",
    "ALT_WINDOW_JJAS": "evcfg_60382b6da34338a1",
    "ALT_WINDOW_2022_2023": "evcfg_6e0be980e30a145b",
    "PROBE_WINDOW_2022": "evcfg_61641956e6eaea54",
    "PROBE_SPATIAL_0P75": "evcfg_b3b373573c816180",
    "PROBE_SEASON_INT_7": "evcfg_b4df921f42339ec6",
    "PROBE_SEASON_STR_7": "evcfg_a338ec9b5842b2fa",
    "PROBE_DEPTH_50_100": "evcfg_ea6f7dbb01e7aca8",
}

EXPECTED_DEPTH_SLICE_IDS = {
    "BIN_0_5": "evcfg_64f3d34eebd31cb8",
    "BIN_5_20": "evcfg_340fbf7f49ac4e3c",
    "BIN_20_50": "evcfg_c274df6a2ef513bb",
    "BIN_50_100": "evcfg_d28dbaae9916a436",
    "BIN_100_200": "evcfg_774881746c1f9fcb",
    "BIN_200_500": "evcfg_f97ae362aef5d203",
    "BIN_500_2000": "evcfg_a656c24b1efae363",
}

EXPECTED_SOURCE_CONFIG_IDS = {
    "argo_individual": "evcfg_06e7ac0e84b39f6c",
    "rama_2021_individual": "evcfg_d9a59ce5cba0d418",
    "rama_2024_individual": "evcfg_1846cc704fe321ed",
    "oisst_argo_descriptive": "evcfg_831d173ae30b1ee1",
    "oisst_argo_fusion": "evcfg_5b3eb7424a48ba09",
    "all_sources_descriptive": "evcfg_360dc024435ed6b7",
    "oisst_argo_rama2021": "evcfg_69db21fb79e56ba9",
    "oisst_argo_rama2024": "evcfg_97210ae4a8464d5e",
    "loo_exclude_oisst": "evcfg_d55f68d4dd78de1b",
    "loo_exclude_argo": "evcfg_3331646260ba8015",
}

LINEAGE_TRANSFORMATION = {
    "spatial_resolution": "coarsen_spatial_representation",
    "temporal_resolution": "aggregate_temporal_resolution",
    "sampling_density": "apply_sampling_density",
    "spatial_subdomain": "slice_spatial_subdomain",
    "temporal_window": "filter_seasonal_and_windows",
}


# ---------------------------------------------------------------------------
# Deterministic serialization helpers
# ---------------------------------------------------------------------------

def sanitize(obj: Any) -> Any:
    """Recursively convert to deterministic JSON-safe values.

    Drops excluded wall-clock/random keys, converts enums/numpy/pydantic models,
    converts non-finite floats to JSON null, and never mutates genuine observation
    timestamps (``timestamp_utc`` is not in the exclusion set for observation
    records; provenance timestamps are stripped explicitly at projection time).
    """
    if obj is None or isinstance(obj, (str, int, bool)):
        return obj
    if isinstance(obj, Enum):
        return sanitize(obj.value)
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, np.ndarray):
        return [sanitize(item) for item in obj.tolist()]
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, Mapping):
        out: Dict[str, Any] = {}
        for key, value in obj.items():
            key_str = str(key)
            if key_str in EXCLUDED_WALL_CLOCK_KEYS:
                continue
            out[key_str] = sanitize(value)
        return out
    if isinstance(obj, (list, tuple, set)):
        return [sanitize(item) for item in obj]
    if hasattr(obj, "model_dump"):
        return sanitize(obj.model_dump(mode="json"))
    return str(obj)


def package_canonical_sha256(payload: Any) -> str:
    """Canonical digest used for package integrity/bundle references."""
    encoded = json.dumps(
        sanitize(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def experiment_canonical_sha256(payload: Any) -> str:
    """Mirror of oceanx.oceanx_engine.multisource.experiment._canonical_sha256."""
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def write_json_file(path: Path, payload: Any) -> None:
    text = json.dumps(
        sanitize(payload),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    ) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def write_text_file(path: Path, text: str) -> None:
    if not text.endswith("\n"):
        text += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_keys_recursive(obj: Any, keys: Sequence[str]) -> Any:
    key_set = set(keys)
    if isinstance(obj, Mapping):
        return {
            str(k): strip_keys_recursive(v, keys)
            for k, v in obj.items()
            if str(k) not in key_set
        }
    if isinstance(obj, list):
        return [strip_keys_recursive(v, keys) for v in obj]
    return obj


def manifest_digest(path: Path, excluded_keys: Sequence[str]) -> Dict[str, Any]:
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    projection = strip_keys_recursive(data, excluded_keys)
    return {
        "path": path.resolve().relative_to(ROOT).as_posix(),
        "actual_sha256": sha256_bytes(raw),
        "deterministic_projection_excluded_keys": sorted(excluded_keys),
        "deterministic_projection_sha256": package_canonical_sha256(projection),
        "entry_count": (
            len(data["files"])
            if isinstance(data, Mapping) and isinstance(data.get("files"), Mapping)
            else len(data)
        ),
    }


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def make_baseline_config(start_date: str = STUDY_START, end_date: str = STUDY_END) -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        name="BoB Baseline 0.25° Daily",
        research_question="Does BoB warming persist across representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box=dict(DOMAIN_BBOX),
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start_date,
                end_date=end_date,
                aggregation="daily",
                sampling_frequency="daily",
            ),
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SATELLITE_SURFACE,
                surface_only=True,
                min_depth_m=0.2,
                max_depth_m=0.2,
                vertical_layers=["SURFACE_0_2M"],
            ),
            sampling=SamplingRepresentationSpec(
                mode="full", sampling_density=1.0, sampling_strategy="full"
            ),
        ),
        composition=SourceCompositionSpec(),
    )


def reissue_config(cfg: EvidenceConfigSpec) -> EvidenceConfigSpec:
    data = cfg.model_dump(mode="json")
    data["config_id"] = None
    return EvidenceConfigSpec.model_validate(data)


def config_projection(cfg: EvidenceConfigSpec) -> Dict[str, Any]:
    data = cfg.model_dump(mode="json")
    data["config_hash"] = cfg.config_hash()
    data["representation_hash"] = cfg.representation_hash()
    data["composition_hash"] = cfg.composition_hash()
    return sanitize(data)


def validation_projection(result: Any) -> Dict[str, Any]:
    return sanitize(result.model_dump(mode="json"))


def provenance_projection(prov: Any) -> Dict[str, Any]:
    data = prov.model_dump(mode="json")
    # TransformationProvenanceRecord.timestamp_utc is wall-clock execution time.
    data.pop("timestamp_utc", None)
    return sanitize(data)


def make_spatial_config(base: EvidenceConfigSpec, res: float) -> EvidenceConfigSpec:
    sp = base.representation.spatial.model_copy(
        update={
            "grid_resolution_deg": res,
            "spatial_aggregation": "coarsen_conservative",
        }
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "spatial_resolution",
            "representation": base.representation.model_copy(update={"spatial": sp}),
        }
    )
    return reissue_config(cfg)


def make_temporal_cadence_config(base: EvidenceConfigSpec, cadence: str) -> EvidenceConfigSpec:
    tm = base.representation.temporal.model_copy(
        update={"aggregation": cadence, "sampling_frequency": cadence}
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "temporal_resolution",
            "representation": base.representation.model_copy(update={"temporal": tm}),
        }
    )
    return reissue_config(cfg)


def make_sampling_config(base: EvidenceConfigSpec) -> EvidenceConfigSpec:
    sm = base.representation.sampling.model_copy(
        update={
            "mode": "controlled_subsample",
            "sampling_density": 0.5,
            "sampling_strategy": "stratified_observation",
            "sampling_seed": GLOBAL_SEED,
        }
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "sampling_density",
            "representation": base.representation.model_copy(update={"sampling": sm}),
        }
    )
    return reissue_config(cfg)


def make_subdomain_config(base: EvidenceConfigSpec) -> EvidenceConfigSpec:
    sp = base.representation.spatial.model_copy(
        update={
            "bounding_box": {
                "lat_min": 6.0,
                "lat_max": 14.0,
                "lon_min": 82.0,
                "lon_max": 88.0,
            }
        }
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "spatial_subdomain",
            "representation": base.representation.model_copy(update={"spatial": sp}),
        }
    )
    return reissue_config(cfg)


def make_jjas_config(base: EvidenceConfigSpec) -> EvidenceConfigSpec:
    tm = base.representation.temporal.model_copy(
        update={"seasonal_selections": ["JJAS"]}
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "temporal_window",
            "representation": base.representation.model_copy(update={"temporal": tm}),
        }
    )
    return reissue_config(cfg)


def make_window_config(
    base: EvidenceConfigSpec, label: str, start_date: str, end_date: str
) -> EvidenceConfigSpec:
    tm = base.representation.temporal.model_copy(
        update={
            "temporal_windows": [
                TemporalWindowSpec(label=label, start_date=start_date, end_date=end_date)
            ]
        }
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "temporal_window",
            "representation": base.representation.model_copy(update={"temporal": tm}),
        }
    )
    return reissue_config(cfg)


def make_season_probe_config(base: EvidenceConfigSpec, season_value: Any) -> EvidenceConfigSpec:
    tm = base.representation.temporal.model_copy(
        update={"seasonal_selections": [season_value]}
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "temporal_window",
            "representation": base.representation.model_copy(update={"temporal": tm}),
        }
    )
    return reissue_config(cfg)


def make_depth_probe_config(base: EvidenceConfigSpec) -> EvidenceConfigSpec:
    dp = DepthRepresentationSpec(
        depth_scope=DepthScope.SUBSURFACE,
        surface_only=False,
        min_depth_m=50.0,
        max_depth_m=100.0,
        vertical_layers=["BIN_50_100"],
        require_depth_compatibility=True,
    )
    cfg = base.model_copy(
        update={
            "config_id": None,
            "dimension_role": "depth_layer",
            "representation": base.representation.model_copy(update={"depth": dp}),
        }
    )
    return reissue_config(cfg)


# ---------------------------------------------------------------------------
# Analysis helpers
# ---------------------------------------------------------------------------

def analysis_spec_dict() -> Dict[str, Any]:
    spec = AnalysisSpecification()
    return sanitize(spec.model_dump(mode="json"))


def require_identifiable_trend(
    rep_id: str,
    regional_da: xr.DataArray,
    times_pd: pd.DatetimeIndex,
    hac: Any,
    cadence: str,
) -> Dict[str, Any]:
    """Apply the gate the production paths apply before a trend may be reported.

    This script calls the analysis functions directly, so it must repeat the gate
    itself. Limits are the ones in ``ExperimentRunner``, including the one-step
    allowance for weekly and monthly series. The plausibility bounds are checked
    on the regional fit because no pixel maps are fitted here.
    """
    spec = AnalysisSpecification()
    margin = {"weekly": 7.0, "monthly": 31.0}.get(cadence, 0.0)
    required_span = MIN_OBSERVATIONAL_SPAN_DAYS - margin
    t_years = (times_pd - times_pd[0]).total_seconds() / (365.25 * 86400.0)
    diagnostic = HarmonicRegression(
        min_observations=spec.min_observations
    ).validate_scientific_identifiability(
        t=t_years.to_numpy(dtype=np.float64),
        y=regional_da.values.astype(np.float64),
        result={"trend": float(hac.trend), "amplitude": float(hac.amplitude)},
        min_temporal_span_days=required_span,
        max_condition_number=float(spec.max_condition_number),
        max_plausible_trend=float(spec.max_plausible_trend),
        max_plausible_amplitude=float(spec.max_plausible_amplitude),
    )
    if not diagnostic["is_valid"]:
        raise RuntimeError(
            f"{rep_id} fails the production identifiability gate: "
            + "; ".join(diagnostic["failure_reasons"])
        )
    return {**diagnostic, "required_span_days": required_span}


def run_series_analysis(
    rep_id: str,
    ds: xr.Dataset,
    cadence: str,
) -> Tuple[xr.DataArray, pd.DatetimeIndex, Dict[str, Any]]:
    regional_da, regional_diag, regional_summary = compute_regional_sst_series(ds)
    times_pd = pd.to_datetime(regional_da["time"].values)
    hac = fit_harmonic_regression_with_hac(
        time_series=regional_da,
        cadence=cadence,
        rep_id=rep_id,
        min_amplitude=0.05,
        min_observations=30,
    )
    identifiability = require_identifiable_trend(rep_id, regional_da, times_pd, hac, cadence)
    rep_seed = derive_deterministic_seed(GLOBAL_SEED, rep_id)
    bootstrap = run_moving_block_bootstrap(
        time_series=regional_da.values,
        timestamps=times_pd,
        rep_id=rep_id,
        n_replications=BOOTSTRAP_REPLICATIONS,
        random_seed=rep_seed,
        min_observations=30,
        model_specification="model_a",
        evaluate_seasonal_diagnostic=True,
        seasonal_diagnostic_alpha=0.01,
        min_semiannual_amplitude=0.05,
        max_autocorrelation_phi=0.80,
        seasonal_diagnostic_method="sieve_bootstrap",
        seasonal_diagnostic_bootstraps=SEASONAL_DIAGNOSTIC_BOOTSTRAPS,
        seasonal_diagnostic_seed=SEASONAL_DIAGNOSTIC_SEED,
    )
    scalar_diag = {
        str(k): sanitize(v)
        for k, v in regional_diag.items()
        if isinstance(v, (str, int, float, bool, type(None)))
        and not isinstance(v, (list, dict, tuple))
    }
    block = {
        "representation_id": rep_id,
        "series_summary": {
            "n_timesteps": int(len(times_pd)),
            "first_timestamp": str(times_pd[0].strftime("%Y-%m-%d")),
            "last_timestamp": str(times_pd[-1].strftime("%Y-%m-%d")),
        },
        "regional_summary": sanitize(regional_summary.model_dump(mode="json")),
        "regional_diagnostics_scalars": scalar_diag,
        "identifiability_gate": sanitize(identifiability),
        "hac": sanitize(hac.model_dump(mode="json")),
        "bootstrap": sanitize(bootstrap.model_dump(mode="json")),
        "bootstrap_seed": rep_seed,
    }
    return regional_da, times_pd, block


def dataset_attr_summary(ds: xr.Dataset) -> Dict[str, Any]:
    keys = (
        "representation_id",
        "dimension_role",
        "temporal_resolution",
        "spatial_res_deg",
        "is_synthetic",
        "data_source",
        "source_cache_subset_sha256",
        "study_period_days",
    )
    attrs = {
        k: sanitize(ds.attrs.get(k))
        for k in keys
        if k in ds.attrs and k != "assembly_timestamp"
    }
    attrs["sizes"] = {str(k): int(v) for k, v in ds.sizes.items() if k != "zlev"}
    return attrs


def source_record_projection(record: Any) -> Dict[str, Any]:
    # sanitize removes provenance.ingested_at_utc while preserving genuine
    # observation timestamps in profile/station summaries.
    return sanitize(record.model_dump(mode="json"))


def source_record_brief(record: Any, n_obs: int) -> Dict[str, Any]:
    return sanitize(
        {
            "source_dataset_id": record.source_dataset_id,
            "source_system": record.source_system.value,
            "dataset_label": record.dataset_label,
            "observation_geometry": record.observation_geometry.value,
            "depth_range": record.depth_range.model_dump(mode="json"),
            "spatial_extent": record.spatial_extent.model_dump(mode="json"),
            "temporal_extent": record.temporal_extent.model_dump(mode="json"),
            "qc_accounting": record.qc_accounting.model_dump(mode="json"),
            "profile_count": record.profile_count,
            "platform_or_station_count": record.platform_or_station_count,
            "vertical_bin_count": len(record.vertical_bins),
            "provenance": record.provenance.model_dump(mode="json"),
            "warnings": record.warnings,
            "accepted_observation_objects": n_obs,
        }
    )


def feasibility_projection(record: Any) -> Dict[str, Any]:
    span = observed_span_days(record.temporal_extent.start_utc, record.temporal_extent.end_utc)
    result = assess_trend_estimand_feasibility(
        span,
        int(record.qc_accounting.accepted_measurements),
        unique_dates=record.temporal_extent.unique_dates,
    )
    result["trend_estimand_verdict"] = result["trend_estimand_verdict"].value
    return sanitize(result)


def compatibility_projection(report: Any) -> Dict[str, Any]:
    return sanitize(report.model_dump(mode="json"))


class _PermissiveValidator:
    """Test-only validator stub used solely to reach materializer guard branches."""

    def validate(self, config: Any, **kwargs: Any) -> Any:
        return SimpleNamespace(
            is_executable=True,
            overall_outcome=ValidationOutcome.VALID,
            reasons=["permissive stub for guard probe"],
            primary_reason="permissive stub for guard probe",
        )


# ---------------------------------------------------------------------------
# Main execution
# ---------------------------------------------------------------------------

def execute_package(output_dir: Path) -> Dict[str, Any]:
    output_dir = output_dir.resolve()
    validator = ScientificEvidenceValidator()

    # ------------------------------------------------------------------
    # 1. Build and validate canonical configurations
    # ------------------------------------------------------------------
    base_config = make_baseline_config()
    assert base_config.config_id == EXPECTED_CONFIG_IDS["baseline"], base_config.config_id
    assert base_config.config_hash() == (
        "89d9be73e9ffeba4752504923fb901589b91e79ee8e4df14e0901d6f0eb79744"
    )

    base_ctx = DatasetCapabilityContext(
        available_bbox=dict(DOMAIN_BBOX),
        native_spatial_resolution_deg=0.25,
        native_temporal_cadence="daily",
        available_start_date=STUDY_START,
        available_end_date=STUDY_END,
        available_days=STUDY_DAYS,
        available_depth_scopes=[DepthScope.SATELLITE_SURFACE],
        is_synthetic=False,
        min_required_days_for_trend=365,
    )
    base_validation = validator.validate(base_config, context=base_ctx)
    assert base_validation.is_executable, base_validation.primary_reason

    alt_specs = [
        {
            "rep_id": "ALT_SPATIAL_0P50",
            "canonical_dimension": "spatial_resolution",
            "config": make_spatial_config(base_config, 0.50),
        },
        {
            "rep_id": "ALT_SPATIAL_1P00",
            "canonical_dimension": "spatial_resolution",
            "config": make_spatial_config(base_config, 1.00),
        },
        {
            "rep_id": "ALT_TEMPORAL_WEEKLY",
            "canonical_dimension": "temporal_resolution",
            "config": make_temporal_cadence_config(base_config, "weekly"),
        },
        {
            "rep_id": "ALT_TEMPORAL_MONTHLY",
            "canonical_dimension": "temporal_resolution",
            "config": make_temporal_cadence_config(base_config, "monthly"),
        },
        {
            "rep_id": "ALT_SAMPLING_0P50",
            "canonical_dimension": "sampling_density",
            "config": make_sampling_config(base_config),
        },
        {
            "rep_id": "ALT_SUBDOMAIN_6N14N_82E88E",
            "canonical_dimension": "spatial_subdomain",
            "config": make_subdomain_config(base_config),
        },
        {
            "rep_id": "ALT_WINDOW_JJAS",
            "canonical_dimension": "temporal_window",
            "config": make_jjas_config(base_config),
        },
        {
            "rep_id": "ALT_WINDOW_2022_2023",
            "canonical_dimension": "temporal_window",
            "config": make_window_config(
                base_config, "2022-2023", "2022-01-01", "2023-12-31"
            ),
        },
    ]
    for entry in alt_specs:
        expected_id = EXPECTED_CONFIG_IDS[entry["rep_id"]]
        assert entry["config"].config_id == expected_id, (
            entry["rep_id"],
            entry["config"].config_id,
            expected_id,
        )

    # Rejected / unsupported validation probes (retained in failure report)
    probe_specs = [
        {
            "probe_id": "PROBE_SPATIAL_0P75",
            "dimension": "spatial_resolution",
            "config": make_spatial_config(base_config, 0.75),
            "expected_outcome": "UNSUPPORTED",
        },
        {
            # An earlier version of this package reported a trend for this window.
            # One calendar year spans 364 days, below the 365.25-day rule, so it
            # is kept here as a refusal rather than dropped.
            "probe_id": "PROBE_WINDOW_2022",
            "dimension": "temporal_window",
            "config": make_window_config(base_config, "2022", "2022-01-01", "2022-12-31"),
            "expected_outcome": "INVALID",
        },
        {
            "probe_id": "PROBE_SEASON_INT_7",
            "dimension": "temporal_window",
            "config": make_season_probe_config(base_config, 7),
            "expected_outcome": "INVALID",
        },
        {
            "probe_id": "PROBE_SEASON_STR_7",
            "dimension": "temporal_window",
            "config": make_season_probe_config(base_config, "7"),
            "expected_outcome": "INVALID",
        },
        {
            "probe_id": "PROBE_DEPTH_50_100",
            "dimension": "depth_regime",
            "config": make_depth_probe_config(base_config),
            "expected_outcome": "UNSUPPORTED",
        },
    ]
    probe_results: List[Dict[str, Any]] = []
    for probe in probe_specs:
        cfg = probe["config"]
        assert cfg.config_id == EXPECTED_CONFIG_IDS[probe["probe_id"]], (
            probe["probe_id"],
            cfg.config_id,
        )
        res = validator.validate(cfg, baseline=base_config, context=base_ctx)
        assert res.overall_outcome.value == probe["expected_outcome"], (
            probe["probe_id"],
            res.overall_outcome.value,
            res.primary_reason,
        )
        probe_results.append(
            {
                "probe_id": probe["probe_id"],
                "dimension": probe["dimension"],
                "config": config_projection(cfg),
                "outcome": res.overall_outcome.value,
                "is_executable": bool(res.is_executable),
                "primary_reason": res.primary_reason,
                "validation": validation_projection(res),
            }
        )

    # ------------------------------------------------------------------
    # 2. Assemble genuine NOAA OISST v2.1 dataset and run baseline
    # ------------------------------------------------------------------
    settings = OceanXSettings(cache_dir=ROOT / "data" / "cache", allow_remote_downloads=False)
    ingestor = OISSTIngestor(config=settings)
    baseline_ds = assemble_multi_year_dataset(
        STUDY_START,
        STUDY_END,
        ingestor=ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    assert str(baseline_ds.attrs.get("source_cache_subset_sha256")) == EXPECTED_OISST_SUBSET_SHA256
    assert str(baseline_ds.attrs.get("is_synthetic", "0")).lower() in ("0", "false")
    baseline_ds.attrs["representation_id"] = "REP_0"
    baseline_ds.attrs["dimension_role"] = "baseline"

    baseline_non_imputation = bool(
        verify_no_zero_filling(
            baseline_ds["sst"],
            baseline_ds["geographic_ocean_mask"],
        )
    )
    assert baseline_non_imputation is True, "Baseline failed non-imputation verification"
    baseline_cov = compute_gridded_coverage_snapshot(baseline_ds)
    baseline_regional_da, baseline_times_pd, baseline_analysis = run_series_analysis(
        "REP_0", baseline_ds, "daily"
    )
    baseline_results = {
        "representation_id": "REP_0",
        "canonical_dimension": "baseline",
        "config": config_projection(base_config),
        "validation": validation_projection(base_validation),
        "dataset_attrs": dataset_attr_summary(baseline_ds),
        "coverage": sanitize(baseline_cov.model_dump(mode="json")),
        "non_imputation_verified": baseline_non_imputation,
        **baseline_analysis,
    }

    base_legacy = base_config.to_legacy_evidence_configuration(
        representation_id="REP_0",
        representation_name=base_config.name,
    )

    # ------------------------------------------------------------------
    # 3. Materialize, analyze, and compare accepted alternatives
    # ------------------------------------------------------------------
    representation_results: Dict[str, Any] = {}
    comparison_results: Dict[str, Any] = {}
    rep_datasets: Dict[str, xr.Dataset] = {"REP_0": baseline_ds}
    rep_series: Dict[str, Tuple[xr.DataArray, pd.DatetimeIndex]] = {
        "REP_0": (baseline_regional_da, baseline_times_pd)
    }
    stability_models: Dict[str, Any] = {}
    dimension_by_rep: Dict[str, str] = {}
    alt_legacy_map: Dict[str, Any] = {}

    for entry in alt_specs:
        rep_id = entry["rep_id"]
        cfg = entry["config"]
        dim = entry["canonical_dimension"]
        val_res = validator.validate(cfg, baseline=base_config, context=base_ctx)
        assert val_res.is_executable, (rep_id, val_res.primary_reason)

        materialized = materialize_gridded_configuration(
            baseline_ds,
            base_config,
            cfg,
            validator=validator,
            context=base_ctx,
        )
        rep_ds = materialized.dataset
        rep_ds.attrs["representation_id"] = rep_id
        rep_ds.attrs["dimension_role"] = dim
        non_imputation = bool(
            verify_no_zero_filling(rep_ds["sst"], rep_ds["geographic_ocean_mask"])
        )
        assert non_imputation is True, f"{rep_id} failed non-imputation verification"
        cov = compute_gridded_coverage_snapshot(rep_ds)
        regional_da, times_pd, analysis_block = run_series_analysis(
            rep_id, rep_ds, str(cfg.representation.temporal.aggregation)
        )
        rep_datasets[rep_id] = rep_ds
        rep_series[rep_id] = (regional_da, times_pd)

        representation_results[rep_id] = {
            "representation_id": rep_id,
            "canonical_dimension": dim,
            "config": config_projection(cfg),
            "validation": validation_projection(val_res),
            "transformation": {
                "provenance": provenance_projection(materialized.provenance),
                "summary": sanitize(materialized.summary),
            },
            "dataset_attrs": dataset_attr_summary(rep_ds),
            "coverage": sanitize(cov.model_dump(mode="json")),
            "non_imputation_verified": non_imputation,
            **analysis_block,
        }

        # Paired inference, stability classification, attribution
        comp_id = f"REP_0_vs_{rep_id}"
        paired_seed = derive_deterministic_seed(GLOBAL_SEED, comp_id)
        paired = compute_paired_trend_inference(
            series_baseline=baseline_regional_da.values,
            timestamps_baseline=baseline_times_pd,
            series_alternative=regional_da.values,
            timestamps_alternative=times_pd,
            baseline_id="REP_0",
            alternative_id=rep_id,
            n_replications=BOOTSTRAP_REPLICATIONS,
            random_seed=paired_seed,
            min_observations=30,
        )
        ov_start = max(baseline_times_pd[0], times_pd[0])
        ov_end = min(baseline_times_pd[-1], times_pd[-1])
        overlap_days = int((ov_end - ov_start).days + 1) if ov_end >= ov_start else 0
        alt_legacy = cfg.to_legacy_evidence_configuration(
            representation_id=rep_id,
            representation_name=cfg.name,
        )
        alt_legacy_map[rep_id] = alt_legacy
        lineage_info = {
            "parent_representation_id": "REP_0",
            "transformation": LINEAGE_TRANSFORMATION[dim],
            "is_deterministic": True,
        }
        stability = classify_finding_stability(
            paired_result=paired,
            prot_threshold=PROT_THRESHOLD,
            base_evidence_cfg=base_legacy,
            alt_evidence_cfg=alt_legacy,
            changed_dimension=dim,
            calendar_overlap_days=overlap_days,
            lineage_provenance=lineage_info,
            is_lineage_verified=True,
        )
        attribution = attribute_representation_effect(
            stability_result=stability,
            changed_dimension=dim,
            evidence_cfg=alt_legacy,
        )
        stability_models[rep_id] = stability
        dimension_by_rep[rep_id] = dim

        base_rep, alt_rep = base_config.representation, cfg.representation
        support_summary = build_paired_support_summary(
            baseline_times_pd,
            times_pd,
            is_same_cadence=base_rep.temporal.aggregation == alt_rep.temporal.aggregation,
            is_same_sampling=sampling_identity(base_rep.sampling)
            == sampling_identity(alt_rep.sampling),
            is_same_domain=base_rep.spatial.bounding_box == alt_rep.spatial.bounding_box,
            is_nested_subdomain=dim == "spatial_subdomain",
            effective_paired_sample_size=paired.effective_paired_sample_size,
            se_method=stability.uncertainty_method_selected,
        )
        comparison_results[comp_id] = {
            "comparison_id": comp_id,
            "baseline_id": "REP_0",
            "alternative_id": rep_id,
            "changed_dimension": dim,
            "paired_seed": paired_seed,
            "calendar_overlap_days": overlap_days,
            "lineage_provenance": lineage_info,
            "paired_support_summary": sanitize(support_summary),
            "paired_inference": sanitize(paired.model_dump(mode="json")),
            "stability_classification": sanitize(stability.model_dump(mode="json")),
            "attribution": sanitize(attribution.model_dump(mode="json")),
        }

    multi_attribution = compute_multidimensional_attribution(
        stability_models,
        dimension_by_rep=dimension_by_rep,
        evidence_configs=alt_legacy_map,
    )
    rsi_result = compute_rsi(
        stability_models,
        prot_threshold=PROT_THRESHOLD,
        total_expected_reps=len(alt_specs),
        dimension_by_rep=dimension_by_rep,
    )

    # ------------------------------------------------------------------
    # 4. Guard probes (deterministic retained failure evidence)
    # ------------------------------------------------------------------
    permissive = _PermissiveValidator()
    guard_probes: List[Dict[str, Any]] = []

    def _record_guard(name: str, target_cfg: EvidenceConfigSpec, baseline_cfg: EvidenceConfigSpec, expected_fragment: str) -> None:
        try:
            materialize_gridded_configuration(
                baseline_ds,
                baseline_cfg,
                target_cfg,
                validator=permissive,  # type: ignore[arg-type]
                context=base_ctx,
            )
            raise AssertionError(f"Guard probe '{name}' did not raise")
        except AssertionError:
            raise
        except Exception as exc:  # noqa: BLE001 - intentionally recording guard failure
            message = str(exc)
            assert expected_fragment in message, (name, message)
            guard_probes.append(
                {
                    "probe_id": name,
                    "target_config_id": target_cfg.config_id,
                    "raised_exception_type": type(exc).__name__,
                    "raised_message": message,
                    "guard_triggered": True,
                    "expected_message_fragment": expected_fragment,
                }
            )

    comp_probe_cfg = reissue_config(
        SourceCompositionGenerator().build_combined_config(
            base_config,
            [
                describe_noaa_oisst_source_record(),
                # Any genuinely distinct source record suffices to change composition_hash.
                describe_noaa_oisst_source_record(
                    dataset_id="noaa_oisst_v21_bob_probe_duplicate_guard",
                ),
            ],
            combination_mode="multi_source_descriptive",
        )
    )
    _record_guard(
        "GUARD_COMPOSITION_CHANGE",
        comp_probe_cfg,
        base_config,
        "cannot change source composition",
    )
    _record_guard(
        "GUARD_DEPTH_CHANGE",
        next(p["config"] for p in probe_specs if p["probe_id"] == "PROBE_DEPTH_50_100"),
        base_config,
        "cannot change depth regime",
    )
    nonsurface_depth = DepthRepresentationSpec(
        depth_scope=DepthScope.SUBSURFACE,
        surface_only=False,
        min_depth_m=50.0,
        max_depth_m=100.0,
        vertical_layers=["BIN_50_100"],
        require_depth_compatibility=True,
    )
    nonsurface_base = reissue_config(
        base_config.model_copy(
            update={
                "config_id": None,
                "dimension_role": "depth_regime",
                "representation": base_config.representation.model_copy(
                    update={"depth": nonsurface_depth}
                ),
            }
        )
    )
    _record_guard(
        "GUARD_NON_SURFACE_ONLY",
        nonsurface_base,
        nonsurface_base,
        "supports only surface",
    )

    # ------------------------------------------------------------------
    # 5. Genuine in-situ ARGO/RAMA ingestion, depth regime evidence
    # ------------------------------------------------------------------
    sources_root = ROOT / "data" / "sources"
    argo_dir = sources_root / "argo"
    rama_dir = sources_root / "rama"
    argo_files = sorted(argo_dir.glob("*.nc"))
    rama_files = sorted(rama_dir.glob("*.nc"))
    assert len(argo_files) == 3, argo_files
    assert len(rama_files) == 2, rama_files

    with tempfile.TemporaryDirectory(prefix="oceanx_evidence_") as tmp_name:
        tmp = Path(tmp_name)
        argo_ingestor = ArgoIngestor(
            cache=MultisourceCache("argo", cache_dir=tmp / "argo_cache")
        )
        argo_record, argo_obs = argo_ingestor.ingest_netcdf_files(
            argo_files,
            requested_bbox=dict(DOMAIN_BBOX),
            allowed_roots=[argo_dir],
            dataset_label="BoB Genuine ARGO Combined Profile Observations (Jan 2024)",
        )
        assert argo_record.source_dataset_id == "argo_99b925edd63a", argo_record.source_dataset_id
        assert len(argo_obs) == 8152, len(argo_obs)

        argo_per_file: List[Dict[str, Any]] = []
        for fp in argo_files:
            rec, obs = argo_ingestor.ingest_netcdf_files(
                [fp], requested_bbox=dict(DOMAIN_BBOX), allowed_roots=[argo_dir]
            )
            argo_per_file.append(source_record_brief(rec, len(obs)))

        rama_ingestor = RamaIngestor(
            cache=MultisourceCache("rama", cache_dir=tmp / "rama_cache")
        )
        rama_records: Dict[str, Any] = {}
        rama_obs_counts: Dict[str, int] = {}
        for fp in rama_files:
            rec, obs = rama_ingestor.ingest_netcdf_files(
                [fp], requested_bbox=dict(DOMAIN_BBOX), allowed_roots=[rama_dir]
            )
            rama_records[fp.name] = rec
            rama_obs_counts[fp.name] = len(obs)
        rama_2021 = rama_records["boboa_2021-01-01_2021-04-04.nc"]
        rama_2024 = rama_records["rama_hourly_2024-01-01_2024-01-03_all_sites.nc"]
        assert rama_2021.source_dataset_id == "rama_d8316ed2aa34"
        assert rama_2024.source_dataset_id == "rama_492a38ce44cd"
        assert rama_obs_counts["boboa_2021-01-01_2021-04-04.nc"] == 0
        assert rama_obs_counts["rama_hourly_2024-01-01_2024-01-03_all_sites.nc"] == 1141

        oisst_record = describe_noaa_oisst_source_record()

        # Explicit seven-bin vertical summary over genuine ARGO accepted observations
        argo_bins = [
            sanitize(vb.model_dump(mode="json"))
            for vb in summarize_vertical_bins(argo_obs, bins=DEFAULT_DEPTH_BINS)
        ]
        bin_count_sum = sum(int(b["measurement_count"]) for b in argo_bins)
        depths = [float(o.depth_m) for o in argo_obs if o.depth_m is not None and math.isfinite(o.depth_m)]
        pressures = [
            float(o.pressure_dbar)
            for o in argo_obs
            if o.pressure_dbar is not None and math.isfinite(o.pressure_dbar)
        ]
        deeper_than_2000 = sum(1 for d in depths if d > 2000.0)
        assert bin_count_sum == 8141, bin_count_sum
        assert deeper_than_2000 == 11, deeper_than_2000
        assert bin_count_sum + deeper_than_2000 == len(argo_obs)

        feasibility = {
            "argo_combined": feasibility_projection(argo_record),
            "rama_2021": feasibility_projection(rama_2021),
            "rama_2024": feasibility_projection(rama_2024),
        }
        assert feasibility["argo_combined"]["trend_estimand_verdict"] == (
            "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
        )
        assert feasibility["rama_2021"]["trend_estimand_verdict"] == (
            "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS"
        )
        assert feasibility["rama_2024"]["trend_estimand_verdict"] == (
            "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
        )
        argo_span_actual = observed_span_days(
            argo_record.temporal_extent.start_utc, argo_record.temporal_extent.end_utc
        )
        assert argo_span_actual is not None
        assert abs(argo_span_actual - 30.418043981481482) < 1e-9

        # Descriptive depth slicing for all seven explicit bins
        depth_gen = DepthRepresentationGenerator()
        depth_slices: Dict[str, Any] = {}
        for bin_spec in DEFAULT_DEPTH_BINS:
            bin_id = bin_spec.bin_id
            res = depth_gen.apply(
                argo_obs, argo_record, base_config, bin_id=bin_id
            )
            reissued = reissue_config(res.output_config)
            assert reissued.config_id == EXPECTED_DEPTH_SLICE_IDS[bin_id], (
                bin_id,
                reissued.config_id,
                EXPECTED_DEPTH_SLICE_IDS[bin_id],
            )
            prov_dict = provenance_projection(res.provenance)
            prov_dict["reissued_output_config_id"] = reissued.config_id
            depth_slices[bin_id] = {
                "bin_id": bin_id,
                "config": config_projection(reissued),
                "raw_output_config_id_before_reissue": res.output_config.config_id,
                "validation_outcome": str(res.provenance.validation_outcome.value),
                "validation_reasons": sanitize(res.provenance.validation_reasons),
                "summary": sanitize(res.summary),
                "provenance": prov_dict,
                "statistical_inference_status": "BLOCKED",
            }
        assert sum(
            int(v["summary"]["retained_observation_count"])
            for v in depth_slices.values()
        ) == 8141

        # OISST subsurface refusal
        oisst_depth_refusal: Dict[str, Any]
        try:
            depth_gen.apply([], oisst_record, base_config, bin_id="BIN_50_100")
            raise AssertionError("Expected OISST depth refusal")
        except AssertionError:
            raise
        except Exception as exc:  # noqa: BLE001
            oisst_depth_refusal = {
                "raised_exception_type": type(exc).__name__,
                "raised_message": str(exc),
                "refused": True,
            }
        assert "Cannot manufacture depth-resolved observations" in oisst_depth_refusal[
            "raised_message"
        ]

        compatibility_reports = {
            "argo_combined_vs_oisst": compatibility_projection(
                evaluate_source_compatibility(oisst_record, argo_record)
            ),
            "rama_2021_vs_oisst": compatibility_projection(
                evaluate_source_compatibility(oisst_record, rama_2021)
            ),
            "rama_2024_vs_oisst": compatibility_projection(
                evaluate_source_compatibility(oisst_record, rama_2024)
            ),
        }

        depth_evidence = {
            "description": (
                "Genuine ARGO/RAMA point-profile ingestion, QC accounting, pressure-to-depth "
                "conversion provenance, explicit vertical bin summaries, and descriptive depth slicing. "
                "Statistical trend/TOST/stability inference against surface-only OISST is blocked."
            ),
            "source_records": {
                "argo_combined": source_record_projection(argo_record),
                "argo_per_file_brief": argo_per_file,
                "rama_2021": source_record_projection(rama_2021),
                "rama_2024": source_record_projection(rama_2024),
                "noaa_oisst_baseline": source_record_projection(oisst_record),
            },
            "rama_accepted_observation_counts": rama_obs_counts,
            "argo_observed_ranges": {
                "accepted_observations": len(argo_obs),
                "depth_min_m": min(depths),
                "depth_max_m": max(depths),
                "pressure_min_dbar": min(pressures),
                "pressure_max_dbar": max(pressures),
                "pressure_to_depth_conversion": (
                    argo_record.depth_range.depth_derivation_method
                    or "documented pressure-to-depth conversion recorded in source provenance"
                ),
            },
            "explicit_vertical_bins": argo_bins,
            "explicit_vertical_bin_accounting": {
                "sum_binned_accepted_observations": bin_count_sum,
                "accepted_observations_total": len(argo_obs),
                "accepted_deeper_than_2000m_outside_explicit_bins": deeper_than_2000,
                "note": (
                    "The seven explicit bins cover 0<=depth<=2000 m; 11 accepted ARGO observations "
                    "deeper than 2000 m are outside the explicit bin coverage and are disclosed, not hidden."
                ),
            },
            "trend_estimand_feasibility": feasibility,
            "descriptive_depth_slices": depth_slices,
            "oisst_subsurface_refusal": oisst_depth_refusal,
            "compatibility_reports": compatibility_reports,
            "blocked_statistical_inference": {
                "status": "BLOCKED",
                "reasons": [
                    "NOAA OISST v2.1 is surface-only (~0.2 m); subsurface depth trends cannot be inferred from it and are not fabricated.",
                    "ARGO Jan 2024 spans 30.418 days (23 unique dates; 8.328% of the 365.25-day annual cycle), below the annual-cycle requirement for Model A trend identification.",
                    "Standalone gridded PMBB/TOST stability inference for in-situ ARGO/RAMA sources is UNSUPPORTED by the ratified compatibility policy.",
                    "RAMA 2021 has zero QC-accepted observations (QC unavailable); RAMA 2024 covers 3 days outside the Bay of Bengal domain at lat=-8.0, lon=65.0.",
                ],
            },
        }

        # ------------------------------------------------------------------
        # 6. Source composition evidence
        # ------------------------------------------------------------------
        ctx_full = DatasetCapabilityContext(
            available_bbox=dict(DOMAIN_BBOX),
            available_depth_scopes=[
                DepthScope.SATELLITE_SURFACE,
                DepthScope.NEAR_SURFACE,
                DepthScope.SUBSURFACE,
                DepthScope.DEPTH_RESOLVED,
                DepthScope.UNKNOWN,
            ],
            available_start_date=STUDY_START,
            available_end_date=STUDY_END,
            available_days=STUDY_DAYS,
            is_synthetic=False,
            min_required_days_for_trend=365,
            registered_sources={
                r.source_dataset_id: r
                for r in (oisst_record, argo_record, rama_2021, rama_2024)
            },
        )
        comp_gen = SourceCompositionGenerator(validator=validator)

        def _comp_entry(
            label: str,
            cfg: EvidenceConfigSpec,
            *,
            expected_id: Optional[str] = None,
        ) -> Tuple[EvidenceConfigSpec, Dict[str, Any]]:
            cfg = reissue_config(cfg)
            if expected_id is not None:
                assert cfg.config_id == expected_id, (label, cfg.config_id, expected_id)
            standalone = validator.validate(cfg, context=ctx_full)
            vs_base = validator.validate(cfg, baseline=base_config, context=ctx_full)
            entry = {
                "label": label,
                "config": config_projection(cfg),
                "standalone_validation": validation_projection(standalone),
                "vs_baseline_validation": validation_projection(vs_base),
            }
            return cfg, entry

        composition_configs: Dict[str, Any] = {}
        composition_models: Dict[str, EvidenceConfigSpec] = {}

        individual_defs = [
            ("argo_individual", argo_record, EXPECTED_SOURCE_CONFIG_IDS["argo_individual"]),
            ("rama_2021_individual", rama_2021, EXPECTED_SOURCE_CONFIG_IDS["rama_2021_individual"]),
            ("rama_2024_individual", rama_2024, EXPECTED_SOURCE_CONFIG_IDS["rama_2024_individual"]),
        ]
        for label, rec, expected_id in individual_defs:
            cfg_in = comp_gen.build_individual_source_config(base_config, rec)
            cfg, entry = _comp_entry(label, cfg_in, expected_id=expected_id)
            composition_configs[label] = entry
            composition_models[label] = cfg

        combined_defs = [
            (
                "oisst_argo_descriptive",
                [oisst_record, argo_record],
                "multi_source_descriptive",
                EXPECTED_SOURCE_CONFIG_IDS["oisst_argo_descriptive"],
            ),
            (
                "oisst_argo_fusion",
                [oisst_record, argo_record],
                "multi_source_fusion",
                EXPECTED_SOURCE_CONFIG_IDS["oisst_argo_fusion"],
            ),
            (
                "all_sources_descriptive",
                [oisst_record, argo_record, rama_2021, rama_2024],
                "multi_source_descriptive",
                EXPECTED_SOURCE_CONFIG_IDS["all_sources_descriptive"],
            ),
            (
                "oisst_argo_rama2021",
                [oisst_record, argo_record, rama_2021],
                "multi_source_descriptive",
                EXPECTED_SOURCE_CONFIG_IDS["oisst_argo_rama2021"],
            ),
            (
                "oisst_argo_rama2024",
                [oisst_record, argo_record, rama_2024],
                "multi_source_descriptive",
                EXPECTED_SOURCE_CONFIG_IDS["oisst_argo_rama2024"],
            ),
        ]
        for label, recs, mode, expected_id in combined_defs:
            cfg_in = comp_gen.build_combined_config(
                base_config, recs, combination_mode=mode
            )
            cfg, entry = _comp_entry(label, cfg_in, expected_id=expected_id)
            composition_configs[label] = entry
            composition_models[label] = cfg

        # Duplicate source_dataset_id guard
        duplicate_guard: Dict[str, Any]
        try:
            comp_gen.build_combined_config(base_config, [argo_record, argo_record])
            raise AssertionError("Duplicate source guard did not raise")
        except AssertionError:
            raise
        except Exception as exc:  # noqa: BLE001
            duplicate_guard = {
                "raised_exception_type": type(exc).__name__,
                "raised_message": str(exc),
                "guard_triggered": True,
            }
        assert "Duplicate source_dataset_id" in duplicate_guard["raised_message"]

        # Leave-one-source-out on OISST + ARGO combined
        loo_results = comp_gen.generate_leave_one_source_out(
            base_config, [oisst_record, argo_record], context=ctx_full
        )
        assert len(loo_results) == 2
        loo_entries: List[Dict[str, Any]] = []
        for idx, res in enumerate(loo_results):
            reissued = reissue_config(res.output_config)
            expected_id = (
                EXPECTED_SOURCE_CONFIG_IDS["loo_exclude_oisst"]
                if reissued.composition.excluded_sources == [oisst_record.source_dataset_id]
                else EXPECTED_SOURCE_CONFIG_IDS["loo_exclude_argo"]
            )
            assert reissued.config_id == expected_id, (reissued.config_id, expected_id)
            standalone = validator.validate(reissued, context=ctx_full)
            prov = provenance_projection(res.provenance)
            prov["reissued_output_config_id"] = reissued.config_id
            loo_entries.append(
                {
                    "label": f"loo_{idx + 1}",
                    "excluded_source": res.summary["excluded_source"],
                    "retained_sources": res.summary["retained_sources"],
                    "config": config_projection(reissued),
                    "summary": sanitize(res.summary),
                    "provenance": prov,
                    "standalone_validation": validation_projection(standalone),
                }
            )
        assert loo_entries[0]["config"]["config_id"] == EXPECTED_SOURCE_CONFIG_IDS["loo_exclude_oisst"]
        assert loo_entries[0]["standalone_validation"]["overall_outcome"] == "UNSUPPORTED"
        assert loo_entries[1]["config"]["config_id"] == EXPECTED_SOURCE_CONFIG_IDS["loo_exclude_argo"]
        assert loo_entries[1]["standalone_validation"]["overall_outcome"] == "VALID"
        assert loo_entries[1]["standalone_validation"]["is_executable"] is True

        # Bounded descriptive ARGO vs OISST colocation via the production runner
        ms_out = tmp / "multisource_out"
        ms_work = tmp / "multisource_work"
        ms_payload = run_real_evidence_experiment(
            ms_out, work_dir=ms_work
        )
        assert ms_payload["deterministic_payload_sha256"] == (
            EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256
        )
        deterministic_payload = {
            k: v
            for k, v in ms_payload.items()
            if k not in ("generated_at_utc", "execution_metadata")
        }
        assert experiment_canonical_sha256(
            {k: v for k, v in deterministic_payload.items() if k != "deterministic_payload_sha256"}
        ) == EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256
        assert (
            experiment_canonical_sha256(
                {
                    k: v
                    for k, v in sanitize(deterministic_payload).items()
                    if k != "deterministic_payload_sha256"
                }
            )
            == EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256
        ), "Sanitization altered deterministic multisource payload"
        without_qc_note = json.loads(json.dumps(deterministic_payload, default=str))
        del without_qc_note["deterministic_payload_sha256"]
        argo_notes = without_qc_note["source_catalogue_snapshot"]["argo"]["provenance"]["notes"]
        assert len(argo_notes) == 1 and argo_notes[0].startswith("pressure_qc:"), argo_notes
        argo_notes.clear()
        assert (
            experiment_canonical_sha256(without_qc_note) == COMMITTED_MULTISOURCE_PAYLOAD_SHA256
        ), "Multisource payload differs from the committed one by more than the pressure-QC note"

        corrected_actual_values = {
            "argo_surface_observed_span_days": round(float(argo_span_actual), 6),
            "argo_surface_unique_dates": int(argo_record.temporal_extent.unique_dates),
            "argo_surface_annual_cycle_coverage_fraction": round(
                float(argo_span_actual) / float(MIN_ANNUAL_CYCLE_DAYS), 6
            ),
            "rama_2024_lat_min": rama_2024.spatial_extent.lat_min,
            "rama_2024_lat_max": rama_2024.spatial_extent.lat_max,
            "rama_2024_lon_min": rama_2024.spatial_extent.lon_min,
            "rama_2024_lon_max": rama_2024.spatial_extent.lon_max,
            "rama_2024_temporal_start_utc": rama_2024.temporal_extent.start_utc,
            "rama_2024_temporal_end_utc": rama_2024.temporal_extent.end_utc,
            "rama_2024_unique_dates": rama_2024.temporal_extent.unique_dates,
        }
        stale_limitations_preserved = list(ms_payload.get("limitations", []))

        source_composition_evidence = {
            "description": (
                "Genuine source-composition validation, leave-one-source-out generation, compatibility "
                "reporting, and bounded descriptive ARGO-OISST colocation. Cross-sensor/depth trend, "
                "TOST, stability, and RSI inference remain blocked/unsupported."
            ),
            "independent_source_validation": False,
            "noaa_oisst_argo_dependency_disclosure": {
                "statement": (
                    "NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO "
                    "profiles; ARGO-OISST agreement is therefore not independent source validation."
                ),
                "independent_source_validation": False,
                "consequence": (
                    "The descriptive ARGO-OISST colocation is reported as non-independent descriptive "
                    "agreement, never as independent cross-sensor validation."
                ),
            },
            "configurations": composition_configs,
            "duplicate_source_guard": duplicate_guard,
            "leave_one_source_out": loo_entries,
            "compatibility_reports": compatibility_reports,
            "feasibility": feasibility,
            "blocked_statistical_inference": {
                "status": "BLOCKED",
                "experiments": [
                    {
                        "experiment": "source_removal_trend_stability",
                        "status": "UNSUPPORTED",
                        "reason": (
                            "Requires a valid multisource trend support; ARGO Jan 2024 spans only "
                            "30.418 days and RAMA 2021 has zero QC-accepted observations."
                        ),
                    },
                    {
                        "experiment": "source_specific_trend_evidence",
                        "status": "UNSUPPORTED",
                        "reason": (
                            "Each non-OISST source lacks one full annual cycle of QC-accepted support, "
                            "so the Model A annual harmonic is not identifiable per source."
                        ),
                    },
                    {
                        "experiment": "controlled_source_composition",
                        "status": "UNSUPPORTED",
                        "reason": (
                            "Composing sources cannot create temporal support; constituent sources "
                            "individually fail the annual-cycle requirement."
                        ),
                    },
                    {
                        "experiment": "cross_sensor_fusion_and_tost",
                        "status": "UNSUPPORTED",
                        "reason": (
                            "Cross-sensor statistical fusion and PMBB/TOST equivalence testing across "
                            "heterogeneous observing geometries are UNSUPPORTED by the ratified policy."
                        ),
                    },
                ],
            },
            "descriptive_multisource_experiment": {
                "experiment_id": EXPERIMENT_ID,
                "evidence_filename": f"{EXPERIMENT_ID}.evidence.json",
                "deterministic_payload_sha256": ms_payload["deterministic_payload_sha256"],
                "deterministic_payload": deterministic_payload,
                "stale_limitations_text_preserved_unchanged": stale_limitations_preserved,
                "corrected_actual_values": corrected_actual_values,
                "stale_text_disclosure": (
                    "The committed deterministic payload's limitations/unsupported_experiments text "
                    "retains historical figures (31 days/8.5% ARGO support; RAMA 2024 at 8S/80.5E). "
                    "That text is preserved byte-for-byte so the committed payload SHA-256 can be reproduced; "
                    "correct actual ingested values are recorded separately in corrected_actual_values."
                ),
            },
            "limitations": [
                "ARGO Jan 2024 covers 30.418 days (23 unique dates, 8.328% of one annual cycle); trend/stability inference is blocked.",
                "RAMA 2021 (BOBOA) has no QC variable, so all values are QC-unavailable and zero observations are admitted.",
                "RAMA 2024 covers 2024-01-01..2024-01-03 at lat=-8.0, lon=65.0, outside the Bay of Bengal domain.",
                "NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; agreement is not independent source validation.",
                "ARGO 0-5 m near-surface temperature is not identical to OISST ~0.2 m foundation SST.",
                "Co-located descriptive pairs are autocorrelated and clustered; descriptive statistics are non-inferential.",
            ],
        }

        # ------------------------------------------------------------------
        # 7. Source input checksums
        # ------------------------------------------------------------------
        input_checksums: Dict[str, Any] = {
            "oisst_cache_manifest": manifest_digest(
                ROOT / "data" / "cache" / "cache_manifest.json", ["created_at"]
            ),
            "argo_source_cache_manifest": manifest_digest(
                ROOT / "data" / "sources" / "argo" / "source_cache_manifest.json",
                ["cached_at_utc", "updated_at_utc", "created_at"],
            ),
            "rama_source_cache_manifest": manifest_digest(
                ROOT / "data" / "sources" / "rama" / "source_cache_manifest.json",
                ["cached_at_utc", "updated_at_utc", "created_at"],
            ),
            "oisst_source_cache_subset_sha256": EXPECTED_OISST_SUBSET_SHA256,
            "script_sha256": sha256_file(Path(__file__).resolve()),
            "source_netcdf_files": [
                {
                    "path": p.resolve().relative_to(ROOT).as_posix(),
                    "sha256": sha256_file(p),
                    "bytes": int(p.stat().st_size),
                }
                for p in sorted(argo_files + rama_files)
            ],
        }

    # temp directory cleaned; all needed values are plain Python objects above

    # ------------------------------------------------------------------
    # 8. Assemble package documents
    # ------------------------------------------------------------------
    cap_report = capability_report()
    cap_counts = {
        "dimensions_total": len(cap_report),
        "implemented_and_executable": sum(
            1 for v in cap_report.values() if v == "IMPLEMENTED_AND_EXECUTABLE"
        ),
        "partially_implemented": sum(
            1 for v in cap_report.values() if v == "PARTIALLY_IMPLEMENTED"
        ),
        "schema_only": sum(1 for v in cap_report.values() if v == "SCHEMA_ONLY"),
        "unsupported": sum(1 for v in cap_report.values() if v == "UNSUPPORTED"),
        "statistical_inference_blocked_dimensions": 2,
    }
    assert cap_counts["implemented_and_executable"] == 5
    assert cap_counts["partially_implemented"] == 1
    assert cap_counts["schema_only"] == 1

    full_dims = [
        "spatial_resolution",
        "temporal_resolution",
        "sampling_density",
        "temporal_window",
        "spatial_subdomain",
    ]
    dimension_experiments = {
        "spatial_resolution": ["ALT_SPATIAL_0P50", "ALT_SPATIAL_1P00"],
        "temporal_resolution": ["ALT_TEMPORAL_WEEKLY", "ALT_TEMPORAL_MONTHLY"],
        "sampling_density": ["ALT_SAMPLING_0P50"],
        "temporal_window": ["ALT_WINDOW_JJAS", "ALT_WINDOW_2022_2023"],
        "spatial_subdomain": ["ALT_SUBDOMAIN_6N14N_82E88E"],
        "depth_regime": [],
        "source_composition": [],
    }
    depth_blockers = [
        "NOAA OISST v2.1 is surface-only (~0.2 m); subsurface depths are never fabricated from it.",
        "ARGO Jan 2024 spans 30.418 days (23 dates, 8.328% of annual cycle), insufficient for Model A trend identification.",
        "Standalone in-situ gridded PMBB/TOST stability inference is UNSUPPORTED by compatibility policy.",
        "RAMA 2021 has zero QC-accepted observations; RAMA 2024 covers 3 days outside the Bay of Bengal domain.",
    ]
    source_blockers = [
        "Cross-sensor statistical fusion and PMBB/TOST equivalence testing are UNSUPPORTED by ratified policy.",
        "ARGO Jan 2024 spans only 30.418 days; RAMA 2021 has zero QC-accepted observations; RAMA 2024 is outside domain.",
        "NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; ARGO-OISST agreement is not independent source validation.",
        "Source-removal trend stability cannot be executed because no valid multisource trend support exists.",
    ]

    dimensions_matrix: Dict[str, Any] = {}
    for dim in (
        "spatial_resolution",
        "temporal_resolution",
        "sampling_density",
        "temporal_window",
        "spatial_subdomain",
        "depth_regime",
        "source_composition",
    ):
        is_blocked = dim in ("depth_regime", "source_composition")
        # A composition change is described and validated but never executed.
        materialized = "NO" if cap_report[dim] == "SCHEMA_ONLY" else "YES"
        dimensions_matrix[dim] = {
            "dimension": dim,
            "label": RepresentationDimension(dim).value,
            "implementation_status": cap_report[dim],
            "evidence_scope": (
                "descriptive_ingestion_qc_validation_and_blocked_statistical_inference"
                if is_blocked
                else "end_to_end_statistical_inference_and_descriptive_execution"
            ),
            "implementation_proved": materialized,
            "execution_proved": materialized,
            "genuine_evidence_proved": "YES",
            "reproducibility_proved": "YES",
            "statistical_inference_blocked": "YES" if is_blocked else "NO",
            "blocker_reasons": (
                depth_blockers if dim == "depth_regime" else source_blockers if dim == "source_composition" else []
            ),
            "experiment_representation_ids": dimension_experiments[dim],
            "evidence_references": (
                [
                    "results.json#/depth_regime_evidence",
                    "experiment_manifest.json#/depth_slice_configs",
                ]
                if dim == "depth_regime"
                else [
                    "results.json#/source_composition_evidence",
                    "experiment_manifest.json#/source_composition_configs",
                ]
                if dim == "source_composition"
                else [
                    "results.json#/representations",
                    "results.json#/comparisons",
                ]
            ),
            "evidence_artifact": (
                "results.json"
                if dim not in ("depth_regime", "source_composition")
                else "results.json + genuine source records"
            ),
        }

    implementation_matrix = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "framework": "OceanX seven-dimensional representation framework",
        "generated_by": "scripts/execute_seven_dimension_representation_evidence.py",
        "evidence_scope": (
            "Genuine observational evidence: five dimensions execute end-to-end statistical "
            "representation sweeps on NOAA OISST v2.1; depth_regime and source_composition "
            "execute genuine in-situ ingestion/QC/validation/descriptive transformations with "
            "statistical inference explicitly blocked/unsupported."
        ),
        "capability_report": cap_report,
        "capability_summary_counts": cap_counts,
        "legacy_api_keys_preserved": {
            "in_situ_argo": "UNSUPPORTED",
            "depth_representation": "UNSUPPORTED",
            "multi_sensor_satellite": "UNSUPPORTED",
        },
        "governance_and_statistical_controls_preserved": {
            "calibration_gate_status": METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
            "operational_governance_status": "INCONCLUSIVE",
            "scientifically_validated_count": 0,
            "prot_threshold_degc_per_year": PROT_THRESHOLD,
            "thresholds_relaxed": False,
            "selection_status_overclaimed": False,
        },
        "dimensions": dimensions_matrix,
        "matrix_notes": [
            "implementation_proved/execution_proved/genuine_evidence_proved/reproducibility_proved are YES only where executed and verified in this package.",
            "For depth_regime and source_composition, the four YES fields refer strictly to the declared descriptive evidence_scope; statistical inference remains blocked.",
            "Capability statuses are not upgraded to full SUPPORTED/IMPLEMENTED_AND_EXECUTABLE for depth_regime or source_composition.",
        ],
    }

    experiment_manifest = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "replay_command": (
            ".venv/Scripts/python.exe scripts/execute_seven_dimension_representation_evidence.py "
            "--output-dir docs/evidence/seven_dimension_representation_evidence"
        ),
        "repo_base_commit": REPO_BASE_COMMIT,
        "research_question": base_config.research_question,
        "domain_bbox": dict(DOMAIN_BBOX),
        "study_period": {
            "start_date": STUDY_START,
            "end_date": STUDY_END,
            "days": STUDY_DAYS,
        },
        "baseline_representation_id": "REP_0",
        "baseline_config": config_projection(base_config),
        "accepted_representations": [
            {
                "representation_id": entry["rep_id"],
                "canonical_dimension": entry["canonical_dimension"],
                "config": config_projection(entry["config"]),
                "lineage_transformation": LINEAGE_TRANSFORMATION[entry["canonical_dimension"]],
            }
            for entry in alt_specs
        ],
        "rejected_and_unsupported_probes": probe_results,
        "analysis_specification": {
            "model_defaults": analysis_spec_dict(),
            "global_seed": GLOBAL_SEED,
            "prot_threshold_degc_per_year": PROT_THRESHOLD,
            "bootstrap_replications": BOOTSTRAP_REPLICATIONS,
            "seasonal_diagnostic_bootstraps": SEASONAL_DIAGNOSTIC_BOOTSTRAPS,
            "seasonal_diagnostic_seed": SEASONAL_DIAGNOSTIC_SEED,
            "paired_bootstrap_replications": BOOTSTRAP_REPLICATIONS,
            "seed_derivation": (
                "derive_deterministic_seed(global_seed, identifier): first 4 bytes of "
                "SHA-256(f'{global_seed}:{identifier}') big-endian mod 2147483647"
            ),
            "per_representation_seeds": {
                rid: derive_deterministic_seed(GLOBAL_SEED, rid)
                for rid in ["REP_0"] + [e["rep_id"] for e in alt_specs]
            },
            "per_comparison_seeds": {
                f"REP_0_vs_{e['rep_id']}": derive_deterministic_seed(
                    GLOBAL_SEED, f"REP_0_vs_{e['rep_id']}"
                )
                for e in alt_specs
            },
        },
        "genuine_observational_inputs": {
            "noaa_oisst_v21": {
                "period": f"{STUDY_START}..{STUDY_END}",
                "daily_cache_files": STUDY_DAYS,
                "cache_dir": "data/cache",
                "source_cache_subset_sha256": EXPECTED_OISST_SUBSET_SHA256,
                "is_synthetic": 0,
                "is_surface_only": True,
                "nominal_depth_m": 0.2,
                "argo_bias_correction_dependency": (
                    "NOAA OISST v2.1 bias correction incorporates in-situ observations including "
                    "ARGO; ARGO-OISST agreement is not independent source validation."
                ),
            },
            "argo": {
                "files": [
                    f"data/sources/argo/{name}"
                    for name in (
                        "argo_2024-01-01_2024-01-31_5.00_15.00_80.00_90.00_0.0_5.0.nc",
                        "argo_2024-01-01_2024-01-31_5.00_15.00_80.00_90.00_50.0_200.0.nc",
                        "argo_2024-01-01_2024-01-31_5.00_15.00_80.00_90.00_all_all.nc",
                    )
                ],
                "period": "2024-01-01..2024-01-31",
                "accepted_observations": 8152,
            },
            "rama": {
                "files": [
                    "data/sources/rama/boboa_2021-01-01_2021-04-04.nc",
                    "data/sources/rama/rama_hourly_2024-01-01_2024-01-03_all_sites.nc",
                ],
                "periods": ["2021-01-01..2021-04-04", "2024-01-01..2024-01-03"],
                "accepted_observations": {"rama_2021": 0, "rama_2024": 1141},
            },
            "input_checksums_reference": "integrity_checksums.json",
        },
        "depth_slice_configs": {
            bin_id: {
                "config": entry["config"],
                "validation_outcome": entry["validation_outcome"],
                "retained_observation_count": entry["summary"]["retained_observation_count"],
            }
            for bin_id, entry in depth_slices.items()
        },
        "source_composition_configs": {
            label: entry["config"]
            for label, entry in composition_configs.items()
        },
        "leave_one_source_out_configs": {
            entry["label"]: entry["config"] for entry in loo_entries
        },
        "software_environment": {
            "oceanx_version": OCEANX_VERSION,
            "python_version": platform.python_version(),
            "numpy_version": importlib.metadata.version("numpy"),
            "pandas_version": importlib.metadata.version("pandas"),
            "xarray_version": importlib.metadata.version("xarray"),
            "pydantic_version": importlib.metadata.version("pydantic"),
            "host_import_workaround": (
                "Local platform._syscmd_ver/win32_ver shim applied before pandas/oceanx "
                "imports to avoid a cmd.exe probe hang on the authoring host; scientific "
                "code is unmodified."
            ),
        },
    }

    results_document = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "baseline": baseline_results,
        "representations": representation_results,
        "comparisons": comparison_results,
        "multidimensional_attribution": sanitize(multi_attribution.model_dump(mode="json")),
        "rsi": sanitize(rsi_result.model_dump(mode="json")),
        "depth_regime_evidence": depth_evidence,
        "source_composition_evidence": source_composition_evidence,
        "capability_report": cap_report,
        "governance_status": {
            "calibration_gate_status": METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
            "operational_governance_status": "INCONCLUSIVE",
            "scientifically_validated_count": 0,
            "prot_threshold_degc_per_year": PROT_THRESHOLD,
            "note": (
                "Existing thresholds, classifications, calibration gate, and governance "
                "were preserved; no governance upgrade is claimed by this evidence package."
            ),
        },
    }

    reproducibility_report = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "deterministic_serialization": {
            "encoding": "UTF-8",
            "line_endings": "LF",
            "json_format": (
                "json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, "
                "allow_nan=False) plus a single trailing newline"
            ),
            "canonical_digest_rule": (
                "SHA-256 over UTF-8 bytes of json.dumps(sanitized_payload, sort_keys=True, "
                "separators=(',', ':'), ensure_ascii=False, allow_nan=False)"
            ),
            "non_finite_floats": "Sanitized to JSON null; allow_nan=False prevents NaN/Infinity output.",
            "path_policy": "Repository-relative POSIX paths only; no absolute host paths in persisted JSON.",
            "wall_clock_timestamps": "Excluded (see excluded_wall_clock_and_random_fields).",
        },
        "excluded_wall_clock_and_random_fields": {
            "top_level_and_nested_keys_excluded": sorted(EXCLUDED_WALL_CLOCK_KEYS),
            "explicitly_stripped_provenance_keys": ["timestamp_utc (TransformationProvenanceRecord only)"],
            "preserved_genuine_observation_timestamps": [
                "profile_summaries[].timestamp_utc",
                "station_summaries[].start_utc",
                "station_summaries[].end_utc",
                "matched_pairs_sample[].timestamp_utc",
                "source temporal_extent start_utc/end_utc",
            ],
            "note": (
                "Provenance wall-clock `timestamp_utc` is stripped only from transformation "
                "provenance records; genuine observation timestamps are preserved."
            ),
        },
        "seeds_and_parameters": experiment_manifest["analysis_specification"],
        "deterministic_transformations_and_configs": {
            "config_id_rule": (
                "config_id = evcfg_ + config_hash[:16]; config_hash excludes name and dimension_role."
            ),
            "model_defaults_used": analysis_spec_dict(),
            "materialization_pipeline_order": [
                "temporal period slice + spatial subdomain slice",
                "deterministic PCG64 sampling density",
                "conservative area-weighted spatial coarsening",
                "calendar-denominator temporal aggregation",
                "temporal window / seasonal filtering",
            ],
            "sampling_seed": GLOBAL_SEED,
            "canonical_config_ids": {
                "baseline": base_config.config_id,
                **{
                    e["rep_id"]: e["config"].config_id for e in alt_specs
                },
                **{
                    p["probe_id"]: p["config"].config_id for p in probe_specs
                },
            },
            "depth_slice_config_ids": {
                k: v["config"]["config_id"] for k, v in depth_slices.items()
            },
            "source_composition_config_ids": {
                k: v["config"]["config_id"] for k, v in composition_configs.items()
            },
            "leave_one_source_out_config_ids": {
                e["label"]: e["config"]["config_id"] for e in loo_entries
            },
        },
        "input_digests": input_checksums,
        "input_integrity_notes": {
            "deterministic_manifest_projections": {
                "oisst_cache_manifest": "Excludes wall-clock created_at from each entry.",
                "argo_source_cache_manifest": "Excludes cached_at_utc/updated_at_utc/created_at.",
                "rama_source_cache_manifest": "Excludes cached_at_utc/updated_at_utc/created_at.",
            },
            "deterministic_payload_reference": {
                "experiment_id": EXPERIMENT_ID,
                "deterministic_payload_sha256": EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256,
                "rule": (
                    "run_real_evidence_experiment deterministic payload excludes only top-level "
                    "generated_at_utc and execution_metadata. This execution adds one ARGO "
                    "pressure-QC provenance note; with that note removed, the payload was "
                    "verified to reproduce the committed SHA-256."
                ),
                "committed_payload_sha256": COMMITTED_MULTISOURCE_PAYLOAD_SHA256,
            },
        },
        "host_python_import_workaround": {
            "applied": True,
            "description": (
                "On the Windows authoring host, importing pandas/oceanx can hang in "
                "platform._syscmd_ver -> subprocess cmd /c ver. The script locally replaces "
                "platform._syscmd_ver and platform.win32_ver before scientific imports."
            ),
            "scope": "Script-local only; no scientific code, data, or thresholds were modified.",
        },
        "replay_verification_method": {
            "steps": [
                "Run the script sequentially into two independent temporary output directories.",
                "Compute SHA-256 of every generated file in both directories.",
                "Verify byte-for-byte equality of all files and bundle_sha256.",
                "Generate the final package directory and verify it matches the temporary replays.",
            ],
            "expected_properties": [
                "No wall-clock or random fields in any file",
                "Byte-identical deterministic replay for identical inputs and environment",
                "integrity_checksums.json bundle_sha256 excludes itself and covers all other files plus deterministic input digests",
            ],
        },
        "environment": experiment_manifest["software_environment"],
        "limitations": [
            "Byte-stability is verified for identical genuine input files and software environment.",
            "Upstream cache manifests contain wall-clock metadata; deterministic projections and actual SHA-256s are both recorded.",
            "The committed deterministic multisource payload preserves stale limitations text; corrected actual values are recorded separately in failure_exclusion_report.json and results.json.",
        ],
    }

    failure_exclusion_report = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "rejected_and_unsupported_configuration_probes": [
            {
                "probe_id": p["probe_id"],
                "dimension": p["dimension"],
                "config_id": p["config"]["config_id"],
                "outcome": p["outcome"],
                "is_executable": p["is_executable"],
                "primary_reason": p["primary_reason"],
                "reasons": p["validation"]["reasons"],
            }
            for p in probe_results
        ],
        "materializer_guard_probes": guard_probes,
        "observation_and_source_exclusions": {
            "argo_combined_qc_accounting": sanitize(argo_record.qc_accounting.model_dump(mode="json")),
            "argo_combined_depth_accounting": {
                "accepted_observations": 8152,
                "explicit_seven_bin_sum": 8141,
                "accepted_deeper_than_2000m_outside_explicit_bins": 11,
                "note": "Disclosed explicitly; no interpolation or silent bin extension.",
            },
            "rama_2021_qc_accounting": sanitize(rama_2021.qc_accounting.model_dump(mode="json")),
            "rama_2024_qc_accounting": sanitize(rama_2024.qc_accounting.model_dump(mode="json")),
            "oisst_baseline_coverage": sanitize(baseline_cov.model_dump(mode="json")),
            "non_imputation_policy": (
                "Missing/land SST cells remain NaN and are never zero-filled; "
                "verify_no_zero_filling returned True for baseline and every accepted representation."
            ),
            "oisst_subsurface_depth_refusal": oisst_depth_refusal,
            "duplicate_source_guard": duplicate_guard,
        },
        "blocked_experiments": [
            {
                "dimension": "depth_regime",
                "experiment": "subsurface_trend_and_tost_inference",
                "status": "UNSUPPORTED",
                "reasons": depth_blockers,
            },
            {
                "dimension": "source_composition",
                "experiment": "cross_sensor_trend_tost_stability_and_source_removal",
                "status": "UNSUPPORTED",
                "reasons": source_blockers,
            },
            {
                "dimension": "source_composition",
                "experiment": "argo_standalone_annual_cycle_trend",
                "status": "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE",
                "reasons": feasibility["argo_combined"]["blocking_requirements"],
            },
            {
                "dimension": "depth_regime",
                "experiment": "rama_2021_trend",
                "status": "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS",
                "reasons": feasibility["rama_2021"]["blocking_requirements"],
            },
            {
                "dimension": "depth_regime",
                "experiment": "rama_2024_trend",
                "status": "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE",
                "reasons": feasibility["rama_2024"]["blocking_requirements"],
            },
        ],
        "stale_or_historical_disclosures": {
            "root_readme_frozen": {
                "commit": REPO_BASE_COMMIT,
                "disclosure": (
                    "At the recorded base commit the root README.md stated '4 of 7 executable'; the current "
                    "verified capability map is 5 IMPLEMENTED_AND_EXECUTABLE, 1 "
                    "PARTIALLY_IMPLEMENTED (depth_regime) and 1 SCHEMA_ONLY "
                    "(source_composition). README.md was later updated to 5 of 7."
                ),
            },
            "committed_multisource_limitations_text": {
                "preserved_deterministic_payload_sha256": COMMITTED_MULTISOURCE_PAYLOAD_SHA256,
                "stale_text_retained_unchanged": stale_limitations_preserved,
                "corrected_actual_values": corrected_actual_values,
                "disclosure": (
                    "Committed deterministic multisource payload limitations mention 31 days/8.5% "
                    "ARGO support and RAMA 2024 at 8S/80.5E. Actual ingested values are 30.418043981 "
                    "days (8.328% of annual cycle; 23 unique dates) and RAMA 2024 lat=-8.0, lon=65.0. "
                    "The limitations text is kept as committed; this execution differs from the "
                    "committed payload only by an added ARGO pressure-QC note."
                ),
            },
            "legacy_synthetic_or_parameterised_depth_rows": {
                "path": "docs/evidence/multisource_results.json",
                "disclosure": (
                    "Existing legacy VERTICAL_DEPTH_TEST rows in docs/evidence/multisource_results.json "
                    "include synthetic/parameterised fixtures and are not genuine observational depth "
                    "evidence. This package's depth evidence uses only genuine ingested ARGO/RAMA data."
                ),
            },
            "pre_existing_documentation_discrepancies_not_silently_edited": [
                "Claim register/demonstration guide stale ARGO figures (+0.0729, 0.2595) and frontend demonstration stage.",
                "KNOWN_LIMITATIONS.md references schema v3 while actual schema is v7.",
                "RSI specification says UNAVAILABLE while code category is Unavailable.",
                "Methodology reversal fallback text (0.002) differs from code max(0.002, 1.96 x SE).",
                "Validation harness docstring references RUN_MANIFEST.json while tier-specific manifests are used.",
                ".env.example admin-token implication.",
                "Benchmark SCEN_07 narrative vs REP_3/spatial_resolution.",
            ],
        },
        "retention_policy": (
            "All rejected configurations, guard exceptions, observation exclusions, stale-text "
            "disclosures, and blocked experiments are retained in this package."
        ),
        "calibration_and_governance": {
            "calibration_gate_status": METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
            "operational_governance_status": "INCONCLUSIVE",
            "scientifically_validated_count": 0,
            "thresholds_relaxed": False,
        },
    }

    # ------------------------------------------------------------------
    # 9. Deterministic README
    # ------------------------------------------------------------------
    base_hac = baseline_results["hac"]
    readme_lines = [
        "# Seven-Dimension Representation Evidence Package",
        "",
        "Deterministic genuine-observational evidence package for OceanX's seven canonical representation dimensions.",
        "",
        "## Scope and Data",
        "",
        "- Baseline: genuine NOAA OISST v2.1 daily SST, Bay of Bengal (5-15N, 80-90E), 2021-01-01..2025-12-31 (1,826 days), surface-only (~0.2 m).",
        "- In-situ: genuine ARGO profile observations (Jan 2024, 8,152 QC-accepted observations) and genuine RAMA/BOBOA files.",
        "- Important source dependency: NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; ARGO-OISST agreement is not independent source validation.",
        "- No synthetic observations, no OISST-derived subsurface temperatures, no silent interpolation/zero-fill, and no relaxed thresholds.",
        "",
        "## Seven-Dimension Status Matrix",
        "",
        "| Dimension | Capability | Scope | Implementation | Execution | Genuine evidence | Reproducibility | Statistical inference blocked |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for dim in (
        "spatial_resolution",
        "temporal_resolution",
        "sampling_density",
        "temporal_window",
        "spatial_subdomain",
        "depth_regime",
        "source_composition",
    ):
        row = dimensions_matrix[dim]
        readme_lines.append(
            f"| `{dim}` | {row['implementation_status']} | {row['evidence_scope']} | "
            f"{row['implementation_proved']} | {row['execution_proved']} | "
            f"{row['genuine_evidence_proved']} | {row['reproducibility_proved']} | "
            f"{row['statistical_inference_blocked']} |"
        )
    readme_lines += [
        "",
        "## Key Verified Results",
        "",
        f"- Baseline config: `{base_config.config_id}` (config hash `{base_config.config_hash()}`).",
        f"- Baseline HAC trend: {base_hac['trend']:.6f} °C/year (HAC SE {base_hac['hac_se']:.6f}, p={base_hac['p_value']:.6g} at the default bandwidth only; p rises to 0.064 at 30 days and a semiannual cycle lowers the trend, see docs/evidence/trend_robustness); PROT = ±{PROT_THRESHOLD:.3f} °C/year preserved.",
        f"- Capability counts: {cap_counts['implemented_and_executable']} IMPLEMENTED_AND_EXECUTABLE, {cap_counts['partially_implemented']} PARTIALLY_IMPLEMENTED, {cap_counts['schema_only']} SCHEMA_ONLY, {cap_counts['unsupported']} UNSUPPORTED.",
        f"- Calibration gate preserved: `{METHOD_STATUS_CALIBRATION_NOT_ACCEPTED}`; operational governance remains `INCONCLUSIVE`; scientifically validated count remains 0.",
        f"- ARGO Jan 2024 observed span: 30.418 days (23 unique dates, 8.328% of annual cycle) — statistical trend/stability inference blocked.",
        f"- Explicit seven-bin ARGO accounting: 8,141 binned accepted observations; 11 accepted observations deeper than 2000 m disclosed outside explicit bins.",
        f"- Descriptive multisource deterministic payload SHA-256: `{EXPECTED_MULTISOURCE_DETERMINISTIC_SHA256}`. It differs from the committed payload (`{COMMITTED_MULTISOURCE_PAYLOAD_SHA256}`) only by an added ARGO pressure-QC note.",
        "",
        "## Files",
        "",
        "- `implementation_matrix.json` — seven-dimension implementation/execution/evidence/reproducibility/blocker matrix.",
        "- `experiment_manifest.json` — configs, analysis parameters, seeds, input data, software environment.",
        "- `results.json` — baseline, accepted representations, paired comparisons, attribution, RSI, depth and source-composition evidence.",
        "- `reproducibility_report.json` — deterministic serialization rules, exclusions, seeds, input digests, replay method.",
        "- `failure_exclusion_report.json` — rejected probes, guard exceptions, exclusions, stale-text disclosures, blocked experiments.",
        "- `integrity_checksums.json` — per-file SHA-256 and deterministic input digests with bundle digest.",
        "",
        "## Replay",
        "",
        "```",
        experiment_manifest["replay_command"],
        "```",
        "",
        "All JSON is deterministic (UTF-8, LF, sorted keys, no wall-clock/random fields; genuine observation timestamps preserved).",
        "",
    ]
    readme_text = "\n".join(readme_lines)

    # ------------------------------------------------------------------
    # 10. Write files and integrity manifest
    # ------------------------------------------------------------------
    output_dir.mkdir(parents=True, exist_ok=True)
    file_payloads = {
        "implementation_matrix.json": implementation_matrix,
        "experiment_manifest.json": experiment_manifest,
        "results.json": results_document,
        "reproducibility_report.json": reproducibility_report,
        "failure_exclusion_report.json": failure_exclusion_report,
    }
    for filename, payload in file_payloads.items():
        write_json_file(output_dir / filename, payload)
    write_text_file(output_dir / "README.md", readme_text)

    file_hashes = {
        filename: sha256_file(output_dir / filename)
        for filename in sorted([*file_payloads.keys(), "README.md"])
    }
    integrity = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_id": PACKAGE_ID,
        "algorithm": "sha256",
        "files": file_hashes,
        "inputs": input_checksums,
        "bundle_sha256": package_canonical_sha256(
            {"files": file_hashes, "inputs": input_checksums}
        ),
        "bundle_canonicalization": (
            "SHA-256 over UTF-8 bytes of json.dumps({files, inputs}, sort_keys=True, "
            "separators=(',', ':'), ensure_ascii=False, allow_nan=False); excludes integrity_checksums.json itself."
        ),
    }
    write_json_file(output_dir / "integrity_checksums.json", integrity)

    return {
        "output_dir": output_dir.as_posix(),
        "files": sorted(list(file_hashes.keys()) + ["integrity_checksums.json"]),
        "bundle_sha256": integrity["bundle_sha256"],
        "baseline_config_id": base_config.config_id,
        "baseline_trend": base_hac["trend"],
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="docs/evidence/seven_dimension_representation_evidence",
        help="Output directory (relative to repo root or absolute).",
    )
    args = parser.parse_args(argv)
    out = Path(args.output_dir)
    if not out.is_absolute():
        out = ROOT / out
    summary = execute_package(out)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
