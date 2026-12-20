"""
OceanX Reporting Engine
=======================
Generates researcher-readable, publication-ready scientific stability reports
in both Markdown (.md) and structured JSON (.json) formats.

Supports both serialized API export payloads (`ExperimentResultsResponse` +
`ProvenanceResponse`) and raw engine result dictionaries (`ExperimentResult`).
Never fabricates missing measurements or standard errors and delegates
multidimensional attribution directly to the authoritative analysis engine.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from scipy import stats as scipy_stats

from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.calibration import (
    METHOD_STATUS_CALIBRATION_ACCEPTED,
    METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
)
from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
    TOSTResult,
)
from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD


def _num(val: Any) -> Optional[float]:
    """Return finite float value or None (never coerces missing/NaN values to 0.0)."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _int_val(val: Any) -> Optional[int]:
    """Return integer value or None when missing/non-finite."""
    if val is None or isinstance(val, bool):
        return None
    try:
        if isinstance(val, float) and not math.isfinite(val):
            return None
        return int(val)
    except (TypeError, ValueError):
        return None


def _fmt_num(
    val: Any,
    spec: str = ".6f",
    signed: bool = False,
    suffix: str = "",
    missing: str = "Not available",
) -> str:
    """Format finite numeric values cleanly while making missing values explicit."""
    n = _num(val)
    if n is None:
        return missing
    fmt_spec = f"+{spec}" if signed and not spec.startswith("+") else spec
    return f"{n:{fmt_spec}}{suffix}"


def _fmt_int(val: Any, missing: str = "Not available") -> str:
    """Format integer count or return explicit missing marker."""
    iv = _int_val(val)
    return str(iv) if iv is not None else missing


def _fmt_ci(
    lower: Any,
    upper: Any,
    spec: str = ".6f",
    suffix: str = "",
    missing: str = "Not available",
) -> str:
    """Format confidence interval bounds when both endpoints are finite."""
    lo = _num(lower)
    hi = _num(upper)
    if lo is None or hi is None:
        return missing
    lo_s = f"{lo:+{spec}}" if not spec.startswith("+") else f"{lo:{spec}}"
    hi_s = f"{hi:+{spec}}" if not spec.startswith("+") else f"{hi:{spec}}"
    return f"[{lo_s}, {hi_s}]{suffix}"


class StabilityReportGenerator:
    """
    Constructs comprehensive scientific stability reports from OceanX experiment outputs.
    Adheres strictly to the 8-section scientific audit specification.
    """

    def __init__(
        self,
        experiment_data: Dict[str, Any],
        provenance_data: Optional[Dict[str, Any]] = None,
        multisource_data: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize with an exported package (`{"experiment": ..., "provenance": ...}`),
        a serialized `ExperimentResult`, or a serialized `ExperimentResultsResponse`.
        """
        if "experiment" in experiment_data and isinstance(experiment_data["experiment"], dict):
            self.exp = experiment_data["experiment"]
            self.prov = experiment_data.get("provenance") or self.exp.get("provenance") or provenance_data or {}
            ms_from_exp = experiment_data.get("multisource")
            if ms_from_exp is None:
                ms_from_exp = self.exp.get("multisource")
            self._multisource_supplied = (multisource_data is not None) or (ms_from_exp is not None)
            self.multisource = multisource_data if multisource_data is not None else (ms_from_exp or {})
        else:
            self.exp = experiment_data
            self.prov = self.exp.get("provenance") or provenance_data or {}
            ms_from_exp = self.exp.get("multisource")
            self._multisource_supplied = (multisource_data is not None) or (ms_from_exp is not None)
            self.multisource = multisource_data if multisource_data is not None else (ms_from_exp or {})

        self.summary = self.exp.get("summary") or {}
        self.representations = self.exp.get("representations") or {}
        self.comparisons = self.exp.get("comparisons") or {}
        self.manifest = self.exp.get("manifest") or {}
        self.config = self.exp.get("config") or {}
        self.rsi = self.exp.get("rsi")
        self.raw_multi_attr = self.exp.get("multidimensional_attribution")

    def _extract_study_metadata(self) -> Dict[str, Any]:
        """Extract domain, temporal period, PROT, and bootstrap configuration without fabrication."""
        rep0_manifest = (self.manifest.get("representations") or {}).get("REP_0") or {}
        rep0_spec = rep0_manifest.get("representation") or {}
        manifest_analysis = self.manifest.get("analysis_specification") or {}

        src_prov = self.prov.get("source_provenance") or {}
        anal_prov = self.prov.get("analysis_provenance") or {}

        bbox = (
            self.config.get("bounding_box")
            or rep0_spec.get("bounding_box")
            or src_prov.get("geographic_subset")
            or {}
        )
        lat_min = _num(self.config.get("lat_min") if "lat_min" in self.config else bbox.get("lat_min"))
        lat_max = _num(self.config.get("lat_max") if "lat_max" in self.config else bbox.get("lat_max"))
        lon_min = _num(self.config.get("lon_min") if "lon_min" in self.config else bbox.get("lon_min"))
        lon_max = _num(self.config.get("lon_max") if "lon_max" in self.config else bbox.get("lon_max"))

        study_period = rep0_spec.get("study_period") or src_prov.get("study_period") or {}
        start_date = self.config.get("start_date") or study_period.get("start_date")
        end_date = self.config.get("end_date") or study_period.get("end_date")

        prot = _num(self.config.get("prot_threshold"))
        if prot is None:
            prot = _num(manifest_analysis.get("prot_threshold"))
        if prot is None:
            prot = _num(anal_prov.get("prot_threshold"))
        if prot is None:
            for comp in self.comparisons.values():
                st_cls = comp.get("stability_classification") or {}
                tost = comp.get("tost_result") or st_cls.get("tost_result") or {}
                cand = _num(tost.get("prot_threshold") if isinstance(tost, dict) else None)
                if cand is None:
                    cand = _num(st_cls.get("prot_threshold") if isinstance(st_cls, dict) else None)
                if cand is not None:
                    prot = cand
                    break

        boot_reps = _int_val(self.config.get("bootstrap_replications"))
        if boot_reps is None:
            boot_reps = _int_val(manifest_analysis.get("bootstrap_replications"))
        if boot_reps is None:
            boot_reps = _int_val(anal_prov.get("bootstrap_replications"))
        if boot_reps is None:
            for comp in self.comparisons.values():
                p_inf = comp.get("paired_inference") or {}
                boot_reps = _int_val(p_inf.get("n_replications"))
                if boot_reps is not None:
                    break

        region_name = self.config.get("region_name")
        if not region_name:
            if (lat_min, lat_max, lon_min, lon_max) == (5.0, 15.0, 80.0, 90.0):
                region_name = "Bay of Bengal"
            elif None not in (lat_min, lat_max, lon_min, lon_max):
                region_name = f"Domain ({lat_min}°N–{lat_max}°N, {lon_min}°E–{lon_max}°E)"
            else:
                region_name = "Not available"

        exec_mode = self.summary.get("execution_mode")
        if not exec_mode and src_prov:
            prod = str(src_prov.get("product_type") or "")
            surl = str(src_prov.get("source_url") or "")
            exec_mode = "synthetic" if ("Synthetic" in prod or "synthetic" in surl.lower()) else "full_archive"

        default_ds_name = (
            "Synthetic Demonstration Benchmark"
            if exec_mode == "synthetic"
            else "NOAA OISST v2.1 AVHRR-only Daily"
        )

        return {
            "region_name": region_name,
            "lat_min": lat_min,
            "lat_max": lat_max,
            "lon_min": lon_min,
            "lon_max": lon_max,
            "start_date": start_date,
            "end_date": end_date,
            "prot_threshold": prot,
            "bootstrap_replications": boot_reps,
            "dataset_name": src_prov.get("dataset_name") or default_ds_name,
            "product_type": src_prov.get("product_type"),
            "dataset_provider": src_prov.get("dataset_provider"),
            "description": self.manifest.get("description") or self.summary.get("description"),
            "research_question": self.manifest.get("research_question") or self.summary.get("research_question"),
            "execution_mode": exec_mode,
        }

    def _find_comparison(self, rep_id: str) -> Dict[str, Any]:
        """Look up comparison dictionary for `rep_id` using canonical ID or `alternative_id`."""
        comp_id = f"REP_0_vs_{rep_id}"
        if comp_id in self.comparisons and isinstance(self.comparisons[comp_id], dict):
            return self.comparisons[comp_id]
        for comp in self.comparisons.values():
            if isinstance(comp, dict) and comp.get("alternative_id") == rep_id:
                return comp
        return {}

    def _extract_comparison_fields(self, comp: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract normalized comparison metrics cleanly across nested (`ComparisonExecutionResult`)
        and flat (`ComparisonDetailResponse`) payloads without fabricating SEs.
        """
        p_inf = comp.get("paired_inference") or {}
        st_cls = comp.get("stability_classification") or {}
        tost = comp.get("tost_result") or st_cls.get("tost_result") or {}

        delta = _num(p_inf.get("delta_trend"))
        if delta is None:
            delta = _num(comp.get("delta_trend"))
        if delta is None:
            delta = _num(tost.get("delta_trend"))
        if delta is None:
            delta = _num(st_cls.get("delta_trend"))

        paired_se = _num(p_inf.get("paired_se"))
        if paired_se is None:
            paired_se = _num(comp.get("paired_se"))

        se_method = (
            comp.get("se_method")
            or (tost.get("se_method") if isinstance(tost, dict) else None)
            or st_cls.get("uncertainty_method_selected")
            or comp.get("uncertainty_method_selected")
        )

        effective_se = _num(comp.get("effective_se"))
        if effective_se is None and isinstance(tost, dict):
            effective_se = _num(tost.get("se"))

        independent_se = _num(p_inf.get("independent_se_diff"))
        if independent_se is None:
            independent_se = _num(comp.get("independent_se_diff"))
        if independent_se is None and se_method == "independent":
            independent_se = effective_se

        tost_p = _num(st_cls.get("tost_p_value"))
        if tost_p is None and isinstance(tost, dict):
            tost_p = _num(tost.get("tost_p_value"))
        if tost_p is None:
            tost_p = _num(comp.get("tost_p_value"))

        ci_90_lower = _num(tost.get("ci_90_lower")) if isinstance(tost, dict) else None
        ci_90_upper = _num(tost.get("ci_90_upper")) if isinstance(tost, dict) else None
        ci_90_tuple = st_cls.get("paired_ci_90") or comp.get("paired_ci_90")
        if ci_90_lower is None and isinstance(ci_90_tuple, (list, tuple)) and len(ci_90_tuple) == 2:
            ci_90_lower = _num(ci_90_tuple[0])
            ci_90_upper = _num(ci_90_tuple[1])
        if ci_90_lower is None and _num(p_inf.get("paired_ci_90_lower")) is not None and se_method in (None, "paired", "method_b"):
            ci_90_lower = _num(p_inf.get("paired_ci_90_lower"))
            ci_90_upper = _num(p_inf.get("paired_ci_90_upper"))

        ci_95_lower = _num(tost.get("ci_95_lower")) if isinstance(tost, dict) else None
        ci_95_upper = _num(tost.get("ci_95_upper")) if isinstance(tost, dict) else None
        ci_95_tuple = st_cls.get("paired_ci_95") or comp.get("paired_ci_95")
        if ci_95_lower is None and isinstance(ci_95_tuple, (list, tuple)) and len(ci_95_tuple) == 2:
            ci_95_lower = _num(ci_95_tuple[0])
            ci_95_upper = _num(ci_95_tuple[1])

        raw_status = st_cls.get("status") or comp.get("stability_status")
        if raw_status is None:
            comp_exec_status = comp.get("status")
            raw_status = "EVALUATION FAILED" if comp_exec_status == "FAILED" else "Not available"

        is_reversal = bool(
            comp.get("is_directional_reversal")
            or st_cls.get("is_directional_reversal")
            or raw_status == StabilityStatus.DIRECTIONAL_REVERSAL.value
        )

        prot_used = _num(tost.get("prot_threshold")) if isinstance(tost, dict) else None
        if prot_used is None:
            prot_used = _num(st_cls.get("prot_threshold"))

        cov_reduction: Optional[float] = None
        if se_method in ("paired", "method_b") and independent_se is not None and independent_se > 0.0 and paired_se is not None:
            cov_reduction = max(0.0, (1.0 - (paired_se / independent_se)) * 100.0)

        return {
            "delta_trend": delta,
            "effective_se": effective_se,
            "se_method": se_method,
            "uncertainty_method_selected": (
                st_cls.get("uncertainty_method_selected")
                or comp.get("uncertainty_method_selected")
                or se_method
            ),
            "paired_se": paired_se,
            "independent_se": independent_se,
            "se_baseline": _num(p_inf.get("se_baseline")) if _num(p_inf.get("se_baseline")) is not None else _num(comp.get("se_baseline")),
            "se_alternative": _num(p_inf.get("se_alternative")) if _num(p_inf.get("se_alternative")) is not None else _num(comp.get("se_alternative")),
            "se_upper_bound": _num(p_inf.get("se_upper_bound")) if _num(p_inf.get("se_upper_bound")) is not None else _num(comp.get("se_upper_bound")),
            "covariance_reduction_pct": cov_reduction,
            "ci_90_lower": ci_90_lower,
            "ci_90_upper": ci_90_upper,
            "ci_95_lower": ci_95_lower,
            "ci_95_upper": ci_95_upper,
            "tost_p_value": tost_p,
            "stability_status": raw_status,
            "is_directional_reversal": is_reversal,
            "prot_threshold": prot_used,
            "inference_limitations": tost.get("inference_limitations") if isinstance(tost, dict) else None,
            "method_b_evaluation": comp.get("method_b_evaluation") or st_cls.get("method_b_evaluation"),
            "paired_support_summary": comp.get("paired_support_summary") or {},
        }

    def _extract_rep_metrics(self, rep_id: str, rep: Dict[str, Any]) -> Dict[str, Any]:
        """Extract representation trend, SE, amplitude, phase, fit metrics, and observation counts."""
        hac = rep.get("hac_inference") or {}
        reg = rep.get("regional_summary") or {}
        cov = rep.get("coverage_diagnostics") or {}

        n_obs = _int_val(hac.get("n_observations"))
        if n_obs is None:
            n_obs = _int_val(reg.get("n_timesteps"))
        if n_obs is None:
            n_obs = _int_val(rep.get("n_observations"))
        if n_obs is None:
            n_obs = _int_val(cov.get("n_timesteps"))

        trend = _num(hac.get("trend"))
        if trend is None:
            trend = _num(rep.get("regional_trend"))

        hac_se = _num(hac.get("hac_se"))
        if hac_se is None:
            hac_se = _num(rep.get("hac_se"))

        df_ci = _int_val(hac.get("degrees_of_freedom"))
        if df_ci is None and n_obs is not None and n_obs > 4:
            df_ci = n_obs - 4
        t_crit = float(scipy_stats.t.ppf(0.975, df=df_ci)) if (df_ci is not None and df_ci > 0) else 1.96

        ci_95_lower = _num(hac.get("ci_95_lower"))
        if ci_95_lower is None:
            ci_95_lower = _num(rep.get("ci_95_lower"))
        if ci_95_lower is None and trend is not None and hac_se is not None:
            ci_95_lower = trend - t_crit * hac_se

        ci_95_upper = _num(hac.get("ci_95_upper"))
        if ci_95_upper is None:
            ci_95_upper = _num(rep.get("ci_95_upper"))
        if ci_95_upper is None and trend is not None and hac_se is not None:
            ci_95_upper = trend + t_crit * hac_se

        amplitude = _num(hac.get("amplitude"))
        if amplitude is None:
            amplitude = _num(rep.get("seasonal_amplitude"))

        phase = _num(hac.get("phase_radians"))
        if phase is None:
            phase = _num(hac.get("phase"))
        if phase is None:
            phase = _num(rep.get("seasonal_phase_rad"))

        rmse = _num(hac.get("rmse"))
        if rmse is None:
            rmse = _num(rep.get("rmse"))

        r_squared = _num(hac.get("r_squared"))
        if r_squared is None:
            r_squared = _num(rep.get("r_squared"))

        p_value = _num(hac.get("p_value"))
        if p_value is None:
            p_value = _num(rep.get("p_value"))

        t_stat = _num(hac.get("t_stat"))
        if t_stat is None:
            t_stat = _num(rep.get("t_stat"))

        peak_day: Optional[int] = None
        if phase is not None:
            t_cycle = (phase / (2.0 * math.pi)) % 1.0
            peak_day = min(366, max(1, int(round((t_cycle * 365.25) + 1.0))))

        seasonal_diag = cov.get("seasonal_diagnostic") or rep.get("seasonal_diagnostic")
        rep_warnings = rep.get("warnings") if isinstance(rep.get("warnings"), list) else []

        return {
            "rep_id": rep_id,
            "n_observations": n_obs,
            "trend": trend,
            "hac_se": hac_se,
            "p_value": p_value,
            "t_stat": t_stat,
            "ci_95_lower": ci_95_lower,
            "ci_95_upper": ci_95_upper,
            "amplitude": amplitude,
            "phase": phase,
            "peak_day": peak_day,
            "rmse": rmse,
            "r_squared": r_squared,
            "status": rep.get("status"),
            "seasonal_diagnostic": seasonal_diag,
            "warnings": rep_warnings,
        }

    def _resolve_multisource_data(self) -> Dict[str, Any]:
        """Resolve multisource datasets, diagnostics, and limitations from context or SQLite catalog."""
        if getattr(self, "_cached_ms_data", None) is not None:
            return self._cached_ms_data

        ms = dict(self.multisource) if isinstance(self.multisource, dict) else {}

        if not getattr(self, "_multisource_supplied", False):
            try:
                import json
                import sqlite3
                from oceanx.oceanx_engine.config.settings import get_cache_dir, get_data_dir, get_sources_dir

                data_dir = get_data_dir()
                cache_dir = get_cache_dir()
                sources_dir = get_sources_dir()
                db_path = sources_dir / "multisource_catalog.db"
                if db_path.exists():
                    argo_id = None
                    argo_tenant = None
                    exp_tenant = (
                        self.exp.get("tenant_id")
                        or self.summary.get("tenant_id")
                        or ms.get("tenant_id")
                    )
                    tenant_clause = " AND tenant_id = ?" if exp_tenant else ""
                    tenant_params = (exp_tenant,) if exp_tenant else ()
                    # WAL-aware read-only connection: omit immutable=1 so committed WAL frames are visible.
                    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=30.0)
                    cur = None
                    try:
                        conn.row_factory = sqlite3.Row
                        conn.execute("PRAGMA query_only = ON;")
                        cur = conn.cursor()

                        # ARGO Full profile
                        argo_row = cur.execute(
                            f"SELECT tenant_id, record_json FROM source_datasets WHERE source_system = 'argo' AND record_json LIKE '%Full%'{tenant_clause} ORDER BY created_at_utc DESC LIMIT 1",
                            tenant_params,
                        ).fetchone()
                        if not argo_row:
                            argo_row = cur.execute(
                                f"SELECT tenant_id, record_json FROM source_datasets WHERE source_system = 'argo'{tenant_clause} ORDER BY created_at_utc DESC LIMIT 1",
                                tenant_params,
                            ).fetchone()
                        if argo_row and not ms.get("argo_summary"):
                            rec = json.loads(argo_row["record_json"])
                            qc = rec.get("qc_accounting") or {}
                            dr = rec.get("depth_range") or {}
                            argo_id = rec.get("source_dataset_id")
                            argo_tenant = argo_row["tenant_id"]
                            ms["argo_summary"] = {
                                "dataset_id": argo_id,
                                "label": rec.get("dataset_label"),
                                "platforms": rec.get("platform_or_station_count"),
                                "profiles": len(rec.get("profile_summaries") or []),
                                "raw_levels": qc.get("total_raw_measurements"),
                                "accepted_measurements": qc.get("accepted_measurements"),
                                "rejected_qc": qc.get("rejected_qc_measurements"),
                                "rejected_nan": qc.get("rejected_missing_or_nan"),
                                "depth_min_m": dr.get("min_depth_m"),
                                "depth_max_m": dr.get("max_depth_m"),
                                "vertical_bins": rec.get("vertical_bins") or [],
                            }

                        # RAMA
                        rama_row = cur.execute(
                            f"SELECT record_json FROM source_datasets WHERE source_system = 'rama' AND (dataset_label LIKE '%Hourly%' OR source_dataset_id LIKE '%492a%'){tenant_clause} ORDER BY created_at_utc DESC LIMIT 1",
                            tenant_params,
                        ).fetchone()
                        if rama_row and not ms.get("rama_summary"):
                            rec = json.loads(rama_row["record_json"])
                            qc = rec.get("qc_accounting") or {}
                            st = rec.get("station_summaries", [{}])[0] if rec.get("station_summaries") else {}
                            lat_v = _num(st.get("latitude"))
                            lon_v = _num(st.get("longitude"))
                            coord_txt = (
                                f"{abs(lat_v):.1f}°{'S' if lat_v < 0 else 'N'}, {abs(lon_v):.1f}°{'W' if lon_v < 0 else 'E'}"
                                if (lat_v is not None and lon_v is not None)
                                else None
                            )
                            st_id = st.get("platform_or_station_id")
                            ms["rama_summary"] = {
                                "dataset_id": rec.get("source_dataset_id"),
                                "label": rec.get("dataset_label"),
                                "station_id": st_id,
                                "wmo_platform_code": st.get("wmo_platform_code"),
                                "location": f"{coord_txt} (Tropical Indian Ocean)" if coord_txt else None,
                                "accepted_measurements": qc.get("accepted_measurements"),
                                "depths": st.get("available_depths_m") or [],
                                "warning": (
                                    f"Station {st_id or 'RAMA'} sits at {coord_txt or 'out-of-domain coordinates'}, "
                                    "outside Bay of Bengal (5°–15°N, 80°–90°E)."
                                ),
                            }

                        # BOBOA
                        boboa_row = cur.execute(
                            f"SELECT record_json FROM source_datasets WHERE source_system = 'rama' AND (dataset_label LIKE '%BOBOA%' OR source_dataset_id LIKE '%d831%'){tenant_clause} ORDER BY created_at_utc DESC LIMIT 1",
                            tenant_params,
                        ).fetchone()
                        if boboa_row and not ms.get("boboa_summary"):
                            rec = json.loads(boboa_row["record_json"])
                            qc = rec.get("qc_accounting") or {}
                            st = rec.get("station_summaries", [{}])[0] if rec.get("station_summaries") else {}
                            ps0 = (rec.get("profile_summaries") or [{}])[0] if rec.get("profile_summaries") else {}
                            te = rec.get("temporal_extent") or {}
                            rej_nan = qc.get("rejected_missing_or_nan")
                            acc_cnt = qc.get("accepted_measurements")
                            lat_v = _num(st.get("latitude"))
                            lon_v = _num(st.get("longitude"))
                            b_coord = (
                                f"{abs(lat_v):.1f}°{'S' if lat_v < 0 else 'N'}, {abs(lon_v):.1f}°{'W' if lon_v < 0 else 'E'}"
                                if (lat_v is not None and lon_v is not None)
                                else None
                            )
                            valid_obs = None
                            if acc_cnt and int(acc_cnt) > 0 and (ps0 or st):
                                valid_obs = {
                                    "time": ps0.get("timestamp_utc") or st.get("start_utc"),
                                    "sst_degC": (
                                        ps0.get("near_surface_temp_degC")
                                        if ps0.get("near_surface_temp_degC") is not None
                                        else st.get("mean_surface_temp_degC")
                                    ),
                                    "depth_m": (
                                        ps0.get("min_depth_m")
                                        if ps0.get("min_depth_m") is not None
                                        else ((st.get("available_depths_m") or [None])[0])
                                    ),
                                }
                            ms["boboa_summary"] = {
                                "dataset_id": rec.get("source_dataset_id"),
                                "label": rec.get("dataset_label"),
                                "station_id": st.get("platform_or_station_id"),
                                "location": f"{b_coord} (Bay of Bengal)" if b_coord else None,
                                "temporal_start": te.get("start_utc"),
                                "temporal_end": te.get("end_utc"),
                                "total_records": qc.get("total_raw_measurements"),
                                "accepted_measurements": acc_cnt,
                                "rejected_nan": rej_nan,
                                "valid_observation": valid_obs,
                                "warning": (
                                    f"Sparse telemetry ({rej_nan} NaNs rejected; {acc_cnt} valid observation(s)); "
                                    "insufficient for time series."
                                ),
                            }
                    finally:
                        if cur is not None:
                            cur.close()
                        conn.close()

                    # Live read-only NOAA-ARGO colocation computed AFTER closing SQLite handle
                    if argo_id and argo_tenant and not ms.get("noaa_argo_colocation"):
                        try:
                            from oceanx.api.services.multisource_service import MultisourceService, NOAA_BASELINE_ID

                            ms_service = MultisourceService(
                                data_dir=data_dir,
                                cache_dir=cache_dir,
                                sources_dir=sources_dir,
                                read_only=True,
                            )
                            eval_res = ms_service.evaluate_compatibility(
                                baseline_dataset_id=NOAA_BASELINE_ID,
                                comparison_dataset_id=argo_id,
                                tenant_id=argo_tenant,
                                persist=False,
                            )
                            ms["noaa_argo_colocation"] = eval_res.get("colocated_diagnostic") or {
                                "status": "UNAVAILABLE",
                                "colocated_pairs": 0,
                                "matched_noaa_dates": 0,
                            }
                        except Exception as exc:
                            ms["noaa_argo_colocation"] = {
                                "status": "UNAVAILABLE",
                                "colocated_pairs": 0,
                                "matched_noaa_dates": 0,
                                "note": f"Colocation diagnostic failed: {exc}",
                            }
            except Exception as exc:
                ms.setdefault("catalog_error", str(exc))

        self._cached_ms_data = ms
        return ms

    def _build_replay_status_section(self, ms_data: Dict[str, Any]) -> Dict[str, Any]:
        """Build Section 16 replay verification state strictly from persisted verification evidence."""
        import json

        exp_id = self.summary.get("experiment_id") or self.exp.get("experiment_id")
        raw = self.summary.get("replay_status")
        if raw is None:
            raw = ms_data.get("replay_status")

        tolerance = 1e-12
        tolerance_label = "< 1e-12"

        if raw is None:
            return {
                "script": "scripts/verify_real_provenance_replay.py",
                "status": "NOT_RUN",
                "raw_replay_status": None,
                "verified": False,
                "experiment_id": exp_id,
                "replay_id": None,
                "executed_at_utc": None,
                "manifest_canonical_hash_match": None,
                "numerical_parity_verified": None,
                "classification_parity_verified": None,
                "numerical_discrepancy": None,
                "tolerance": tolerance,
                "tolerance_label": tolerance_label,
                "replay_provenance_sha256": None,
                "mismatches": [],
                "failure_details": None,
                "status_summary": (
                    f"NOT RUN — No persisted replay_verifications record exists for experiment "
                    f"{exp_id or 'unknown'}; independent reproducibility parity is currently UNVERIFIED."
                ),
            }

        if not isinstance(raw, dict):
            detail = f"Invalid replay verification record type: {type(raw).__name__}"
            return {
                "script": "scripts/verify_real_provenance_replay.py",
                "status": "ERROR",
                "raw_replay_status": None,
                "verified": False,
                "experiment_id": exp_id,
                "replay_id": None,
                "executed_at_utc": None,
                "manifest_canonical_hash_match": None,
                "numerical_parity_verified": None,
                "classification_parity_verified": None,
                "numerical_discrepancy": None,
                "tolerance": tolerance,
                "tolerance_label": tolerance_label,
                "replay_provenance_sha256": None,
                "mismatches": [],
                "failure_details": detail,
                "status_summary": f"ERROR — Unreadable replay verification record ({detail}).",
            }

        details: Dict[str, Any] = {}
        parse_error: Optional[str] = None
        raw_details = raw.get("details")
        raw_details_json = raw.get("details_json")
        if isinstance(raw_details, dict):
            details = raw_details
        elif isinstance(raw_details_json, dict):
            details = raw_details_json
        elif isinstance(raw_details_json, str) and raw_details_json.strip():
            try:
                parsed = json.loads(raw_details_json)
                if isinstance(parsed, dict):
                    details = parsed
                else:
                    parse_error = "Corrupt replay details_json payload (expected JSON object)."
            except Exception as exc:
                parse_error = f"Malformed replay details_json payload: {exc}"

        exp_id = raw.get("experiment_id") or exp_id
        replay_id = raw.get("replay_id")
        executed_at = raw.get("executed_at_utc")
        raw_state = str(raw.get("replay_status") or raw.get("status") or "").strip().upper()
        manifest_raw = raw.get("manifest_hash_verified")
        num_parity_raw = raw.get("numerical_parity_verified")
        cls_parity_raw = raw.get("classification_parity_verified")
        manifest_ok = bool(manifest_raw) if manifest_raw is not None else None
        num_parity_ok = bool(num_parity_raw) if num_parity_raw is not None else None
        cls_parity_ok = bool(cls_parity_raw) if cls_parity_raw is not None else None

        diff = _num(raw.get("max_numerical_diff"))
        if diff is None:
            diff = _num(raw.get("discrepancy"))

        if details.get("tolerance") is not None and _num(details.get("tolerance")) is not None:
            tolerance = float(_num(details.get("tolerance")))
            tolerance_label = f"< {tolerance:.0e}".replace("e-0", "e-")

        raw_mismatches = details.get("mismatches") or raw.get("mismatches") or []
        mismatches = [str(m) for m in raw_mismatches] if isinstance(raw_mismatches, list) else [str(raw_mismatches)]

        err_parts: List[str] = []
        if parse_error:
            err_parts.append(parse_error)
        for msg in (raw.get("error_message"), details.get("error_message"), details.get("message")):
            if msg and str(msg) not in err_parts:
                err_parts.append(str(msg))
        if mismatches:
            joined = "; ".join(mismatches[:5])
            if joined not in err_parts:
                err_parts.append(f"Mismatches: {joined}")

        if parse_error or raw_state == "ERROR":
            canonical_status = "ERROR"
        elif raw_state in ("VERIFIED", "PASSED"):
            if manifest_ok is False or num_parity_ok is False or cls_parity_ok is False:
                canonical_status = "FAILED"
                err_parts.append("Verification parity flag reported False despite VERIFIED state.")
            elif diff is None:
                canonical_status = "ERROR"
                err_parts.append("Verified replay record is missing numerical discrepancy measurement (max_numerical_diff).")
            else:
                canonical_status = "PASSED"
        elif raw_state in ("FAILED", "NUMERICAL_MISMATCH", "CANCELLED"):
            canonical_status = "FAILED"
        elif raw_state in ("QUEUED", "RUNNING", "CANCELLING"):
            canonical_status = "RUNNING"
        else:
            canonical_status = "UNKNOWN"
            if raw_state:
                err_parts.append(f"Unrecognized replay verification state: {raw_state}")
            else:
                err_parts.append("Replay verification record has empty replay_status.")

        failure_details = " | ".join(err_parts) if err_parts else None
        diff_str = f"{diff:.3e}" if diff is not None else "N/A"

        if canonical_status == "PASSED":
            summary = (
                f"PASSED — Replay {replay_id or 'N/A'} verified at {executed_at or 'N/A'}: "
                f"manifest hash match confirmed, max numerical discrepancy = {diff_str} (tolerance {tolerance_label})."
            )
        elif canonical_status == "FAILED":
            summary = (
                f"FAILED ({raw_state}) — Replay {replay_id or 'N/A'} recorded at {executed_at or 'N/A'}: "
                f"max numerical discrepancy = {diff_str} (tolerance {tolerance_label})."
                f"{(' ' + failure_details) if failure_details else ''}"
            )
        elif canonical_status == "RUNNING":
            summary = (
                f"RUNNING ({raw_state}) — Replay {replay_id or 'N/A'} started/recorded at {executed_at or 'N/A'}; "
                "reproducibility parity is not yet verified."
            )
        else:
            summary = (
                f"{canonical_status} — Unable to verify reproducibility for experiment {exp_id or 'unknown'}"
                f"{(': ' + failure_details) if failure_details else '.'}"
            )

        return {
            "script": "scripts/verify_real_provenance_replay.py",
            "status": canonical_status,
            "raw_replay_status": raw_state or None,
            "verified": canonical_status == "PASSED",
            "experiment_id": exp_id,
            "replay_id": replay_id,
            "executed_at_utc": executed_at,
            "manifest_canonical_hash_match": manifest_ok,
            "numerical_parity_verified": num_parity_ok,
            "classification_parity_verified": cls_parity_ok,
            "numerical_discrepancy": diff,
            "tolerance": tolerance,
            "tolerance_label": tolerance_label,
            "replay_provenance_sha256": raw.get("replay_provenance_sha256"),
            "mismatches": mismatches,
            "failure_details": failure_details,
            "status_summary": summary,
        }

    def generate_json_report(self) -> Dict[str, Any]:
        """Generate structured JSON report containing 18 consolidated sections and legacy sections A-H."""
        study = self._extract_study_metadata()
        exec_summary = self._build_executive_summary()
        baseline = self._build_baseline_data()
        matrix = self._build_comparison_matrix_data()
        tost = self._build_tost_data()
        attribution = self._build_attribution_data()
        provenance = self._build_provenance_data()
        caveats = self._build_caveats_data()

        ms_data = self._resolve_multisource_data()
        argo_info = ms_data.get("argo_summary") or {}
        coloc_info = ms_data.get("noaa_argo_colocation") or {}
        rama_info = ms_data.get("rama_summary") or {}
        boboa_info = ms_data.get("boboa_summary") or {}
        sec16 = self._build_replay_status_section(ms_data)

        rep0_dict = self.representations.get("REP_0") or {}
        rep0_dict = rep0_dict if isinstance(rep0_dict, dict) else {}
        rep0_cov = rep0_dict.get("coverage_diagnostics") or {}
        rep0_cov = rep0_cov if isinstance(rep0_cov, dict) else {}
        trans_prov = self.prov.get("transformation_provenance") or {}
        trans_params = trans_prov.get("transformation_parameters") or {}

        grid_res = _num(rep0_dict.get("spatial_resolution"))
        eligible_cells = _int_val(rep0_cov.get("eligible_ocean_cells"))
        if eligible_cells is None:
            eligible_cells = _int_val(rep0_dict.get("eligible_ocean_cells"))
        excluded_cells = _int_val(rep0_cov.get("excluded_cell_count"))
        if excluded_cells is None:
            excluded_cells = _int_val(rep0_dict.get("excluded_cell_count"))
        total_cells = (
            eligible_cells + excluded_cells
            if (eligible_cells is not None and excluded_cells is not None)
            else None
        )
        effective_area_km2 = _num(rep0_cov.get("effective_ocean_area_km2"))
        if effective_area_km2 is None:
            effective_area_km2 = _num(rep0_dict.get("effective_ocean_area_km2"))

        expected_days = _int_val(trans_params.get("n_expected_observations"))
        available_days = _int_val(trans_params.get("n_available_observations"))
        if available_days is None:
            available_days = _int_val(baseline.get("n_observations"))
        missing_days = _int_val(trans_params.get("n_missing_observations"))
        if missing_days is None and expected_days is not None and available_days is not None:
            missing_days = max(0, expected_days - available_days)

        temp_comp_pct: Optional[float] = None
        if expected_days and available_days is not None:
            temp_comp_pct = round((available_days / expected_days) * 100.0, 2)
        else:
            raw_tc = _num(rep0_cov.get("temporal_completeness"))
            if raw_tc is None:
                raw_tc = _num(rep0_dict.get("temporal_completeness"))
            if raw_tc is not None:
                temp_comp_pct = round(raw_tc * 100.0, 2)

        is_synthetic = study.get("execution_mode") == "synthetic"
        if is_synthetic:
            archive_path_str = f"In-memory synthetic dataset ({_fmt_int(available_days)} timestamps)"
            cache_manifest_path = None
        else:
            cnt_str = f"{available_days:,}" if available_days is not None else "Not available"
            archive_path_str = f"data/cache/ ({cnt_str} daily NetCDF files)"
            cache_manifest_path = "data/cache/cache_manifest.json"

        # Dynamic Section 6 table from actual experiment representations
        ordered_sec6_ids: List[str] = [
            rid for rid in ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4") if rid in self.representations
        ]
        for rid in self.representations.keys():
            if rid not in ordered_sec6_ids:
                ordered_sec6_ids.append(rid)

        base_spatial = grid_res
        sec6: List[Dict[str, Any]] = []
        for rid in ordered_sec6_ids:
            r_obj = self.representations.get(rid) or {}
            r_dict = r_obj if isinstance(r_obj, dict) else {}
            r_metrics = self._extract_rep_metrics(rid, r_dict)
            t_res = str(r_dict.get("temporal_resolution") or "").lower()
            if not t_res:
                if rid == "REP_1":
                    t_res = "weekly"
                elif rid == "REP_2":
                    t_res = "monthly"
                elif rid in ("REP_0", "REP_3", "REP_4"):
                    t_res = "daily"
            if t_res == "daily":
                cadence_label = "Daily"
            elif t_res == "weekly":
                cadence_label = "Weekly (W-MON)"
            elif t_res == "monthly":
                cadence_label = "Monthly (MS)"
            else:
                cadence_label = t_res or "Not available"

            s_res = _num(r_dict.get("spatial_resolution"))
            if s_res is None:
                s_res = {"REP_0": 0.25, "REP_1": 0.25, "REP_2": 0.25, "REP_3": 0.50, "REP_4": 1.00}.get(rid)

            samp_dens = _num(r_dict.get("sampling_density"))
            samp_strat = r_dict.get("sampling_strategy")
            if samp_dens is not None and samp_dens < 1.0:
                sampling_label = f"{samp_strat or 'Stratified'} ({samp_dens * 100:.0f}%)"
            else:
                sampling_label = "Unconstrained (100%)"

            dim_role = str(r_dict.get("dimension_role") or "").lower()
            if rid == "REP_0":
                role_label = "Reference Baseline"
            elif dim_role == "temporal_resolution" or t_res in ("weekly", "monthly"):
                role_label = "Temporal Coarsening"
            elif dim_role == "spatial_resolution" or (s_res is not None and base_spatial is not None and s_res > base_spatial):
                role_label = "Spatial Coarsening"
            elif dim_role == "sampling_density" or (samp_dens is not None and samp_dens < 1.0):
                role_label = "Sampling Density Perturbation"
            else:
                role_label = "Alternative Representation"

            sec6.append({
                "rep_id": rid,
                "cadence": cadence_label,
                "resolution_deg": s_res,
                "sampling": sampling_label,
                "n_obs": r_metrics["n_observations"],
                "role": role_label,
                "trend": r_metrics["trend"],
                "hac_se": r_metrics["hac_se"],
                "seasonal_diagnostic": r_metrics.get("seasonal_diagnostic"),
                "warnings": r_metrics.get("warnings") or [],
            })

        reversals_count = sum(
            1
            for c in self.comparisons.values()
            if isinstance(c, dict) and self._extract_comparison_fields(c)["is_directional_reversal"]
        )

        # 18 consolidated sections
        sec1 = {
            "project_title": "Representation-Aware Stability Analysis of Multisource Ocean Evidence",
            "research_question": study.get("research_question") or "After an ocean investigation produces a finding, how stable is that finding when evidence representation and composition are systematically varied?",
            "platform_role": "Researcher-support platform (does not claim to autonomously establish scientific truth)",
            "core_methodology": "8-step stability analysis protocol with controlled representation transformations and TOST equivalence evaluation",
        }
        sec2 = {
            "region_name": study["region_name"],
            "bounding_box": {"lat_min": study["lat_min"], "lat_max": study["lat_max"], "lon_min": study["lon_min"], "lon_max": study["lon_max"]},
            "period": f"{study['start_date']} to {study['end_date']}" if (study["start_date"] and study["end_date"]) else None,
            "grid_resolution_deg": grid_res,
            "total_grid_cells": total_cells,
            "valid_ocean_cells": eligible_cells,
            "land_cells_excluded": excluded_cells,
            "effective_ocean_area_km2": effective_area_km2,
            "land_sea_mask": trans_prov.get("mask_source") or "lsmask.oisst.nc (threshold Mi >= 0.50)",
        }
        sec3 = {
            "dataset_name": study["dataset_name"],
            "provider": study.get("dataset_provider") or ("Synthetic benchmark generator" if is_synthetic else "NOAA NCEI"),
            "product_type": study.get("product_type") or "AVHRR-only Daily Optimum Interpolation SST v2.1",
            "archive_path": archive_path_str,
            "cache_manifest_path": cache_manifest_path,
            "observation_geometry": "gridded_2d",
            "depth_nominal": "Surface (~0.2 m foundation bulk SST)",
            "canonical_hash": provenance.get("specification_hash"),
        }
        sec4 = {
            "temporal_completeness_pct": temp_comp_pct,
            "expected_daily_files": expected_days,
            "verified_cache_files": available_days if not is_synthetic else None,
            "available_observations": available_days,
            "missing_files": missing_days,
            "ocean_cells_per_timestamp": eligible_cells,
            "epistemic_distinction": (
                "Data quality problems (missing observations, telemetry dropouts, sensor failure, cloud masking) "
                "are sampling/physical defects and are strictly distinguished from scientific instability (sensitivity "
                "across representation choices under complete, intact data)."
            ),
        }
        sec5 = baseline
        sec7 = {
            "comparisons": matrix,
            "tost_evaluations": tost,
            "four_classifications_preserved": ["STABLE", "UNSTABLE", "INCONCLUSIVE", "DIRECTIONAL_REVERSAL"],
            "directional_reversals_count": reversals_count,
        }
        rsi_dict = self.rsi if isinstance(self.rsi, dict) else {}
        sec8 = {
            "rsi_final": _num(rsi_dict.get("rsi_final")),
            "rsi_temporal": _num(rsi_dict.get("rsi_temporal")),
            "rsi_spatial": _num(rsi_dict.get("rsi_spatial")),
            "rsi_sampling": _num(rsi_dict.get("rsi_sampling")),
            "rsi_dimension_equal": _num(rsi_dict.get("rsi_dimension_equal")),
            "scores_by_rep": rsi_dict.get("scores_by_rep") or {},
            "rsi_qualitative": rsi_dict.get("qualitative_category") or "Not available",
            "rsi_qualitative_status": "PROVISIONAL_DESCRIPTIVE_GUIDANCE",
            "rsi_qualitative_note": (
                "Qualitative category thresholds follow DOC-SPEC-RSI Section 3 provisional descriptive guidance "
                "and are not formally ratified SDR thresholds."
            ),
            "rsi_formula_spec": "SDR-008 Option A",
            "attribution": attribution,
        }
        vbins = argo_info.get("vertical_bins") or []
        acc_levels = _int_val(argo_info.get("accepted_measurements"))
        binned_levels = (
            sum(int(b.get("valid_measurement_count") or b.get("measurement_count") or b.get("n") or 0) for b in vbins)
            if vbins
            else None
        )
        unbinned_deeper = (
            (acc_levels - binned_levels)
            if (acc_levels is not None and binned_levels is not None and acc_levels > binned_levels)
            else (0 if (acc_levels is not None and binned_levels is not None) else None)
        )
        sec9 = {
            "source": "Ifremer ERDDAP / GDAC ARGO",
            "region": study["region_name"],
            "period": argo_info.get("label") or ("Not available" if not argo_info else "Not specified"),
            "active_floats": argo_info.get("platforms"),
            "profiles_collected": argo_info.get("profiles"),
            "raw_levels": argo_info.get("raw_levels"),
            "accepted_levels": acc_levels,
            "rejected_qc": argo_info.get("rejected_qc"),
            "rejected_nan": argo_info.get("rejected_nan"),
            "depth_max_m": _num(argo_info.get("depth_max_m")),
            "binned_levels_0_2000m": binned_levels,
            "unbinned_gt_2000m_levels": unbinned_deeper,
            "bin_boundary_convention": "Half-open intervals [min_depth_m, max_depth_m) except closed final bin [500, 2000] m",
            "vertical_bins": vbins,
        }

        coloc_pairs = coloc_info.get("colocated_pairs")
        has_valid_coloc = bool(
            coloc_pairs is not None
            and int(coloc_pairs) > 0
            and coloc_info.get("mean_diff_insitu_minus_noaa_degC") is not None
        )
        if has_valid_coloc:
            coloc_bias = _num(coloc_info.get("mean_diff_insitu_minus_noaa_degC"))
            coloc_rmse = _num(coloc_info.get("rmse_degC"))
            coloc_min = _num(coloc_info.get("min_diff_degC"))
            coloc_max = _num(coloc_info.get("max_diff_degC"))
            coloc_dates = coloc_info.get("matched_noaa_dates")
            coloc_status = coloc_info.get("status") or "DESCRIPTIVE_ONLY"
        else:
            coloc_bias = None
            coloc_rmse = None
            coloc_min = None
            coloc_max = None
            coloc_dates = coloc_info.get("matched_noaa_dates") if coloc_info and coloc_info.get("matched_noaa_dates") is not None else 0
            coloc_status = coloc_info.get("status") or "UNAVAILABLE"

        sec10 = {
            "status": coloc_status,
            "available": has_valid_coloc,
            "bias_convention": "ARGO - NOAA",
            "disclaimer": coloc_info.get("disclaimer") or coloc_info.get("note") or (
                "DESCRIPTIVE DIAGNOSTIC ONLY — NOT FORMAL STATISTICAL EQUIVALENCE"
                if has_valid_coloc
                else "Colocation diagnostic unavailable (no matched near-surface ARGO/NOAA pairs)."
            ),
            "temporal_overlap_days": coloc_dates if has_valid_coloc else None,
            "noaa_observation_dates": coloc_dates,
            "colocated_pairs": int(coloc_pairs) if coloc_pairs is not None else 0,
            "mean_bias_degC": coloc_bias,
            "rmse_degC": coloc_rmse,
            "min_diff_degC": coloc_min,
            "max_diff_degC": coloc_max,
            "formal_tost_status": "UNSUPPORTED",
        }

        rama_depths = rama_info.get("depths") or []
        sec11 = {
            "source": "PMEL OceanSITES rama_hourly_temp",
            "station": rama_info.get("station_id"),
            "wmo_code": rama_info.get("wmo_platform_code"),
            "location": rama_info.get("location"),
            "accepted_records": rama_info.get("accepted_measurements"),
            "depth_levels": len(rama_depths) if rama_depths else None,
            "geographic_limitation": rama_info.get("warning") or "RAMA station record not available in current catalog.",
            "compatibility": "NOT_COMPATIBLE" if rama_info else "UNAVAILABLE",
        }

        boboa_acc = boboa_info.get("accepted_measurements")
        boboa_rej_nan = boboa_info.get("rejected_nan")
        boboa_total = boboa_info.get("total_records")
        if boboa_total is None and boboa_acc is not None and boboa_rej_nan is not None:
            boboa_total = int(boboa_acc) + int(boboa_rej_nan)
        b_start = boboa_info.get("temporal_start")
        b_end = boboa_info.get("temporal_end")
        boboa_period = (
            f"{str(b_start)[:10]} to {str(b_end)[:10]}"
            if (b_start and b_end)
            else (boboa_info.get("label") if boboa_info else None)
        )
        sec12 = {
            "source": boboa_info.get("label") or ("PMEL BOBOA Mooring" if boboa_info else "PMEL BOBOA Mooring (Unavailable)"),
            "location": boboa_info.get("location"),
            "period": boboa_period,
            "total_records": boboa_total,
            "telemetry_nan_rejected": boboa_rej_nan,
            "valid_observations": boboa_acc,
            "valid_measurement": boboa_info.get("valid_observation"),
            "telemetry_limitation": boboa_info.get("warning") or "PMEL BOBOA dataset not available in current catalog.",
            "compatibility": "NOT_COMPATIBLE" if boboa_info else "UNAVAILABLE",
        }
        dynamic_compat = ms_data.get("compatibility_matrix")
        if isinstance(dynamic_compat, list) and dynamic_compat:
            sec13 = [
                {
                    "pair": f"{study['dataset_name']} vs {c.get('comparison_dataset_id') or c.get('candidate_label') or 'Candidate'}",
                    "status": c.get("overall_compatibility") or "UNKNOWN",
                    "inference": "UNSUPPORTED",
                    "reasons": c.get("reasons") or [],
                }
                for c in dynamic_compat
                if isinstance(c, dict)
            ]
        else:
            sec13 = [
                {
                    "pair": f"{study['dataset_name']} vs ARGO Full",
                    "status": "COMPATIBLE_WITH_LIMITATIONS" if argo_info else "UNAVAILABLE",
                    "inference": "UNSUPPORTED",
                },
                {
                    "pair": f"{study['dataset_name']} vs ARGO Surface (0-5m)",
                    "status": "COMPATIBLE_WITH_LIMITATIONS" if has_valid_coloc else coloc_status,
                    "inference": "UNSUPPORTED (Descriptive colocation only)",
                },
                {
                    "pair": f"{study['dataset_name']} vs ARGO Subsurface (50-200m)",
                    "status": "NOT_COMPATIBLE" if argo_info else "UNAVAILABLE",
                    "inference": "UNSUPPORTED",
                },
                {
                    "pair": f"{study['dataset_name']} vs PMEL BOBOA",
                    "status": "NOT_COMPATIBLE" if boboa_info else "UNAVAILABLE",
                    "inference": "UNSUPPORTED",
                },
                {
                    "pair": f"{study['dataset_name']} vs PMEL RAMA",
                    "status": "NOT_COMPATIBLE" if rama_info else "UNAVAILABLE",
                    "inference": "UNSUPPORTED",
                },
            ]
        coloc_disclosure_note = (
            f"Descriptive colocation agreement (ARGO − NOAA mean bias {coloc_bias:+.4f} °C across {sec10['colocated_pairs']} pairs) must NOT be conflated with statistical equivalence."
            if has_valid_coloc and coloc_bias is not None
            else "Descriptive near-surface colocation statistics (unavailable for this catalog/cache) must NOT be conflated with statistical equivalence."
        )
        sec14 = [
            "Formal cross-sensor TOST equivalence is UNSUPPORTED (no joint statistical estimator approved).",
            "Formal cross-depth thermal equivalence (surface bulk vs subsurface thermocline) is UNSUPPORTED.",
            coloc_disclosure_note,
        ]
        sec15 = provenance
        sec17 = caveats

        b_trend = baseline.get("trend")
        b_se = baseline.get("hac_se")
        rep0_dict = self.representations.get("REP_0") or {}
        b_p = _num((rep0_dict.get("hac_inference") or {}).get("p_value") if isinstance(rep0_dict, dict) else None)
        if b_p is None and isinstance(rep0_dict, dict):
            b_p = _num(rep0_dict.get("p_value"))
        if b_trend is not None and b_se is not None:
            b_dir = "warming" if b_trend >= 0.0 else "cooling"
            p_part = f", p = {b_p:.4f}" if b_p is not None else ""
            finding_text = f"Baseline {b_dir} of {b_trend:+.6f} °C/yr (HAC SE = {b_se:.6f} °C/yr{p_part})."
        elif b_trend is not None:
            b_dir = "warming" if b_trend >= 0.0 else "cooling"
            finding_text = f"Baseline {b_dir} of {b_trend:+.6f} °C/yr (HAC SE: Not available)."
        else:
            finding_text = "Baseline linear trend: Not available."

        rsi_val = _num((self.rsi or {}).get("rsi_final"))
        rsi_str = f"{rsi_val:.4f}" if rsi_val is not None else "Not available"
        w_temp = _num(attribution.get("weight_temporal"))
        w_spat = _num(attribution.get("weight_spatial"))
        w_samp = _num(attribution.get("weight_sampling"))
        weight_notes: List[str] = []
        if w_temp is not None:
            weight_notes.append(f"temporal resolution {w_temp * 100:.1f}%")
        if w_spat is not None:
            weight_notes.append(f"spatial resolution {w_spat * 100:.1f}%")
        if w_samp is not None:
            weight_notes.append(f"sampling density {w_samp * 100:.1f}%")
        if weight_notes:
            attr_text = (
                f"Shares of the observed point-estimate difference, one change at a time: {'; '.join(weight_notes)}. "
                "Shares do not show a cause and are not meaningful when the differences are below the margin. "
                f"RSI Option A = {rsi_str}."
            )
        else:
            attr_text = f"Largest among cadence, grid and sampling changes (window, subdomain and depth are not ranked): {attribution.get('dominant_dimension', 'Not available')}. RSI Option A = {rsi_str}."

        coloc_summary_text = (
            f"Near-surface ARGO (0-5m) shows descriptive agreement (ARGO - NOAA bias {coloc_bias:+.4f} °C, RMSE {coloc_rmse:.4f} °C across {sec10['colocated_pairs']} pairs). Formal cross-sensor TOST is UNSUPPORTED."
            if has_valid_coloc and coloc_bias is not None and coloc_rmse is not None
            else "Near-surface ARGO/NOAA colocation diagnostic is currently UNAVAILABLE (0 matched pairs). Formal cross-sensor TOST is UNSUPPORTED."
        )

        trends_valid = [m["trend"] for m in matrix if m.get("trend") is not None]
        rep_sens_text = (
            f"Estimated slopes span {min(trends_valid):+.4f} to {max(trends_valid):+.4f} °C/yr across representations."
            if trends_valid
            else "Representation sensitivity metrics unavailable."
        )
        all_rep_warnings = [
            f"{row['rep_id']}: {w}"
            for row in sec6
            for w in (row.get("warnings") or [])
        ]
        diag_summary = {
            row["rep_id"]: row["seasonal_diagnostic"].get("status")
            for row in sec6
            if isinstance(row.get("seasonal_diagnostic"), dict) and row["seasonal_diagnostic"].get("status")
        }
        repro_summary = sec16["status_summary"]
        if sec16.get("mismatches"):
            repro_summary = f"{repro_summary} Recorded mismatches: {'; '.join(sec16['mismatches'][:5])}."

        sec18 = {
            "finding": finding_text,
            "representation_sensitivity": rep_sens_text,
            "stability": f"Overall stability: {exec_summary.get('overall_stability')}. Directional reversals: {sec7['directional_reversals_count']}.",
            "attribution": attr_text,
            "multisource_evidence": (
                f"{argo_info.get('profiles')} ARGO profiles recorded ({argo_info.get('accepted_measurements')} QC-accepted levels)."
                if argo_info.get("profiles") is not None
                else "ARGO multisource catalog evidence unavailable."
            ),
            "compatibility": coloc_summary_text,
            "limitations": "Satellite observes ~0.2m bulk SST; cannot detect barrier layer OHC; BOBOA has sparse telemetry; no joint cross-sensor test is ratified.",
            "seasonal_diagnostics": diag_summary,
            "warnings": all_rep_warnings,
            "reproducibility": repro_summary,
        }

        return {
            "report_metadata": {
                "report_version": "2.0.0",
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "experiment_id": self.summary.get("experiment_id") or self.exp.get("experiment_id"),
                "experiment_name": self.summary.get("name"),
                "overall_status": exec_summary.get("overall_stability"),
                "consolidated_sections_count": 18,
            },
            # 18 Consolidated Sections
            "section_1_project_and_research_question": sec1,
            "section_2_study_region_and_period": sec2,
            "section_3_noaa_dataset_provenance": sec3,
            "section_4_dataset_coverage_and_quality": sec4,
            "section_5_baseline_scientific_result": sec5,
            "section_6_representation_configurations": sec6,
            "section_7_stability_results": sec7,
            "section_8_rsi_and_attribution": sec8,
            "section_9_argo_ingestion_and_vertical_profile": sec9,
            "section_10_noaa_argo_descriptive_diagnostic": sec10,
            "section_11_rama_evidence_and_limitations": sec11,
            "section_12_boboa_evidence_and_limitations": sec12,
            "section_13_compatibility_assessment": sec13,
            "section_14_unsupported_inference_disclosures": sec14,
            "section_15_experiment_provenance": sec15,
            "section_16_replay_verification_status": sec16,
            "section_17_scientific_limitations": sec17,
            "section_18_final_researcher_interpretation": sec18,
            # Legacy backwards-compatible aliases
            "section_a_executive_summary": exec_summary,
            "section_b_study_definition": {
                "region_name": study["region_name"],
                "bounding_box": {
                    "lat_min": study["lat_min"],
                    "lat_max": study["lat_max"],
                    "lon_min": study["lon_min"],
                    "lon_max": study["lon_max"],
                },
                "start_date": study["start_date"],
                "end_date": study["end_date"],
                "dataset": self.config.get("dataset", "NOAA OISST v2.1 AVHRR-only Daily"),
                "source_dataset": study["dataset_name"],
                "product_type": study["product_type"],
                "land_sea_mask": "lsmask.oisst.nc",
                "weighting_method": "Spherical quadrangle area integration with time-dependent valid ocean support",
            },
            "section_c_baseline_representation": baseline,
            "section_d_cross_representation_matrix": matrix,
            "section_e_tost_assessment": tost,
            "section_f_attribution_analysis": attribution,
            "section_g_caveats_and_boundaries": caveats,
            "section_h_provenance_ledger": provenance,
        }

    def generate_markdown_report(self) -> str:
        """Generate publication-ready Markdown stability report."""
        exp_id = self.summary.get("experiment_id") or self.exp.get("experiment_id") or "Not available"
        exp_name = self.summary.get("name") or "OceanX Stability Experiment"
        study = self._extract_study_metadata()
        exec_summary = self._build_executive_summary()
        overall_stability = exec_summary["overall_stability"]
        baseline = self._build_baseline_data()
        matrix = self._build_comparison_matrix_data()
        tost = self._build_tost_data()
        attribution = self._build_attribution_data()
        provenance = self._build_provenance_data()

        if overall_stability == "STABLE":
            status_badge = "**STABLE**"
        elif overall_stability == "DIRECTIONAL_REVERSAL":
            status_badge = "**DIRECTIONAL_REVERSAL**"
        elif overall_stability == "UNSTABLE":
            status_badge = "**UNSTABLE**"
        elif overall_stability == "INCONCLUSIVE":
            status_badge = "**INCONCLUSIVE**"
        elif overall_stability == "REPRESENTATION_SENSITIVE":
            status_badge = "**REPRESENTATION SENSITIVE**"
        else:
            status_badge = f"**{overall_stability}**"

        prot_display = _fmt_num(study["prot_threshold"], spec=".4f", suffix=" °C/year")
        if prot_display != "Not available":
            prot_display = f"±{prot_display}"

        bbox_str = (
            f"{study['region_name']}: {study['lat_min']}°N–{study['lat_max']}°N, {study['lon_min']}°E–{study['lon_max']}°E"
            if None not in (study["lat_min"], study["lat_max"], study["lon_min"], study["lon_max"])
            else "Not available"
        )
        period_str = (
            f"{study['start_date']} to {study['end_date']}"
            if study["start_date"] and study["end_date"]
            else "Not available"
        )

        md: List[str] = []
        md.append(f"# OceanX Scientific Stability Report: {exp_name}")
        md.append(f"**Experiment ID:** `{exp_id}`  ")
        md.append(f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  ")
        evidence_label = (
            "SYNTHETIC DEMONSTRATION BENCHMARK (NOT EMPIRICAL OCEAN EVIDENCE)"
            if study.get("execution_mode") == "synthetic"
            else (f"EMPIRICAL OBSERVATIONAL DATA ({study['execution_mode']})" if study.get("execution_mode") else "Not available")
        )
        md.append(f"**Evidence Basis:** `{evidence_label}`  ")
        md.append(f"**Overall Classification:** {status_badge}  ")
        if self.rsi and _num(self.rsi.get("rsi_final")) is not None:
            dim_eq = _num(self.rsi.get("rsi_dimension_equal"))
            dim_eq_note = f" | Dimension-Equal Diagnostic: `{_fmt_num(dim_eq, spec='.4f')}`" if dim_eq is not None else ""
            md.append(
                f"**Representation Stability Index (RSI Option A — SDR-008):** "
                f"`{_fmt_num(self.rsi.get('rsi_final'), spec='.4f')}` "
                f"(`{self.rsi.get('qualitative_category', 'Not available')}` — provisional descriptive guidance per `DOC-SPEC-RSI Section 3`; not a ratified SDR threshold){dim_eq_note}  "
            )
        md.append("\n---\n")

        # Section A
        md.append("## Section A: Executive Summary & Scientific Statement\n")
        rq_text = study.get("research_question") or (
            "Does the detected sea surface temperature trend in the target ocean domain remain "
            "statistically and practically invariant across spatial, temporal, and sampling-density representations?"
        )
        md.append(f"> **Research Question:** *{rq_text}*\n")
        if study.get("description"):
            md.append(f"- **Experiment Description:** {study['description']}")
        md.append(f"- **Finding Summary:** {exec_summary['scientific_statement']}")
        md.append(f"- **Overall Stability Status:** `{overall_stability}`")
        md.append(f"- **Directional Reversals Observed:** `{'YES' if exec_summary['has_directional_reversal'] else 'NONE'}`")
        md.append(f"- **Maximum Absolute Trend Discrepancy:** `{_fmt_num(exec_summary['max_delta_trend'], spec='.6f', suffix=' °C/year')}`")
        md.append(f"- **Practically Relevant Threshold (PROT):** `{prot_display}`\n")

        # Section B
        md.append("## Section B: Study Definition & Spatiotemporal Domain\n")
        md.append("| Dimension | Specification |")
        md.append("|---|---|")
        md.append(f"| **Geographic Domain** | {bbox_str} |")
        md.append(f"| **Temporal Coverage** | {period_str} |")
        dataset_desc = study["dataset_name"]
        if study.get("product_type"):
            dataset_desc = f"{dataset_desc} ({study['product_type']})"
        md.append(f"| **Primary Dataset** | {dataset_desc} |")
        md.append("| **Ancillary Data** | NOAA Official Land-Sea Mask (`lsmask.oisst.nc`, threshold $M_i \\ge 0.50$) |")
        rep0_md = self.representations.get("REP_0") or {}
        rep0_md = rep0_md if isinstance(rep0_md, dict) else {}
        rep0_cov_md = rep0_md.get("coverage_diagnostics") or {}
        elig_md = _int_val(rep0_cov_md.get("eligible_ocean_cells") if isinstance(rep0_cov_md, dict) else None)
        if elig_md is None:
            elig_md = _int_val(rep0_md.get("eligible_ocean_cells"))
        excl_md = _int_val(rep0_cov_md.get("excluded_cell_count") if isinstance(rep0_cov_md, dict) else None)
        area_md = _num(rep0_cov_md.get("effective_ocean_area_km2") if isinstance(rep0_cov_md, dict) else None)
        if area_md is None:
            area_md = _num(rep0_md.get("effective_ocean_area_km2"))
        if elig_md is not None and excl_md is not None:
            tot_md = elig_md + excl_md
            pct_ocean = (elig_md / tot_md) * 100.0 if tot_md > 0 else 0.0
            area_note = f", effective ocean area `{area_md:,.2f} km²`" if area_md is not None else ""
            md.append(
                f"| **Grid Mask Geometry** | `{tot_md}` total cells (`{elig_md}` ocean = `{pct_ocean:.4f}%`, "
                f"`{excl_md}` land excluded{area_note}) |"
            )
        md.append("| **Area Weighting** | Exact spherical quadrangle integration: $A(\\phi_1, \\phi_2, \\Delta\\lambda) = R_E^2 \\Delta\\lambda (\\sin\\phi_2 - \\sin\\phi_1)$ |")
        md.append("| **Support Contract** | Time-dependent valid ocean area: $A_{\\text{valid}}(C,t) = A_{\\text{eff}}(C) \\cdot f_{\\text{valid}}(C,t)$ |\n")

        # Section C
        md.append("## Section C: Baseline Representation & Findings (REP_0: Daily 0.25°)\n")
        md.append(f"- **Sample Size ($N$):** `{_fmt_int(baseline['n_observations'])}` timestamps")
        md.append(f"- **Linear Trend Rate ($\\beta_1$):** `{_fmt_num(baseline['trend'], spec='.6f', signed=True, suffix=' °C/year')}`")
        md.append(f"- **Newey-West HAC Standard Error:** `{_fmt_num(baseline['hac_se'], spec='.6f', suffix=' °C/year')}`")
        md.append(f"- **Two-Sided Trend $p$-value ($H_0: \\beta_1 = 0$):** `{_fmt_num(baseline.get('p_value'), spec='.6f')}`")
        md.append(
            f"- **95% HAC Confidence Interval:** "
            f"`{_fmt_ci(baseline['ci_95_lower'], baseline['ci_95_upper'], spec='.6f', suffix=' °C/year')}`"
        )
        md.append(f"- **Seasonal Annual Amplitude ($A$):** `{_fmt_num(baseline['amplitude'], spec='.4f', suffix=' °C')}`")
        phase_str = _fmt_num(baseline["phase"], spec=".4f", suffix=" rad")
        peak_str = _fmt_int(baseline["peak_day"])
        md.append(f"- **Seasonal Phase ($\\theta$):** `{phase_str}` (Annual peak around day `{peak_str}`)")
        md.append(
            f"- **Harmonic Model Fit:** $R^2 =$ `{_fmt_num(baseline['r_squared'], spec='.4f')}`, "
            f"$\\text{{RMSE}} =$ `{_fmt_num(baseline['rmse'], spec='.4f', suffix=' °C')}`\n"
        )

        # Section D
        md.append("## Section D: Cross-Representation Comparison Matrix\n")
        md.append(
            "| Rep ID | Description | Dimension | $N$ | Trend (°C/yr) | HAC SE | Amplitude (°C) | "
            "$\\Delta_{\\text{trend}}$ vs Base | Effective TOST SE | Inference Method | Paired SE | TOST $p$-value | Status |"
        )
        md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for row in matrix:
            n_str = _fmt_int(row["n_obs"])
            trend_str = _fmt_num(row["trend"], spec=".6f", signed=True)
            hac_str = _fmt_num(row["hac_se"], spec=".6f")
            amp_str = _fmt_num(row["amplitude"], spec=".4f")
            delta_str = "—" if row["rep_id"] == "REP_0" else _fmt_num(row["delta_trend"], spec=".6f", signed=True)
            eff_se_str = "—" if row["rep_id"] == "REP_0" else _fmt_num(row["effective_se"], spec=".6f")
            method_str = "—" if row["rep_id"] == "REP_0" else (row["se_method"] or "Not available")
            pse_str = "—" if row["rep_id"] == "REP_0" else _fmt_num(row["paired_se"], spec=".6f")
            pval_str = "—" if row["rep_id"] == "REP_0" else _fmt_num(row["tost_p_value"], spec=".4e")
            status_cell = row["stability_status"]
            md.append(
                f"| `{row['rep_id']}` | {row['name']} | {row['dimension']} | {n_str} | "
                f"{trend_str} | {hac_str} | {amp_str} | "
                f"{delta_str} | {eff_se_str} | `{method_str}` | {pse_str} | {pval_str} | **{status_cell}** |"
            )
        md.append("")

        # Section E
        md.append("## Section E: Two One-Sided Test (TOST) Equivalence Assessment\n")
        tost_prot = tost["prot_threshold"]
        tost_prot_str = _fmt_num(tost_prot, spec=".4f")
        md.append(
            "To avoid conflating statistical insignificance with scientific equivalence, OceanX implements "
            "the Two One-Sided Tests (TOST) procedure against the researcher-defined Practically Relevant "
            f"Objective Threshold ($\\pm\\Delta_{{\\text{{equiv}}}} = \\pm {tost_prot_str}$ °C/year).\n"
        )
        md.append("$$\\begin{cases} H_{01}: \\Delta_{\\text{trend}} \\le -\\Delta_{\\text{equiv}} \\\\ H_{02}: \\Delta_{\\text{trend}} \\ge +\\Delta_{\\text{equiv}} \\end{cases}$$")
        md.append("Equivalence is established at level $\\alpha = 0.05$ if and only if $\\max(p_1, p_2) < 0.05$.\n")
        md.append("| Comparison | $\\Delta_{\\text{trend}}$ (°C/yr) | Effective TOST SE | Method | Paired SE | 90% TOST CI | Max TOST $p$-val | Covariance Reduction | Equivalence Result |")
        md.append("|---|---|---|---|---|---|---|---|---|")
        for c in tost["comparisons"]:
            delta_str = _fmt_num(c.get("delta_trend"), spec=".6f", signed=True)
            eff_se_str = _fmt_num(c.get("effective_se"), spec=".6f")
            method_str = c.get("se_method") or "Not available"
            pse_str = _fmt_num(c.get("paired_se"), spec=".6f")
            ci_str = _fmt_ci(c.get("ci_90_lower"), c.get("ci_90_upper"), spec=".6f")
            pval_str = _fmt_num(c.get("tost_p_value"), spec=".4e")
            cov_val = _num(c.get("covariance_reduction_pct"))
            if cov_val is not None:
                cov_str = f"{cov_val:.1f}%"
            elif c.get("se_method") == "independent":
                cov_str = "N/A (independent SE)"
            else:
                cov_str = "Not available"
            md.append(
                f"| `{c['comparison_id']}` | `{delta_str}` | `{eff_se_str}` | `{method_str}` | "
                f"`{pse_str}` | `{ci_str}` | `{pval_str}` | `{cov_str}` | **{c.get('status', 'Not available')}** |"
            )
        md.append(
            "\n> **Statistical Note on Effective Inference Uncertainty (Method A) & Paired Support Granularity:** "
            "For same-cadence comparisons sharing identical daily timestamps (`REP_3`, `REP_4`, and sampling-density "
            "variants), OceanX applies synchronous Paired Moving Block Bootstrap (`paired` SE) over the **1D regional-mean "
            "SST series** (`paired_timesteps`, not unaggregated 2D pixel pairs), preserving positive estimator covariance "
            "without inflating temporal N across spatial cells. Under `stratified_observation`, per-timestep ocean coverage "
            "$C_t$ tracks the retained daily cell fraction, whereas cumulative pixel-trend support (`spatial_coverage`) tracks "
            "unique cells reaching $\\ge 30$ valid timesteps. For cross-cadence temporal comparisons (`REP_1` weekly, `REP_2` "
            "monthly), production default `se_choice=\"auto\"` selects the Method A independent difference standard error "
            "$\\sqrt{\\widehat{\\text{Var}}(\\hat{\\beta}_0) + \\widehat{\\text{Var}}(\\hat{\\beta}_k)}$ (conditionally "
            "conservative under $\\text{Cov} \\ge 0$); any recorded `paired_se` for cross-cadence rows is a diagnostic "
            "quantile approximation not used in TOST.\n"
        )

        # Section F
        md.append("## Section F: Dimension Attribution Analysis\n")
        md.append(f"- **Largest among cadence, grid and sampling changes (window, subdomain and depth are not ranked):** `{attribution['dominant_dimension']}`")
        md.append(f"- **Mean Spatial $\\Delta_{{\\text{{trend}}}}$ Discrepancy ($I_{{\\text{{spatial}}}}$):** `{_fmt_num(attribution['spatial_impact'], spec='.6f', suffix=' °C/year')}`")
        md.append(f"- **Mean Temporal $\\Delta_{{\\text{{trend}}}}$ Discrepancy ($I_{{\\text{{temporal}}}}$):** `{_fmt_num(attribution['temporal_impact'], spec='.6f', suffix=' °C/year')}`")
        if attribution.get("sampling_impact") is not None:
            md.append(f"- **Mean Sampling Density $\\Delta_{{\\text{{trend}}}}$ Discrepancy ($I_{{\\text{{sampling}}}}$):** `{_fmt_num(attribution['sampling_impact'], spec='.6f', suffix=' °C/year')}`")
        weight_parts = [
            f"Spatial = `{_fmt_num(attribution['weight_spatial'] * 100.0 if attribution['weight_spatial'] is not None else None, spec='.1f', suffix='%')}`",
            f"Temporal = `{_fmt_num(attribution['weight_temporal'] * 100.0 if attribution['weight_temporal'] is not None else None, spec='.1f', suffix='%')}`",
        ]
        if attribution.get("weight_sampling") is not None:
            weight_parts.append(
                f"Sampling = `{_fmt_num(attribution['weight_sampling'] * 100.0, spec='.1f', suffix='%')}`"
            )
        md.append(f"- **Relative Point-Estimate Weights:** {', '.join(weight_parts)}")
        md.append(f"- **Attribution Interpretation:** {attribution['narrative']}")
        if attribution.get("limitations"):
            md.append(f"- **Attribution Scope & Limitations:** {attribution['limitations']}")
        md.append("")

        # Section G
        md.append("## Section G: Methodological Caveats & Research Scope Boundaries\n")
        for idx, caveat in enumerate(self._build_caveats_data(), start=1):
            md.append(f"{idx}. {caveat}")
        md.append("")

        # Section H
        md.append("## Section H: Provenance, Canonical Hashes & Reproducibility Ledger\n")
        md.append("| Provenance Field | Value |")
        md.append("|---|---|")
        md.append(f"| **Experiment UUID** | `{provenance['experiment_id'] or 'Not available'}` |")
        md.append(f"| **RFC 8785 Canonical Spec / Provenance Hash** | `{provenance['specification_hash'] or 'Not available'}` |")
        md.append(f"| **Global RNG Seed** | `{_fmt_int(provenance['random_seed'])}` |")
        md.append(f"| **Bootstrap Replications ($B$)** | `{_fmt_int(study['bootstrap_replications'])}` |")
        md.append(f"| **Python Runtime** | `{provenance['python_version'] or 'Not available'}` |")
        md.append(
            f"| **Core Libraries** | NumPy `{provenance['numpy_version'] or 'Not available'}`, "
            f"SciPy `{provenance['scipy_version'] or 'Not available'}`, "
            f"xarray `{provenance['xarray_version'] or 'Not available'}` |"
        )
        md.append(
            f"| **Execution Wall Clock Time** | "
            f"`{_fmt_num(provenance['execution_time_seconds'], spec='.2f', suffix=' seconds')}` |"
        )
        md.append("| **Database Persistence** | SQLite WAL mode (`oceanx_experiments.db`) |\n")

        # Multisource & Interpretation Extensions (Phase 4C 18-Section Research Report)
        ms_data = self._resolve_multisource_data()
        argo_info = ms_data.get("argo_summary") or {}
        coloc_info = ms_data.get("noaa_argo_colocation") or {}
        rama_info = ms_data.get("rama_summary") or {}
        boboa_info = ms_data.get("boboa_summary") or {}
        sec16_replay = self._build_replay_status_section(ms_data)

        coloc_pairs = coloc_info.get("colocated_pairs")
        has_valid_coloc = bool(
            coloc_pairs is not None
            and int(coloc_pairs) > 0
            and coloc_info.get("mean_diff_insitu_minus_noaa_degC") is not None
        )
        coloc_bias = _num(coloc_info.get("mean_diff_insitu_minus_noaa_degC")) if has_valid_coloc else None
        coloc_rmse = _num(coloc_info.get("rmse_degC")) if has_valid_coloc else None
        coloc_min = _num(coloc_info.get("min_diff_degC")) if has_valid_coloc else None
        coloc_max = _num(coloc_info.get("max_diff_degC")) if has_valid_coloc else None
        coloc_dates = coloc_info.get("matched_noaa_dates") if has_valid_coloc else (coloc_info.get("matched_noaa_dates") if coloc_info else 0)
        coloc_status = coloc_info.get("status") or ("DESCRIPTIVE_ONLY" if has_valid_coloc else "UNAVAILABLE")

        # Section 9
        md.append("## Section 9: Genuine ARGO Evidence & Vertical Temperature Structure\n")
        if argo_info:
            md.append(f"- **Observational Array:** Ifremer ERDDAP / GDAC Core ARGO (`{_fmt_int(argo_info.get('platforms'))}` active floats, `{_fmt_int(argo_info.get('profiles'))}` profiles)")
            md.append(f"- **Geographic Domain:** {study['region_name']}")
            md.append(
                f"- **Quality Control Accounting:** `{_fmt_int(argo_info.get('accepted_measurements'))}` QC-accepted levels, "
                f"`{_fmt_int(argo_info.get('rejected_qc'))}` QC-rejected levels, `{_fmt_int(argo_info.get('rejected_nan'))}` missing/NaN rejected"
            )
            vbins = argo_info.get("vertical_bins") or []
            if vbins:
                md.append("- **Non-Interpolated Discrete Depth Stratification (`DEFAULT_DEPTH_BINS`):**\n")
                md.append("| Depth Stratum | Bin Bounds (m) | Measurement Count ($n$) | Mean Temperature (°C) |")
                md.append("|---|---|---|---|")
                binned_sum = 0
                for idx_b, b in enumerate(vbins):
                    cnt = int(b.get("valid_measurement_count") or b.get("measurement_count") or b.get("n") or 0)
                    binned_sum += cnt
                    m_val = b.get("mean_value") if b.get("mean_value") is not None else b.get("mean_temp_degC")
                    close_char = "]" if idx_b == len(vbins) - 1 else ")"
                    bounds_lbl = f"[{b.get('min_depth_m', 0):.0f}, {b.get('max_depth_m', 0):.0f}{close_char} m"
                    md.append(f"| {b.get('label', 'Bin')} | `{bounds_lbl}` | `{cnt}` | `{_fmt_num(m_val, spec='.4f')} °C` |")
                acc_total = _int_val(argo_info.get("accepted_measurements"))
                max_d = _num(argo_info.get("depth_max_m"))
                if acc_total is not None and acc_total > binned_sum:
                    deeper_cnt = acc_total - binned_sum
                    max_d_txt = f" (maximum derived depth `{max_d:.4f} m`)" if max_d is not None else ""
                    md.append(
                        f"\n- **Deep Profile Tail (>2000 m):** Binned strata `[0, 2000]` m sum to `{binned_sum}` measurements; "
                        f"`{deeper_cnt}` additional QC-accepted levels lie deeper than `2000` m{max_d_txt}, accounting "
                        f"for all `{acc_total}` accepted levels (`{_fmt_int(argo_info.get('raw_levels'))}` raw minus "
                        f"`{_fmt_int(argo_info.get('rejected_qc'))}` QC-rejected)."
                    )
        else:
            md.append("- **Catalog Status:** ARGO observational dataset not available in current catalog.")
        md.append("\n> **Epistemic Distinction:** ARGO floats provide autonomous Lagrangian vertical profiling of in-situ temperature and salinity down to 2000 dbar, physically distinct from NOAA OISST's gridded L4 surface foundation SST (~0.2 m). These observing systems cannot be treated as interchangeable.\n")

        # Section 10
        md.append("## Section 10: NOAA–ARGO Descriptive Colocation Diagnostic\n")
        md.append("> **WARNING: DESCRIPTIVE DIAGNOSTIC — NOT FORMAL STATISTICAL EQUIVALENCE**\n")
        md.append(f"- **Diagnostic Status:** `{coloc_status}` (`{coloc_dates or 0}` matched NOAA observation dates, `{coloc_pairs or 0}` near-surface <= 5.0 m pairs)")
        if has_valid_coloc:
            md.append(f"- **Mean Bias (ARGO − NOAA / In-situ − NOAA):** `{_fmt_num(coloc_bias, spec='.4f', signed=True, suffix=' °C')}`")
            md.append(f"- **Root Mean Square Error (RMSE):** `{_fmt_num(coloc_rmse, spec='.4f', suffix=' °C')}`")
            md.append(f"- **Discrepancy Range (ARGO − NOAA):** Min `{_fmt_num(coloc_min, spec='.3f')} °C`, Max `{_fmt_num(coloc_max, spec='.3f')} °C`")
        else:
            md.append("- **Mean Bias (ARGO − NOAA / In-situ − NOAA):** `Not available` (no matched near-surface colocation pairs)")
            md.append("- **Root Mean Square Error (RMSE):** `Not available`")
            md.append("- **Discrepancy Range (ARGO − NOAA):** `Not available`")
        md.append("- **Formal Cross-Sensor TOST Inference:** `UNSUPPORTED` (no joint covariance estimator ratified)\n")

        # Section 11
        md.append("## Section 11: RAMA Moored Buoy Evidence & Geographic Limitation\n")
        if rama_info:
            rama_depths = rama_info.get("depths") or []
            md.append(f"- **Observing Platform:** PMEL OceanSITES RAMA Mooring `{rama_info.get('station_id') or 'Not available'}` (WMO `{rama_info.get('wmo_platform_code') or 'Not available'}`)")
            md.append(f"- **Station Coordinates:** {rama_info.get('location') or '8.0°S, 65.0°E (Tropical Indian Ocean)'}")
            md.append(f"- **Accepted Records:** `{_fmt_int(rama_info.get('accepted_measurements'))}` QC-accepted records across `{len(rama_depths)}` depths")
            md.append(f"- **Geographic Limitation:** {rama_info.get('warning') or 'Outside Bay of Bengal domain'}. Compatibility is strictly marked `NOT_COMPATIBLE`.\n")
        else:
            md.append("- **Catalog Status:** RAMA mooring record not available in current catalog.\n")

        # Section 12
        md.append("## Section 12: PMEL BOBOA Evidence & Telemetry Continuity Limitation\n")
        if boboa_info:
            b_acc = boboa_info.get("accepted_measurements")
            b_rej = boboa_info.get("rejected_nan")
            b_tot = boboa_info.get("total_records")
            if b_tot is None and b_acc is not None and b_rej is not None:
                b_tot = int(b_acc) + int(b_rej)
            md.append(f"- **Observing Platform:** PMEL Bay of Bengal Ocean Acidification Mooring ({boboa_info.get('location') or '15.0°N, 90.0°E'})")
            md.append(f"- **Records Ingested:** `{_fmt_int(b_tot)}` total records")
            md.append(f"- **Telemetry QC Accounting:** `{_fmt_int(b_rej)}` missing/NaN records rejected (`rejected_missing_or_nan`); `{_fmt_int(b_acc)}` valid observation(s)")
            b_obs = boboa_info.get("valid_observation") if isinstance(boboa_info.get("valid_observation"), dict) else None
            if b_obs:
                md.append(
                    f"- **Valid Retained Sample:** Timestamp `{b_obs.get('time') or 'Not available'}`, "
                    f"SST `{_fmt_num(b_obs.get('sst_degC'), spec='.2f', suffix=' °C')}` at `{_fmt_num(b_obs.get('depth_m'), spec='.1f', suffix=' m')}`"
                )
            md.append(f"- **Telemetry Limitation:** {boboa_info.get('warning') or 'Telemetry dropout limitation'}. Compatibility is strictly marked `NOT_COMPATIBLE`.\n")
        else:
            md.append("- **Catalog Status:** PMEL BOBOA mooring record not available in current catalog.\n")

        # Section 13
        md.append("## Section 13: Multisource Compatibility Assessment Matrix\n")
        md.append("| Baseline Dataset | Candidate Dataset | Overall Compatibility | Inference Policy | Operational Reason |")
        md.append("|---|---|---|---|---|")
        coloc_matrix_reason = (
            f"Colocation diagnostic eligible ({coloc_pairs} pairs, ARGO − NOAA bias {_fmt_num(coloc_bias, spec='.4f', signed=True, suffix=' °C')}); cross-sensor TOST unratified."
            if has_valid_coloc
            else "Near-surface colocation diagnostic unavailable in current catalog/cache; cross-sensor TOST unratified."
        )
        md.append("| NOAA OISST v2.1 | ARGO Floats (Full 0–2000m) | `COMPATIBLE_WITH_LIMITATIONS` | `UNSUPPORTED` | Overlap present; Lagrangian profile geometry & depth stratification cannot be collapsed into 2D grid. |")
        md.append(f"| NOAA OISST v2.1 | ARGO Near-Surface (0–5m) | `{'COMPATIBLE_WITH_LIMITATIONS' if has_valid_coloc else coloc_status}` | `UNSUPPORTED` | {coloc_matrix_reason} |")
        md.append("| NOAA OISST v2.1 | ARGO Subsurface (50–200m) | `NOT_COMPATIBLE` | `UNSUPPORTED` | Surface bulk SST and thermocline represent physically non-equivalent thermal regimes. |")
        md.append("| NOAA OISST v2.1 | PMEL BOBOA Mooring | `NOT_COMPATIBLE` | `UNSUPPORTED` | Sparse telemetry dropout; fails temporal overlap requirement. |")
        md.append("| NOAA OISST v2.1 | PMEL RAMA Mooring (8s65e) | `NOT_COMPATIBLE` | `UNSUPPORTED` | Station sits in Tropical Indian Ocean (8°S, 65°E); zero spatial overlap with Bay of Bengal. |\n")

        # Section 14
        md.append("## Section 14: Formal Unsupported Inference Disclosures\n")
        md.append("1. **Cross-Sensor Equivalence:** OceanX does NOT support formal TOST equivalence between heterogeneous sensor networks (satellite radiometer vs profiling floats vs moorings).")
        md.append("2. **Cross-Depth Equivalence:** Testing equivalence between surface foundation SST (~0.2m) and subsurface layers (>=50m) is strictly blocked.")
        if has_valid_coloc:
            md.append(f"3. **Descriptive vs Statistical Equivalence:** Descriptive near-surface colocation agreement (ARGO − NOAA {_fmt_num(coloc_bias, spec='.4f', signed=True, suffix=' °C')} bias, {_fmt_num(coloc_rmse, spec='.4f', suffix=' °C')} RMSE) is a diagnostic comparison only and must never be asserted as statistical trend equivalence.")
        else:
            md.append("3. **Descriptive vs Statistical Equivalence:** Descriptive near-surface colocation comparisons are diagnostic only (and currently unavailable for this catalog/cache) and must never be asserted as statistical trend equivalence.")
        md.append("4. **Sensor Harmonization:** Multi-sensor joint causal inference remains unsupported pending ratified multisource harmonization protocols.\n")

        # Section 16
        md.append("## Section 16: Provenance Replay & Determinism Verification\n")
        md.append(f"- **Verification Engine:** `{sec16_replay['script']}` / persisted `replay_verifications` ledger")
        md.append(f"- **Verification Outcome:** **`{sec16_replay['status']}`**" + (f" (`{sec16_replay['raw_replay_status']}`)" if sec16_replay.get("raw_replay_status") and sec16_replay["raw_replay_status"] != sec16_replay["status"] else ""))
        md.append(f"- **Replay ID / Experiment ID:** `{sec16_replay['replay_id'] or 'None recorded'}` / `{sec16_replay['experiment_id'] or 'Not available'}`")
        md.append(f"- **Executed At (UTC):** `{sec16_replay['executed_at_utc'] or 'Not run'}`")
        hash_disp = (
            "`Matched`"
            if sec16_replay["manifest_canonical_hash_match"] is True
            else ("`MISMATCH`" if sec16_replay["manifest_canonical_hash_match"] is False else "`Not verified`")
        )
        md.append(f"- **RFC 8785 Canonical Manifest Agreement:** {hash_disp}")
        diff_disp = (
            f"`{sec16_replay['numerical_discrepancy']:.3e}` (tolerance `{sec16_replay['tolerance_label']}`)"
            if sec16_replay["numerical_discrepancy"] is not None
            else f"`Not available` (tolerance `{sec16_replay['tolerance_label']}`)"
        )
        md.append(f"- **Observed Numerical Discrepancy:** {diff_disp}")
        if sec16_replay.get("failure_details"):
            md.append(f"- **Failure / Diagnostic Details:** {sec16_replay['failure_details']}")
        md.append(f"- **Summary:** {sec16_replay['status_summary']}\n")

        # Section 18
        rsi_num = _num((self.rsi or {}).get("rsi_final"))
        w_temp = _num(attribution.get("weight_temporal"))
        w_spat = _num(attribution.get("weight_spatial"))
        w_samp = _num(attribution.get("weight_sampling"))
        w_temp_str = f"{w_temp * 100:.1f}%" if w_temp is not None else "Not available"
        w_spat_str = f"{w_spat * 100:.1f}%" if w_spat is not None else "Not available"
        w_samp_part = f", sampling weight: {w_samp * 100:.1f}%" if w_samp is not None else ""
        trends_valid = [m["trend"] for m in matrix if m.get("trend") is not None]
        deltas_valid = [abs(m["delta_trend"]) for m in matrix if m.get("delta_trend") is not None]
        slope_span = (
            f"`{min(trends_valid):+.4f}` to `{max(trends_valid):+.4f}` °C/year"
            if trends_valid
            else "`Not available`"
        )
        max_delta_disp = f"`{max(deltas_valid):.4f}` °C/year" if deltas_valid else "`Not available`"
        rep0_dict = self.representations.get("REP_0") or {}
        b_p = _num((rep0_dict.get("hac_inference") or {}).get("p_value") if isinstance(rep0_dict, dict) else None)
        if b_p is None and isinstance(rep0_dict, dict):
            b_p = _num(rep0_dict.get("p_value"))
        b_p_text = f", $p = {b_p:.4f}$" if b_p is not None else ""
        reversals_md = sum(
            1
            for c in self.comparisons.values()
            if isinstance(c, dict) and self._extract_comparison_fields(c)["is_directional_reversal"]
        )
        rsi_cat_md = (self.rsi or {}).get("qualitative_category") if isinstance(self.rsi, dict) else None
        rsi_cat_suffix = (
            f" (`{rsi_cat_md}` — provisional descriptive guidance per `DOC-SPEC-RSI Section 3`; not a ratified SDR threshold)"
            if rsi_cat_md
            else ""
        )

        md.append("## Section 18: Final Researcher Interpretation & Synthesis (Sections A–H)\n")
        md.append(f"### A. Baseline Finding\nUnder primary representation `REP_0`, the estimated linear trend is `{_fmt_num(baseline['trend'], spec='.6f', signed=True, suffix=' °C/year')}` (Newey-West HAC SE = `{_fmt_num(baseline['hac_se'], spec='.6f', suffix=' °C/year')}`{b_p_text}) with seasonal amplitude `{_fmt_num(baseline['amplitude'], spec='.4f', suffix=' °C')}`.\n")
        md.append(f"### B. Representation Sensitivity\nAcross evaluated representations, estimated slopes span {slope_span} (maximum $|\\Delta| = {max_delta_disp}$).\n")
        md.append(f"### C. Stability Classifications\nOverall stability classification: **`{overall_stability}`** (directional reversals: `{reversals_md}`).\n")
        md.append(
            f"### D. Multidimensional Attribution & RSI (SDR-008 Option A)\n"
            f"Largest among cadence, grid and sampling changes: `{attribution.get('dominant_dimension', 'Not available')}` "
            f"(temporal weight: {w_temp_str}, spatial weight: {w_spat_str}{w_samp_part}; window, subdomain and depth changes are not ranked; simultaneous multi-factor interactions unmodeled). "
            f"Composite Representation Stability Index (Option A piecewise ratio $r_k = |\\Delta_k|/\\text{{PROT}}$, "
            f"90% interval width $W_{{90,k}} = \\max(|L_{{90,k}}|,|U_{{90,k}}|)$; "
            f"STABLE $= 1 - 0.40\\min(r_k,1)$, INCONCLUSIVE $= 0.50\\max(0.40,\\min(1,\\text{{PROT}}/W_{{90,k}}))$, "
            f"UNSTABLE $= 0.20/\\max(r_k,1)$, REVERSAL $= 0$): $\\text{{RSI}} = {_fmt_num(rsi_num, spec='.4f')}${rsi_cat_suffix}.\n"
        )
        md.append(
            f"### E. Multisource Evidence\n"
            + (
                f"Catalog records `{_fmt_int(argo_info.get('profiles'))}` ARGO profiles (`{_fmt_int(argo_info.get('accepted_measurements'))}` QC-accepted levels); "
                if argo_info
                else "ARGO profile counts unavailable; "
            )
            + (
                f"BOBOA reports `{_fmt_int(boboa_info.get('accepted_measurements'))}` valid / `{_fmt_int(boboa_info.get('rejected_nan'))}` missing-or-NaN records; "
                if boboa_info
                else "BOBOA summary unavailable; "
            )
            + (
                f"RAMA `{rama_info.get('station_id') or 'station'}` records `{_fmt_int(rama_info.get('accepted_measurements'))}` accepted measurements.\n"
                if rama_info
                else "RAMA summary unavailable.\n"
            )
        )
        if has_valid_coloc:
            md.append(f"### F. Compatibility & Diagnostic Boundaries\nNear-surface ARGO (0–5m) descriptive colocation with NOAA OISST yields ARGO − NOAA bias = `{_fmt_num(coloc_bias, spec='.4f', signed=True, suffix=' °C')}` and RMSE = `{_fmt_num(coloc_rmse, spec='.4f', suffix=' °C')}` across `{coloc_pairs}` pairs. Subsurface layers and out-of-domain RAMA are `NOT_COMPATIBLE`. Formal cross-sensor TOST equivalence remains `UNSUPPORTED`.\n")
        else:
            md.append("### F. Compatibility & Diagnostic Boundaries\nNear-surface ARGO/NOAA colocation diagnostic is currently unavailable (`0` matched pairs). Subsurface layers and out-of-domain RAMA are `NOT_COMPATIBLE`. Formal cross-sensor TOST equivalence remains `UNSUPPORTED`.\n")
        md.append(f"### G. Epistemic Limitations\n1. Satellite radiometry measures ~0.2m foundation SST and cannot infer Ocean Heat Content or subsurface thermocline dynamics.\n2. Temporal sample size reduction inflates HAC uncertainty under independent SE, rendering equivalence inconclusive.\n3. Telemetry gaps in BOBOA preclude multi-year in-situ time series validation.\n4. Descriptive near-surface agreement must never be conflated with formal statistical trend equivalence.\n")
        md.append(f"### H. Reproducibility Assurance\n{sec16_replay['status_summary']}\n")

        md.append("---\n")
        md.append("*OceanX Research Platform — Automated Scientific Stability Report*")

        return "\n".join(md)

    def _build_executive_summary(self) -> Dict[str, Any]:
        """Synthesize high-level executive findings without fabricating missing metrics."""
        overall_stability = self.summary.get("overall_stability") or "UNKNOWN"
        deltas: List[float] = []
        has_reversal = False
        unstable_count = 0
        inconclusive_count = 0
        total_comps = len(self.comparisons)

        for comp in self.comparisons.values():
            if not isinstance(comp, dict):
                continue
            fields = self._extract_comparison_fields(comp)
            if fields["delta_trend"] is not None:
                deltas.append(abs(fields["delta_trend"]))
            if fields["is_directional_reversal"]:
                has_reversal = True
            status_val = fields["stability_status"]
            if status_val in ("UNSTABLE", "NON_EQUIVALENT"):
                unstable_count += 1
            elif status_val == "INCONCLUSIVE":
                inconclusive_count += 1

        max_delta: Optional[float] = max(deltas) if deltas else None

        if overall_stability == "STABLE":
            statement = (
                "The oceanographic finding is robustly STABLE. Across evaluated spatial and temporal "
                "representations, trend variations remain strictly within the practical equivalence boundary "
                "with zero directional sign reversals."
            )
        elif overall_stability == "DIRECTIONAL_REVERSAL":
            statement = (
                "A DIRECTIONAL SIGN REVERSAL was detected under at least one alternative representation, "
                "indicating that the qualitative direction of the oceanographic trend depends on representation choice."
            )
        elif overall_stability == "UNSTABLE":
            statement = (
                "The oceanographic finding is UNSTABLE. Representation transformations induce statistically "
                "significant trend discrepancies exceeding the configured PROT equivalence boundary."
            )
        elif overall_stability == "INCONCLUSIVE":
            statement = (
                "The overall stability assessment is INCONCLUSIVE: at least one comparison's equivalence interval "
                "extends beyond PROT without statistically confirming instability or directional reversal."
            )
        elif overall_stability == "REPRESENTATION_SENSITIVE":
            statement = (
                "The oceanographic finding exhibits REPRESENTATION SENSITIVITY across evaluated scales."
            )
        else:
            statement = (
                f"Stability summary status is '{overall_stability}'. Complete comparison metrics may be unavailable."
            )

        return {
            "overall_stability": overall_stability,
            "scientific_statement": statement,
            "max_delta_trend": max_delta,
            "has_directional_reversal": has_reversal,
            "unstable_comparisons_count": unstable_count,
            "inconclusive_comparisons_count": inconclusive_count,
            "total_comparisons": total_comps,
        }

    def _build_baseline_data(self) -> Dict[str, Any]:
        """Extract baseline (REP_0) parameters from nested or flat payload formats."""
        rep0 = self.representations.get("REP_0") or {}
        metrics = self._extract_rep_metrics("REP_0", rep0 if isinstance(rep0, dict) else {})
        raw_name = rep0.get("name") if isinstance(rep0, dict) else None
        display_name = raw_name if (raw_name and raw_name != "REP_0") else "Baseline Daily 0.25°"
        return {
            "rep_id": "REP_0",
            "name": display_name,
            **metrics,
        }

    def _build_comparison_matrix_data(self) -> List[Dict[str, Any]]:
        """Construct tabular comparison matrix across representations."""
        meta = {
            "REP_0": ("Baseline Daily 0.25°", "Baseline", "Daily", "0.25°"),
            "REP_1": ("Aggregated Weekly 0.25°", "Temporal", "Weekly", "0.25°"),
            "REP_2": ("Aggregated Monthly 0.25°", "Temporal", "Monthly", "0.25°"),
            "REP_3": ("Coarsened Daily 0.50°", "Spatial", "Daily", "0.50°"),
            "REP_4": ("Coarsened Daily 1.00°", "Spatial", "Daily", "1.00°"),
        }

        ordered_ids: List[str] = [rid for rid in ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4") if rid in self.representations]
        for rid in self.representations.keys():
            if rid not in ordered_ids:
                ordered_ids.append(rid)
        if not ordered_ids:
            ordered_ids = ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]

        matrix: List[Dict[str, Any]] = []
        for rep_id in ordered_ids:
            rep = self.representations.get(rep_id) or {}
            rep_dict = rep if isinstance(rep, dict) else {}
            m = self._extract_rep_metrics(rep_id, rep_dict)
            desc, dim, _t_scale, _s_res = meta.get(
                rep_id,
                (
                    rep_dict.get("name", "Alternative"),
                    "Sampling" if "samp" in rep_id.lower() or rep_dict.get("dimension_role") == "sampling_density" else "Unknown",
                    str(rep_dict.get("temporal_resolution", "Unknown")),
                    f"{rep_dict.get('spatial_resolution', 'Unknown')}°",
                ),
            )
            raw_name = rep_dict.get("name")
            display_name = raw_name if (raw_name and raw_name != rep_id) else desc

            if rep_id == "REP_0":
                matrix.append({
                    "rep_id": rep_id,
                    "name": display_name,
                    "dimension": dim,
                    "n_obs": m["n_observations"],
                    "trend": m["trend"],
                    "hac_se": m["hac_se"],
                    "amplitude": m["amplitude"],
                    "delta_trend": None,
                    "effective_se": None,
                    "se_method": None,
                    "paired_se": None,
                    "tost_p_value": None,
                    "stability_status": "BASELINE" if m["status"] != "FAILED" else "FAILED",
                })
            else:
                comp = self._find_comparison(rep_id)
                c_fields = self._extract_comparison_fields(comp) if comp else {}
                matrix.append({
                    "rep_id": rep_id,
                    "name": display_name,
                    "dimension": dim,
                    "n_obs": m["n_observations"],
                    "trend": m["trend"],
                    "hac_se": m["hac_se"],
                    "amplitude": m["amplitude"],
                    "delta_trend": c_fields.get("delta_trend"),
                    "effective_se": c_fields.get("effective_se"),
                    "se_method": c_fields.get("se_method"),
                    "uncertainty_method_selected": c_fields.get("uncertainty_method_selected"),
                    "paired_se": c_fields.get("paired_se"),
                    "independent_se": c_fields.get("independent_se"),
                    "se_baseline": c_fields.get("se_baseline"),
                    "se_alternative": c_fields.get("se_alternative"),
                    "se_upper_bound": c_fields.get("se_upper_bound"),
                    "method_b_evaluation": c_fields.get("method_b_evaluation"),
                    "tost_p_value": c_fields.get("tost_p_value"),
                    "stability_status": c_fields.get("stability_status", "Not available"),
                })
        return matrix

    def _build_tost_data(self) -> Dict[str, Any]:
        """Extract TOST equivalence test parameters and effective uncertainty without fabrication."""
        study = self._extract_study_metadata()
        prot = study["prot_threshold"] if study["prot_threshold"] is not None else DEFAULT_PROT_THRESHOLD
        comps_list: List[Dict[str, Any]] = []

        for cid, comp in self.comparisons.items():
            if not isinstance(comp, dict):
                continue
            fields = self._extract_comparison_fields(comp)
            comps_list.append({
                "comparison_id": cid,
                "delta_trend": fields["delta_trend"],
                "effective_se": fields["effective_se"],
                "se_method": fields["se_method"],
                "uncertainty_method_selected": fields["uncertainty_method_selected"],
                "paired_se": fields["paired_se"],
                "independent_se": fields["independent_se"],
                "se_baseline": fields["se_baseline"],
                "se_alternative": fields["se_alternative"],
                "se_upper_bound": fields["se_upper_bound"],
                "covariance_reduction_pct": fields["covariance_reduction_pct"],
                "ci_90_lower": fields["ci_90_lower"],
                "ci_90_upper": fields["ci_90_upper"],
                "ci_95_lower": fields["ci_95_lower"],
                "ci_95_upper": fields["ci_95_upper"],
                "tost_p_value": fields["tost_p_value"],
                "status": fields["stability_status"],
                "method_b_evaluation": fields["method_b_evaluation"],
                "paired_support_summary": fields["paired_support_summary"],
            })

        return {
            "prot_threshold": prot,
            "alpha": 0.05,
            "comparisons": comps_list,
        }

    def _build_attribution_data(self) -> Dict[str, Any]:
        """
        Return authoritative multidimensional attribution results matching `attribution.py`.
        Consumes persisted/computed `multidimensional_attribution` when present, or delegates
        directly to `compute_multidimensional_attribution()`.
        """
        if isinstance(self.raw_multi_attr, dict) and "dominant_dimension" in self.raw_multi_attr:
            i_temp = _num(self.raw_multi_attr.get("temporal_impact"))
            i_spat = _num(self.raw_multi_attr.get("spatial_impact"))
            i_samp = _num(self.raw_multi_attr.get("sampling_impact"))
            w_temp = _num(self.raw_multi_attr.get("weight_temporal"))
            w_spat = _num(self.raw_multi_attr.get("weight_spatial"))
            w_samp = _num(self.raw_multi_attr.get("weight_sampling"))
            dom = self.raw_multi_attr.get("dominant_dimension", "unavailable")
            stmt = self.raw_multi_attr.get("attribution_statement", "")
            return {
                "dominant_dimension": dom,
                "temporal_impact": i_temp,
                "spatial_impact": i_spat,
                "sampling_impact": i_samp,
                "weight_temporal": w_temp,
                "weight_spatial": w_spat,
                "weight_sampling": w_samp,
                "max_discrepancy_rep": self.raw_multi_attr.get("max_discrepancy_rep"),
                "max_discrepancy_delta": _num(self.raw_multi_attr.get("max_discrepancy_delta")),
                "temporal_mean_delta": i_temp,
                "spatial_mean_delta": i_spat,
                "sampling_mean_delta": i_samp,
                "narrative": stmt,
                "attribution_statement": stmt,
                "limitations": self.raw_multi_attr.get("limitations"),
            }

        stability_dict: Dict[str, StabilityClassificationResult] = {}
        study = self._extract_study_metadata()
        default_prot = study["prot_threshold"] if study["prot_threshold"] is not None else DEFAULT_PROT_THRESHOLD

        for comp in self.comparisons.values():
            if not isinstance(comp, dict) or comp.get("status") == "FAILED":
                continue
            alt_id = comp.get("alternative_id")
            if not alt_id:
                continue

            st_cls = comp.get("stability_classification")
            if isinstance(st_cls, dict) and st_cls:
                try:
                    stability_dict[alt_id] = StabilityClassificationResult.model_validate(st_cls)
                    continue
                except Exception:
                    pass

            fields = self._extract_comparison_fields(comp)
            delta = fields["delta_trend"]
            status_str = fields["stability_status"]
            if delta is None or status_str not in {s.value for s in StabilityStatus}:
                continue

            ci90: Tuple[float, float] = (
                fields["ci_90_lower"] if fields["ci_90_lower"] is not None else float("nan"),
                fields["ci_90_upper"] if fields["ci_90_upper"] is not None else float("nan"),
            )
            ci95: Tuple[float, float] = (
                fields["ci_95_lower"] if fields["ci_95_lower"] is not None else float("nan"),
                fields["ci_95_upper"] if fields["ci_95_upper"] is not None else float("nan"),
            )

            tost_obj = None
            raw_tost = comp.get("tost_result")
            if isinstance(raw_tost, dict):
                try:
                    tost_obj = TOSTResult.model_validate(raw_tost)
                except Exception:
                    tost_obj = None

            stability_dict[alt_id] = StabilityClassificationResult(
                baseline_id=comp.get("baseline_id", "REP_0"),
                alternative_id=alt_id,
                delta_trend=delta,
                prot_threshold=fields["prot_threshold"] if fields["prot_threshold"] is not None else default_prot,
                status=StabilityStatus(status_str),
                paired_ci_90=ci90,
                paired_ci_95=ci95,
                tost_p_value=fields["tost_p_value"] if fields["tost_p_value"] is not None else float("nan"),
                is_directional_reversal=fields["is_directional_reversal"],
                justification=comp.get("justification") or "",
                tost_result=tost_obj,
                uncertainty_method_selected=fields["se_method"],
            )

        dimension_by_rep = {
            comp.get("alternative_id"): comp.get("changed_dimension")
            for comp in self.comparisons.values()
            if isinstance(comp, dict) and comp.get("alternative_id") and comp.get("changed_dimension")
        }
        attr_eval = compute_multidimensional_attribution(stability_dict, dimension_by_rep=dimension_by_rep)
        return {
            "dominant_dimension": attr_eval.dominant_dimension,
            "temporal_impact": attr_eval.temporal_impact,
            "spatial_impact": attr_eval.spatial_impact,
            "sampling_impact": attr_eval.sampling_impact,
            "weight_temporal": attr_eval.weight_temporal,
            "weight_spatial": attr_eval.weight_spatial,
            "weight_sampling": attr_eval.weight_sampling,
            "max_discrepancy_rep": attr_eval.max_discrepancy_rep,
            "max_discrepancy_delta": attr_eval.max_discrepancy_delta,
            "temporal_mean_delta": attr_eval.temporal_impact,
            "spatial_mean_delta": attr_eval.spatial_impact,
            "sampling_mean_delta": attr_eval.sampling_impact,
            "narrative": attr_eval.attribution_statement,
            "attribution_statement": attr_eval.attribution_statement,
            "limitations": attr_eval.limitations,
        }

    def _build_caveats_data(self) -> List[str]:
        """Compile scientific boundaries and caveats."""
        return [
            "NOAA OISST v2.1 AVHRR-only measures bulk SST (~0.2m) tuned with in-situ drifters; not a direct measure of Ocean Heat Content (OHC).",
            "Spatial applicability is geographically bounded to the analyzed regional domain (default Bay of Bengal 5°N–15°N, 80°E–90°E).",
            "Cells with fractional ocean area < 0.50 are excluded by the official NOAA ocean mask.",
            "Unobserved pixels due to land or missing satellite data are preserved as NaN and are never imputed.",
            "Under sparse sampling, daily basin-mean coverage (daily_spatial_coverage) measures mean per-timestep ocean fraction, whereas pixel_union_spatial_coverage measures cumulative ocean cells meeting >=30 observations; PMBB pairs 1D regional-mean trajectories on overlapping timesteps.",
            "Unsupported representation dimensions in current scope (excluded from evaluation and attribution): multi_sensor_satellite, in_situ_argo, and depth_representation.",
            "Current attribution evaluates one-factor-at-a-time shifts around REP_0; simultaneous spatial x temporal x sampling interactions remain unmodeled.",
            f"Method status is {METHOD_STATUS_CALIBRATION_ACCEPTED}: unconditional false-alarm rate calibration is accepted under the predeclared 0.005-0.015 corridor (all 15 SUPPORTED null scenarios pass).",
        ]

    def _build_provenance_data(self) -> Dict[str, Any]:
        """Extract provenance and audit records without fabricating missing runtime metadata."""
        anal_prov = self.prov.get("analysis_provenance") or {}
        soft_prov = self.prov.get("software_provenance") or {}
        deps = soft_prov.get("dependency_versions") or {}

        exp_id = self.summary.get("experiment_id") or self.exp.get("experiment_id") or self.prov.get("experiment_id")
        spec_hash = (
            self.prov.get("canonical_sha256")
            or self.prov.get("specification_hash")
            or self.summary.get("manifest_hash")
            or self.exp.get("manifest_hash")
            or self.manifest.get("manifest_hash")
        )
        seed = _int_val(self.config.get("random_seed"))
        if seed is None:
            seed = _int_val(self.summary.get("global_seed"))
        if seed is None:
            seed = _int_val(anal_prov.get("random_seed"))

        exec_time = _num(self.summary.get("duration_seconds"))
        if exec_time is None:
            exec_time = _num(self.summary.get("execution_time_seconds"))

        return {
            "experiment_id": exp_id,
            "specification_hash": spec_hash,
            "random_seed": seed,
            "python_version": soft_prov.get("python_version"),
            "numpy_version": deps.get("numpy"),
            "scipy_version": deps.get("scipy"),
            "xarray_version": deps.get("xarray"),
            "execution_time_seconds": exec_time,
        }
