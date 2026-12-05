"""
Modular Temporal Representation Generator (Implementation 02, Phase 2B).

Supports:
- Daily, weekly (ISO Monday-Sunday), and monthly (calendar month) aggregation via
  `aggregate_temporal_resolution` with strict calendar-day denominator discipline
- Alternative temporal windows via `extract_temporal_subset`
- Seasonal subset selection (months 1..12 or standard season codes DJF/MAM/JJA/SON/JJAS)
  preserving exact timestamps, geographic masks, and non-imputation invariants.

Never silently introduces missing periods or mutates the baseline dataset.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Union
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    TemporalRepresentationSpec,
    TemporalWindowSpec,
)
from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
from oceanx.oceanx_engine.ingestion.validation import CoordinateError
from oceanx.oceanx_engine.preprocessing.masks import create_analysis_mask, create_valid_sst_mask
from oceanx.oceanx_engine.preprocessing.temporal import (
    aggregate_temporal_resolution,
    extract_temporal_subset,
)
from oceanx.oceanx_engine.representation.builder import attach_baseline_area_accounting
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_gridded_coverage_snapshot,
    make_transformation_id,
)


SEASON_MONTH_MAP: Dict[str, List[int]] = {
    "DJF": [12, 1, 2],
    "MAM": [3, 4, 5],
    "JJA": [6, 7, 8],
    "SON": [9, 10, 11],
    "JJAS": [6, 7, 8, 9],
    "OND": [10, 11, 12],
    "ON": [10, 11],
    "JF": [1, 2],
    "NDJ": [11, 12, 1],
}


def resolve_seasonal_months(selections: Sequence[Union[int, str]]) -> List[int]:
    """Expand seasonal codes (e.g. 'JJAS', 'DJF') or integer months into sorted unique calendar months [1..12]."""
    months: set[int] = set()
    for item in selections:
        if isinstance(item, int):
            if 1 <= item <= 12:
                months.add(item)
            else:
                raise ValueError(f"Invalid calendar month: {item}")
        else:
            code = str(item).strip().upper()
            if code in SEASON_MONTH_MAP:
                months.update(SEASON_MONTH_MAP[code])
            elif code.isdigit() and 1 <= int(code) <= 12:
                months.add(int(code))
            else:
                raise ValueError(f"Unknown season code {item!r}.")
    return sorted(months)


def _filter_seasonal_and_windows(
    ds: xr.Dataset,
    windows: Sequence[TemporalWindowSpec],
    seasonal_selections: Sequence[Union[int, str]],
) -> xr.Dataset:
    """Filter timesteps cleanly to selected temporal windows and/or seasonal months."""
    out = ds.copy(deep=True)
    times = pd.to_datetime(out["time"].values)
    keep_mask = np.ones(len(times), dtype=bool)

    if windows:
        win_mask = np.zeros(len(times), dtype=bool)
        for win in windows:
            s_day = pd.Timestamp(win.start_date).normalize()
            e_exclusive = pd.Timestamp(win.end_date).normalize() + pd.Timedelta(days=1)
            naive_t = times.tz_localize(None) if times.tz is not None else times
            win_mask |= np.asarray((naive_t >= s_day) & (naive_t < e_exclusive), dtype=bool)
        keep_mask &= win_mask

    if seasonal_selections:
        allowed_months = set(resolve_seasonal_months(seasonal_selections))
        season_mask = np.asarray([int(t.month) in allowed_months for t in times], dtype=bool)
        keep_mask &= season_mask

    if not np.any(keep_mask):
        raise CoordinateError("Temporal window/seasonal filtering retained zero observations.")
    return out.isel(time=keep_mask).copy(deep=True)


class TemporalRepresentationGenerator:
    """Generates validated temporal aggregation, window, and seasonal alternatives."""

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def build_config(
        self,
        baseline: EvidenceConfigSpec,
        *,
        aggregation: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        temporal_windows: Optional[List[TemporalWindowSpec]] = None,
        seasonal_selections: Optional[List[Union[int, str]]] = None,
        name: Optional[str] = None,
    ) -> EvidenceConfigSpec:
        b_tm = baseline.representation.temporal
        target_agg = (aggregation or b_tm.aggregation).strip().lower()
        target_start = start_date or b_tm.start_date
        target_end = end_date or b_tm.end_date
        target_windows = list(b_tm.temporal_windows if temporal_windows is None else temporal_windows)
        target_seasons = list(b_tm.seasonal_selections if seasonal_selections is None else seasonal_selections)

        new_tm = TemporalRepresentationSpec(
            start_date=target_start,
            end_date=target_end,
            aggregation=target_agg,  # type: ignore[arg-type]
            sampling_frequency=target_agg,
            temporal_windows=target_windows,
            seasonal_selections=target_seasons,
        )
        new_rep = baseline.representation.model_copy(update={"temporal": new_tm})
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": name or f"Temporal {target_agg} ({target_start}..{target_end})",
                "dimension_role": "temporal_resolution",
                "representation": new_rep,
            }
        )

    def apply(
        self,
        baseline_ds: xr.Dataset,
        baseline_config: EvidenceConfigSpec,
        *,
        aggregation: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        temporal_windows: Optional[List[TemporalWindowSpec]] = None,
        seasonal_selections: Optional[List[Union[int, str]]] = None,
        context: Optional[DatasetCapabilityContext] = None,
        allow_window_change: bool = False,
    ) -> TransformationExecutionResult:
        """Apply temporal aggregation, windowing, or seasonal subsetting with strict provenance."""
        out_cfg = self.build_config(
            baseline_config,
            aggregation=aggregation,
            start_date=start_date,
            end_date=end_date,
            temporal_windows=temporal_windows,
            seasonal_selections=seasonal_selections,
        )
        val_res = self.validator.validate(
            out_cfg,
            baseline=None if allow_window_change else baseline_config,
            context=context,
        )
        if not val_res.is_executable:
            raise ValueError(
                f"Temporal transformation rejected ({val_res.overall_outcome.value}): {val_res.primary_reason}"
            )

        in_snap = compute_gridded_coverage_snapshot(baseline_ds)
        work = attach_baseline_area_accounting(baseline_ds)
        tm = out_cfg.representation.temporal
        sp_period = StudyPeriod(start_date=tm.start_date, end_date=tm.end_date)

        # Subset outer period cleanly first (no boundary leakage)
        work = extract_temporal_subset(work, study_period=sp_period)

        # Apply cadence aggregation before or after window filtering:
        # aggregate_temporal_resolution handles full-period W-MON / MS calendar denominators cleanly
        if tm.aggregation in ("weekly", "monthly"):
            static_var_names = [
                "cell_area_km2",
                "fractional_ocean_coverage",
                "effective_ocean_area_km2",
                "geographic_ocean_mask",
                "excluded_coastal_area_km2",
            ]
            static_vars = {v: work[v].copy(deep=True) for v in static_var_names if v in work}
            time_ds = work.drop_vars(
                [v for v in ["valid_sst_mask", "analysis_mask", "time_dependent_valid_fraction", "valid_ocean_area_km2"] if v in work]
            )
            agg_ds = aggregate_temporal_resolution(
                time_ds,
                target_freq=tm.aggregation,
                study_period=sp_period,
                min_valid_frac=float(out_cfg.representation.spatial.min_valid_fraction),
            )
            for k, v in static_vars.items():
                agg_ds[k] = v
            geo_mask = agg_ds["geographic_ocean_mask"]
            valid_sst = create_valid_sst_mask(agg_ds)
            analysis_msk = create_analysis_mask(geo_mask, valid_sst)
            agg_ds["valid_sst_mask"] = valid_sst
            agg_ds["analysis_mask"] = analysis_msk
            agg_ds["valid_ocean_area_km2"] = xr.where(analysis_msk, agg_ds["cell_area_km2"], 0.0).transpose("time", "lat", "lon")
            agg_ds["time_dependent_valid_fraction"] = xr.where(geo_mask, valid_sst.astype(np.float64), 0.0).transpose("time", "lat", "lon")
            work = agg_ds

        if tm.temporal_windows or tm.seasonal_selections:
            work = _filter_seasonal_and_windows(work, tm.temporal_windows, tm.seasonal_selections)

        work.attrs["representation_id"] = out_cfg.config_id
        work.attrs["dimension_role"] = "temporal_resolution"
        work.attrs["temporal_resolution"] = tm.aggregation
        out_snap = compute_gridded_coverage_snapshot(work)

        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(baseline_config, out_cfg, "temporal"),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or "",
            output_config_hash=out_cfg.config_hash(),
            dimension="temporal",
            changed_dimensions=["temporal"],
            original_parameters=baseline_config.representation.temporal.model_dump(),
            new_parameters=out_cfg.representation.temporal.model_dump(),
            source_dataset_ids=[s.source_dataset_id for s in baseline_config.composition.sources if s.included],
            input_coverage=in_snap,
            output_coverage=out_snap,
            input_observation_count=in_snap.valid_observations,
            output_observation_count=out_snap.valid_observations,
            validation_outcome=val_res.overall_outcome,
            validation_reasons=val_res.reasons,
        ).finalize_hash()

        return TransformationExecutionResult(
            output_config=out_cfg,
            provenance=prov,
            dataset=work,
        )
