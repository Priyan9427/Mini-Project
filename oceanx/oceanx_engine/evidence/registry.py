"""
Evidence Configuration Registry & Versioning Engine (Implementation 01, Phase 4).

Provides:
- Tenant-isolated creation, retrieval, and immutable versioning (`version = 1, 2, ...`).
- Canonical RFC 8785 configuration comparison distinguishing:
  - `IDENTICAL` (same config_hash)
  - `SAME_EVIDENCE_NEW_REPRESENTATION` (identical composition_hash, different representation_hash)
  - `DIFFERENT_EVIDENCE_COMPOSITION` (different composition_hash)
- Parent-baseline lineage and transformation metadata.
- Persistent validation history (recording both approved and rejected proposals).
- Strict execution gating preventing INVALID, UNSUPPORTED, or NOT_COMPARABLE
  configurations from entering experiment execution.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
)
from oceanx.oceanx_engine.evidence.validator import (
    EvidenceValidationResult,
    ScientificEvidenceValidator,
    ValidationOutcome,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


class RegistryValidationGateError(ValueError):
    """Raised when an invalid, unsupported, or non-comparable configuration is blocked from registration or execution."""

    def __init__(self, message: str, validation_result: EvidenceValidationResult):
        super().__init__(message)
        self.validation_result = validation_result


class RegisteredEvidenceConfig(BaseModel):
    """Persisted record representing one immutable version of an EvidenceConfigSpec."""

    model_config = ConfigDict(extra="forbid")

    config_id: str
    version: int
    tenant_id: str
    name: str
    role: Literal["baseline", "alternative", "standalone"]
    parent_baseline_id: Optional[str] = None
    parent_baseline_version: Optional[int] = None
    config_hash: str
    representation_hash: str
    composition_hash: str
    transformation_metadata: Dict[str, Any] = Field(default_factory=dict)
    latest_validation_outcome: ValidationOutcome
    is_executable: bool
    created_at_utc: str
    config: EvidenceConfigSpec
    latest_validation: Optional[EvidenceValidationResult] = None


class EvidenceDimensionDiff(BaseModel):
    """Structured difference across a single evidence configuration axis."""

    model_config = ConfigDict(extra="forbid")

    dimension: str
    changed: bool
    baseline_value: Any
    candidate_value: Any


class EvidenceComparisonReport(BaseModel):
    """Structured scientific comparison between two evidence configurations."""

    model_config = ConfigDict(extra="forbid")

    baseline_config_id: str
    baseline_version: Optional[int] = None
    baseline_config_hash: str
    candidate_config_id: str
    candidate_version: Optional[int] = None
    candidate_config_hash: str
    relationship_type: Literal[
        "IDENTICAL",
        "SAME_EVIDENCE_NEW_REPRESENTATION",
        "DIFFERENT_EVIDENCE_COMPOSITION",
    ]
    same_evidence_composition: bool
    same_representation: bool
    is_comparable_for_stability: bool
    changed_dimensions: List[str] = Field(default_factory=list)
    dimension_diffs: List[EvidenceDimensionDiff] = Field(default_factory=list)
    summary: str


def _row_to_registered(row: Dict[str, Any], validation_row: Optional[Dict[str, Any]] = None) -> RegisteredEvidenceConfig:
    cfg = EvidenceConfigSpec.model_validate_json(row["config_json"])
    meta = json.loads(row["transformation_metadata_json"] or "{}")
    val_obj = (
        EvidenceValidationResult.model_validate_json(validation_row["result_json"])
        if validation_row is not None
        else None
    )
    return RegisteredEvidenceConfig(
        config_id=row["config_id"],
        version=int(row["version"]),
        tenant_id=row["tenant_id"],
        name=row["name"],
        role=row["role"],
        parent_baseline_id=row["parent_baseline_id"],
        parent_baseline_version=row["parent_baseline_version"],
        config_hash=row["config_hash"],
        representation_hash=row["representation_hash"],
        composition_hash=row["composition_hash"],
        transformation_metadata=meta,
        latest_validation_outcome=ValidationOutcome(row["latest_validation_outcome"]),
        is_executable=bool(row["is_executable"]),
        created_at_utc=row["created_at_utc"],
        config=cfg,
        latest_validation=val_obj,
    )


def _compute_transformation_metadata(
    config: EvidenceConfigSpec,
    baseline: Optional[EvidenceConfigSpec],
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = dict(extra_metadata or {})
    if baseline is None:
        meta.setdefault("derivation", "baseline_or_standalone")
        meta.setdefault("changed_dimensions", [])
        return meta

    diff = compare_evidence_specs(baseline, config)
    meta.setdefault("derivation", "derived_alternative")
    meta["relationship_type"] = diff.relationship_type
    meta["changed_dimensions"] = diff.changed_dimensions
    meta["same_evidence_composition"] = diff.same_evidence_composition
    return meta


def compare_evidence_specs(
    baseline: EvidenceConfigSpec,
    candidate: EvidenceConfigSpec,
    *,
    baseline_version: Optional[int] = None,
    candidate_version: Optional[int] = None,
) -> EvidenceComparisonReport:
    """
    Compare two `EvidenceConfigSpec` objects canonically across all 5 dimensions,
    explicitly distinguishing a new representation of the same evidence from a
    different underlying evidence composition.
    """
    b_rep = baseline.to_canonical_representation_dict()
    c_rep = candidate.to_canonical_representation_dict()
    b_comp = baseline.to_canonical_composition_dict()
    c_comp = candidate.to_canonical_composition_dict()

    b_hash = baseline.config_hash()
    c_hash = candidate.config_hash()
    b_rep_hash = baseline.representation_hash()
    c_rep_hash = candidate.representation_hash()
    b_comp_hash = baseline.composition_hash()
    c_comp_hash = candidate.composition_hash()

    same_comp = b_comp_hash == c_comp_hash
    same_rep = b_rep_hash == c_rep_hash

    diffs: List[EvidenceDimensionDiff] = []
    changed_dims: List[str] = []
    for axis in ("spatial", "temporal", "depth", "sampling"):
        changed = b_rep[axis] != c_rep[axis]
        if changed:
            changed_dims.append(axis)
        diffs.append(EvidenceDimensionDiff(
            dimension=axis,
            changed=changed,
            baseline_value=b_rep[axis],
            candidate_value=c_rep[axis],
        ))

    comp_changed = not same_comp
    if comp_changed:
        changed_dims.append("composition")
    diffs.append(EvidenceDimensionDiff(
        dimension="composition",
        changed=comp_changed,
        baseline_value=b_comp,
        candidate_value=c_comp,
    ))

    if b_hash == c_hash:
        relationship = "IDENTICAL"
        comparable = True
        summary = "Configurations share identical representation and evidence composition."
    elif same_comp:
        relationship = "SAME_EVIDENCE_NEW_REPRESENTATION"
        comparable = (
            b_rep["spatial"]["bounding_box"] == c_rep["spatial"]["bounding_box"]
            and b_rep["temporal"]["start_date"] == c_rep["temporal"]["start_date"]
            and b_rep["temporal"]["end_date"] == c_rep["temporal"]["end_date"]
            and b_rep["depth"]["depth_scope"] == c_rep["depth"]["depth_scope"]
            and b_rep["depth"]["surface_only"] == c_rep["depth"]["surface_only"]
        )
        summary = (
            f"Candidate preserves underlying evidence composition ({b_comp_hash[:12]}) while varying "
            f"representation dimension(s): {changed_dims}."
        )
    else:
        relationship = "DIFFERENT_EVIDENCE_COMPOSITION"
        comparable = False
        summary = (
            "Candidate modifies underlying evidence composition "
            f"(baseline={b_comp_hash[:12]} vs candidate={c_comp_hash[:12]}); "
            "this constitutes a different evidence dataset rather than a pure representation transform."
        )

    return EvidenceComparisonReport(
        baseline_config_id=baseline.config_id or f"evcfg_{b_hash[:16]}",
        baseline_version=baseline_version,
        baseline_config_hash=b_hash,
        candidate_config_id=candidate.config_id or f"evcfg_{c_hash[:16]}",
        candidate_version=candidate_version,
        candidate_config_hash=c_hash,
        relationship_type=relationship,
        same_evidence_composition=same_comp,
        same_representation=same_rep,
        is_comparable_for_stability=comparable,
        changed_dimensions=changed_dims,
        dimension_diffs=diffs,
        summary=summary,
    )


class EvidenceConfigurationRegistry:
    """
    Persistent, versioned registry integrating `ScientificEvidenceValidator`
    with `ExperimentDatabase` SQLite storage.
    """

    def __init__(
        self,
        db: ExperimentDatabase,
        validator: Optional[ScientificEvidenceValidator] = None,
    ):
        self.db = db
        self.validator = validator or ScientificEvidenceValidator()

    def validate_only(
        self,
        config: EvidenceConfigSpec,
        *,
        tenant_id: str = "default_tenant",
        parent_baseline_id: Optional[str] = None,
        parent_baseline_version: Optional[int] = None,
        context: Optional[DatasetCapabilityContext] = None,
        research_question: Optional[str] = None,
        record_history: bool = True,
    ) -> EvidenceValidationResult:
        """
        Validate a configuration (optionally against a registered parent baseline)
        and optionally record the validation result in audit history.
        """
        baseline_spec: Optional[EvidenceConfigSpec] = None
        if parent_baseline_id is not None:
            parent_reg = self.get_configuration(
                parent_baseline_id,
                tenant_id=tenant_id,
                version=parent_baseline_version,
            )
            if parent_reg is None:
                raise KeyError(f"Parent baseline configuration '{parent_baseline_id}' not found.")
            baseline_spec = parent_reg.config

        val_res = self.validator.validate(
            config,
            baseline=baseline_spec,
            context=context,
            research_question=research_question,
        )
        if record_history:
            self.db.save_evidence_validation_record(
                validation_id=val_res.validation_id,
                tenant_id=tenant_id,
                config_id=val_res.config_id,
                config_version=None,
                config_hash=val_res.config_hash,
                baseline_config_id=parent_baseline_id,
                overall_outcome=val_res.overall_outcome.value,
                is_executable=val_res.is_executable,
                primary_reason=val_res.primary_reason,
                result_json=val_res.model_dump_json(),
                validated_at_utc=val_res.validated_at_utc,
            )
        return val_res

    def register_configuration(
        self,
        config: EvidenceConfigSpec,
        *,
        tenant_id: str = "default_tenant",
        role: Literal["baseline", "alternative", "standalone"] = "standalone",
        parent_baseline_id: Optional[str] = None,
        parent_baseline_version: Optional[int] = None,
        context: Optional[DatasetCapabilityContext] = None,
        research_question: Optional[str] = None,
        transformation_metadata: Optional[Dict[str, Any]] = None,
        require_executable: bool = True,
    ) -> RegisteredEvidenceConfig:
        """
        Validate and register an immutable configuration version.

        Always persists the `EvidenceValidationResult` to `evidence_validation_history`
        so rejected configurations remain inspectable. When `require_executable=True`,
        raises `RegistryValidationGateError` if validation returns INVALID, UNSUPPORTED,
        or NOT_COMPARABLE without mutating `evidence_configurations`.
        """
        baseline_reg: Optional[RegisteredEvidenceConfig] = None
        if role == "alternative" and parent_baseline_id is None:
            raise ValueError("Alternative configurations must specify parent_baseline_id.")
        if parent_baseline_id is not None:
            baseline_reg = self.get_configuration(
                parent_baseline_id,
                tenant_id=tenant_id,
                version=parent_baseline_version,
            )
            if baseline_reg is None:
                raise KeyError(f"Parent baseline configuration '{parent_baseline_id}' not found.")
            parent_baseline_version = baseline_reg.version

        val_res = self.validator.validate(
            config,
            baseline=baseline_reg.config if baseline_reg else None,
            context=context,
            research_question=research_question,
        )

        if require_executable and not val_res.is_executable:
            self.db.save_evidence_validation_record(
                validation_id=val_res.validation_id,
                tenant_id=tenant_id,
                config_id=val_res.config_id,
                config_version=None,
                config_hash=val_res.config_hash,
                baseline_config_id=parent_baseline_id,
                overall_outcome=val_res.overall_outcome.value,
                is_executable=False,
                primary_reason=val_res.primary_reason,
                result_json=val_res.model_dump_json(),
                validated_at_utc=val_res.validated_at_utc,
            )
            raise RegistryValidationGateError(
                f"Configuration '{val_res.config_id}' rejected ({val_res.overall_outcome.value}): {val_res.primary_reason}",
                val_res,
            )

        meta = _compute_transformation_metadata(
            config,
            baseline_reg.config if baseline_reg else None,
            extra_metadata=transformation_metadata,
        )
        now_utc = datetime.now(timezone.utc).isoformat()
        cfg_id = config.config_id or val_res.config_id

        version, _created = self.db.save_evidence_configuration_version(
            tenant_id=tenant_id,
            config_id=cfg_id,
            name=config.name,
            role=role,
            parent_baseline_id=parent_baseline_id,
            parent_baseline_version=parent_baseline_version,
            config_hash=val_res.config_hash,
            representation_hash=val_res.representation_hash,
            composition_hash=val_res.composition_hash,
            config_json=config.model_dump_json(),
            transformation_metadata_json=json.dumps(meta, sort_keys=True),
            latest_validation_outcome=val_res.overall_outcome.value,
            is_executable=val_res.is_executable,
            created_at_utc=now_utc,
        )

        self.db.save_evidence_validation_record(
            validation_id=val_res.validation_id,
            tenant_id=tenant_id,
            config_id=cfg_id,
            config_version=version,
            config_hash=val_res.config_hash,
            baseline_config_id=parent_baseline_id,
            overall_outcome=val_res.overall_outcome.value,
            is_executable=val_res.is_executable,
            primary_reason=val_res.primary_reason,
            result_json=val_res.model_dump_json(),
            validated_at_utc=val_res.validated_at_utc,
        )

        row = self.db.get_evidence_configuration(tenant_id, cfg_id, version=version)
        assert row is not None
        val_hist = self.db.list_evidence_validation_history(tenant_id, config_id=cfg_id, limit=1)
        return _row_to_registered(row, val_hist[0] if val_hist else None)

    def get_configuration(
        self,
        config_id: str,
        *,
        tenant_id: str = "default_tenant",
        version: Optional[int] = None,
    ) -> Optional[RegisteredEvidenceConfig]:
        row = self.db.get_evidence_configuration(tenant_id, config_id, version=version)
        if row is None:
            return None
        val_hist = self.db.list_evidence_validation_history(
            tenant_id,
            config_id=config_id,
            config_hash=row["config_hash"],
            limit=1,
        )
        return _row_to_registered(row, val_hist[0] if val_hist else None)

    def get_versions(
        self,
        config_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> List[RegisteredEvidenceConfig]:
        rows = self.db.list_evidence_configuration_versions(tenant_id, config_id)
        out: List[RegisteredEvidenceConfig] = []
        for row in rows:
            val_hist = self.db.list_evidence_validation_history(
                tenant_id,
                config_id=config_id,
                config_hash=row["config_hash"],
                limit=1,
            )
            out.append(_row_to_registered(row, val_hist[0] if val_hist else None))
        return out

    def list_configurations(
        self,
        *,
        tenant_id: str = "default_tenant",
        parent_baseline_id: Optional[str] = None,
        role: Optional[str] = None,
        outcome: Optional[str] = None,
        limit: int = 100,
    ) -> List[RegisteredEvidenceConfig]:
        rows = self.db.list_evidence_configurations(
            tenant_id,
            parent_baseline_id=parent_baseline_id,
            role=role,
            outcome=outcome,
            limit=limit,
        )
        return [_row_to_registered(r) for r in rows]

    def get_validation_history(
        self,
        config_id: str,
        *,
        tenant_id: str = "default_tenant",
        limit: int = 100,
    ) -> List[EvidenceValidationResult]:
        rows = self.db.list_evidence_validation_history(tenant_id, config_id=config_id, limit=limit)
        return [EvidenceValidationResult.model_validate_json(r["result_json"]) for r in rows]

    def compare_registered(
        self,
        baseline_config_id: str,
        candidate_config_id: str,
        *,
        tenant_id: str = "default_tenant",
        baseline_version: Optional[int] = None,
        candidate_version: Optional[int] = None,
    ) -> EvidenceComparisonReport:
        b_reg = self.get_configuration(baseline_config_id, tenant_id=tenant_id, version=baseline_version)
        if b_reg is None:
            raise KeyError(f"Baseline configuration '{baseline_config_id}' not found.")
        c_reg = self.get_configuration(candidate_config_id, tenant_id=tenant_id, version=candidate_version)
        if c_reg is None:
            raise KeyError(f"Candidate configuration '{candidate_config_id}' not found.")
        return compare_evidence_specs(
            b_reg.config,
            c_reg.config,
            baseline_version=b_reg.version,
            candidate_version=c_reg.version,
        )

    def assert_executable_for_experiment(
        self,
        baseline_config_id: str,
        alternative_config_ids: List[str],
        *,
        tenant_id: str = "default_tenant",
        context: Optional[DatasetCapabilityContext] = None,
    ) -> Tuple[RegisteredEvidenceConfig, List[RegisteredEvidenceConfig], List[EvidenceValidationResult]]:
        """
        Re-verify baseline and all registered alternative configurations against current
        dataset capabilities prior to entering experiment execution. Raises `RegistryValidationGateError`
        on any INVALID, UNSUPPORTED, or NOT_COMPARABLE result.
        """
        b_reg = self.get_configuration(baseline_config_id, tenant_id=tenant_id)
        if b_reg is None:
            raise KeyError(f"Baseline configuration '{baseline_config_id}' not found.")
        b_val = self.validator.validate(b_reg.config, context=context)
        if not b_val.is_executable:
            raise RegistryValidationGateError(
                f"Baseline configuration '{b_reg.config_id}' blocked ({b_val.overall_outcome.value}): {b_val.primary_reason}",
                b_val,
            )

        alt_regs: List[RegisteredEvidenceConfig] = []
        val_results: List[EvidenceValidationResult] = [b_val]
        for aid in alternative_config_ids:
            a_reg = self.get_configuration(aid, tenant_id=tenant_id)
            if a_reg is None:
                raise KeyError(f"Alternative configuration '{aid}' not found.")
            a_val = self.validator.validate(a_reg.config, baseline=b_reg.config, context=context)
            val_results.append(a_val)
            if not a_val.is_executable:
                raise RegistryValidationGateError(
                    f"Alternative configuration '{a_reg.config_id}' blocked ({a_val.overall_outcome.value}): {a_val.primary_reason}",
                    a_val,
                )
            alt_regs.append(a_reg)
        return b_reg, alt_regs, val_results
