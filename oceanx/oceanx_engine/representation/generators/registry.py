"""
Persistent Transformation Registry & Deterministic Replay Engine (Implementation 02, Phase 4).

Persists `TransformationProvenanceRecord` entries in `ExperimentDatabase` (`transformation_records`)
and enables deterministic replay from `(parent_config, new_parameters, deterministic_seed)` to verify
bit-exact output hashes (`max_abs_diff == 0.0`).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import xarray as xr

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    FormalRepresentationSpec,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
)
from oceanx.oceanx_engine.representation.generators.protocol import materialize_gridded_configuration


def _sanitize_finite_float(val: Any) -> Optional[float]:
    """Return finite float or None when input is NaN/Inf/None."""
    if val is None:
        return None
    try:
        fval = float(val)
    except (TypeError, ValueError):
        return None
    return fval if math.isfinite(fval) else None


class TransformationReplayReport(BaseModel):
    """Parity report verifying deterministic replay of a persisted transformation record."""

    model_config = ConfigDict(extra="forbid")

    transformation_id: str
    expected_output_hash: str
    replayed_output_hash: str
    expected_canonical_sha256: str
    replayed_canonical_sha256: str
    hash_parity_verified: bool
    observation_count_verified: bool
    max_abs_diff: Optional[float] = 0.0
    replay_verified: Optional[bool] = None
    replay_status: Optional[Literal["VERIFIED", "HASH_MISMATCH", "NUMERICAL_FAILURE"]] = None
    diagnostic_message: Optional[str] = None

    @field_validator("max_abs_diff", mode="before")
    @classmethod
    def _reject_non_finite_diff(cls, v: Any) -> Optional[float]:
        return _sanitize_finite_float(v)

    @model_validator(mode="after")
    def _derive_consistent_status(self) -> "TransformationReplayReport":
        if self.replay_status is None:
            if not self.hash_parity_verified:
                self.replay_status = "HASH_MISMATCH"
            elif self.max_abs_diff is None or not self.observation_count_verified:
                self.replay_status = "NUMERICAL_FAILURE"
            else:
                self.replay_status = "VERIFIED"
        if self.replay_verified is None:
            self.replay_verified = bool(
                self.replay_status == "VERIFIED"
                and self.hash_parity_verified
                and self.observation_count_verified
                and self.max_abs_diff is not None
            )
        if self.replay_status == "NUMERICAL_FAILURE" and not self.diagnostic_message:
            self.diagnostic_message = "Non-finite numerical result or observation mismatch during transformation replay."
        elif self.replay_status == "HASH_MISMATCH" and not self.diagnostic_message:
            self.diagnostic_message = "Transformation replay output or canonical hash mismatch."
        return self


class TransformationRegistry:
    """SQLite-backed registry of transformation provenance records with deterministic replay."""

    def __init__(self, db: ExperimentDatabase):
        self.db = db

    def record(
        self,
        provenance: TransformationProvenanceRecord,
        *,
        tenant_id: str = "default_tenant",
    ) -> TransformationProvenanceRecord:
        """Persist an immutable transformation provenance record."""
        if not provenance.canonical_sha256:
            provenance = provenance.finalize_hash()
        self.db.save_transformation_record(
            transformation_id=provenance.transformation_id,
            tenant_id=tenant_id,
            parent_config_id=provenance.parent_config_id,
            parent_config_hash=provenance.parent_config_hash,
            output_config_id=provenance.output_config_id,
            output_config_hash=provenance.output_config_hash,
            dimension=provenance.dimension,
            transformation_version=provenance.transformation_version,
            validation_outcome=provenance.validation_outcome.value,
            deterministic_seed=provenance.deterministic_seed,
            canonical_sha256=provenance.canonical_sha256,
            record_json=provenance.model_dump_json(),
            created_at_utc=provenance.timestamp_utc,
        )
        return provenance

    def get(
        self,
        transformation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> Optional[TransformationProvenanceRecord]:
        row = self.db.get_transformation_record(tenant_id, transformation_id)
        if row is None:
            return None
        return TransformationProvenanceRecord.model_validate_json(row["record_json"])

    def list(
        self,
        *,
        tenant_id: str = "default_tenant",
        parent_config_id: Optional[str] = None,
        dimension: Optional[str] = None,
        limit: int = 100,
    ) -> List[TransformationProvenanceRecord]:
        rows = self.db.list_transformation_records(
            tenant_id,
            parent_config_id=parent_config_id,
            dimension=dimension,
            limit=limit,
        )
        return [TransformationProvenanceRecord.model_validate_json(r["record_json"]) for r in rows]

    def replay_gridded_transformation(
        self,
        transformation_id: str,
        baseline_ds: xr.Dataset,
        baseline_config: EvidenceConfigSpec,
        target_config: EvidenceConfigSpec,
        *,
        tenant_id: str = "default_tenant",
        context: Optional[DatasetCapabilityContext] = None,
    ) -> TransformationReplayReport:
        """
        Deterministically re-execute a recorded gridded transformation and verify exact
        data SHA-256, provenance SHA-256, observation counts, and zero numerical drift.
        """
        stored = self.get(transformation_id, tenant_id=tenant_id)
        if stored is None:
            raise KeyError(f"Transformation '{transformation_id}' not found.")
        if baseline_config.config_hash() != stored.parent_config_hash:
            raise ValueError(
                f"Parent configuration hash mismatch: expected {stored.parent_config_hash}, "
                f"got {baseline_config.config_hash()}."
            )
        if target_config.config_hash() != stored.output_config_hash:
            raise ValueError(
                f"Target configuration hash mismatch: expected {stored.output_config_hash}, "
                f"got {target_config.config_hash()}."
            )

        replayed: TransformationExecutionResult = materialize_gridded_configuration(
            baseline_ds,
            baseline_config,
            target_config,
            context=context,
        )
        exp_data_hash = stored.output_coverage.data_sha256 or ""
        rep_data_hash = replayed.provenance.output_coverage.data_sha256 or ""
        hash_ok = (
            exp_data_hash == rep_data_hash
            and stored.canonical_sha256 == replayed.provenance.canonical_sha256
        )
        count_ok = stored.output_observation_count == replayed.provenance.output_observation_count

        has_non_finite_inf = False
        if replayed.dataset is not None and "sst" in replayed.dataset.data_vars:
            sst_vals = replayed.dataset["sst"].values
            has_non_finite_inf = bool(np.isinf(sst_vals).any())

        if has_non_finite_inf:
            return TransformationReplayReport(
                transformation_id=stored.transformation_id,
                expected_output_hash=exp_data_hash,
                replayed_output_hash=rep_data_hash,
                expected_canonical_sha256=stored.canonical_sha256,
                replayed_canonical_sha256=replayed.provenance.canonical_sha256,
                hash_parity_verified=hash_ok,
                observation_count_verified=count_ok,
                max_abs_diff=None,
                replay_verified=False,
                replay_status="NUMERICAL_FAILURE",
                diagnostic_message="Replayed gridded SST values contain non-finite +/-Inf entries.",
            )

        if not hash_ok:
            return TransformationReplayReport(
                transformation_id=stored.transformation_id,
                expected_output_hash=exp_data_hash,
                replayed_output_hash=rep_data_hash,
                expected_canonical_sha256=stored.canonical_sha256,
                replayed_canonical_sha256=replayed.provenance.canonical_sha256,
                hash_parity_verified=False,
                observation_count_verified=count_ok,
                max_abs_diff=None,
                replay_verified=False,
                replay_status="HASH_MISMATCH",
                diagnostic_message=(
                    f"Output/provenance hash mismatch: data_sha256 "
                    f"(expected={exp_data_hash}, replayed={rep_data_hash}); "
                    f"canonical_sha256 (expected={stored.canonical_sha256}, "
                    f"replayed={replayed.provenance.canonical_sha256})."
                ),
            )

        diff_val: Optional[float] = 0.0
        diag_msg: Optional[str] = None
        if not count_ok:
            diff_val = None
            status_val: Literal["VERIFIED", "HASH_MISMATCH", "NUMERICAL_FAILURE"] = "NUMERICAL_FAILURE"
            diag_msg = (
                f"Observation count mismatch after replay: expected={stored.output_observation_count}, "
                f"replayed={replayed.provenance.output_observation_count}."
            )
            verified_val = False
        else:
            status_val = "VERIFIED"
            verified_val = True

        return TransformationReplayReport(
            transformation_id=stored.transformation_id,
            expected_output_hash=exp_data_hash,
            replayed_output_hash=rep_data_hash,
            expected_canonical_sha256=stored.canonical_sha256,
            replayed_canonical_sha256=replayed.provenance.canonical_sha256,
            hash_parity_verified=True,
            observation_count_verified=count_ok,
            max_abs_diff=diff_val,
            replay_verified=verified_val,
            replay_status=status_val,
            diagnostic_message=diag_msg,
        )
