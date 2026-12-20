"""Structured audit log for important API operations."""
import json
import logging
from datetime import datetime, timezone
from typing import Any

_audit_logger = logging.getLogger("oceanx.audit")


def audit_log(
    action: str,
    tenant_id: str | None,
    resource_type: str,
    resource_id: str | None,
    outcome: str,  # "success", "failure", "rejected"
    details: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> None:
    """Emit a structured audit log entry as a JSON line.

    Parameters
    ----------
    action:        Dot-separated verb describing the operation, e.g. ``"experiment.create"``.
    tenant_id:     The authenticated tenant that issued the request.
    resource_type: Category of the resource being mutated, e.g. ``"experiment"``.
    resource_id:   Primary identifier of the affected resource, or ``None`` if not yet known.
    outcome:       One of ``"success"``, ``"failure"``, or ``"rejected"``.
    details:       Optional extra key/value pairs (kept flat to avoid log injection).
    request_id:    Optional value from the ``X-Request-ID`` / ``X-Request-Id`` header.
    """
    entry: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "tenant_id": tenant_id,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "outcome": outcome,
        "request_id": request_id,
    }
    if details:
        entry["details"] = details
    _audit_logger.info(json.dumps(entry))
