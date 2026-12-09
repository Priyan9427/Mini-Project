"""
Authentication, Tenant Identification, and Role-Based Access Control (RBAC).

Enforces server-side authorization:
- Validates tenant identifier format to prevent CWE-22 directory traversal.
- Manages tenant contexts and roles (ADMIN, RESEARCHER, AUDITOR).
- Validates API tokens and authorization headers against hashed credentials.
- Strict authentication: Missing or invalid credentials produce HTTP 401 Unauthorized.
- Prevents cross-tenant impersonation via unverified X-Tenant-ID headers.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import logging
import os
import re
import secrets
import threading
from typing import Any, Dict, Optional, Set
from fastapi import Header, HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

# Valid tenant ID: 3-64 characters, lowercase/uppercase alphanumeric, hyphens, and underscores
TENANT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-]{3,64}$")

# Credentials that are seeded only under explicit development mode, plus published
# placeholders from .env.example. They must never be accepted when OCEANX_DEV_MODE
# is disabled. tests/security/test_production_hardening.py fails if a dev-mode
# key is seeded without being listed here.
KNOWN_DEVELOPMENT_API_KEYS = frozenset(
    {
        "key-admin-global",
        "key-tenant-alpha",
        "key-tenant-beta",
        "key-tenant-auditor",
        "key-revoked-sample",
        "key-expired-sample",
        "dev-key-replace-me",
    }
)


class Role(str, Enum):
    ADMIN = "admin"
    RESEARCHER = "researcher"
    AUDITOR = "auditor"


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    user_id: str
    role: Role


@dataclass(frozen=True)
class ApiKeyRecord:
    key_hash: str
    tenant_id: str
    user_id: str
    role: Role
    is_active: bool = True
    expires_at_utc: Optional[str] = None


def hash_api_key(raw_key: str) -> str:
    """Compute cryptographic SHA-256 digest of an API key."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


# In-memory server-side registry of hashed credentials
# Keys are SHA-256 hashes of the raw API keys
_KEY_REGISTRY: Dict[str, ApiKeyRecord] = {}
_KEY_REGISTRY_LOCK = threading.RLock()


def is_dev_mode_enabled() -> bool:
    """Return True only when development default API credentials are explicitly opted into."""
    return os.environ.get("OCEANX_DEV_MODE", "").strip().lower() in ("1", "true", "yes", "on")


def _parse_and_normalize_utc_iso(expires_at_utc: Any) -> str:
    """Validate that an expiry timestamp is timezone-aware ISO-8601 and normalize it to UTC."""
    if not isinstance(expires_at_utc, str) or not expires_at_utc.strip():
        raise ValueError("expires_at_utc must be a non-empty timezone-aware ISO-8601 string.")
    raw = expires_at_utc.strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 expires_at_utc '{expires_at_utc}' in API key configuration.") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(
            f"Timezone-naive expires_at_utc '{expires_at_utc}' is not allowed; include a timezone offset (e.g., 'Z' or '+00:00')."
        )
    return dt.astimezone(timezone.utc).isoformat()


def register_api_key(
    raw_key: str,
    tenant_id: str,
    user_id: str,
    role: Role,
    is_active: bool = True,
    expires_at_utc: Optional[str] = None,
) -> None:
    """Register a hashed API credential into the authoritative server-side registry."""
    normalized_expiry = _parse_and_normalize_utc_iso(expires_at_utc) if expires_at_utc is not None else None
    k_hash = hash_api_key(raw_key)
    with _KEY_REGISTRY_LOCK:
        _KEY_REGISTRY[k_hash] = ApiKeyRecord(
            key_hash=k_hash,
            tenant_id=tenant_id,
            user_id=user_id,
            role=role,
            is_active=is_active,
            expires_at_utc=normalized_expiry,
        )


def revoke_api_key(raw_key: str) -> None:
    """Revoke an active API credential by raw key."""
    k_hash = hash_api_key(raw_key)
    with _KEY_REGISTRY_LOCK:
        if k_hash in _KEY_REGISTRY:
            rec = _KEY_REGISTRY[k_hash]
            _KEY_REGISTRY[k_hash] = ApiKeyRecord(
                key_hash=rec.key_hash,
                tenant_id=rec.tenant_id,
                user_id=rec.user_id,
                role=rec.role,
                is_active=False,
                expires_at_utc=rec.expires_at_utc,
            )


def _validate_api_key_record_fields(
    raw_key: str,
    tenant_id: str,
    user_id: str,
    role_val: Any,
    is_active: bool = True,
    expires_at_utc: Optional[str] = None,
) -> ApiKeyRecord:
    """Validate API key configuration fields fail-closed without logging raw secrets."""
    if not isinstance(raw_key, str) or not raw_key.strip():
        raise ValueError("Configured API key must be a non-empty string.")
    if not isinstance(tenant_id, str) or not TENANT_ID_PATTERN.match(tenant_id.strip()):
        raise ValueError(f"Configured tenant_id '{tenant_id}' violates TENANT_ID_PATTERN.")
    clean_tenant = tenant_id.strip()

    clean_user = str(user_id).strip() if user_id is not None else ""
    if not clean_user:
        clean_user = f"{clean_tenant}_user"

    if isinstance(role_val, Role):
        parsed_role = role_val
    elif isinstance(role_val, str):
        try:
            parsed_role = Role(role_val.strip().lower())
        except ValueError as exc:
            raise ValueError(f"Unsupported role '{role_val}' in API key configuration.") from exc
    else:
        raise ValueError("API key role must be a valid Role string.")

    normalized_expiry = _parse_and_normalize_utc_iso(expires_at_utc) if expires_at_utc is not None else None

    return ApiKeyRecord(
        key_hash=hash_api_key(raw_key),
        tenant_id=clean_tenant,
        user_id=clean_user,
        role=parsed_role,
        is_active=bool(is_active),
        expires_at_utc=normalized_expiry,
    )


def load_api_keys_from_env(env_value: Optional[str] = None) -> int:
    """
    Parse, validate, and install API keys from `OCEANX_API_KEYS` (fail-closed).

    Supported formats:
    - JSON array: `[{"key": "...", "tenant_id": "...", "role": "researcher", "user_id": "..."}]`
    - JSON object: `{"raw_key": {"tenant_id": "...", "role": "researcher"}}`
    - Delimited pairs: `key1:tenant1:researcher,key2:tenant2:user2:auditor`
    """
    raw_env = os.environ.get("OCEANX_API_KEYS") if env_value is None else env_value
    if raw_env is None or not raw_env.strip():
        _KEY_REGISTRY.clear()
        raise ValueError("OCEANX_API_KEYS must be non-empty when configured.")

    spec_text = raw_env.strip()
    parsed_records: Dict[str, ApiKeyRecord] = {}
    raw_keys_seen: Set[str] = set()

    if spec_text.startswith("[") or spec_text.startswith("{"):
        try:
            data = json.loads(spec_text)
        except json.JSONDecodeError as exc:
            _KEY_REGISTRY.clear()
            raise ValueError("Malformed JSON in OCEANX_API_KEYS.") from exc

        entries = []
        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    raise ValueError("Each entry in OCEANX_API_KEYS JSON array must be an object.")
                entries.append(item)
        elif isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, str):
                    entries.append({"key": k, "tenant_id": v, "role": Role.RESEARCHER.value})
                elif isinstance(v, dict):
                    entries.append({"key": k, **v})
                else:
                    raise ValueError("Invalid mapping value in OCEANX_API_KEYS JSON object.")
        else:
            raise ValueError("OCEANX_API_KEYS JSON must be an object or array.")

        if not entries:
            raise ValueError("OCEANX_API_KEYS JSON contained zero API key definitions.")

        for entry in entries:
            rec = _validate_api_key_record_fields(
                raw_key=entry.get("key", ""),
                tenant_id=entry.get("tenant_id", ""),
                user_id=entry.get("user_id") or f"{entry.get('tenant_id', '')}_user",
                role_val=entry.get("role", Role.RESEARCHER.value),
                is_active=entry.get("is_active", True),
                expires_at_utc=entry.get("expires_at_utc"),
            )
            raw_keys_seen.add(str(entry.get("key", "")).strip())
            parsed_records[rec.key_hash] = rec
    else:
        tokens = [tok.strip() for tok in re.split(r"[,;]", spec_text) if tok.strip()]
        if not tokens:
            _KEY_REGISTRY.clear()
            raise ValueError("OCEANX_API_KEYS contained zero valid entries.")
        for tok in tokens:
            parts = [p.strip() for p in tok.split(":")]
            if len(parts) == 3:
                raw_k, t_id, r_val = parts
                u_id = f"{t_id}_user"
            elif len(parts) == 4:
                raw_k, t_id, u_id, r_val = parts
            else:
                _KEY_REGISTRY.clear()
                raise ValueError(
                    "Invalid OCEANX_API_KEYS entry format; expected 'key:tenant_id:role' or 'key:tenant_id:user_id:role'."
                )
            rec = _validate_api_key_record_fields(
                raw_key=raw_k,
                tenant_id=t_id,
                user_id=u_id,
                role_val=r_val,
            )
            raw_keys_seen.add(raw_k.strip())
            parsed_records[rec.key_hash] = rec

    if not is_dev_mode_enabled():
        leaked = sorted(raw_keys_seen & KNOWN_DEVELOPMENT_API_KEYS)
        if leaked:
            _KEY_REGISTRY.clear()
            raise ValueError(
                "Development API key(s) are not permitted when OCEANX_DEV_MODE is disabled: "
                + ", ".join(leaked)
            )

    with _KEY_REGISTRY_LOCK:
        _KEY_REGISTRY.clear()
        _KEY_REGISTRY.update(parsed_records)
    logger.info(f"Configured {len(parsed_records)} API credential(s) from OCEANX_API_KEYS.")
    return len(parsed_records)


def reset_default_keys(allow_dev_defaults: Optional[bool] = None) -> None:
    """
    Initialize authoritative API keys from `OCEANX_API_KEYS`, or development defaults
    strictly when explicit development mode (`OCEANX_DEV_MODE=1`) is enabled.
    """
    if "OCEANX_API_KEYS" in os.environ:
        load_api_keys_from_env()
        return

    use_dev_defaults = is_dev_mode_enabled() if allow_dev_defaults is None else bool(allow_dev_defaults)
    with _KEY_REGISTRY_LOCK:
        _KEY_REGISTRY.clear()
        if not use_dev_defaults:
            return

        logger.warning(
            "OCEANX_DEV_MODE is enabled without OCEANX_API_KEYS; registering known local development credentials."
        )
        # Global Admin Key
        register_api_key("key-admin-global", "admin_tenant", "admin_user", Role.ADMIN)
        # Tenant Alpha Researcher Key
        register_api_key("key-tenant-alpha", "tenant_alpha", "user_alpha", Role.RESEARCHER)
        # Tenant Beta Researcher Key
        register_api_key("key-tenant-beta", "tenant_beta", "user_beta", Role.RESEARCHER)
        # Tenant Alpha Auditor Key
        register_api_key("key-tenant-auditor", "tenant_alpha", "auditor_user", Role.AUDITOR)
        # Explicitly Revoked Key for Testing
        register_api_key("key-revoked-sample", "tenant_alpha", "revoked_user", Role.RESEARCHER, is_active=False)
        # Explicitly Expired Key for Testing (expired in 2020)
        register_api_key(
            "key-expired-sample",
            "tenant_alpha",
            "expired_user",
            Role.RESEARCHER,
            expires_at_utc="2020-01-01T00:00:00Z",
        )


def initialize_auth_registry() -> int:
    """
    Enforce fail-closed startup credential initialization:
    - If `OCEANX_API_KEYS` is set, validate and load configured keys.
    - Else if `OCEANX_DEV_MODE` is explicitly enabled, seed development defaults.
    - Otherwise fail startup immediately so no default credentials exist in production.
    """
    with _KEY_REGISTRY_LOCK:
        if "OCEANX_API_KEYS" in os.environ:
            return load_api_keys_from_env()
        if is_dev_mode_enabled():
            reset_default_keys(allow_dev_defaults=True)
            return len(_KEY_REGISTRY)
        _KEY_REGISTRY.clear()
        raise RuntimeError(
            "API startup blocked: OCEANX_API_KEYS must be configured in production "
            "(or set OCEANX_DEV_MODE=1 explicitly for local development)."
        )


# Seed keys on import only if OCEANX_API_KEYS or explicit OCEANX_DEV_MODE is present
reset_default_keys()

bearer_scheme = HTTPBearer(auto_error=False)
api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def validate_tenant_id(tenant_id: str) -> str:
    """Validate tenant ID format to block path traversal, empty IDs, or special characters."""
    if not tenant_id or not TENANT_ID_PATTERN.match(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid tenant_id '{tenant_id}'. Must be 3-64 alphanumeric characters, underscores, or hyphens.",
        )
    return tenant_id


def get_current_tenant(
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    x_api_key: Optional[str] = Security(api_key_scheme),
    bearer_token: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> TenantContext:
    """
    Authenticate request and resolve TenantContext.

    Rules:
    1. Tenant ID format validation: If X-Tenant-ID is supplied, it is validated first.
       Malformed or path traversal attempts immediately produce HTTP 400 Bad Request.
    2. A valid API key or Bearer token is strictly required. Missing credentials result in HTTP 401.
    3. Credentials are authenticated against server-side SHA-256 hashed records.
    4. Revoked credentials produce HTTP 401.
    5. Expired credentials produce HTTP 401.
    6. Client-supplied X-Tenant-ID header cannot grant access or change tenant identity without authorization:
       - For non-admin roles: X-Tenant-ID must match the credential's bound tenant (or be omitted).
         Mismatched X-Tenant-ID produces HTTP 403 Forbidden.
       - For ADMIN roles: X-Tenant-ID may be used to select the operational tenant context.
    7. If X-Tenant-ID is omitted, tenant identity is safely assigned from the credential's bound tenant.
    8. No unauthenticated fallbacks, anonymous users, or unverified headers are permitted.
    """
    # 1. Early input format sanitization on tenant header
    if x_tenant_id is not None:
        validate_tenant_id(x_tenant_id)

    token_str: Optional[str] = None
    if x_api_key is not None:
        token_str = x_api_key.strip()
    elif bearer_token is not None and bearer_token.credentials:
        token_str = bearer_token.credentials.strip()

    # 2. Require credentials
    if not token_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Missing X-API-Key or Authorization Bearer header.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Look up hashed token with constant-time comparison to prevent timing attacks
    token_hash = hash_api_key(token_str)
    record = None
    with _KEY_REGISTRY_LOCK:
        registry_items = list(_KEY_REGISTRY.items())
    for k_hash, rec in registry_items:
        if secrets.compare_digest(k_hash, token_hash):
            record = rec
            break
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Check revocation
    if not record.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 5. Check expiration (fail-closed if malformed or timezone-naive)
    if record.expires_at_utc:
        try:
            exp_dt = datetime.fromisoformat(record.expires_at_utc.replace("Z", "+00:00"))
            if exp_dt.tzinfo is None or exp_dt.utcoffset() is None:
                raise ValueError("Timezone-naive expiration timestamp.")
            is_expired = datetime.now(timezone.utc) > exp_dt.astimezone(timezone.utc)
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        if is_expired:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # 6. Resolve and validate tenant context
    if x_tenant_id:
        validated_tenant = validate_tenant_id(x_tenant_id)
        if record.role == Role.ADMIN:
            # Admin can operate within any tenant context
            return TenantContext(tenant_id=validated_tenant, user_id=record.user_id, role=record.role)

        # Non-admin tenant binding check
        if validated_tenant != record.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Credentials are not authorized for tenant '{validated_tenant}'.",
            )
        return TenantContext(tenant_id=record.tenant_id, user_id=record.user_id, role=record.role)

    # If X-Tenant-ID omitted, securely default to the tenant bound to the credential
    return TenantContext(tenant_id=record.tenant_id, user_id=record.user_id, role=record.role)


def require_role(*allowed_roles: Role):
    """Dependency factory ensuring the authenticated caller has one of the allowed roles."""
    def role_checker(tenant: TenantContext = Security(get_current_tenant)) -> TenantContext:
        if tenant.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires role {[r.value for r in allowed_roles]}, but user has role '{tenant.role.value}'.",
            )
        return tenant
    return role_checker
