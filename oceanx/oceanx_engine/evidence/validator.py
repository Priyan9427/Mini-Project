"""
Scientific Validation Engine for OceanX Evidence Configurations (Implementation 01, Phase 3).

Evaluates whether a proposed `EvidenceConfigSpec` (and optional comparison against a
baseline `EvidenceConfigSpec`) is scientifically defensible given dataset capabilities,
physical geometry, temporal coverage, depth availability, missing-data policy, source
compatibility, and research-question preservation.

Never approves scientifically invalid or non-comparable configurations merely because an
underlying numerical array operation could execute.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple
import uuid

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    NOAA_BASELINE_DATASET_ID,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityStatus,
    DepthScope,
    SourceDatasetRecord,
    SourceSystem,
)
from oceanx.oceanx_engine.orchestration.manifest import (
    SUPPORTED_SPATIAL_ALTERNATIVES,
    validate_domain_spatial_compatibility,
)
from oceanx.oceanx_engine.representation.depth import DEFAULT_DEPTH_BINS
from oceanx.oceanx_engine.representation.subdomain import (
    SpatialSubdomainValidationError,
    validate_spatial_subdomain_bbox,
)
from oceanx.oceanx_engine.representation.temporal_selection import (
    MIN_OBSERVATIONAL_SPAN_DAYS,
    SEASON_MONTH_MAP,
    temporal_selection_mask,
)


class ValidationOutcome(str, Enum):
    """Explicit scientific validation outcomes."""

    VALID = "VALID"
    WARNING = "WARNING"
    NOT_COMPARABLE = "NOT_COMPARABLE"
    UNSUPPORTED = "UNSUPPORTED"
    INVALID = "INVALID"


_OUTCOME_SEVERITY: Dict[ValidationOutcome, int] = {
    ValidationOutcome.VALID: 0,
    ValidationOutcome.WARNING: 1,
    ValidationOutcome.NOT_COMPARABLE: 2,
    ValidationOutcome.UNSUPPORTED: 3,
    ValidationOutcome.INVALID: 4,
}

_KNOWN_SEASON_CODES = frozenset(SEASON_MONTH_MAP)
_VALID_BIN_IDS = {b.bin_id: b for b in DEFAULT_DEPTH_BINS}
_SUBDAILY_FREQS = frozenset({"hourly", "1h", "3h", "6h", "12h", "subdaily", "sub_daily"})


def _worst_outcome(outcomes: List[ValidationOutcome]) -> ValidationOutcome:
    if not outcomes:
        return ValidationOutcome.VALID
    return max(outcomes, key=lambda o: _OUTCOME_SEVERITY[o])


def _parse_iso_date(val: str) -> Optional[date]:
    try:
        return date.fromisoformat(str(val).strip())
    except ValueError:
        return None


def _keeps_same_days(a: TemporalRepresentationSpec, b: TemporalRepresentationSpec) -> bool:
    """True when two selections over one study period keep exactly the same days."""
    if (a.start_date, a.end_date) != (b.start_date, b.end_date):
        return False
    start, end = _parse_iso_date(a.start_date), _parse_iso_date(a.end_date)
    if start is None or end is None or end < start:
        return False
    days = pd.date_range(start, end, freq="D")
    try:
        masks = [temporal_selection_mask(days, t.temporal_windows, t.seasonal_selections) for t in (a, b)]
    except ValueError:
        # An unknown season or malformed window is reported by the temporal rules.
        return False
    return bool((masks[0] == masks[1]).all())


def _bbox_overlaps(a: Dict[str, float], b: Dict[str, float]) -> bool:
    return not (
        a["lat_max"] <= b["lat_min"]
        or b["lat_max"] <= a["lat_min"]
        or a["lon_max"] <= b["lon_min"]
        or b["lon_max"] <= a["lon_min"]
    )


class ValidationRuleFinding(BaseModel):
    """Individual rule evaluation record with an explicit scientific reason."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    dimension: str
    outcome: ValidationOutcome
    reason: str
    details: Dict[str, Any] = Field(default_factory=dict)


class EvidenceValidationResult(BaseModel):
    """Complete scientific validation result for an EvidenceConfigSpec."""

    model_config = ConfigDict(extra="forbid")

    validation_id: str = Field(default_factory=lambda: f"evval_{uuid.uuid4().hex[:12]}")
    config_id: str
    config_hash: str
    representation_hash: str
    composition_hash: str
    baseline_config_id: Optional[str] = None
    baseline_config_hash: Optional[str] = None
    overall_outcome: ValidationOutcome
    is_executable: bool
    is_comparable_to_baseline: Optional[bool] = None
    same_evidence_composition: Optional[bool] = None
    primary_reason: str
    reasons: List[str] = Field(default_factory=list)
    findings: List[ValidationRuleFinding] = Field(default_factory=list)
    validated_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ScientificEvidenceValidator:
    """
    Scientific validation gate checking spatial, temporal, depth, sampling,
    source composition/compatibility, and research-question preservation rules.
    """

    def validate(
        self,
        config: EvidenceConfigSpec,
        *,
        baseline: Optional[EvidenceConfigSpec] = None,
        context: Optional[DatasetCapabilityContext] = None,
        research_question: Optional[str] = None,
    ) -> EvidenceValidationResult:
        """
        Validate a proposed evidence configuration against dataset capabilities
        and an optional parent baseline configuration.
        """
        ctx = context or DatasetCapabilityContext()
        findings: List[ValidationRuleFinding] = []
        rq = (research_question or config.research_question or (baseline.research_question if baseline else None) or "").strip()

        # 1. Source composition & capability rules
        self._validate_source_composition(config, ctx, findings)

        # 2. Spatial representation rules
        self._validate_spatial(config, ctx, findings)

        # 3. Temporal representation & coverage rules
        self._validate_temporal(config, ctx, rq, findings)

        # 4. Depth representation rules
        self._validate_depth(config, ctx, findings)

        # 5. Sampling & missing-data rules
        self._validate_sampling(config, findings)

        # 6. Research-question & baseline comparability rules
        is_comparable: Optional[bool] = None
        same_composition: Optional[bool] = None
        if baseline is not None:
            is_comparable, same_composition = self._validate_baseline_comparability(
                baseline=baseline,
                alternative=config,
                context=ctx,
                research_question=rq,
                findings=findings,
            )

        overall = _worst_outcome([f.outcome for f in findings])
        is_executable = overall in (ValidationOutcome.VALID, ValidationOutcome.WARNING)
        if baseline is not None and is_comparable is False and overall in (ValidationOutcome.VALID, ValidationOutcome.WARNING):
            overall = ValidationOutcome.NOT_COMPARABLE
            is_executable = False

        non_ok_reasons = [
            f"[{f.dimension}:{f.outcome.value}] {f.reason}"
            for f in findings
            if f.outcome != ValidationOutcome.VALID
        ]
        if not non_ok_reasons:
            reasons = ["All spatial, temporal, depth, sampling, and source scientific validity checks passed."]
            primary_reason = reasons[0]
        else:
            reasons = non_ok_reasons
            worst_finding = next((f for f in findings if f.outcome == overall), findings[0])
            primary_reason = f"[{worst_finding.dimension}:{worst_finding.outcome.value}] {worst_finding.reason}"

        return EvidenceValidationResult(
            config_id=config.config_id or f"evcfg_{config.config_hash()[:16]}",
            config_hash=config.config_hash(),
            representation_hash=config.representation_hash(),
            composition_hash=config.composition_hash(),
            baseline_config_id=baseline.config_id if baseline else None,
            baseline_config_hash=baseline.config_hash() if baseline else None,
            overall_outcome=overall,
            is_executable=is_executable,
            is_comparable_to_baseline=is_comparable,
            same_evidence_composition=same_composition,
            primary_reason=primary_reason,
            reasons=reasons,
            findings=findings,
        )

    def _validate_source_composition(
        self,
        config: EvidenceConfigSpec,
        ctx: DatasetCapabilityContext,
        findings: List[ValidationRuleFinding],
    ) -> None:
        comp = config.composition
        included = [s for s in comp.sources if s.included]
        if not included:
            findings.append(ValidationRuleFinding(
                rule_id="SRC_NO_INCLUDED_SOURCES",
                dimension="composition",
                outcome=ValidationOutcome.INVALID,
                reason="Evidence composition must include at least one observational data source.",
            ))
            return

        included_ids = {s.source_dataset_id for s in included}
        excluded_set = set(comp.excluded_sources)
        overlap_inc_exc = included_ids & excluded_set
        if overlap_inc_exc:
            findings.append(ValidationRuleFinding(
                rule_id="SRC_CONFLICTING_INCLUSION_EXCLUSION",
                dimension="composition",
                outcome=ValidationOutcome.INVALID,
                reason=f"Source dataset(s) {sorted(overlap_inc_exc)} cannot be both included and excluded.",
            ))

        systems = {s.source_system for s in included}
        if comp.combination_mode == "multi_source_fusion" and len(systems) > 1:
            findings.append(ValidationRuleFinding(
                rule_id="SRC_CROSS_SENSOR_FUSION_UNSUPPORTED",
                dimension="composition",
                outcome=ValidationOutcome.UNSUPPORTED,
                reason=(
                    "Cross-sensor statistical fusion across heterogeneous ocean observing systems "
                    f"({sorted(s.value for s in systems)}) is UNSUPPORTED; satellite gridded L4 SST, "
                    "drifting ARGO profiles, and fixed RAMA moorings have incompatible observation geometries."
                ),
            ))
        elif len(included) > 1 and comp.combination_mode == "single_source":
            findings.append(ValidationRuleFinding(
                rule_id="SRC_SINGLE_SOURCE_MODE_MISMATCH",
                dimension="composition",
                outcome=ValidationOutcome.INVALID,
                reason="combination_mode='single_source' cannot include multiple source entries.",
            ))

        for src in included:
            if not src.variables:
                findings.append(ValidationRuleFinding(
                    rule_id="SRC_EMPTY_VARIABLES",
                    dimension="composition",
                    outcome=ValidationOutcome.INVALID,
                    reason=f"Source '{src.source_dataset_id}' must declare at least one physical variable.",
                ))
            if src.source_system == SourceSystem.UNKNOWN:
                findings.append(ValidationRuleFinding(
                    rule_id="SRC_UNKNOWN_SYSTEM",
                    dimension="composition",
                    outcome=ValidationOutcome.INVALID,
                    reason=f"Source '{src.source_dataset_id}' specifies an UNKNOWN observing system.",
                ))
            if src.source_system in (SourceSystem.ARGO, SourceSystem.RAMA):
                rec = ctx.registered_sources.get(src.source_dataset_id)
                if rec is None:
                    findings.append(ValidationRuleFinding(
                        rule_id="SRC_UNREGISTERED_IN_SITU",
                        dimension="composition",
                        outcome=ValidationOutcome.UNSUPPORTED if comp.combination_mode != "multi_source_descriptive" else ValidationOutcome.WARNING,
                        reason=(
                            f"In-situ source '{src.source_dataset_id}' ({src.source_system.value}) lacks ingested catalog metadata "
                            "in the multisource registry; gridded statistical stability inference is UNSUPPORTED for unharmonized in-situ sources."
                        ),
                    ))
                else:
                    if comp.combination_mode == "single_source":
                        findings.append(ValidationRuleFinding(
                            rule_id="SRC_IN_SITU_TOST_UNSUPPORTED",
                            dimension="composition",
                            outcome=ValidationOutcome.UNSUPPORTED,
                            reason=(
                                f"Standalone PMBB/TOST gridded stability inference for '{src.source_dataset_id}' "
                                f"({rec.observation_geometry.value}) is UNSUPPORTED; use /api/v1/sources descriptive colocation."
                            ),
                        ))
            elif src.source_system == SourceSystem.NOAA_OISST:
                allowed_noaa_vars = {"sst", "anom", "err", "ice"}
                unknown_vars = {v.lower() for v in src.variables} - allowed_noaa_vars
                if unknown_vars:
                    findings.append(ValidationRuleFinding(
                        rule_id="SRC_UNKNOWN_OISST_VARIABLE",
                        dimension="composition",
                        outcome=ValidationOutcome.INVALID,
                        reason=f"NOAA OISST v2.1 does not provide variable(s): {sorted(unknown_vars)}.",
                    ))

        if comp.combination_mode == "multi_source_descriptive" and len(included) >= 2:
            # Evaluate pairwise compatibility against registered metadata when available
            noaa_record = ctx.registered_sources.get(NOAA_BASELINE_DATASET_ID) or describe_noaa_oisst_source_record(
                lat_min=ctx.available_bbox["lat_min"],
                lat_max=ctx.available_bbox["lat_max"],
                lon_min=ctx.available_bbox["lon_min"],
                lon_max=ctx.available_bbox["lon_max"],
                start_date=config.representation.temporal.start_date,
                end_date=config.representation.temporal.end_date,
            )
            for src in included:
                if src.source_system == SourceSystem.NOAA_OISST:
                    continue
                comp_rec = ctx.registered_sources.get(src.source_dataset_id)
                if comp_rec is not None:
                    rep = evaluate_source_compatibility(noaa_record, comp_rec)
                    if rep.overall_status == CompatibilityStatus.NOT_COMPATIBLE:
                        findings.append(ValidationRuleFinding(
                            rule_id="SRC_COMPAT_NOT_COMPATIBLE",
                            dimension="composition",
                            outcome=ValidationOutcome.NOT_COMPARABLE,
                            reason=(
                                f"Source '{src.source_dataset_id}' is NOT_COMPATIBLE with NOAA OISST baseline: "
                                + "; ".join(d.summary for d in rep.dimensions if d.status == CompatibilityStatus.NOT_COMPATIBLE)
                            ),
                        ))
                    else:
                        findings.append(ValidationRuleFinding(
                            rule_id="SRC_DESCRIPTIVE_ONLY_WARNING",
                            dimension="composition",
                            outcome=ValidationOutcome.WARNING,
                            reason=rep.unsupported_reason or "Cross-sensor combination restricted to non-inferential colocation diagnostics.",
                        ))

        if not any(f.dimension == "composition" for f in findings):
            findings.append(ValidationRuleFinding(
                rule_id="SRC_VALID",
                dimension="composition",
                outcome=ValidationOutcome.VALID,
                reason="Source composition and measurement characteristics are scientifically valid.",
            ))

    def _validate_spatial(
        self,
        config: EvidenceConfigSpec,
        ctx: DatasetCapabilityContext,
        findings: List[ValidationRuleFinding],
    ) -> None:
        sp = config.representation.spatial
        bbox = sp.bounding_box
        required_keys = {"lat_min", "lat_max", "lon_min", "lon_max"}
        if not required_keys.issubset(bbox.keys()):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_MISSING_BOUNDS",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason=f"Spatial bounding_box must include keys {sorted(required_keys)}.",
            ))
            return

        lat_min = float(bbox["lat_min"])
        lat_max = float(bbox["lat_max"])
        lon_min = float(bbox["lon_min"])
        lon_max = float(bbox["lon_max"])

        if not all(math.isfinite(v) for v in (lat_min, lat_max, lon_min, lon_max)):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_NONFINITE",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason="Bounding box coordinates must all be finite numbers.",
            ))
            return

        if lat_min < -90.0 or lat_max > 90.0 or lat_max <= lat_min or lon_max <= lon_min or lon_min < -180.0 or lon_max > 360.0:
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_INVERTED_OR_OUT_OF_RANGE",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason=f"Invalid geographic bounds: lat=[{lat_min}, {lat_max}], lon=[{lon_min}, {lon_max}].",
            ))
            return

        if not _bbox_overlaps(bbox, ctx.available_bbox):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_DISJOINT_FROM_DATASET",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason=(
                    f"Requested bounding box {bbox} has zero geographic overlap with available dataset "
                    f"domain {ctx.available_bbox}."
                ),
            ))
            return

        if (
            lat_min < ctx.available_bbox["lat_min"] - 1e-6
            or lat_max > ctx.available_bbox["lat_max"] + 1e-6
            or lon_min < ctx.available_bbox["lon_min"] - 1e-6
            or lon_max > ctx.available_bbox["lon_max"] + 1e-6
        ):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_EXCEEDS_AVAILABLE_DOMAIN",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason=(
                    f"Requested bounding box {bbox} extends outside verified dataset coverage "
                    f"{ctx.available_bbox}; extrapolation beyond observed domain is prohibited."
                ),
            ))
            return

        if not (0.0 < float(sp.min_valid_fraction) <= 1.0):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_INVALID_MIN_FRACTION",
                dimension="spatial",
                outcome=ValidationOutcome.INVALID,
                reason=f"min_valid_fraction must lie within (0.0, 1.0], got {sp.min_valid_fraction}.",
            ))

        included_noaa = any(s.included and s.source_system == SourceSystem.NOAA_OISST for s in config.composition.sources)
        if included_noaa:
            if sp.grid_resolution_deg is None or not math.isfinite(sp.grid_resolution_deg) or sp.grid_resolution_deg <= 0.0:
                findings.append(ValidationRuleFinding(
                    rule_id="SPATIAL_MISSING_RESOLUTION",
                    dimension="spatial",
                    outcome=ValidationOutcome.INVALID,
                    reason="Gridded NOAA OISST configuration requires a positive finite grid_resolution_deg.",
                ))
                return

            res = round(float(sp.grid_resolution_deg), 4)
            native_res = float(ctx.native_spatial_resolution_deg)
            if res < native_res - 1e-6:
                findings.append(ValidationRuleFinding(
                    rule_id="SPATIAL_UPSAMPLING_FORBIDDEN",
                    dimension="spatial",
                    outcome=ValidationOutcome.INVALID,
                    reason=(
                        f"Requested spatial resolution {res}° is finer than native source resolution "
                        f"{native_res}°; spatial upsampling/downscaling invents sub-grid detail."
                    ),
                ))
                return

            # Check divisibility on native 0.25° grid
            is_native = abs(res - native_res) < 1e-6
            if is_native:
                try:
                    validate_domain_spatial_compatibility(lat_min, lat_max, lon_min, lon_max, [])
                except ValueError as exc:
                    findings.append(ValidationRuleFinding(
                        rule_id="SPATIAL_GRID_MISALIGNED",
                        dimension="spatial",
                        outcome=ValidationOutcome.INVALID,
                        reason=str(exc),
                    ))
                    return
                if sp.spatial_aggregation == "coarsen_conservative":
                    findings.append(ValidationRuleFinding(
                        rule_id="SPATIAL_AGGREGATION_NATIVE_CONFLICT",
                        dimension="spatial",
                        outcome=ValidationOutcome.WARNING,
                        reason="spatial_aggregation='coarsen_conservative' specified on native 0.25° resolution (no coarsening factor > 1).",
                    ))
            else:
                if round(res, 2) not in SUPPORTED_SPATIAL_ALTERNATIVES:
                    findings.append(ValidationRuleFinding(
                        rule_id="SPATIAL_RESOLUTION_UNSUPPORTED",
                        dimension="spatial",
                        outcome=ValidationOutcome.UNSUPPORTED,
                        reason=(
                            f"Grid resolution {res}° is not in supported conservative coarsening resolutions "
                            f"{(native_res, *SUPPORTED_SPATIAL_ALTERNATIVES)}."
                        ),
                    ))
                    return
                try:
                    validate_domain_spatial_compatibility(lat_min, lat_max, lon_min, lon_max, [res])
                except ValueError as exc:
                    findings.append(ValidationRuleFinding(
                        rule_id="SPATIAL_FACTOR_INCOMPATIBLE",
                        dimension="spatial",
                        outcome=ValidationOutcome.INVALID,
                        reason=str(exc),
                    ))
                    return

            # Check coarse cell count warning (< 4x4 coarse cells)
            n_lat_cells = int(round((lat_max - lat_min) / res))
            n_lon_cells = int(round((lon_max - lon_min) / res))
            if min(n_lat_cells, n_lon_cells) < 2:
                findings.append(ValidationRuleFinding(
                    rule_id="SPATIAL_DOMAIN_TOO_SMALL",
                    dimension="spatial",
                    outcome=ValidationOutcome.WARNING,
                    reason=(
                        f"Coarsened grid yields only {n_lat_cells}x{n_lon_cells} cells at {res}°; "
                        "regional representation variance may be overly coarse."
                    ),
                ))

        if not any(f.dimension == "spatial" for f in findings):
            findings.append(ValidationRuleFinding(
                rule_id="SPATIAL_VALID",
                dimension="spatial",
                outcome=ValidationOutcome.VALID,
                reason="Spatial bounding box, grid resolution, aggregation, and mask satisfy compatibility rules.",
            ))

    def _validate_temporal(
        self,
        config: EvidenceConfigSpec,
        ctx: DatasetCapabilityContext,
        research_question: str,
        findings: List[ValidationRuleFinding],
    ) -> None:
        tm = config.representation.temporal
        start_d = _parse_iso_date(tm.start_date)
        end_d = _parse_iso_date(tm.end_date)
        if start_d is None or end_d is None:
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_MALFORMED_DATE",
                dimension="temporal",
                outcome=ValidationOutcome.INVALID,
                reason=f"Invalid calendar date(s): start_date={tm.start_date!r}, end_date={tm.end_date!r}.",
            ))
            return

        if end_d <= start_d:
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_NONPOSITIVE_SPAN",
                dimension="temporal",
                outcome=ValidationOutcome.INVALID,
                reason=f"end_date ({tm.end_date}) must be strictly after start_date ({tm.start_date}).",
            ))
            return

        span_days = (end_d - start_d).days + 1

        if ctx.available_start_date and ctx.available_end_date:
            av_s = _parse_iso_date(ctx.available_start_date)
            av_e = _parse_iso_date(ctx.available_end_date)
            if av_s and av_e:
                ov_s = max(start_d, av_s)
                ov_e = min(end_d, av_e)
                if ov_e < ov_s:
                    findings.append(ValidationRuleFinding(
                        rule_id="TEMP_NO_ARCHIVE_OVERLAP",
                        dimension="temporal",
                        outcome=ValidationOutcome.INVALID,
                        reason=(
                            f"Requested period {tm.start_date}..{tm.end_date} does not overlap available archive "
                            f"{ctx.available_start_date}..{ctx.available_end_date}."
                        ),
                    ))
                    return
                if start_d < av_s or end_d > av_e:
                    findings.append(ValidationRuleFinding(
                        rule_id="TEMP_PARTIAL_ARCHIVE_COVERAGE",
                        dimension="temporal",
                        outcome=ValidationOutcome.WARNING,
                        reason=(
                            f"Requested period {tm.start_date}..{tm.end_date} extends outside verified archive "
                            f"{ctx.available_start_date}..{ctx.available_end_date}."
                        ),
                    ))

        # Sampling frequency vs native cadence check
        freq_norm = tm.sampling_frequency.strip().lower()
        if ctx.native_temporal_cadence.lower() == "daily" and freq_norm in _SUBDAILY_FREQS:
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_SUBDAILY_UPSAMPLING_FORBIDDEN",
                dimension="temporal",
                outcome=ValidationOutcome.INVALID,
                reason=f"Sampling frequency '{tm.sampling_frequency}' exceeds native daily archive resolution.",
            ))
            return

        # Temporal window containment check
        for win in tm.temporal_windows:
            ws = _parse_iso_date(win.start_date)
            we = _parse_iso_date(win.end_date)
            if ws is None or we is None or we < ws:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_INVALID_WINDOW",
                    dimension="temporal",
                    outcome=ValidationOutcome.INVALID,
                    reason=f"Temporal window '{win.label}' has invalid dates [{win.start_date}, {win.end_date}].",
                ))
                return
            if ws < start_d or we > end_d:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_WINDOW_OUTSIDE_PERIOD",
                    dimension="temporal",
                    outcome=ValidationOutcome.INVALID,
                    reason=(
                        f"Temporal window '{win.label}' [{win.start_date}, {win.end_date}] lies outside "
                        f"study period [{tm.start_date}, {tm.end_date}]."
                    ),
                ))
                return

        # Seasonal selection check
        if tm.seasonal_selections:
            for item in tm.seasonal_selections:
                if isinstance(item, int):
                    if item < 1 or item > 12:
                        findings.append(ValidationRuleFinding(
                            rule_id="TEMP_INVALID_SEASON_MONTH",
                            dimension="temporal",
                            outcome=ValidationOutcome.INVALID,
                            reason=f"Invalid calendar month in seasonal_selections: {item} (expected 1..12).",
                        ))
                        return
                else:
                    code = str(item).strip().upper()
                    if code not in _KNOWN_SEASON_CODES:
                        findings.append(ValidationRuleFinding(
                            rule_id="TEMP_INVALID_SEASON_CODE",
                            dimension="temporal",
                            outcome=ValidationOutcome.INVALID,
                            reason=f"Unknown seasonal_selections code {item!r}. Expected months 1..12 or {sorted(_KNOWN_SEASON_CODES)}.",
                        ))
                        return

        if (tm.temporal_windows or tm.seasonal_selections) and not self._validate_temporal_selection(
            tm, start_d, end_d, ctx, findings
        ):
            return

        # Minimum temporal span gate
        if span_days < ctx.min_required_days_for_trend:
            if ctx.is_synthetic:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_SYNTHETIC_SHORT_SPAN",
                    dimension="temporal",
                    outcome=ValidationOutcome.WARNING,
                    reason=(
                        f"Synthetic demo span is {span_days} days (< {ctx.min_required_days_for_trend} days); "
                        "observational harmonic trend inference requires >= 1 full annual cycle."
                    ),
                ))
            else:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_INSUFFICIENT_ANNUAL_SPAN",
                    dimension="temporal",
                    outcome=ValidationOutcome.INVALID,
                    reason=(
                        f"Temporal span {span_days} days is below required {ctx.min_required_days_for_trend} days "
                        "(>= 1 full annual cycle required to avoid seasonal-trend confounding)."
                    ),
                ))
                return

        if tm.aggregation == "monthly" and not ctx.is_synthetic:
            approx_months = (end_d.year - start_d.year) * 12 + (end_d.month - start_d.month) + 1
            if approx_months < 12:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_MONTHLY_TOO_FEW_MONTHS",
                    dimension="temporal",
                    outcome=ValidationOutcome.INVALID,
                    reason=f"Monthly aggregation covers only ~{approx_months} months; minimum 12 months required.",
                ))
                return
            if approx_months < 24:
                findings.append(ValidationRuleFinding(
                    rule_id="TEMP_MONTHLY_SHORT_SERIES_WARNING",
                    dimension="temporal",
                    outcome=ValidationOutcome.WARNING,
                    reason=f"Monthly aggregation covers ~{approx_months} months (< 24 months); HAC/bootstrap uncertainty intervals will be wider.",
                ))

        if tm.aggregation == "weekly" and not ctx.is_synthetic and span_days < 28:
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_WEEKLY_TOO_SHORT",
                dimension="temporal",
                outcome=ValidationOutcome.INVALID,
                reason=f"Weekly aggregation over {span_days} days yields fewer than 4 weeks.",
            ))
            return

        if research_question and any(tok in research_question.lower() for tok in ("multi-year", "decadal", "interannual")) and span_days < 730 and not ctx.is_synthetic:
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_RQ_MULTIANNUAL_WARNING",
                dimension="temporal",
                outcome=ValidationOutcome.WARNING,
                reason=f"Research question mentions multi-year/interannual variability, but window spans {span_days} days (< 2 years).",
            ))

        if not any(f.dimension == "temporal" for f in findings):
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_VALID",
                dimension="temporal",
                outcome=ValidationOutcome.VALID,
                reason=f"Temporal domain ({tm.start_date}..{tm.end_date}, {span_days} days, {tm.aggregation}) is valid.",
            ))

    def _validate_temporal_selection(
        self,
        tm: TemporalRepresentationSpec,
        start_d: date,
        end_d: date,
        ctx: DatasetCapabilityContext,
        findings: List[ValidationRuleFinding],
    ) -> bool:
        """Refuse a window or season that cannot give a trend, before anything runs.

        The kept days come from the same mask the materializer applies, so this
        gate and the runtime cannot disagree. Returns False when rejected.
        """

        def reject(rule_id: str, outcome: ValidationOutcome, reason: str) -> bool:
            findings.append(ValidationRuleFinding(
                rule_id=rule_id, dimension="temporal", outcome=outcome, reason=reason,
            ))
            return False

        if tm.aggregation in ("weekly", "monthly"):
            return reject(
                "TEMP_CADENCE_WITH_SELECTION_UNSUPPORTED",
                ValidationOutcome.UNSUPPORTED,
                f"A temporal window or season cannot be combined with {tm.aggregation} aggregation: whole bins are "
                "kept or dropped by their start date, so a bin that straddles the edge mixes excluded days with "
                "included ones. Use daily cadence with the window or season, or change cadence in a separate configuration.",
            )

        # Judge the selection on the days that can exist, not on days outside the archive.
        av_s = _parse_iso_date(ctx.available_start_date) if ctx.available_start_date else None
        av_e = _parse_iso_date(ctx.available_end_date) if ctx.available_end_date else None
        days = pd.date_range(max(start_d, av_s or start_d), min(end_d, av_e or end_d), freq="D")
        kept = days[temporal_selection_mask(days, tm.temporal_windows, tm.seasonal_selections)]

        if len(kept) == 0:
            return reject(
                "TEMP_SELECTION_RETAINS_NOTHING",
                ValidationOutcome.INVALID,
                f"The temporal window/season selection retains no days of {tm.start_date}..{tm.end_date}; "
                "the windows and the seasons do not overlap.",
            )
        if len(kept) == len(days):
            return reject(
                "TEMP_SELECTION_REMOVES_NOTHING",
                ValidationOutcome.INVALID,
                f"The temporal window/season selection removes no days of {tm.start_date}..{tm.end_date}; "
                "it would compare the full record with itself.",
            )
        months = sorted(set(kept.month))
        if len(months) == 1:
            return reject(
                "TEMP_SINGLE_MONTH_SEASON_COLLAPSE",
                ValidationOutcome.INVALID,
                f"The temporal window/season selection keeps a single calendar month (month {months[0]}), which "
                "eliminates the annual cycle needed for Model A harmonic regression.",
            )
        elapsed_days = (kept[-1] - kept[0]).days
        if elapsed_days < MIN_OBSERVATIONAL_SPAN_DAYS:
            reason = (
                f"The temporal window/season selection spans {elapsed_days} days from {kept[0].date()} to "
                f"{kept[-1].date()}; an observational trend needs at least {MIN_OBSERVATIONAL_SPAN_DAYS} days."
            )
            if not ctx.is_synthetic:
                return reject("TEMP_SELECTION_SPAN_TOO_SHORT", ValidationOutcome.INVALID, reason)
            findings.append(ValidationRuleFinding(
                rule_id="TEMP_SELECTION_SPAN_TOO_SHORT",
                dimension="temporal",
                outcome=ValidationOutcome.WARNING,
                reason=f"{reason} Accepted for the synthetic demonstration only.",
            ))
        return True

    def _validate_depth(
        self,
        config: EvidenceConfigSpec,
        ctx: DatasetCapabilityContext,
        findings: List[ValidationRuleFinding],
    ) -> None:
        dp = config.representation.depth
        if dp.min_depth_m is not None and not math.isfinite(dp.min_depth_m):
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_NONFINITE_MIN",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason="min_depth_m must be finite.",
            ))
            return
        if dp.max_depth_m is not None and not math.isfinite(dp.max_depth_m):
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_NONFINITE_MAX",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason="max_depth_m must be finite.",
            ))
            return
        if dp.min_depth_m is not None and (dp.min_depth_m < -5.0 or dp.min_depth_m > 12000.0):
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_OUT_OF_PHYSICAL_BOUNDS",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason=f"min_depth_m={dp.min_depth_m} m is outside physical ocean bounds [-5, 12000] m.",
            ))
            return
        if dp.max_depth_m is not None and (dp.max_depth_m < -5.0 or dp.max_depth_m > 12000.0):
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_OUT_OF_PHYSICAL_BOUNDS",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason=f"max_depth_m={dp.max_depth_m} m is outside physical ocean bounds [-5, 12000] m.",
            ))
            return
        if dp.min_depth_m is not None and dp.max_depth_m is not None and dp.max_depth_m < dp.min_depth_m:
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_INVERTED_RANGE",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason=f"max_depth_m ({dp.max_depth_m}) cannot be less than min_depth_m ({dp.min_depth_m}).",
            ))
            return

        if dp.depth_scope == DepthScope.UNKNOWN:
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_UNKNOWN_SCOPE",
                dimension="depth",
                outcome=ValidationOutcome.INVALID,
                reason="Depth scope cannot be UNKNOWN for a formally registered evidence configuration.",
            ))
            return

        # Check depth bin consistency
        for layer in dp.vertical_layers:
            if layer in _VALID_BIN_IDS:
                spec = _VALID_BIN_IDS[layer]
                if dp.surface_only and spec.depth_scope == DepthScope.SUBSURFACE:
                    findings.append(ValidationRuleFinding(
                        rule_id="DEPTH_LAYER_SURFACE_CONTRADICTION",
                        dimension="depth",
                        outcome=ValidationOutcome.INVALID,
                        reason=f"Vertical layer '{layer}' is subsurface but surface_only=True was declared.",
                    ))
                    return

        included_systems = {s.source_system for s in config.composition.sources if s.included}
        only_oisst = included_systems == {SourceSystem.NOAA_OISST}
        if only_oisst:
            requests_subsurface = (
                not dp.surface_only
                or dp.depth_scope != DepthScope.SATELLITE_SURFACE
                or (dp.min_depth_m is not None and dp.min_depth_m > 1.0)
                or (dp.max_depth_m is not None and dp.max_depth_m > 1.0)
                or any(layer in _VALID_BIN_IDS and _VALID_BIN_IDS[layer].depth_scope == DepthScope.SUBSURFACE for layer in dp.vertical_layers)
            )
            if requests_subsurface:
                findings.append(ValidationRuleFinding(
                    rule_id="DEPTH_OISST_SUBSURFACE_UNSUPPORTED",
                    dimension="depth",
                    outcome=ValidationOutcome.UNSUPPORTED,
                    reason=(
                        "NOAA OISST v2.1 represents surface/foundation SST (~0.2 m) only; subsurface depth "
                        f"intervals [{dp.min_depth_m}, {dp.max_depth_m}] m and vertical profiles are UNSUPPORTED on OISST."
                    ),
                ))
                return

        if dp.depth_scope not in ctx.available_depth_scopes and not only_oisst:
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_SCOPE_UNAVAILABLE_IN_CONTEXT",
                dimension="depth",
                outcome=ValidationOutcome.WARNING,
                reason=(
                    f"Requested depth scope '{dp.depth_scope.value}' requires in-situ source verification against "
                    f"context available scopes {[d.value for d in ctx.available_depth_scopes]}."
                ),
            ))

        if not any(f.dimension == "depth" for f in findings):
            findings.append(ValidationRuleFinding(
                rule_id="DEPTH_VALID",
                dimension="depth",
                outcome=ValidationOutcome.VALID,
                reason=f"Depth configuration ({dp.depth_scope.value}, surface_only={dp.surface_only}) matches source vertical capabilities.",
            ))

    def _validate_sampling(
        self,
        config: EvidenceConfigSpec,
        findings: List[ValidationRuleFinding],
    ) -> None:
        sm = config.representation.sampling

        if sm.missing_data_policy in ("zero_fill", "linear_interpolate"):
            findings.append(ValidationRuleFinding(
                rule_id="SAMP_IMPUTATION_FORBIDDEN",
                dimension="sampling",
                outcome=ValidationOutcome.INVALID,
                reason=(
                    f"missing_data_policy='{sm.missing_data_policy}' violates OceanX's strict non-imputation invariant "
                    "(land/missing SST cells must remain NaN and never be zero-filled or silently interpolated)."
                ),
            ))
            return

        if not math.isfinite(sm.sampling_density) or sm.sampling_density <= 0.0 or sm.sampling_density > 1.0:
            findings.append(ValidationRuleFinding(
                rule_id="SAMP_DENSITY_OUT_OF_RANGE",
                dimension="sampling",
                outcome=ValidationOutcome.INVALID,
                reason=f"sampling_density must lie in (0.0, 1.0], got {sm.sampling_density}.",
            ))
            return

        if sm.sampling_seed is not None and sm.sampling_seed < 0:
            findings.append(ValidationRuleFinding(
                rule_id="SAMP_NEGATIVE_SEED",
                dimension="sampling",
                outcome=ValidationOutcome.INVALID,
                reason=f"sampling_seed must be non-negative, got {sm.sampling_seed}.",
            ))
            return

        if sm.mode == "full" and sm.sampling_density < 1.0 - 1e-9:
            findings.append(ValidationRuleFinding(
                rule_id="SAMP_MODE_DENSITY_CONTRADICTION",
                dimension="sampling",
                outcome=ValidationOutcome.INVALID,
                reason=f"sampling.mode='full' conflicts with sampling_density={sm.sampling_density} (< 1.0).",
            ))
            return

        if sm.mode == "controlled_subsample":
            if sm.sampling_strategy == "full" and sm.sampling_density < 1.0 - 1e-9:
                findings.append(ValidationRuleFinding(
                    rule_id="SAMP_STRATEGY_FULL_CONFLICT",
                    dimension="sampling",
                    outcome=ValidationOutcome.INVALID,
                    reason="controlled_subsample with density < 1.0 must specify stratified_observation, spatial_pixel, or temporal_random.",
                ))
                return
            if sm.sampling_density < 0.15:
                findings.append(ValidationRuleFinding(
                    rule_id="SAMP_EXTREME_SPARSITY_WARNING",
                    dimension="sampling",
                    outcome=ValidationOutcome.WARNING,
                    reason=(
                        f"sampling_density={sm.sampling_density:.0%} retains under 15% of observations; "
                        "regression coverage and bootstrap precision may degrade severely."
                    ),
                ))

        if not any(f.dimension == "sampling" for f in findings):
            findings.append(ValidationRuleFinding(
                rule_id="SAMP_VALID",
                dimension="sampling",
                outcome=ValidationOutcome.VALID,
                reason="Sampling representation and missing-data policy comply with non-imputation constraints.",
            ))

    def _validate_baseline_comparability(
        self,
        *,
        baseline: EvidenceConfigSpec,
        alternative: EvidenceConfigSpec,
        context: DatasetCapabilityContext,
        research_question: str,
        findings: List[ValidationRuleFinding],
    ) -> Tuple[bool, bool]:
        """
        Verify whether `alternative` represents the same underlying evidence as `baseline`
        and preserves comparability for representation stability testing.
        Returns `(is_comparable, same_evidence_composition)`.
        """
        base_comp_hash = baseline.composition_hash()
        alt_comp_hash = alternative.composition_hash()
        same_composition = base_comp_hash == alt_comp_hash

        if not same_composition:
            findings.append(ValidationRuleFinding(
                rule_id="COMP_DIFFERENT_EVIDENCE_COMPOSITION",
                dimension="comparability",
                outcome=ValidationOutcome.NOT_COMPARABLE,
                reason=(
                    "Alternative configuration changes underlying Evidence Composition "
                    f"(baseline composition_hash={base_comp_hash[:12]} vs candidate={alt_comp_hash[:12]}). "
                    "OceanX representation-stability comparisons hold evidence composition fixed; changing "
                    "sources, variables, or composition subsets produces a different evidence dataset."
                ),
                details={
                    "baseline_composition_hash": base_comp_hash,
                    "alternative_composition_hash": alt_comp_hash,
                },
            ))
            return False, False

        # Domain & temporal bounds comparability against baseline
        b_bbox = baseline.representation.spatial.bounding_box
        a_bbox = alternative.representation.spatial.bounding_box
        if not _bbox_overlaps(b_bbox, a_bbox):
            findings.append(ValidationRuleFinding(
                rule_id="COMP_DISJOINT_SPATIAL_DOMAIN",
                dimension="comparability",
                outcome=ValidationOutcome.NOT_COMPARABLE,
                reason=f"Alternative domain {a_bbox} does not overlap baseline domain {b_bbox}.",
            ))
            return False, True

        if b_bbox != a_bbox:
            if alternative.dimension_role != "spatial_subdomain":
                findings.append(ValidationRuleFinding(
                    rule_id="COMP_CHANGED_SPATIAL_DOMAIN",
                    dimension="comparability",
                    outcome=ValidationOutcome.NOT_COMPARABLE,
                    reason=(
                        f"Alternative bounding_box {a_bbox} alters geographic support relative to baseline {b_bbox}; "
                        "regionally averaged findings are not directly comparable. An intentional nested "
                        "subdomain must declare dimension_role='spatial_subdomain'."
                    ),
                ))
                return False, True

            try:
                validate_spatial_subdomain_bbox(a_bbox, b_bbox)
            except SpatialSubdomainValidationError as exc:
                rule_id = {
                    "NOT_NESTED": "COMP_SUBDOMAIN_NOT_NESTED",
                    "NOT_GRID_ALIGNED": "COMP_SUBDOMAIN_NOT_GRID_ALIGNED",
                    "NOT_A_SUBDOMAIN": "COMP_SUBDOMAIN_IDENTICAL_TO_BASELINE",
                    "INVERTED_OR_EMPTY": "COMP_SUBDOMAIN_INVALID_BOUNDS",
                    "MISSING_KEYS": "COMP_SUBDOMAIN_INVALID_BOUNDS",
                    "NONFINITE": "COMP_SUBDOMAIN_INVALID_BOUNDS",
                }.get(exc.code, "COMP_SUBDOMAIN_INVALID")
                findings.append(ValidationRuleFinding(
                    rule_id=rule_id,
                    dimension="comparability",
                    outcome=ValidationOutcome.NOT_COMPARABLE,
                    reason=(
                        f"Explicit spatial_subdomain alternative {a_bbox} violates the controlled "
                        f"nested-subdomain contract relative to baseline {b_bbox}: {exc}"
                    ),
                    details={
                        "validation_code": exc.code,
                        "baseline_bounding_box": b_bbox,
                        "alternative_bounding_box": a_bbox,
                    },
                ))
                return False, True

            findings.append(ValidationRuleFinding(
                rule_id="COMP_EXPLICIT_NESTED_SUBDOMAIN",
                dimension="comparability",
                outcome=ValidationOutcome.WARNING,
                reason=(
                    f"Alternative bounding_box {a_bbox} is an explicit, strictly nested, native-grid-aligned "
                    f"subdomain of baseline {b_bbox}. The estimand is the area-weighted regional mean over "
                    "restricted geographic support, not the full-domain mean; this is a controlled "
                    "geographic-sensitivity comparison, not an identical-support replicate."
                ),
                details={
                    "baseline_bounding_box": b_bbox,
                    "alternative_bounding_box": a_bbox,
                    "estimand_scope": "nested_subdomain_area_weighted_mean",
                },
            ))

        b_tm = baseline.representation.temporal
        a_tm = alternative.representation.temporal
        if (b_tm.start_date, b_tm.end_date) != (a_tm.start_date, a_tm.end_date):
            findings.append(ValidationRuleFinding(
                rule_id="COMP_CHANGED_STUDY_PERIOD",
                dimension="comparability",
                outcome=ValidationOutcome.NOT_COMPARABLE,
                reason=(
                    f"Alternative study period [{a_tm.start_date}, {a_tm.end_date}] differs from baseline "
                    f"[{b_tm.start_date}, {b_tm.end_date}], confounding secular trend comparison."
                ),
            ))
            return False, True

        # Depth compatibility
        b_dp = baseline.representation.depth
        a_dp = alternative.representation.depth
        if b_dp.depth_scope != a_dp.depth_scope or b_dp.surface_only != a_dp.surface_only:
            findings.append(ValidationRuleFinding(
                rule_id="COMP_DEPTH_REGIME_MISMATCH",
                dimension="comparability",
                outcome=ValidationOutcome.NOT_COMPARABLE,
                reason=(
                    f"Depth regime mismatch between baseline ({b_dp.depth_scope.value}, surface_only={b_dp.surface_only}) "
                    f"and alternative ({a_dp.depth_scope.value}, surface_only={a_dp.surface_only})."
                ),
            ))
            return False, True

        # Research question preservation
        if (
            baseline.research_question
            and alternative.research_question
            and baseline.research_question.strip().lower() != alternative.research_question.strip().lower()
        ):
            findings.append(ValidationRuleFinding(
                rule_id="COMP_RESEARCH_QUESTION_DRIFT",
                dimension="comparability",
                outcome=ValidationOutcome.NOT_COMPARABLE,
                reason=(
                    "Alternative configuration alters the scientific research_question relative to baseline, "
                    "invalidating paired representation stability comparison."
                ),
            ))
            return False, True

        # Identical representation check
        if baseline.representation_hash() == alternative.representation_hash():
            findings.append(ValidationRuleFinding(
                rule_id="COMP_IDENTICAL_TO_BASELINE",
                dimension="comparability",
                outcome=ValidationOutcome.WARNING,
                reason="Alternative configuration is canonically identical to the parent baseline configuration.",
            ))
            return True, True

        # Check multi-axis warning (encouraging OFAT discipline while permitting valid joint alternatives)
        changed_axes: List[str] = []
        if alternative.representation.temporal.aggregation != b_tm.aggregation:
            changed_axes.append("temporal")
        if alternative.representation.spatial.grid_resolution_deg != baseline.representation.spatial.grid_resolution_deg:
            changed_axes.append("spatial")
        if alternative.representation.sampling.sampling_density != baseline.representation.sampling.sampling_density:
            changed_axes.append("sampling")
        if b_bbox != a_bbox:
            changed_axes.append("spatial_subdomain")
        a_tm = alternative.representation.temporal
        if (
            a_tm.temporal_windows != b_tm.temporal_windows
            or a_tm.seasonal_selections != b_tm.seasonal_selections
        ):
            changed_axes.append("temporal_window")
            if changed_axes == ["temporal_window"] and _keeps_same_days(a_tm, b_tm):
                findings.append(ValidationRuleFinding(
                    rule_id="COMP_SELECTION_SAME_DAYS_AS_BASELINE",
                    dimension="comparability",
                    outcome=ValidationOutcome.INVALID,
                    reason=(
                        "The alternative window/season selection keeps exactly the same days as the baseline, "
                        "so the comparison would test the data against itself."
                    ),
                ))
                return True, True
        if len(changed_axes) > 1:
            findings.append(ValidationRuleFinding(
                rule_id="COMP_MULTIFACTOR_VARIATION_WARNING",
                dimension="comparability",
                outcome=ValidationOutcome.WARNING,
                reason=(
                    f"Alternative modifies multiple representation axes simultaneously ({changed_axes}) relative to baseline; "
                    "single-factor attribution cannot uniquely isolate one factor."
                ),
                details={"changed_axes": changed_axes},
            ))
        else:
            findings.append(ValidationRuleFinding(
                rule_id="COMP_VALID",
                dimension="comparability",
                outcome=ValidationOutcome.VALID,
                reason=(
                    "Alternative configuration preserves evidence composition and research question while testing a "
                    f"valid representation transformation ({changed_axes or ['representation_parameter']})."
                ),
                details={"changed_axes": changed_axes},
            ))
        return True, True
