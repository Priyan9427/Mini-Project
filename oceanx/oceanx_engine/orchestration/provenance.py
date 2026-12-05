"""
Cryptographic provenance capture and canonical RFC 8785 hashing system.

Provides complete provenance tracking for:
- Source data origin and integrity
- Spatial and temporal transformations
- Statistical models and uncertainty algorithms
- Runtime software environment and dependencies
"""

from datetime import datetime, timezone
import hashlib
import importlib.metadata
import logging
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
from typing import Any, Dict, List, Optional
import pydantic

_REPO_ROOT = Path(__file__).resolve().parents[3]

from oceanx._version import __version__ as _OCEANX_VERSION
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisProvenance,
    AnalysisSpecification,
    EvidenceConfiguration,
    ExperimentManifestModel,
    ExperimentProvenanceRecord,
    SoftwareProvenance,
    SourceProvenance,
    TransformationProvenance,
)
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
    jcs_canonicalize,
    normalize_to_jcs,
)

logger = logging.getLogger(__name__)

SCIENTIFIC_PROVENANCE_SCHEMA = "oceanx.scientific_provenance.v1"
EXECUTION_LINEAGE_SCHEMA = "oceanx.execution_lineage.v1"


def _safe_hostname() -> Optional[str]:
    """Return the executing hostname, or ``None`` when the platform refuses to disclose it."""
    try:
        return socket.gethostname() or None
    except Exception:
        return None


def capture_software_provenance(
    app_version: Optional[str] = None,
    captured_at_utc: Optional[str] = None,
) -> SoftwareProvenance:
    """
    Capture current runtime software environment, Python version, OS platform,
    and exact installed package versions.

    The returned metadata is execution lineage, not scientific identity. It is
    intentionally excluded from ``scientific_provenance_sha256`` and is hashed
    separately by :func:`compute_execution_lineage_sha256`.
    """
    if app_version is None:
        app_version = _OCEANX_VERSION
    git_commit: Optional[str] = None
    git_dirty: bool = False

    try:
        commit_res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(_REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if commit_res.returncode == 0 and commit_res.stdout.strip():
            git_commit = commit_res.stdout.strip()

        status_res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(_REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if status_res.returncode == 0:
            git_dirty = len(status_res.stdout.strip()) > 0
    except Exception as e:
        logger.debug(f"Git inspection omitted or failed: {e}")

    dep_names = ["numpy", "scipy", "pandas", "xarray", "pydantic", "rfc8785", "pytest"]
    dependencies: Dict[str, str] = {}
    for dep in dep_names:
        try:
            dependencies[dep] = importlib.metadata.version(dep)
        except Exception:
            dependencies[dep] = "installed"

    return SoftwareProvenance(
        git_commit=git_commit,
        git_dirty=git_dirty,
        python_version=sys.version.split()[0],
        dependency_versions=dependencies,
        os_platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
        app_version=app_version,
        captured_at_utc=captured_at_utc or datetime.now(timezone.utc).isoformat(),
        hostname=_safe_hostname(),
    )


def compute_file_sha256(file_path: str, chunk_size: int = 65536) -> str:
    """
    Compute raw byte SHA-256 cryptographic checksum for file integrity verification.
    """
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_config_hash(config: EvidenceConfiguration) -> str:
    """
    Compute RFC 8785 canonical hash of an EvidenceConfiguration.

    Uses `to_canonical_manifest_dict()` so optional `None`-valued Phase-3
    representation extension keys do not cause historical provenance hash drift.
    """
    return compute_canonical_sha256(config.to_canonical_manifest_dict())


def compute_analysis_spec_hash(spec: AnalysisSpecification) -> str:
    """
    Compute RFC 8785 canonical hash of an AnalysisSpecification.
    """
    return compute_canonical_sha256(spec.model_dump())


def compute_scientific_provenance_sha256(
    experiment_id: str,
    source_provenance: SourceProvenance,
    transformation_provenance: TransformationProvenance,
    analysis_provenance: AnalysisProvenance,
) -> str:
    """
    Hash the immutable scientific identity of an experiment.

    Covered: source product identity, geographic/period bounds, source checksum,
    transformation rules, and the analysis specification (including the seed,
    equivalence margin, and uncertainty method).

    Excluded: download/execution timestamps, hostname, operating system, Python
    and dependency versions. Those belong to the execution lineage and must not
    change the scientific identity across replays.
    """
    source_payload = source_provenance.model_dump()
    source_payload.pop("download_timestamp_utc", None)
    payload = {
        "schema": SCIENTIFIC_PROVENANCE_SCHEMA,
        "experiment_id": experiment_id,
        "source_provenance": source_payload,
        "transformation_provenance": transformation_provenance.model_dump(),
        "analysis_provenance": analysis_provenance.model_dump(),
    }
    return compute_canonical_sha256(payload)


def compute_execution_lineage_sha256(
    experiment_id: str,
    software_provenance: SoftwareProvenance,
    source_download_timestamp_utc: Optional[str] = None,
) -> str:
    """
    Hash execution-only metadata that is expected to vary between runs.

    This hash is diagnostic: it records where, when, and with which runtime an
    experiment executed. It is deliberately not part of the scientific identity.
    """
    payload = {
        "schema": EXECUTION_LINEAGE_SCHEMA,
        "experiment_id": experiment_id,
        "source_download_timestamp_utc": source_download_timestamp_utc,
        "software_provenance": software_provenance.model_dump(),
    }
    return compute_canonical_sha256(payload)


def verify_scientific_provenance_identity(
    original: ExperimentProvenanceRecord,
    replayed: ExperimentProvenanceRecord,
) -> tuple[Optional[bool], Optional[str]]:
    """
    Compare the scientific identity of an original and replayed provenance record.

    Returns ``(verified, reason)``. ``verified`` is ``None`` when the original
    record predates the scientific/execution split and therefore cannot be
    compared without a false negative.
    """
    expected = original.scientific_provenance_sha256
    actual = replayed.scientific_provenance_sha256
    if expected is None:
        return None, (
            "Original provenance predates the scientific/execution hash split; "
            "scientific identity replay comparison is not available."
        )
    if actual is None:
        return False, "Replayed provenance did not emit a scientific provenance hash."
    if expected != actual:
        return False, (
            f"Scientific provenance hash mismatch: expected {expected}, replayed {actual}."
        )
    return True, None


def build_experiment_provenance(
    experiment_id: str,
    source_file_path: Optional[str] = None,
    source_checksum: Optional[str] = None,
    source_url: str = "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr",
    study_period_start: str = "2021-01-01",
    study_period_end: str = "2025-12-31",
    lat_min: float = 5.0,
    lat_max: float = 15.0,
    lon_min: float = 80.0,
    lon_max: float = 90.0,
    analysis_spec: Optional[AnalysisSpecification] = None,
    random_seed: int = 42,
    app_version: Optional[str] = None,
    is_synthetic: bool = False,
    observation_counts: Optional[Dict[str, int]] = None,
    source_download_timestamp_utc: Optional[str] = None,
    execution_timestamp_utc: Optional[str] = None,
) -> ExperimentProvenanceRecord:
    """
    Assemble the complete four-part ExperimentProvenanceRecord.

    ``canonical_sha256`` remains populated for backward compatibility and is now
    exactly the scientific identity hash. Execution metadata is hashed
    separately into ``execution_lineage_sha256``.
    """
    if analysis_spec is None:
        analysis_spec = AnalysisSpecification()

    if source_checksum is None:
        if source_file_path and os.path.exists(source_file_path):
            source_checksum = compute_file_sha256(source_file_path)
        elif is_synthetic:
            source_checksum = hashlib.sha256(f"synthetic:{study_period_start}:{study_period_end}:{random_seed}".encode()).hexdigest()
        else:
            source_checksum = "UNAVAILABLE"

    source_ts = source_download_timestamp_utc or datetime.now(timezone.utc).isoformat()

    if is_synthetic:
        source_prov = SourceProvenance(
            dataset_provider="Synthetic Model Generator (Deterministic)",
            dataset_name="Deterministic Synthetic OISST Benchmark",
            dataset_version="synthetic-v1",
            product_type="Synthetic Benchmark Model",
            source_url="internal://synthetic_oisst_generator",
            download_timestamp_utc=source_ts,
            source_file_name="synthetic_oisst_baseline.nc",
            source_file_checksum=source_checksum,
            local_cache_key=f"synthetic_bob_{study_period_start}_{study_period_end}",
            geographic_subset={
                "lat_min": float(lat_min),
                "lat_max": float(lat_max),
                "lon_min": float(lon_min),
                "lon_max": float(lon_max),
            },
            study_period={"start_date": study_period_start, "end_date": study_period_end},
        )
    else:
        source_prov = SourceProvenance(
            dataset_provider="NOAA NCEI",
            dataset_name="NOAA Daily Optimum Interpolation SST (OISST) v2.1",
            dataset_version="v02r01",
            product_type="AVHRR-only Daily",
            source_url=source_url,
            download_timestamp_utc=source_ts,
            source_file_name=os.path.basename(source_file_path) if source_file_path else "oisst_assembled.nc",
            source_file_checksum=source_checksum,
            local_cache_key=f"oisst_bob_{study_period_start}_{study_period_end}",
            geographic_subset={
                "lat_min": float(lat_min),
                "lat_max": float(lat_max),
                "lon_min": float(lon_min),
                "lon_max": float(lon_max),
            },
            study_period={"start_date": study_period_start, "end_date": study_period_end},
        )

    trans_params: Dict[str, Any] = {
        "r_e_km": 6371.007180918475,
        "min_valid_fraction": 0.50,
    }
    if observation_counts:
        trans_params.update(observation_counts)

    trans_prov = TransformationProvenance(
        mask_source="NOAA OISST official landsea mask",
        spatial_aggregation_method="Spherical quadrangle authalic area weighting",
        temporal_aggregation_convention="ISO 8601 calendar periods with >= 50% temporal completeness",
        area_calculation_method="Exact spherical boundaries (R = 6371.007180918475 km)",
        missing_data_policy="Strict non-imputation; dynamic daily valid area weighting",
        coverage_threshold=0.50,
        transformation_parameters=trans_params,
    )

    anal_prov = AnalysisProvenance(
        model_identifier=f"{analysis_spec.model_name} v{analysis_spec.model_version}",
        model_parameters={
            "harmonic_period_days": analysis_spec.harmonic_period_days,
            "min_observations": analysis_spec.min_observations,
            "reference_time_origin": analysis_spec.reference_time_origin,
        },
        hac_estimator=analysis_spec.hac_estimator,
        bootstrap_method=analysis_spec.bootstrap_method,
        block_length_method=analysis_spec.block_length_selection,
        bootstrap_replications=analysis_spec.bootstrap_replications,
        random_seed=random_seed,
        prot_threshold=analysis_spec.prot_threshold,
        phase_cutoff=analysis_spec.operational_phase_cutoff,
        statistical_classification_method="Two One-Sided Tests (TOST) Equivalence",
    )

    soft_prov = capture_software_provenance(
        app_version=app_version,
        captured_at_utc=execution_timestamp_utc,
    )

    scientific_sha256 = compute_scientific_provenance_sha256(
        experiment_id=experiment_id,
        source_provenance=source_prov,
        transformation_provenance=trans_prov,
        analysis_provenance=anal_prov,
    )
    execution_sha256 = compute_execution_lineage_sha256(
        experiment_id=experiment_id,
        software_provenance=soft_prov,
        source_download_timestamp_utc=source_prov.download_timestamp_utc,
    )

    return ExperimentProvenanceRecord(
        experiment_id=experiment_id,
        source_provenance=source_prov,
        transformation_provenance=trans_prov,
        analysis_provenance=anal_prov,
        software_provenance=soft_prov,
        canonical_sha256=scientific_sha256,
        scientific_provenance_sha256=scientific_sha256,
        execution_lineage_sha256=execution_sha256,
    )
