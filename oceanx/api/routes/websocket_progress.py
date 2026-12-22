"""
WebSocket endpoint for real-time experiment progress streaming.

Clients connect to ``ws://<host>/api/v1/ws/experiments/{experiment_id}/progress``
and receive JSON progress messages every 2 seconds until the experiment reaches
a terminal state or the client disconnects.

Authentication is handled via a ``token`` query-parameter because browsers do
not support custom headers on the ``WebSocket`` constructor.  Pass the same
Bearer token that HTTP requests use:

    ws://localhost:8000/api/v1/ws/experiments/abc123/progress?token=<TOKEN>
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    _KEY_REGISTRY,
    _KEY_REGISTRY_LOCK,
    hash_api_key,
    is_dev_mode_enabled,
)

router = APIRouter(tags=["Experiments"])
logger = logging.getLogger(__name__)

# Experiments that reached a lifecycle state we no longer need to poll.
_TERMINAL_STATES = frozenset({"COMPLETED", "FAILED", "CANCELLED", "PARTIAL_FAILURE"})

# How often (seconds) to push an update to the connected client.
_POLL_INTERVAL_SECONDS = 2.0


def _authenticate_ws_token(token: Optional[str]) -> Optional[TenantContext]:
    """
    Authenticate a WebSocket connection using the supplied token string.

    Returns a ``TenantContext`` on success, or ``None`` when the token is
    invalid / absent.  Development mode (OCEANX_DEV_MODE=1) accepts any
    non-empty string as a valid researcher token to match HTTP dev-mode
    behaviour.
    """
    if not token:
        return None

    # Always try the registry first so that known dev keys (key-tenant-alpha,
    # key-admin-global, etc.) resolve to their actual tenant context — the same
    # context that was used when the experiment was created via HTTP.
    token_hash = hash_api_key(token)
    with _KEY_REGISTRY_LOCK:
        record = _KEY_REGISTRY.get(token_hash)

    if record is not None and record.is_active:
        # Check expiry — same logic as HTTP auth (fail-closed on bad timestamp)
        if record.expires_at_utc:
            from datetime import datetime, timezone as _tz
            try:
                exp_dt = datetime.fromisoformat(record.expires_at_utc.replace("Z", "+00:00"))
                if datetime.now(_tz.utc) > exp_dt.astimezone(_tz.utc):
                    return None
            except (ValueError, TypeError):
                return None
        return TenantContext(
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            role=record.role,
        )

    # In dev mode accept any non-empty unknown token with a generic dev context.
    # This preserves the original dev-mode permissiveness for callers that don't
    # supply one of the seeded dev keys.
    if is_dev_mode_enabled():
        return TenantContext(
            tenant_id="dev-tenant",
            user_id="dev-user",
            role=Role.RESEARCHER,
        )

    return None


@router.websocket("/ws/experiments/{experiment_id}/progress")
async def experiment_progress_ws(
    websocket: WebSocket,
    experiment_id: str,
    token: Optional[str] = Query(default=None, description="Bearer token for authentication"),
) -> None:
    """
    Stream real-time experiment progress updates via WebSocket.

    Sends a JSON message every 2 seconds with the current experiment status.
    Closes automatically when the experiment reaches a terminal state
    (COMPLETED, FAILED, CANCELLED, PARTIAL_FAILURE).

    **Connection URL**
    ``ws://<host>/api/v1/ws/experiments/{experiment_id}/progress?token=<TOKEN>``

    **Message format** (sent every ~2 s)::

        {
            "experiment_id": "abc123",
            "status": "RUNNING",
            "is_terminal": false,
            "progress_pct": 40.0,
            "completed_representations": 2,
            "total_representations": 5,
            "current_stage": "REP_2",
            "stage_label": "Spatial coarsening",
            "elapsed_seconds": 8.3,
            "message": "2 of 5 representations complete",
            "timestamp_utc": "2026-12-20T10:00:00+00:00"
        }

    On error or authentication failure a close code is sent:

    * ``4001`` — authentication required / invalid token
    * ``4004`` — experiment not found (or not owned by the caller's tenant)
    * ``1011`` — unexpected server error
    """
    # --- Authenticate ---
    tenant = _authenticate_ws_token(token)
    if tenant is None:
        await websocket.close(code=4001, reason="Authentication required: supply ?token=<your-api-key>")
        return

    await websocket.accept()
    logger.info(
        "WebSocket connected: experiment=%s tenant=%s",
        experiment_id,
        tenant.tenant_id,
    )

    service = get_orchestration_service()

    # Verify that the experiment exists and belongs to this tenant before
    # starting the polling loop, so we can send a clean 4004 close code
    # rather than an error mid-stream.
    try:
        service.get_experiment_status(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        await websocket.close(
            code=4004,
            reason=f"Experiment '{experiment_id}' not found.",
        )
        return
    except Exception as exc:
        logger.error(
            "WebSocket pre-check failed for experiment %s: %s",
            experiment_id,
            exc,
            exc_info=True,
        )
        await websocket.close(code=1011, reason="Server error during experiment lookup.")
        return

    try:
        while True:
            # --- Poll current status ---
            try:
                status_obj = service.get_experiment_status(
                    experiment_id, tenant_id=tenant.tenant_id
                )
            except KeyError:
                # Experiment was deleted after connection; close gracefully.
                await websocket.close(
                    code=4004,
                    reason=f"Experiment '{experiment_id}' no longer exists.",
                )
                return
            except Exception as exc:
                logger.error(
                    "WebSocket status poll error for experiment %s: %s",
                    experiment_id,
                    exc,
                    exc_info=True,
                )
                await websocket.close(code=1011, reason="Server error polling experiment status.")
                return

            # --- Derive progress percentage ---
            total = status_obj.total_representations or 5
            completed = status_obj.completed_representations or 0
            progress_pct = round((completed / total) * 100.0, 1)

            # Clamp to 100 on terminal success so the UI doesn't show 80 % on COMPLETED
            if status_obj.status in _TERMINAL_STATES and status_obj.status == "COMPLETED":
                progress_pct = 100.0

            # --- Build human-readable message ---
            if status_obj.status == "COMPLETED":
                human_message = f"Experiment complete — all {total} representations processed."
            elif status_obj.status == "PARTIAL_FAILURE":
                human_message = (
                    f"Partial failure: {completed} of {total} representations succeeded."
                )
            elif status_obj.status in {"FAILED", "CANCELLED"}:
                human_message = (
                    status_obj.error_message
                    or status_obj.cancellation_reason
                    or f"Experiment {status_obj.status.lower()}."
                )
            else:
                human_message = f"{completed} of {total} representations complete."

            # --- Compose and send update ---
            payload = {
                "experiment_id": experiment_id,
                "status": status_obj.status,
                "is_terminal": status_obj.is_terminal,
                "progress_pct": progress_pct,
                "completed_representations": completed,
                "total_representations": total,
                "current_stage": status_obj.current_stage,
                "stage_label": status_obj.stage_label,
                "elapsed_seconds": status_obj.elapsed_seconds,
                "message": human_message,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }

            await websocket.send_json(payload)

            # --- Stop streaming once a terminal state is reached ---
            if status_obj.is_terminal or status_obj.status in _TERMINAL_STATES:
                logger.info(
                    "WebSocket experiment %s reached terminal state %s — closing stream.",
                    experiment_id,
                    status_obj.status,
                )
                await websocket.close(code=1000)
                return

            # --- Wait before next poll ---
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)

    except WebSocketDisconnect:
        logger.info(
            "WebSocket client disconnected for experiment %s",
            experiment_id,
        )
    except Exception as exc:
        logger.error(
            "Unexpected WebSocket error for experiment %s: %s",
            experiment_id,
            exc,
            exc_info=True,
        )
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
