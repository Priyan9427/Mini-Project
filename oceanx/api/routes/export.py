"""
Export endpoints providing downloadable JSON, CSV, and Markdown research artifacts.
Enforces multi-tenant data isolation.
"""

import csv
from io import StringIO
import json
import math
from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import ReportPreviewResponse
from oceanx.api.security.auth import TenantContext, get_current_tenant
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.reporting.stability_report import StabilityReportGenerator

router = APIRouter(prefix="/experiments", tags=["Export"])


def _sanitize_csv_cell(val: Any) -> str:
    """Serialize cell safely for RFC 4180 CSV while neutralizing CWE-1236 spreadsheet formulas."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, (int, float)):
        f = float(val)
        return str(val) if math.isfinite(f) else ""
    s = str(val).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    stripped = s.lstrip()
    if stripped.startswith(("=", "+", "-", "@", "\t")):
        if stripped.startswith(("-", "+")):
            try:
                if math.isfinite(float(stripped)):
                    return s
            except ValueError:
                pass
        return "'" + s
    return s


@router.get("/{experiment_id}/report", response_model=ReportPreviewResponse, summary="Preview rendered Markdown and structured JSON research report")
def get_experiment_report_preview(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ReportPreviewResponse:
    """Generate and return publication-ready Markdown and structured JSON scientific report without writing fabricated metrics."""
    try:
        return service.get_report_preview(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/export", summary="Export experiment research package")
def export_experiment(
    experiment_id: str,
    format: str = Query(default="json", pattern="^(json|csv|markdown|md)$"),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> Response:
    """
    Export complete research package containing representations, comparisons,
    provenance, and stability classifications in JSON, CSV, or Markdown format.
    Enforces tenant boundaries so tenants can only export their own experiments.
    """
    try:
        pkg = service.export_experiment(experiment_id, export_format=format, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")

    # Sanitize experiment_id for Content-Disposition header (prevent header injection)
    safe_exp_id = "".join(c for c in experiment_id if c.isalnum() or c in "-_")[:64] or "export"

    if format == "json":
        content = json.dumps(pkg, indent=2)
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="oceanx_experiment_{safe_exp_id}.json"',
                "Cache-Control": "no-store",
            },
        )
    elif format in ("markdown", "md"):
        gen = StabilityReportGenerator(pkg, multisource_data=pkg.get("multisource"))
        md_content = gen.generate_markdown_report()
        return Response(
            content=md_content,
            media_type="text/markdown",
            headers={
                "Content-Disposition": f'attachment; filename="oceanx_stability_report_{safe_exp_id}.md"',
                "Cache-Control": "no-store",
            },
        )
    else:
        # CSV format of comparison table using RFC 4180 writer & CWE-1236 formula neutralization
        comparisons = pkg.get("experiment", {}).get("comparisons", {})
        csv_buffer = StringIO()
        writer = csv.writer(csv_buffer, lineterminator="\n")
        writer.writerow(
            [
                "comparison_id",
                "baseline_id",
                "alternative_id",
                "changed_dimension",
                "status",
                "delta_trend_degC_yr",
                "effective_se",
                "se_method",
                "paired_se",
                "independent_se_diff",
                "tost_p_value",
                "stability_status",
                "directional_reversal",
                "ci90_lower",
                "ci90_upper",
                "ci95_lower",
                "ci95_upper",
                "tost_t1",
                "tost_p1",
                "tost_t2",
                "tost_p2",
                "conclusion_category",
            ]
        )

        for cid, c in comparisons.items():
            tost = c.get("tost_result") or {}
            eff_se = c.get("effective_se") if c.get("effective_se") is not None else tost.get("se")
            se_method = c.get("se_method") or tost.get("se_method")
            indep_se = c.get("independent_se_diff")
            ci90 = c.get("paired_ci_90") or []
            ci95 = c.get("paired_ci_95") or []
            writer.writerow(
                [
                    _sanitize_csv_cell(cid),
                    _sanitize_csv_cell(c.get("baseline_id")),
                    _sanitize_csv_cell(c.get("alternative_id")),
                    _sanitize_csv_cell(c.get("changed_dimension")),
                    _sanitize_csv_cell(c.get("status")),
                    _sanitize_csv_cell(c.get("delta_trend")),
                    _sanitize_csv_cell(eff_se),
                    _sanitize_csv_cell(se_method),
                    _sanitize_csv_cell(c.get("paired_se")),
                    _sanitize_csv_cell(indep_se),
                    _sanitize_csv_cell(c.get("tost_p_value")),
                    _sanitize_csv_cell(c.get("stability_status")),
                    _sanitize_csv_cell(c.get("is_directional_reversal")),
                    _sanitize_csv_cell(ci90[0] if len(ci90) > 0 else None),
                    _sanitize_csv_cell(ci90[1] if len(ci90) > 1 else None),
                    _sanitize_csv_cell(ci95[0] if len(ci95) > 0 else None),
                    _sanitize_csv_cell(ci95[1] if len(ci95) > 1 else None),
                    _sanitize_csv_cell(tost.get("t1")),
                    _sanitize_csv_cell(tost.get("p1")),
                    _sanitize_csv_cell(tost.get("t2")),
                    _sanitize_csv_cell(tost.get("p2")),
                    _sanitize_csv_cell(c.get("conclusion_category")),
                ]
            )
        return Response(
            content=csv_buffer.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="oceanx_comparisons_{safe_exp_id}.csv"',
                "Cache-Control": "no-store",
            },
        )
