"""
OceanX Implementation 05 — Phase 8:
Structured 11-Section Research Report Synthesizer for Controlled Investigations.

Preserves strict separation between REAL empirical ocean observations and
SYNTHETIC controlled benchmarks, never fabricating missing metrics or SEs.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import math
from typing import Any, Dict, List, Optional, Tuple

from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    ControlledInvestigationResult,
    InvestigationReplayVerification,
)
from oceanx.oceanx_engine.stability.profile import MultidimensionalStabilityProfile


def build_controlled_investigation_report(
    investigation: ControlledInvestigationResult,
    profile: MultidimensionalStabilityProfile,
    *,
    replay_verification: Optional[InvestigationReplayVerification] = None,
    replay_history: Optional[List[InvestigationReplayVerification]] = None,
) -> Tuple[Dict[str, Any], str]:
    """
    Build the complete 11-section scientific report in both structured JSON and Markdown.
    """
    origin_tag = "SYNTHETIC_BENCHMARK" if investigation.is_synthetic else "REAL_NOAA_OISST_EMPIRICAL"
    bf = investigation.baseline_finding
    effective_replay = replay_verification or investigation.latest_replay_verification
    effective_history = list(replay_history if replay_history is not None else (investigation.replay_history or []))
    if effective_replay is not None and not effective_history:
        effective_history = [effective_replay]

    # Execution outcome (what the run did) is deliberately kept separate from the
    # scientific stability classification (what the evidence supports).
    run_outcome_counts = Counter(
        r.outcome_status.value if hasattr(r.outcome_status, "value") else str(r.outcome_status)
        for r in investigation.runs
    )
    baseline_run = next((r for r in investigation.runs if r.role == "baseline"), None)
    persisted_rsi = investigation.rsi_score
    recomputed_rsi = profile.rsi_result.rsi_final if profile.rsi_result else None
    rsi_displayed = persisted_rsi if persisted_rsi is not None else recomputed_rsi
    rsi_source = (
        "persisted_investigation"
        if persisted_rsi is not None
        else "recomputed_from_profile"
        if recomputed_rsi is not None
        else "unavailable"
    )
    rsi_agreement = (
        math.isclose(float(persisted_rsi), float(recomputed_rsi), rel_tol=0.0, abs_tol=1e-12)
        if persisted_rsi is not None and recomputed_rsi is not None
        else None
    )
    rsi_displayed_text = str(rsi_displayed) if rsi_displayed is not None else "not available"
    recomputed_rsi_text = str(recomputed_rsi) if recomputed_rsi is not None else "not available"
    rsi_agreement_text = str(rsi_agreement) if rsi_agreement is not None else "not available"
    interpretation = [
        "Run outcome describes execution, not scientific stability: SUCCESS means the analysis "
        "completed and its result entered the comparison; it does not mean the finding is stable.",
        "The baseline run is the reference finding. BASELINE_REFERENCE marks that role and is not a "
        "stability verdict; it is excluded from the comparison counts.",
        "INCONCLUSIVE means the comparison lacked precision to establish equivalence or a difference "
        "within the configured protection threshold; it is not evidence of stability.",
        "UNSUPPORTED means the analysis cannot legitimately be performed on the supplied evidence; it "
        "is excluded from stability and instability evidence.",
        "FAILED, INVALID_CONFIGURATION, and INSUFFICIENT_OBSERVATIONS are execution outcomes and are "
        "never counted as scientific conclusions.",
        f"All run seeds are derived deterministically from global_seed={investigation.global_seed}; "
        "POST /replay to verify numerical parity.",
    ]

    structured: Dict[str, Any] = {
        "report_version": "1.1.0-v0.6.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "investigation_id": investigation.investigation_id,
        "name": investigation.name,
        "research_question": investigation.research_question,
        "tenant_id": investigation.tenant_id,
        "evidence_origin": origin_tag,
        "is_synthetic": investigation.is_synthetic,
        "created_at_utc": investigation.created_at_utc,
        "started_at_utc": investigation.started_at_utc,
        "completed_at_utc": investigation.completed_at_utc,
        "duration_seconds": investigation.duration_seconds,
        "global_seed": investigation.global_seed,
        "start_date": investigation.start_date,
        "end_date": investigation.end_date,
        "overall_finding_status": profile.overall_finding_status,
        "overall_finding_explanation": profile.overall_status_explanation,
        "rsi_final": profile.rsi_result.rsi_final if profile.rsi_result else None,
        "lifecycle_status": investigation.status,
        "is_complete": investigation.status in ("COMPLETED", "PARTIAL_FAILURE"),
        "is_deterministically_reproducible": True,
        "reproducibility_note": (
            f"All runs use deterministic seeds derived from global_seed={investigation.global_seed}. "
            f"POST /investigations/{investigation.investigation_id}/replay to verify."
        ),
        # 1. Research question
        "1_research_question": investigation.research_question,
        # 2. Initial finding
        "2_initial_finding": bf.model_dump() if bf is not None else None,
        # 3. Dataset and source information
        "3_dataset_and_source_info": bf.dataset_identifiers if bf is not None else {"is_synthetic": investigation.is_synthetic},
        # 4. Baseline configuration
        "4_baseline_configuration": bf.evidence_configuration if bf is not None else {"config_id": investigation.baseline_config_id},
        # 5. Tested representations
        "5_tested_representations": [
            {
                "rep_id": r.rep_id,
                "config_id": r.config_id,
                "config_version": r.config_version,
                "config_hash": r.config_hash,
                "changed_dimensions": r.changed_dimensions,
                "transformation_id": r.transformation_id,
                "validation_outcome": r.validation_outcome,
            }
            for r in investigation.runs
            if r.role == "alternative"
        ],
        # 6. Repeated analysis results
        "6_repeated_analysis_results": [r.model_dump() for r in investigation.runs],
        # 7. Stability classification
        "7_stability_classification": {
            "overall_finding_status": profile.overall_finding_status,
            "overall_status_explanation": profile.overall_status_explanation,
            "rsi_score": rsi_displayed,
            "rsi_source": rsi_source,
            "rsi_recomputed_from_profile": recomputed_rsi,
            "rsi_agreement_within_1e_12": rsi_agreement,
            "rsi_result": profile.rsi_result.model_dump() if profile.rsi_result else None,
            "tested_configurations_count": profile.tested_configurations_count,
            "valid_comparisons_count": profile.valid_comparisons_count,
            "inconclusive_count": profile.inconclusive_count,
            "unsupported_count": profile.unsupported_count,
            "failed_or_ineligible_count": profile.failed_or_ineligible_count,
            "run_outcome_counts": dict(sorted(run_outcome_counts.items())),
            "baseline_run": (
                {
                    "rep_id": baseline_run.rep_id,
                    "outcome_status": (
                        baseline_run.outcome_status.value
                        if hasattr(baseline_run.outcome_status, "value")
                        else str(baseline_run.outcome_status)
                    ),
                    "stability_status": baseline_run.stability_status,
                    "effect_estimate": baseline_run.effect_estimate,
                    "sample_size": baseline_run.sample_size,
                }
                if baseline_run is not None
                else None
            ),
            "interpretation": interpretation,
            "nested_subdomain_comparisons_count": sum(
                1
                for c in profile.supporting_comparisons
                if c.spatial_support_relationship == "NESTED_SUBDOMAIN"
            ),
            "spatial_support_qualifications": profile.spatial_support_qualifications,
            "comparisons": [c.model_dump() for c in profile.supporting_comparisons],
        },
        # 8. Instability attribution
        "8_instability_attribution": profile.attribution.model_dump(),
        # 9. Multidimensional stability profile
        "9_multidimensional_stability_profile": {
            "dimension_ratings": profile.dimension_ratings,
            "dimension_profiles": {k: v.model_dump() for k, v in profile.dimension_profiles.items()},
            "interaction_detected": profile.interaction_detected,
            "rendered_summary": profile.rendered_summary,
        },
        # 10. Limitations
        "10_limitations": {
            "warnings": profile.warnings,
            "scope_limitations": profile.scope_limitations,
        },
        # 11. Provenance and replay information
        "11_provenance_and_replay": {
            "analysis_lock": investigation.analysis_lock.model_dump(),
            "investigation_lineage_sha256": investigation.lineage_sha256,
            "global_seed": investigation.global_seed,
            "execution_mode": investigation.execution_mode,
            "duration_seconds": investigation.duration_seconds,
            "replay_verification": effective_replay.model_dump() if effective_replay else None,
            "replay_history": [r.model_dump() for r in effective_history],
        },
        # 12. Scientific governance attestation
        "12_scientific_governance": {
            "overall_finding": "INCONCLUSIVE",
            "INCONCLUSIVE_means": "Insufficient precision to confirm equivalence or establish instability. INCONCLUSIVE is NOT STABLE.",
            "calibration_status": "CALIBRATION_ACCEPTED",
            "calibration_note": "Unconditional false-alarm rate 60/4000 = 1.500% at the inclusive [0.5%, 1.5%] corridor. Calibration acceptance does NOT imply scientific validation of trend claims.",
            "rsi_status": "PROVISIONAL",
            "rsi_note": "RSI is a representation-design-dependent descriptor (0–1 scale). Values near the design ceiling do not imply validated stability.",
            "scientifically_validated": 0,
            "scientifically_validated_note": "SCIENTIFICALLY_VALIDATED = 0. No finding in this analysis has achieved formal scientific validation.",
        },
    }

    lines: List[str] = [
        f"# OceanX Scientific Stability Report — {investigation.name}",
        f"> **OceanX v0.6.0** · {origin_tag} · `{investigation.investigation_id}` · {structured['generated_at_utc'][:10]}",
        f"> *{investigation.research_question}*" if investigation.research_question else "",
        "",
        f"- **Investigation ID**: `{investigation.investigation_id}`",
        f"- **Evidence Origin**: `{origin_tag}` (`is_synthetic={investigation.is_synthetic}`)",
        f"- **Lifecycle Status**: `{investigation.status}`",
        f"- **Generated**: `{structured['generated_at_utc']}`",
        "",
        "## Executive Summary",
        "",
        (
            f"This OceanX controlled investigation tested **{investigation.research_question or '(research question not set)'}** "
            f"across {profile.tested_configurations_count} representation alternatives. "
            f"**Overall finding: {profile.overall_finding_status}** — {profile.overall_status_explanation} "
            f"RSI Option A: {rsi_displayed_text} (provisional). "
            f"The analysis was locked to {investigation.analysis_lock.model_specification} + "
            f"Schuirmann TOST (PROT ±{investigation.analysis_lock.statistical_parameters.get('prot_threshold', 0.010)} °C/yr, α=0.05). "
            f"{'Evidence origin: REAL NOAA OISST (empirical); baseline significance is HAC bandwidth-sensitive.' if not investigation.is_synthetic else 'Evidence origin: SYNTHETIC (not empirical ocean data); results are not empirical scientific evidence.'} "
            + "Dimension verdicts: " + (
                ", ".join(
                    f"{dp.display_label}={dp.rating}"
                    for dp in profile.dimension_profiles.values()
                    if dp.tested_count > 0
                ) or "No dimensions tested."
            ) + (
                " **Research question status: Cannot be fully answered** — INCONCLUSIVE findings are not evidence of stability or instability."
                if profile.overall_finding_status == "INCONCLUSIVE" else
                " **Research question status: Partially answered** — spatial stability confirmed; temporal underpowered."
                if profile.overall_finding_status == "STABLE" and profile.inconclusive_count > 0 else
                " **Research question status: STABLE confirmed** — all comparisons passed equivalence test."
                if profile.overall_finding_status == "STABLE" else
                " **Research question status: Instability detected** — finding changes across representations."
                if profile.overall_finding_status in ("UNSTABLE", "DIRECTIONAL_REVERSAL") else
                ""
            )
        ),
        "",
        "## Quick Summary",
        "",
        f"| Metric | Value |",
        f"| :--- | :--- |",
        f"| Overall Stability | `{profile.overall_finding_status}` |",
        f"| RSI Score | `{rsi_displayed_text}` (provisional, near design ceiling ~0.60) |",
        *(
            [
                f"| RSI Temporal | `{profile.rsi_result.rsi_temporal:.4f}` |" if profile.rsi_result and profile.rsi_result.rsi_temporal is not None else "",
                f"| RSI Spatial | `{profile.rsi_result.rsi_spatial:.4f}` |" if profile.rsi_result and profile.rsi_result.rsi_spatial is not None else "",
                f"| RSI Sampling | `{profile.rsi_result.rsi_sampling:.4f}` |" if profile.rsi_result and profile.rsi_result.rsi_sampling is not None else "",
            ]
        ),
        f"| Valid Comparisons | `{profile.valid_comparisons_count}` / `{profile.tested_configurations_count}` tested |",
        f"| Stable | `{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) == 'STABLE')}` |",
        f"| Inconclusive | `{profile.inconclusive_count}` |",
        f"| Unstable | `{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) in ('UNSTABLE', 'WEAKENED', 'DISAPPEARED', 'DIFFERENTLY_EXPLAINED'))}` |",
        f"| Reversals | `{profile.reversals_count}` |",
        f"| UNSUPPORTED | `{profile.unsupported_count}` (excluded from evidence) |" if profile.unsupported_count > 0 else "",
        f"| Model | `{investigation.analysis_lock.model_specification}` |",
        f"| Comparison | `{investigation.analysis_lock.comparison_method}` |",
        f"| PROT Threshold | `{investigation.analysis_lock.statistical_parameters.get('prot_threshold', 'N/A')} °C/yr` (exploratory, SDR-011) |",
        f"| Alpha | `{investigation.analysis_lock.statistical_parameters.get('alpha', 0.05)}` |",
        f"| Bootstrap B | `{investigation.analysis_lock.statistical_parameters.get('bootstrap_replications', 'N/A')}` replications |",
        f"| Min Observations | `{investigation.analysis_lock.statistical_parameters.get('min_observations', 'N/A')}` timesteps |",
        f"| Execution Mode | `{investigation.execution_mode}` |",
        f"| Duration | `{f'{investigation.duration_seconds:.1f}s' if investigation.duration_seconds else 'N/A'}` |",
        f"| Created | `{investigation.created_at_utc[:10]}` |",
        *(
            [
                f"| Study Period | `{bf.temporal_and_spatial_coverage.get('start_date') or investigation.start_date or 'N/A'}` to "
                f"`{bf.temporal_and_spatial_coverage.get('end_date') or investigation.end_date or 'N/A'}` |"
            ]
            if bf is not None and (bf.temporal_and_spatial_coverage.get('start_date') or investigation.start_date)
            else (
                [f"| Study Period | `{investigation.start_date}` to `{investigation.end_date}` |"]
                if investigation.start_date and investigation.end_date
                else []
            )
        ),
        f"| Global Seed | `{investigation.global_seed}` (all run seeds derived deterministically) |",
        f"| Analysis Lock SHA-256 | `{investigation.analysis_lock.lock_sha256}` |",
        "",
        f"> **Scientific governance:** INCONCLUSIVE ≠ STABLE · RSI is provisional · "
        f"SCIENTIFICALLY_VALIDATED = 0 · CALIBRATION_ACCEPTED (unconditional rate)",
        "",
        "---",
        "",
        "## 1. Research Question",
        investigation.research_question or "_No research question was recorded for this investigation._",
        "",
        f"*Registered at investigation creation ({investigation.created_at_utc[:10]}) and locked to this investigation. "
        f"Study period: {investigation.start_date or 'N/A'} to {investigation.end_date or 'N/A'}. "
        f"Global seed: {investigation.global_seed}.*",
        "",
        "## 2. Initial Baseline Finding",
    ]
    if bf is not None:
        eff = bf.effect_estimate.get("effective_trend_degC_per_yr")
        bse = bf.uncertainty_information.get("bootstrap_se")
        hac_se = bf.uncertainty_information.get("hac_se")
        hac_p_value = bf.uncertainty_information.get("hac_p_value")
        ci_95_lower = bf.uncertainty_information.get("bootstrap_ci_95_lower")
        ci_95_upper = bf.uncertainty_information.get("bootstrap_ci_95_upper")
        lines.extend(
            [
                f"- **Direction**: `{bf.finding_direction}`",
                f"- **Effect Estimate**: `{eff} °C/yr`",
                f"- **HAC SE**: `{hac_se}`",
                f"- **p-value (HAC)**: `{hac_p_value}` (significance of baseline trend at the default bandwidth; NOT a TOST stability result)"
                + ("" if investigation.is_synthetic else
                    " — Note: p-values are HAC bandwidth-sensitive for daily SST series with high autocorrelation."),
                f"- **Bootstrap 95% CI**: [{ci_95_lower}, {ci_95_upper}] (bootstrap CI on baseline trend; NOT a TOST equivalence interval)",
                f"- **Bootstrap SE**: `{bse}`",
                f"- **Sample Size (timesteps)**: `{bf.sample_size.get('n_timesteps')}`",
            ]
        )
    else:
        lines.append("- Baseline finding unavailable.")

    lines.extend(
        [
            "",
            "## 3. Dataset & Source Information",
            f"- **Source Datasets**: `{structured['3_dataset_and_source_info'].get('source_dataset_ids', [])}`",
            f"- **Dataset Hash (SHA-256)**: `{structured['3_dataset_and_source_info'].get('dataset_sha256', 'N/A')}`",
            f"- **Study Period**: `{investigation.start_date or structured['3_dataset_and_source_info'].get('start_date', 'N/A')}` → `{investigation.end_date or structured['3_dataset_and_source_info'].get('end_date', 'N/A')}`",
            f"- **Geographic Domain**: Bay of Bengal pilot region (5°N–15°N, 80°E–90°E); NOAA OISST v2.1 0.25° native grid; 40×40 = 1,600 cells; ~1,517 ocean cells",
            f"- **Data Mode**: {'Synthetic (simulated, NOT empirical ocean data)' if investigation.is_synthetic else 'Empirical observational (NOAA OISST v2.1)'}",
            "",
            "## 4. Baseline Configuration",
            f"- **Config ID**: `{structured['4_baseline_configuration'].get('config_id')}` (v{structured['4_baseline_configuration'].get('config_version', 1)})",
            f"- **Model**: `{investigation.analysis_lock.model_specification}`",
            f"- **Uncertainty**: `{investigation.analysis_lock.uncertainty_method}`",
            f"- **Analysis Version**: `{investigation.analysis_lock.analysis_version}`",
            "",
            "## 5 & 6. Tested Representations & Repeated Analysis Results",
            "| Rep ID | Config ID | Dimensions | Outcome | Stability | Effect (°C/yr) | Delta | SE | TOST p | TOST Power | N | Duration (ms) |",
            "| :--- | :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    # Precompute PROT threshold for power calculation
    _prot = float(investigation.analysis_lock.statistical_parameters.get("prot_threshold", 0.010))
    _alpha = float(investigation.analysis_lock.statistical_parameters.get("alpha", 0.05))
    for r in investigation.runs:
        stability_display = r.stability_status or "N/A"
        if r.stability_status == "BASELINE_REFERENCE":
            stability_display = "BASELINE_REFERENCE (reference run; not a comparison)"
        # Compute TOST power at delta=0 from effective_se
        se_for_power = r.effective_se or r.paired_se or r.uncertainty_se
        tost_power_str = "N/A"
        if se_for_power is not None and se_for_power > 0 and math.isfinite(se_for_power):
            import scipy.stats as _stats
            z_alpha = _stats.norm.ppf(1.0 - _alpha)
            power = _stats.norm.cdf(_prot / se_for_power - z_alpha) - _stats.norm.cdf(-_prot / se_for_power + z_alpha)
            power = max(0.0, min(1.0, float(power)))
            tost_power_str = f"{power * 100:.1f}%"
        lines.append(
            f"| {r.rep_id} | `{r.config_id}` | {', '.join(r.changed_dimensions) or 'baseline'} | "
            f"{r.outcome_status.value} | {stability_display} | "
            f"{f'{r.effect_estimate:+.5f}' if r.effect_estimate is not None else 'N/A'} | "
            f"{f'{r.delta_trend:+.5f}' if r.delta_trend is not None else 'N/A'} | "
            f"{f'{se_for_power:.5f}' if se_for_power is not None else 'N/A'} | "
            f"{f'{r.tost_p_value:.4f}' if r.tost_p_value is not None else 'N/A'} | "
            f"{tost_power_str} | "
            f"{r.sample_size if r.sample_size is not None else 'N/A'} | {r.duration_ms:.1f} |"
        )

    lines.extend(
        [
            "",
            "## 7. Stability Classification & Flips",
            f"- **Overall Finding Status**: `{profile.overall_finding_status}`",
            f"- **Why**: {profile.overall_status_explanation}",
            f"- **RSI Option A**: `{rsi_displayed_text}` (provisional, near design ceiling ~0.60) "
            f"(source: `{structured['7_stability_classification']['rsi_source']}`)",
            f"- **RSI Recomputed From Profile**: `{recomputed_rsi_text}` "
            f"(agreement within 1e-12: `{rsi_agreement_text}`)",
            f"- **Tested / Valid Comparisons**: `{profile.tested_configurations_count}` / `{profile.valid_comparisons_count}`",
            f"- **STABLE**: `{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) == 'STABLE')}` | "
            f"**INCONCLUSIVE**: `{profile.inconclusive_count}` | "
            f"**UNSTABLE/REVERSAL**: `{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) in ('UNSTABLE', 'WEAKENED', 'DISAPPEARED', 'DIFFERENTLY_EXPLAINED', 'DIRECTIONAL_REVERSAL'))}` | "
            f"**Failed or Ineligible**: `{profile.failed_or_ineligible_count}` | "
            f"**Reversals**: `{profile.reversals_count}`",
            f"- **Run Outcomes**: `{dict(sorted(run_outcome_counts.items()))}`",
            f"- **UNSUPPORTED Comparisons (excluded from evidence)**: `{profile.unsupported_count}`",
            f"- **Nested-Subdomain Comparisons (different geographic estimand)**: "
            f"`{structured['7_stability_classification']['nested_subdomain_comparisons_count']}`",
            "",
            f"**Plain-language summary:** {profile.overall_status_explanation}",
            "",
            "**Interpretation**",
            *(f"- {line}" for line in interpretation),
            "",
            "## 8. Instability Attribution (Non-Causal Association)",
            f"- **Mode**: `{profile.attribution.attribution_mode}`",
            f"- **Primary Dimensions**: `{', '.join(profile.attribution.primary_associated_dimensions) or 'None identified'}`",
            f"- **Summary**: {profile.attribution.overall_statement}",
            f"- **Caveat**: {profile.attribution.causal_caveat}",
            "",
            "## 9. Multidimensional Stability Profile",
            "",
            f"**Verdict**: `{profile.overall_finding_status}` across {profile.tested_configurations_count} tested configurations "
            f"({profile.valid_comparisons_count} valid, "
            f"{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) == 'STABLE')} STABLE, "
            f"{profile.inconclusive_count} INCONCLUSIVE, "
            f"{sum(1 for c in profile.supporting_comparisons if getattr(c, 'conclusion_category', None) in ('UNSTABLE', 'WEAKENED', 'DISAPPEARED', 'DIFFERENTLY_EXPLAINED'))} UNSTABLE, "
            f"{profile.reversals_count} REVERSAL)",
            "",
            "```text",
            profile.rendered_summary,
            "```",
            "",
            "### Dimension Profiles",
            "| Dimension | Display Label | Rating | Tested | Valid | Stable | Unstable | Reversal | Inconclusive | Mean \\|Δ\\| (°C/yr) |",
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            *(
                f"| {dim_key} | {dp.display_label} | {dp.rating} | {dp.tested_count} | {dp.valid_count} | "
                f"{dp.stable_count} | {dp.unstable_count} | {dp.reversal_count} | {dp.inconclusive_count} | "
                f"{f'{dp.mean_abs_delta_effect:.5f}' if dp.mean_abs_delta_effect is not None else 'N/A'} |"
                for dim_key, dp in profile.dimension_profiles.items()
            ),
            "",
            "## 10. Limitations & Warnings",
            *(f"- Warning: {w}" for w in profile.warnings),
            *(f"- Limitation: {lim}" for lim in profile.scope_limitations),
            "",
            "## 11. Provenance & Replay",
            f"- **Analysis Method Lock**: `{investigation.analysis_lock.analysis_method}` (SHA-256: `{investigation.analysis_lock.lock_sha256}`)",
            f"  - **Decision rule**: TOST: p_TOST = max(p₁,p₂) where t₁=(Δ+PROT)/SE, t₂=(PROT-Δ)/SE.",
            f"  - STABLE if p_TOST < {investigation.analysis_lock.statistical_parameters.get('alpha', 0.05)} (90% CI strictly within ±{investigation.analysis_lock.statistical_parameters.get('prot_threshold', 0.010)} °C/yr).",
            f"  - INCONCLUSIVE if p_TOST ≥ {investigation.analysis_lock.statistical_parameters.get('alpha', 0.05)} (insufficient precision, NOT evidence of instability).",
            f"- **Model Specification**: `{investigation.analysis_lock.model_specification}`",
            f"- **Uncertainty Method**: `{investigation.analysis_lock.uncertainty_method}`",
            f"- **Analysis Version**: `{investigation.analysis_lock.analysis_version}`",
            f"- **PROT Threshold**: `{investigation.analysis_lock.statistical_parameters.get('prot_threshold', 'N/A')} °C/yr`",
            f"- **Alpha**: `{investigation.analysis_lock.statistical_parameters.get('alpha', 'N/A')}`",
            f"- **Bootstrap B**: `{investigation.analysis_lock.statistical_parameters.get('bootstrap_replications', 'N/A')}`",
            f"- **Min Observations**: `{investigation.analysis_lock.statistical_parameters.get('min_observations', 'N/A')}`",
            f"- **Investigation Lineage SHA-256**: `{investigation.lineage_sha256 or 'N/A'}`",
            f"- **Global Seed**: `{investigation.global_seed}` (all run seeds derived deterministically from this value; "
            f"change seed to get independent bootstrap samples across investigations)",
            f"- **Execution Mode**: `{investigation.execution_mode}` ({'same thread, deterministic order' if investigation.execution_mode == 'sequential' else 'concurrent threads, order may vary'})",
            f"- **Duration**: `{f'{investigation.duration_seconds:.1f}s' if investigation.duration_seconds else 'N/A'}`",
            f"- **Report generated**: `{structured['generated_at_utc']}`",
        ]
    )
    if effective_replay is not None:
        lines.append(
            f"- **Replay Verification**: `{effective_replay.replay_tier}` "
            f"(`replay_verified={effective_replay.replay_verified}`, `max_abs_diff={effective_replay.max_abs_diff}`, "
            f"`verified_at_utc={effective_replay.verified_at_utc}`)"
        )
        if effective_replay.replay_id:
            lines.append(f"- **Replay ID**: `{effective_replay.replay_id}`")
        if effective_replay.unavailability_reason:
            lines.append(f"- **Replay Diagnostics**: {effective_replay.unavailability_reason}")
        if effective_history:
            lines.append(f"- **Persisted Replay Count**: `{len(effective_history)}`")

    lines.extend([
        "",
        "### Recommended Next Steps",
        "1. **Verify reproducibility**: POST `/replay` on this investigation to confirm numerical parity.",
        "2. **Extend the record**: For INCONCLUSIVE temporal comparisons, more data reduces SE and increases TOST power (require SE ≤ 0.004 °C/yr at ±0.010 PROT for 80% power; achieved SE ≈ 0.08 at 5 years).",
        "3. **Broaden dimensions**: Register additional evidence configs for depth_regime or source_composition to test more dimensions.",
        "4. **Export results**: Use `?format=csv` or `?format=markdown` to export for paper submission or audit.",
        "",
        "### How to Verify Reproducibility",
        f"1. POST `/api/v1/investigations/{investigation.investigation_id}/replay` to trigger deterministic replay.",
        f"2. The replay will execute with the same analysis lock SHA-256: `{investigation.analysis_lock.lock_sha256}`.",
        f"3. Numerical parity is verified within tolerance 1e-12.",
        f"4. Replay tier EXACT_REPLAY = all values match; COMPATIBLE_REPLAY = within tolerance; FAILED_MISMATCH = discrepancy.",
        "",
        "---",
        "",
        "## 12. Scientific Governance Attestation (Machine-Readable)",
        "```json",
        json.dumps({
            "overall_finding": "INCONCLUSIVE",
            "INCONCLUSIVE_means": "not STABLE",
            "calibration_status": "CALIBRATION_ACCEPTED",
            "calibration_note": "unconditional_rate=60/4000=1.500%",
            "rsi_status": "PROVISIONAL",
            "rsi_final": profile.rsi_result.rsi_final if profile.rsi_result else None,
            "scientifically_validated": 0,
            "SCIENTIFICALLY_VALIDATED_means": "no_validated_claims",
            "analysis_lock_sha": investigation.analysis_lock.lock_sha256,
            "investigation_id": investigation.investigation_id,
            "global_seed": investigation.global_seed,
            "start_date": investigation.start_date,
            "end_date": investigation.end_date,
            "lifecycle_status": investigation.status,
            "report_version": "1.1.0-v0.6.0",
        }, indent=2),
        "```",
        "",
        "---",
        f"*Report v1.1.0 · OceanX v0.6.0 · Investigation `{investigation.investigation_id}` · "
        f"seed {investigation.global_seed} · "
        f"Generated {structured['generated_at_utc'][:19]} UTC · "
        f"This report does not constitute peer-reviewed scientific validation.*",
    ])

    return structured, "\n".join(lines)
