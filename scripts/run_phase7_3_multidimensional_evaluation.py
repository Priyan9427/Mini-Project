#!/usr/bin/env python3
"""
OceanX V2 — Phase 7.3: Multidimensional Representation Sensitivity Evaluation Engine.

Executes the central representation-stability experiment on the authoritative five-year
NOAA OISST v2.1 observational archive (2021-01-01 to 2025-12-31, Bay of Bengal).

Controlled Experiments:
1. Temporal Cadence Variations:
   - T01: Weekly aggregation (ISO 7-day, REP_1)
   - T02: Monthly aggregation (Calendar month, REP_2)
   - T03: Fortnightly aggregation (14-day)
2. Spatial Resolution Variations:
   - S01: 0.50° spatial coarsening (REP_3)
   - S02: 1.00° spatial coarsening (REP_4)
   - S03: 2.00° spatial coarsening
3. Temporal Window Variations:
   - W01: Early 3-year sub-period (2021-01-01 to 2023-12-31)
   - W02: Late 3-year sub-period (2023-01-01 to 2025-12-31)
   - W03: First 4-year sub-period (2021-01-01 to 2024-12-31)
4. Sampling Density & Missingness Variations:
   - D01: 3-day subsampling
   - D02: 5-day subsampling
   - D03: 10-day subsampling
   - M01: Controlled 15% monsoon dropout (Jun–Sep)
   - M02: Controlled 30% monsoon dropout (Jun–Sep)
5. Observation Subsets:
   - SUB01: Southwest Monsoon / Summer subset (Jun 1 – Sep 30)
   - SUB02: Northeast Monsoon / Winter subset (Nov 1 – Feb 28/29)
   - SUB03: Western Shelf / Coastal domain (80°E–84°E)
   - SUB04: Deep Central Basin / Open ocean (85°E–90°E)
6. Depth Representation:
   - DEP01: Subsurface depth profile (Documented as PHYSICALLY_UNSUPPORTED)
7. Targeted Interaction Experiments:
   - INT01: Spatial Scale (1.00°) × Temporal Aggregation (Monthly)
   - INT02: Temporal Window (Early 3-yr) × Sampling Density (5-day)
   - INT03: Spatial Scale (1.00°) × Observation Subset (Open ocean 85°E–90°E)

SDR-006 (PROT = ±0.010 °C/yr) and Method A production default are strictly enforced.
"""

import argparse
from functools import partial
import hashlib
import json
import logging
import math
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import xarray as xr
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.contracts import StabilityStatus
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.rsi import compute_representation_score, compute_rsi
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
    compute_tost_equivalence,
)
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.representation.coarsening import coarsen_spatial_representation

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("phase7_3_sensitivity")

# Silence noisy sub-loggers
logging.getLogger("oceanx.oceanx_engine.analysis.paired").setLevel(logging.WARNING)
logging.getLogger("oceanx.oceanx_engine.analysis.stability").setLevel(logging.WARNING)
logging.getLogger("oceanx.oceanx_engine.analysis.hac").setLevel(logging.WARNING)


def audit_cache_manifest(cache_dir: Path) -> Dict[str, Any]:
    """Audit the physical 5-year NOAA OISST cache for 100% completeness."""
    expected_dates = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    manifest_path = cache_dir / "cache_manifest.json"
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

    present_count = 0
    total_bytes = 0
    missing = []
    hasher = hashlib.sha256()

    for d in expected_dates:
        filename = f"oisst_bob_{d.strftime('%Y%m%d')}.nc"
        fp = cache_dir / filename
        if fp.exists() and fp.stat().st_size > 0:
            present_count += 1
            sz = fp.stat().st_size
            total_bytes += sz
            hasher.update(filename.encode("utf-8"))
            hasher.update(str(sz).encode("utf-8"))
        else:
            missing.append(d.strftime("%Y-%m-%d"))

    archive_fingerprint = hasher.hexdigest()
    logger.info(
        f"Cache audit: {present_count}/{len(expected_dates)} daily files present "
        f"({total_bytes / (1024*1024):.2f} MB, SHA-256 fingerprint: {archive_fingerprint[:16]}...)"
    )
    return {
        "expected_days": len(expected_dates),
        "present_count": present_count,
        "missing_count": len(missing),
        "completeness_pct": present_count / len(expected_dates) * 100.0,
        "total_megabytes": total_bytes / (1024 * 1024),
        "archive_fingerprint": archive_fingerprint,
    }


def evaluate_comparison(
    exp_id: str,
    name: str,
    dimension: str,
    y_base: np.ndarray,
    t_base: pd.DatetimeIndex,
    y_alt: np.ndarray,
    t_alt: pd.DatetimeIndex,
    alt_rep_id: str,
    justification: str,
    is_cross_cadence: bool = False,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    random_seed: int = 42,
    alternative_cadence: str = "daily",
    model_specification: str = "model_a",
) -> Dict[str, Any]:
    """Execute rigorous paired inference, HAC estimation, and Schuirmann TOST classification.

    ``alternative_cadence`` selects the HAC bandwidth rule for the alternative series. It is
    stated by the caller because identifiers such as ``REP_2`` do not say "monthly".
    """
    hac_base = fit_harmonic_regression_with_hac(
        y_base, timestamps=t_base, cadence="daily", model_specification=model_specification
    )
    hac_alt = fit_harmonic_regression_with_hac(
        y_alt, timestamps=t_alt, cadence=alternative_cadence, model_specification=model_specification
    )

    paired = compute_paired_trend_inference(
        y_base,
        t_base,
        y_alt,
        t_alt,
        alternative_id=alt_rep_id,
        n_replications=150,
        random_seed=random_seed,
        model_specification=model_specification,
    )

    se_choice = "independent" if is_cross_cadence else "auto"
    stab = classify_finding_stability(
        paired,
        prot_threshold=prot_threshold,
        se_choice=se_choice,
    )
    score_sk = compute_representation_score(stab, prot_threshold=prot_threshold)

    delta_beta = paired.delta_trend
    se_val = stab.tost_result.se
    ci_90 = stab.paired_ci_90
    ci_95 = stab.paired_ci_95

    return {
        "experiment_id": exp_id,
        "name": name,
        "dimension": dimension,
        "factor_baseline": f"Daily 0.25° (N={len(y_base)})",
        "factor_alternative": f"{alt_rep_id} (N={len(y_alt)})",
        "n_baseline": len(y_base),
        "n_alternative": len(y_alt),
        "trend_baseline": float(hac_base.trend),
        "hac_se_baseline": float(hac_base.hac_se),
        "p_value_baseline": float(hac_base.p_value) if hac_base.p_value is not None else 0.0,
        "amplitude_baseline": float(hac_base.amplitude),
        "phase_baseline": float(hac_base.phase_radians) if hac_base.phase_radians is not None else 0.0,
        "trend_alternative": float(hac_alt.trend),
        "hac_se_alternative": float(hac_alt.hac_se),
        "p_value_alternative": float(hac_alt.p_value) if hac_alt.p_value is not None else 0.0,
        "amplitude_alternative": float(hac_alt.amplitude),
        "phase_alternative": float(hac_alt.phase_radians) if hac_alt.phase_radians is not None else 0.0,
        "delta_trend": float(delta_beta),
        "delta_trend_pct": float(delta_beta / hac_base.trend * 100.0) if hac_base.trend != 0 else 0.0,
        "se_delta": float(se_val),
        "ci_90_lower": float(ci_90[0]),
        "ci_90_upper": float(ci_90[1]),
        "ci_95_lower": float(ci_95[0]),
        "ci_95_upper": float(ci_95[1]),
        "tost_p_value": float(stab.tost_p_value) if stab.tost_p_value is not None else 1.0,
        "stability_status": stab.status.value,
        "is_directional_reversal": bool(stab.is_directional_reversal),
        "score_sk": float(score_sk),
        "uncertainty_method": stab.uncertainty_method_selected,
        "justification": justification,
    }


def generate_forest_plot_svg(experiments: List[Dict[str, Any]], out_path: Path):
    """Generate high-resolution vector SVG forest plot showing effect sizes and TOST bounds."""
    # Filter out unsupported experiments for visualization
    valid_exps = [e for e in experiments if e.get("stability_status") != "PHYSICALLY_UNSUPPORTED"]
    n_items = len(valid_exps)

    svg_w = 980
    row_h = 28
    margin_top = 80
    margin_bottom = 60
    margin_left = 320
    margin_right = 220
    svg_h = margin_top + n_items * row_h + margin_bottom

    plot_w = svg_w - margin_left - margin_right
    x_min = -0.060
    x_max = +0.060
    scale_x = lambda val: margin_left + (val - x_min) / (x_max - x_min) * plot_w

    x_zero = scale_x(0.0)
    x_prot_neg = scale_x(-0.010)
    x_prot_pos = scale_x(+0.010)

    lines = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">')
    lines.append('  <style>')
    lines.append('    .title { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 16px; font-weight: bold; fill: #0f172a; }')
    lines.append('    .subtitle { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 12px; fill: #64748b; }')
    lines.append('    .axis-text { font-family: monospace; font-size: 10px; fill: #475569; text-anchor: middle; }')
    lines.append('    .label { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 11px; fill: #1e293b; }')
    lines.append('    .stat-text { font-family: monospace; font-size: 10px; fill: #0f172a; }')
    lines.append('    .corridor { fill: #ecfdf5; stroke: #10b981; stroke-dasharray: 4,4; stroke-width: 1.5; }')
    lines.append('  </style>')
    lines.append('  <rect width="100%" height="100%" fill="#ffffff" />')

    # Title
    lines.append(f'  <text x="{margin_left}" y="30" class="title">OceanX V2 — Multidimensional Representation Stability Forest Plot</text>')
    lines.append(f'  <text x="{margin_left}" y="48" class="subtitle">Observational Pilot Study (NOAA OISST v2.1, 2021–2025, Bay of Bengal). Corridor: PROT = ±0.010 °C/yr</text>')

    # Corridor shading
    lines.append(f'  <rect x="{x_prot_neg}" y="{margin_top}" width="{x_prot_pos - x_prot_neg}" height="{n_items * row_h}" class="corridor" />')
    lines.append(f'  <line x1="{x_zero}" y1="{margin_top}" x2="{x_zero}" y2="{margin_top + n_items * row_h}" stroke="#94a3b8" stroke-width="1" />')

    # X axis grid
    for val in [-0.06, -0.04, -0.02, -0.01, 0.0, 0.01, 0.02, 0.04, 0.06]:
        cx = scale_x(val)
        lines.append(f'  <line x1="{cx}" y1="{margin_top}" x2="{cx}" y2="{margin_top + n_items * row_h}" stroke="#e2e8f0" stroke-width="0.8" />')
        lines.append(f'  <text x="{cx}" y="{margin_top + n_items * row_h + 18}" class="axis-text">{val:+.2f}</text>')

    lines.append(f'  <text x="{x_zero}" y="{margin_top + n_items * row_h + 34}" class="axis-text" font-weight="bold">Trend Discrepancy Delta (deg C/year)</text>')

    # Rows
    for i, exp in enumerate(valid_exps):
        y = margin_top + i * row_h + row_h / 2
        bg_fill = "#f8fafc" if i % 2 == 0 else "#ffffff"
        lines.append(f'  <rect x="10" y="{y - row_h/2}" width="{svg_w - 20}" height="{row_h}" fill="{bg_fill}" />')

        # Experiment label
        name = exp["name"]
        dim = exp["dimension"]
        status = exp["stability_status"]
        delta = exp["delta_trend"]
        ci90_lo = exp["ci_90_lower"]
        ci90_hi = exp["ci_90_upper"]

        status_color = "#10b981" if status == "STABLE" else ("#ef4444" if status in ("UNSTABLE", "DIRECTIONAL_REVERSAL") else "#f59e0b")

        lines.append(f'  <text x="20" y="{y + 4}" class="label">{exp["experiment_id"]}: {name[:36]}</text>')

        # CI line clamped to plot bounds
        x_lo = max(margin_left, min(margin_left + plot_w, scale_x(ci90_lo)))
        x_hi = max(margin_left, min(margin_left + plot_w, scale_x(ci90_hi)))
        x_pt = max(margin_left, min(margin_left + plot_w, scale_x(delta)))

        lines.append(f'  <line x1="{x_lo}" y1="{y}" x2="{x_hi}" y2="{y}" stroke="{status_color}" stroke-width="2.5" />')
        lines.append(f'  <circle cx="{x_pt}" cy="{y}" r="3.5" fill="{status_color}" stroke="#ffffff" stroke-width="1" />')

        # Stat text
        lines.append(f'  <text x="{margin_left + plot_w + 15}" y="{y + 4}" class="stat-text" fill="{status_color}">[{status}] Delta={delta:+.4f}</text>')

    lines.append('</svg>')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    logger.info(f"Forest plot SVG saved to {out_path}")


def generate_radar_chart_svg(dim_scores: Dict[str, float], out_path: Path):
    """Generate vector SVG multi-dimensional radar plot showing stability scores by dimension."""
    svg_w = 600
    svg_h = 500
    cx = 300
    cy = 260
    radius = 160

    dims = list(dim_scores.keys())
    scores = [dim_scores[d] for d in dims]
    n_axes = len(dims)

    lines = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">')
    lines.append('  <style>')
    lines.append('    .radar-title { font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 15px; font-weight: bold; fill: #0f172a; text-anchor: middle; }')
    lines.append('    .axis-lbl { font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 11px; fill: #1e293b; text-anchor: middle; font-weight: 500; }')
    lines.append('    .grid-circle { fill: none; stroke: #cbd5e1; stroke-width: 0.8; stroke-dasharray: 2,2; }')
    lines.append('    .polygon { fill: rgba(16, 185, 129, 0.25); stroke: #10b981; stroke-width: 2.2; }')
    lines.append('  </style>')
    lines.append('  <rect width="100%" height="100%" fill="#ffffff" />')
    lines.append(f'  <text x="{cx}" y="35" class="radar-title">OceanX V2 — Multi-Dimensional Representation Stability Profile</text>')

    # Concentric rings
    for r_lvl in [0.2, 0.4, 0.6, 0.8, 1.0]:
        r = radius * r_lvl
        lines.append(f'  <circle cx="{cx}" cy="{cy}" r="{r}" class="grid-circle" />')
        lines.append(f'  <text x="{cx + 5}" y="{cy - r + 10}" font-family="monospace" font-size="9" fill="#94a3b8">{r_lvl:.1f}</text>')

    # Axis spokes and labels
    poly_pts = []
    for i, (dim, score) in enumerate(zip(dims, scores)):
        angle = -math.pi / 2 + 2 * math.pi * i / n_axes
        ax_x = cx + radius * math.cos(angle)
        ax_y = cy + radius * math.sin(angle)
        lines.append(f'  <line x1="{cx}" y1="{cy}" x2="{ax_x}" y2="{ax_y}" stroke="#94a3b8" stroke-width="1" />')

        # Label position
        lbl_x = cx + (radius + 28) * math.cos(angle)
        lbl_y = cy + (radius + 20) * math.sin(angle)
        lines.append(f'  <text x="{lbl_x}" y="{lbl_y}" class="axis-lbl">{dim}\n({score:.2f})</text>')

        # Polygon point
        pt_r = radius * min(1.0, max(0.0, score))
        px = cx + pt_r * math.cos(angle)
        py = cy + pt_r * math.sin(angle)
        poly_pts.append(f"{px:.1f},{py:.1f}")

    lines.append(f'  <polygon points="{" ".join(poly_pts)}" class="polygon" />')

    # Points on vertices
    for pt in poly_pts:
        px, py = pt.split(",")
        lines.append(f'  <circle cx="{px}" cy="{py}" r="4" fill="#10b981" stroke="#ffffff" stroke-width="1.5" />')

    lines.append('</svg>')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    logger.info(f"Radar chart SVG saved to {out_path}")


def run_phase_7_3_evaluation(
    model_specification: str = "model_a",
    evidence_dir: Path = Path("docs/evidence"),
) -> Dict[str, Any]:
    """Execute the 22-experiment sensitivity evaluation with one seasonal model for every fit."""
    evaluate = partial(evaluate_comparison, model_specification=model_specification)
    logger.info("Starting Phase 7.3 Multidimensional Representation Sensitivity Evaluation...")
    t0_suite = time.time()

    cache_dir = Path("data/cache")
    audit = audit_cache_manifest(cache_dir)
    assert audit["missing_count"] == 0, f"Cache audit failed: {audit['missing_count']} files missing!"

    # 1. Assemble Multiannual Baseline Dataset
    logger.info("Assembling 5-year NOAA OISST v2.1 observational field (2021-01-01 to 2025-12-31)...")
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    times_base = pd.DatetimeIndex(ds.time.values)
    reg_base_da, _, _ = compute_regional_sst_series(ds)
    y_base = reg_base_da.values.astype(np.float64)

    hac_base = fit_harmonic_regression_with_hac(
        y_base, timestamps=times_base, cadence="daily", model_specification=model_specification
    )
    logger.info(
        f"Baseline REP_0 fit: Trend = {hac_base.trend:+.6f} °C/yr, HAC SE = {hac_base.hac_se:.6f}, "
        f"p = {hac_base.p_value:.6f}, Amp = {hac_base.amplitude:.4f} °C, R2 = {hac_base.r_squared:.4f}"
    )

    experiments: List[Dict[str, Any]] = []

    # ==========================================
    # GROUP 1: TEMPORAL CADENCE VARIATIONS
    # ==========================================
    logger.info("Evaluating Group 1: Temporal Cadence Variations...")
    df_base = pd.DataFrame({"sst": y_base}, index=times_base)

    # T01: Weekly Aggregation (REP_1)
    df_weekly = df_base.resample("W-MON").mean().dropna()
    y_weekly = df_weekly["sst"].values
    t_weekly = df_weekly.index
    experiments.append(
        evaluate(
            exp_id="EXP_T01",
            name="Weekly Temporal Aggregation (REP_1)",
            dimension="temporal_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_weekly,
            t_alt=t_weekly,
            alt_rep_id="REP_1",
            alternative_cadence="weekly",
            justification="ISO 7-day aggregation; tests intra-seasonal aliasing and cadence sensitivity.",
            is_cross_cadence=True,
        )
    )

    # T02: Monthly Aggregation (REP_2)
    df_monthly = df_base.resample("MS").mean().dropna()
    y_monthly = df_monthly["sst"].values
    t_monthly = df_monthly.index
    experiments.append(
        evaluate(
            exp_id="EXP_T02",
            name="Monthly Temporal Aggregation (REP_2)",
            dimension="temporal_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_monthly,
            t_alt=t_monthly,
            alt_rep_id="REP_2",
            alternative_cadence="monthly",
            justification="Calendar monthly binning; standard in CMIP/IPCC multi-model climate reporting.",
            is_cross_cadence=True,
        )
    )

    # T03: Fortnightly Aggregation (14-day)
    df_fortnight = df_base.resample("2W").mean().dropna()
    y_fortnight = df_fortnight["sst"].values
    t_fortnight = df_fortnight.index
    experiments.append(
        evaluate(
            exp_id="EXP_T03",
            name="Fortnightly Temporal Aggregation (14-day)",
            dimension="temporal_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_fortnight,
            t_alt=t_fortnight,
            alt_rep_id="REP_14D",
            alternative_cadence="weekly",
            justification="14-day biweekly binning bridging weekly and monthly observational cadences.",
            is_cross_cadence=True,
        )
    )

    # ==========================================
    # GROUP 2: SPATIAL COARSENING VARIATIONS
    # ==========================================
    logger.info("Evaluating Group 2: Spatial Resolution Variations...")

    # S01: 0.50° Spatial Coarsening (REP_3)
    ds_050 = coarsen_spatial_representation(ds, target_res=0.50)
    reg_050_da, _, _ = compute_regional_sst_series(ds_050)
    experiments.append(
        evaluate(
            exp_id="EXP_S01",
            name="0.50° Spatial Coarsening (REP_3)",
            dimension="spatial_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_050_da.values,
            t_alt=times_base,
            alt_rep_id="REP_3",
            justification="2x2 authalic spherical coarsening preserving exact ocean cell integrals.",
            is_cross_cadence=False,
        )
    )

    # S02: 1.00° Spatial Coarsening (REP_4)
    ds_100 = coarsen_spatial_representation(ds, target_res=1.00)
    reg_100_da, _, _ = compute_regional_sst_series(ds_100)
    experiments.append(
        evaluate(
            exp_id="EXP_S02",
            name="1.00° Spatial Coarsening (REP_4)",
            dimension="spatial_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_100_da.values,
            t_alt=times_base,
            alt_rep_id="REP_4",
            justification="4x4 authalic spherical coarsening matching standard 1° global climate models.",
            is_cross_cadence=False,
        )
    )

    # S03: 2.00° Spatial Coarsening
    ds_200 = coarsen_spatial_representation(ds, target_res=2.00)
    reg_200_da, _, _ = compute_regional_sst_series(ds_200)
    experiments.append(
        evaluate(
            exp_id="EXP_S03",
            name="2.00° Spatial Coarsening",
            dimension="spatial_resolution",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_200_da.values,
            t_alt=times_base,
            alt_rep_id="REP_2DEG",
            justification="8x8 authalic coarsening; tests whether broad coastal exclusion introduces bias.",
            is_cross_cadence=False,
        )
    )

    # ==========================================
    # GROUP 3: TEMPORAL WINDOW VARIATIONS
    # ==========================================
    logger.info("Evaluating Group 3: Temporal Window Variations...")

    # W01: Early 3-year Window (2021-01-01 to 2023-12-31)
    mask_w1 = times_base <= pd.Timestamp("2023-12-31")
    y_w1 = y_base[mask_w1]
    t_w1 = times_base[mask_w1]
    experiments.append(
        evaluate(
            exp_id="EXP_W01",
            name="Early 3-Year Window (2021–2023)",
            dimension="temporal_window",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_w1,
            t_alt=t_w1,
            alt_rep_id="WIN_21_23",
            justification="Examines early 3-year sub-period trend sensitivity before 2024–2025 heatwave events.",
            is_cross_cadence=True,
        )
    )

    # W02: Late 3-year Window (2023-01-01 to 2025-12-31)
    mask_w2 = times_base >= pd.Timestamp("2023-01-01")
    y_w2 = y_base[mask_w2]
    t_w2 = times_base[mask_w2]
    experiments.append(
        evaluate(
            exp_id="EXP_W02",
            name="Late 3-Year Window (2023–2025)",
            dimension="temporal_window",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_w2,
            t_alt=t_w2,
            alt_rep_id="WIN_23_25",
            justification="Examines late 3-year sub-period capturing recent global and regional warming surges.",
            is_cross_cadence=True,
        )
    )

    # W03: First 4-year Window (2021-01-01 to 2024-12-31)
    mask_w3 = times_base <= pd.Timestamp("2024-12-31")
    y_w3 = y_base[mask_w3]
    t_w3 = times_base[mask_w3]
    experiments.append(
        evaluate(
            exp_id="EXP_W03",
            name="First 4-Year Window (2021–2024)",
            dimension="temporal_window",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_w3,
            t_alt=t_w3,
            alt_rep_id="WIN_21_24",
            justification="4-year truncation testing sensitivity to the terminal 2025 observation year.",
            is_cross_cadence=True,
        )
    )

    # ==========================================
    # GROUP 4: SAMPLING DENSITY & MISSING DATA
    # ==========================================
    logger.info("Evaluating Group 4: Sampling Density & Missingness Variations...")

    # D01: 3-day Subsampling
    mask_d3 = np.arange(len(y_base)) % 3 == 0
    experiments.append(
        evaluate(
            exp_id="EXP_D01",
            name="3-Day Reduced Sampling",
            dimension="sampling_density",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_d3],
            t_alt=times_base[mask_d3],
            alt_rep_id="SMP_3D",
            justification="Reduced observation frequency simulating orbital repeat cycles (every 3 days).",
            is_cross_cadence=True,
        )
    )

    # D02: 5-day Subsampling
    mask_d5 = np.arange(len(y_base)) % 5 == 0
    experiments.append(
        evaluate(
            exp_id="EXP_D02",
            name="5-Day Reduced Sampling",
            dimension="sampling_density",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_d5],
            t_alt=times_base[mask_d5],
            alt_rep_id="SMP_5D",
            justification="Subsampling every 5th day simulating pentad climatological products.",
            is_cross_cadence=True,
        )
    )

    # D03: 10-day Subsampling
    mask_d10 = np.arange(len(y_base)) % 10 == 0
    experiments.append(
        evaluate(
            exp_id="EXP_D03",
            name="10-Day Reduced Sampling",
            dimension="sampling_density",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_d10],
            t_alt=times_base[mask_d10],
            alt_rep_id="SMP_10D",
            justification="Dekadal observation cadence simulating sparse operational monitoring tracks.",
            is_cross_cadence=True,
        )
    )

    # M01: Controlled 15% Monsoon Missingness Dropout
    rng_m = np.random.default_rng(42)
    is_monsoon = times_base.month.isin([6, 7, 8, 9])
    monsoon_dropout_15 = rng_m.uniform(0, 1, size=len(y_base)) < 0.15
    mask_m1 = ~(is_monsoon & monsoon_dropout_15)
    experiments.append(
        evaluate(
            exp_id="EXP_M01",
            name="Monsoon Cloud Dropout (15%)",
            dimension="missing_data",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_m1],
            t_alt=times_base[mask_m1],
            alt_rep_id="DRP_15PCT",
            justification="Simulates 15% infrared satellite cloud obscuration during southwest monsoon.",
            is_cross_cadence=True,
        )
    )

    # M02: Controlled 30% Monsoon Missingness Dropout
    monsoon_dropout_30 = rng_m.uniform(0, 1, size=len(y_base)) < 0.30
    mask_m2 = ~(is_monsoon & monsoon_dropout_30)
    experiments.append(
        evaluate(
            exp_id="EXP_M02",
            name="Monsoon Cloud Dropout (30%)",
            dimension="missing_data",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_m2],
            t_alt=times_base[mask_m2],
            alt_rep_id="DRP_30PCT",
            justification="Simulates severe 30% persistent monsoon cloud gaps across Bay of Bengal.",
            is_cross_cadence=True,
        )
    )

    # ==========================================
    # GROUP 5: OBSERVATION SUBSETS
    # ==========================================
    logger.info("Evaluating Group 5: Observation Subsets...")

    # SUB01: Southwest Monsoon / Summer Subset (Jun 1 – Sep 30)
    mask_summer = times_base.month.isin([6, 7, 8, 9])
    experiments.append(
        evaluate(
            exp_id="EXP_SUB01",
            name="Summer / SW Monsoon Subset (Jun–Sep)",
            dimension="observation_subset",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_summer],
            t_alt=times_base[mask_summer],
            alt_rep_id="SUB_SW_MONSOON",
            justification="Examines whether summer monsoon warming rate diverges from annual average.",
            is_cross_cadence=True,
        )
    )

    # SUB02: Northeast Monsoon / Winter Subset (Nov 1 – Feb 28/29)
    mask_winter = times_base.month.isin([11, 12, 1, 2])
    experiments.append(
        evaluate(
            exp_id="EXP_SUB02",
            name="Winter / NE Monsoon Subset (Nov–Feb)",
            dimension="observation_subset",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_winter],
            t_alt=times_base[mask_winter],
            alt_rep_id="SUB_NE_MONSOON",
            justification="Examines dry winter season warming trajectory vs annual baseline.",
            is_cross_cadence=True,
        )
    )

    # SUB03: Western Shelf / Coastal domain (80°E–84°E)
    ds_shelf = ds.sel(lon=slice(80.0, 84.0))
    reg_shelf_da, _, _ = compute_regional_sst_series(ds_shelf)
    experiments.append(
        evaluate(
            exp_id="EXP_SUB03",
            name="Western Shelf / Coastal Subset (80°E–84°E)",
            dimension="observation_subset",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_shelf_da.values,
            t_alt=times_base,
            alt_rep_id="SUB_COASTAL",
            justification="Restricts domain to Indian coastline / shelf waters subject to river runoff.",
            is_cross_cadence=False,
        )
    )

    # SUB04: Deep Central Basin / Open Ocean domain (85°E–90°E)
    ds_open = ds.sel(lon=slice(85.0, 90.0))
    reg_open_da, _, _ = compute_regional_sst_series(ds_open)
    experiments.append(
        evaluate(
            exp_id="EXP_SUB04",
            name="Deep Central Basin Subset (85°E–90°E)",
            dimension="observation_subset",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_open_da.values,
            t_alt=times_base,
            alt_rep_id="SUB_OPEN_OCEAN",
            justification="Restricts domain to deep central basin waters away from coastal boundary.",
            is_cross_cadence=False,
        )
    )

    # ==========================================
    # GROUP 6: DEPTH REPRESENTATION (EXPLICIT BOUNDARY)
    # ==========================================
    logger.info("Evaluating Group 6: Depth Representation...")
    experiments.append({
        "experiment_id": "EXP_DEP01",
        "name": "Subsurface Depth Profile Variation",
        "dimension": "depth_representation",
        "factor_baseline": "Surface Foundation SST (0m)",
        "factor_alternative": "Unsupported",
        "n_baseline": len(y_base),
        "n_alternative": 0,
        "trend_baseline": float(hac_base.trend),
        "hac_se_baseline": float(hac_base.hac_se),
        "p_value_baseline": float(hac_base.p_value) if hac_base.p_value is not None else 0.0,
        "amplitude_baseline": float(hac_base.amplitude),
        "phase_baseline": float(hac_base.phase_radians) if hac_base.phase_radians is not None else 0.0,
        "trend_alternative": float("nan"),
        "hac_se_alternative": float("nan"),
        "p_value_alternative": float("nan"),
        "amplitude_alternative": float("nan"),
        "phase_alternative": float("nan"),
        "delta_trend": float("nan"),
        "delta_trend_pct": float("nan"),
        "se_delta": float("nan"),
        "ci_90_lower": float("nan"),
        "ci_90_upper": float("nan"),
        "ci_95_lower": float("nan"),
        "ci_95_upper": float("nan"),
        "tost_p_value": float("nan"),
        "stability_status": "PHYSICALLY_UNSUPPORTED",
        "is_directional_reversal": False,
        "score_sk": float("nan"),
        "uncertainty_method": "none",
        "justification": (
            "NOAA OISST v2.1 AVHRR is strictly a foundation sea surface temperature (SST) product "
            "calibrated at depth z=0m. Subsurface vertical profiles are physically unsupported in this "
            "data product and are excluded from synthetic distortion in adherence to Phase 7.3 directives."
        ),
    })

    # ==========================================
    # GROUP 7: TARGETED SCIENTIFIC INTERACTIONS
    # ==========================================
    logger.info("Evaluating Group 7: Targeted Interaction Experiments...")

    # INT01: Spatial Scale (1.00°) × Temporal Aggregation (Monthly)
    df_100 = pd.DataFrame({"sst": reg_100_da.values}, index=times_base)
    df_100_monthly = df_100.resample("MS").mean().dropna()
    experiments.append(
        evaluate(
            exp_id="EXP_INT01",
            name="Spatial (1.00°) × Temporal (Monthly)",
            dimension="interaction_spatial_temporal",
            y_base=y_base,
            t_base=times_base,
            y_alt=df_100_monthly["sst"].values,
            t_alt=df_100_monthly.index,
            alt_rep_id="INT_1DEG_MONTHLY",
            alternative_cadence="monthly",
            justification="Simultaneous 4x4 spatial coarsening and monthly binning matching coarse climate models.",
            is_cross_cadence=True,
        )
    )

    # INT02: Temporal Window (Early 3-yr) × Sampling Density (5-day)
    mask_int2 = (times_base <= pd.Timestamp("2023-12-31")) & (np.arange(len(y_base)) % 5 == 0)
    experiments.append(
        evaluate(
            exp_id="EXP_INT02",
            name="Temporal Window (2021–2023) × Sampling (5-day)",
            dimension="interaction_window_sampling",
            y_base=y_base,
            t_base=times_base,
            y_alt=y_base[mask_int2],
            t_alt=times_base[mask_int2],
            alt_rep_id="INT_EARLY3Y_5D",
            justification="Truncated 3-year early observation window with reduced pentad sampling cadence.",
            is_cross_cadence=True,
        )
    )

    # INT03: Spatial Scale (1.00°) × Observation Subset (Open ocean 85°E–90°E)
    ds_open_100 = coarsen_spatial_representation(ds_open, target_res=1.00)
    reg_open_100_da, _, _ = compute_regional_sst_series(ds_open_100)
    experiments.append(
        evaluate(
            exp_id="EXP_INT03",
            name="Spatial (1.00°) × Open Ocean (85°E–90°E)",
            dimension="interaction_spatial_subset",
            y_base=y_base,
            t_base=times_base,
            y_alt=reg_open_100_da.values,
            t_alt=times_base,
            alt_rep_id="INT_1DEG_OPEN",
            justification="1.00° spatial coarsening restricted to central basin open ocean waters.",
            is_cross_cadence=False,
        )
    )

    # ==========================================
    # DIMENSIONAL STABILITY SCORES & RADAR DATA
    # ==========================================
    dim_scores = {
        "Spatial Resolution": float(np.nanmean([e["score_sk"] for e in experiments if e["dimension"] == "spatial_resolution"])),
        "Temporal Cadence": float(np.nanmean([e["score_sk"] for e in experiments if e["dimension"] == "temporal_resolution"])),
        "Temporal Window": float(np.nanmean([e["score_sk"] for e in experiments if e["dimension"] == "temporal_window"])),
        "Sampling & Missingness": float(np.nanmean([e["score_sk"] for e in experiments if e["dimension"] in ("sampling_density", "missing_data")])),
        "Observation Subsets": float(np.nanmean([e["score_sk"] for e in experiments if e["dimension"] == "observation_subset"])),
    }

    # Generate Visualizations
    figures_dir = evidence_dir / "figures"
    forest_svg_path = figures_dir / "sensitivity_stability_forest_plot.svg"
    radar_svg_path = figures_dir / "sensitivity_representation_radar.svg"

    generate_forest_plot_svg(experiments, forest_svg_path)
    generate_radar_chart_svg(dim_scores, radar_svg_path)

    # Final summary statistics
    n_stable = sum(1 for e in experiments if e["stability_status"] == "STABLE")
    n_unstable = sum(1 for e in experiments if e["stability_status"] == "UNSTABLE")
    n_inconc = sum(1 for e in experiments if e["stability_status"] == "INCONCLUSIVE")
    n_reversals = sum(1 for e in experiments if e.get("is_directional_reversal", False))
    n_unsupported = sum(1 for e in experiments if e["stability_status"] == "PHYSICALLY_UNSUPPORTED")

    t_total = time.time() - t0_suite

    results_payload = {
        "metadata": {
            "title": "OceanX V2 Phase 7.3 Multidimensional Representation Sensitivity Evaluation",
            "execution_date": "2026-11-22",
            "git_commit": "cb12426",
            "dataset": "NOAA High-Resolution Daily OISST v2.1 AVHRR-only",
            "geographic_domain": "Bay of Bengal (5°N–15°N, 80°E–90°E)",
            "study_period": "2021-01-01 to 2025-12-31",
            "prot_threshold": DEFAULT_PROT_THRESHOLD,
            "duration_seconds": t_total,
            "archive_audit": audit,
        },
        "baseline_finding": {
            "rep_id": "REP_0",
            "cadence": "daily",
            "spatial_resolution": "0.25°",
            "observations_count": len(y_base),
            "trend_c_per_year": float(hac_base.trend),
            "hac_se_c_per_year": float(hac_base.hac_se),
            "p_value": float(hac_base.p_value),
            "seasonal_amplitude_c": float(hac_base.amplitude),
            "seasonal_phase_rad": float(hac_base.phase_radians),
            "r_squared": float(hac_base.r_squared),
        },
        "summary_counts": {
            "total_experiments": len(experiments),
            "stable_count": n_stable,
            "unstable_count": n_unstable,
            "inconclusive_count": n_inconc,
            "reversal_count": n_reversals,
            "physically_unsupported_count": n_unsupported,
        },
        "dimension_scores": dim_scores,
        "experiments": experiments,
    }

    out_json = evidence_dir / "sensitivity_results.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(results_payload, f, indent=2)

    logger.info(f"Phase 7.3 Evaluation completed in {t_total:.2f}s. Results written to {out_json}")
    return results_payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="22-experiment sensitivity evaluation")
    parser.add_argument("--model-specification", choices=("model_a", "model_b"), default="model_a")
    parser.add_argument("--evidence-dir", type=Path, default=Path("docs/evidence"))
    args = parser.parse_args()
    res = run_phase_7_3_evaluation(args.model_specification, args.evidence_dir)
    print("\n--- EXPERIMENT RESULTS SUMMARY ---")
    print(f"Total Experiments: {res['summary_counts']['total_experiments']}")
    print(f"STABLE: {res['summary_counts']['stable_count']}")
    print(f"UNSTABLE: {res['summary_counts']['unstable_count']}")
    print(f"INCONCLUSIVE: {res['summary_counts']['inconclusive_count']}")
    print(f"PHYSICALLY UNSUPPORTED: {res['summary_counts']['physically_unsupported_count']}")
    print("\nDimension Scores:")
    for d, s in res["dimension_scores"].items():
        print(f"  {d}: {s:.4f}")
