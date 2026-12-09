"""
Secure Multisource Cache & Download Layer (ARGO / RAMA / BOBOA).

Completely isolated from NOAA OISST v2.1's `data/cache/` directory and cache
manifest so legacy NOAA experiments, checksums, and coverage caches are never
altered. Stores external source artifacts under `<data_dir>/sources/<source>/`.

Enforces:
- Strict URL scheme & official host allowlist validation (anti-SSRF)
- Path-traversal protection on cache file names and local paths
- Download byte-size caps, timeouts, and fail-fast unreachable redirect checks
- Atomic temp-file writes + SHA-256 verification and JSON manifest indexing
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from oceanx.oceanx_engine.config.settings import assert_sources_cache_isolated, get_sources_dir

logger = logging.getLogger(__name__)

ALLOWED_OFFICIAL_HOSTS: Set[str] = {
    "erddap.ifremer.fr",
    "data-argo.ifremer.fr",
    "data.pmel.noaa.gov",
    "www.pmel.noaa.gov",
    "osmc.noaa.gov",
    "upwell.pfeg.noaa.gov",
    "coastwatch.pfeg.noaa.gov",
    "www.ncei.noaa.gov",
}

DEFAULT_MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024  # 64 MB safety cap per request


class MultisourceSecurityError(ValueError):
    """Raised when a source URL or local path violates security or allowlist rules."""


class MultisourceDownloadError(RuntimeError):
    """Raised when an official source download fails, times out, or exceeds limits."""


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def validate_official_source_url(url: str, extra_allowed_hosts: Optional[Set[str]] = None) -> str:
    """Validate that url uses https:// (or http:// only for explicit NOAA/PMEL ERDDAP) and an allowlisted host."""
    parsed = urlparse(str(url).strip())
    if parsed.scheme not in {"https", "http"}:
        raise MultisourceSecurityError(f"Disallowed URL scheme {parsed.scheme!r} for external ocean source.")
    if parsed.scheme == "http":
        raise MultisourceSecurityError(f"Insecure plain HTTP source URL rejected: {url}")
    host = (parsed.hostname or "").lower()
    allowed = set(ALLOWED_OFFICIAL_HOSTS)
    if extra_allowed_hosts:
        allowed.update(h.lower() for h in extra_allowed_hosts)
    if host not in allowed:
        raise MultisourceSecurityError(
            f"Host {host!r} is not in OceanX official source allowlist: {sorted(allowed)}"
        )
    return str(url).strip()


_MULTISOURCE_CACHE_LOCKS_GUARD = threading.Lock()
_MULTISOURCE_CACHE_LOCKS: Dict[str, threading.RLock] = {}


def _get_dir_rlock(path: Path) -> threading.RLock:
    norm = os.path.normcase(str(path.resolve()))
    with _MULTISOURCE_CACHE_LOCKS_GUARD:
        lk = _MULTISOURCE_CACHE_LOCKS.get(norm)
        if lk is None:
            lk = threading.RLock()
            _MULTISOURCE_CACHE_LOCKS[norm] = lk
        return lk


def validate_multisource_tenant_id(tenant_id: str) -> str:
    """Validate that tenant_id is non-empty, traversal-free, and safe for directory isolation."""
    if tenant_id is None:
        raise MultisourceSecurityError("tenant_id is required and cannot be None.")
    if not isinstance(tenant_id, str):
        raise MultisourceSecurityError(f"tenant_id must be a string, got {type(tenant_id).__name__}.")
    clean = tenant_id.strip()
    if not clean:
        raise MultisourceSecurityError("tenant_id cannot be empty or whitespace.")
    if any(seq in clean.lower() for seq in ("..", "/", "\\", "%2e", "%2f", "%5c", "\x00")):
        raise MultisourceSecurityError(f"Tenant identifier contains forbidden traversal characters: '{tenant_id}'.")
    if not re.match(r"^[a-zA-Z0-9_\-]+$", clean):
        raise MultisourceSecurityError(
            f"Invalid characters in tenant_id '{clean}'. Must contain only alphanumeric, underscore, or hyphen."
        )
    return clean


def sanitize_cache_key(raw_key: str) -> str:
    """Sanitize cache filenames cleanly against path traversal."""
    raw = str(raw_key or "").strip()
    if not raw or ".." in raw or "/" in raw or "\\" in raw or "\x00" in raw:
        raise MultisourceSecurityError(f"Unsafe path traversal characters in cache key: {raw_key}")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._")
    if not cleaned:
        raise MultisourceSecurityError("Empty or invalid cache filename.")
    if ".." in cleaned or "/" in cleaned or "\\" in cleaned:
        raise MultisourceSecurityError(f"Unsafe path traversal characters in cache key: {raw_key}")
    return cleaned[:160]


def reject_network_or_device_path(raw: str) -> None:
    """Reject UNC, extended-length, and device paths without touching the filesystem.

    Resolving ``\\\\host\\share\\...`` on Windows opens an SMB connection to a
    caller-chosen host (potential NTLM credential leak). Local NetCDF sources
    must be ordinary local paths.
    """
    s = str(raw)
    if s.startswith(("\\\\", "//", "\\/", "/\\")):
        raise MultisourceSecurityError("Network (UNC) and device paths are not permitted for local sources.")


_NETCDF_SUFFIXES = frozenset({".nc", ".nc4", ".cdf"})


def _within_roots(path: Path, roots: List[Path]) -> bool:
    norm = Path(os.path.normcase(str(path)))
    return any(norm.is_relative_to(Path(os.path.normcase(str(r)))) for r in roots)


def validate_local_source_path(file_path: Path, allowed_roots: Optional[List[Path]] = None) -> Path:
    """Ensure a local NetCDF ingestion path is inside the allowed roots and is a regular file.

    Disallowed paths are rejected before any existence check, so callers cannot
    probe which server paths exist. The resolved path is checked again after
    resolution to catch symlink/junction escapes.

    Network/device paths are not rejected here unconditionally: server-generated
    paths (downloads cached under a configured sources dir, which may itself be
    a UNC share) legitimately reach this function with ``allowed_roots=None``.
    Caller-supplied paths are screened by ``reject_network_or_device_path``
    before resolution at the API boundary, and when ``allowed_roots`` is given
    an out-of-root UNC path fails the lexical check below without any
    filesystem or network access.
    """
    if Path(file_path).suffix.lower() not in _NETCDF_SUFFIXES:
        raise MultisourceSecurityError(
            f"Unsupported source extension {Path(file_path).suffix!r}; expected .nc/.nc4/.cdf"
        )
    roots = [Path(r).resolve() for r in allowed_roots] if allowed_roots else []
    if roots:
        # Lexical pre-check: no filesystem access for the caller's path. Roots
        # are server-controlled, so both their lexical and resolved forms count.
        lexical_roots = roots + [Path(os.path.abspath(str(r))) for r in allowed_roots or []]
        lexical = Path(os.path.abspath(str(file_path)))
        if not _within_roots(lexical, lexical_roots):
            raise MultisourceSecurityError("Local source path is outside allowed roots.")
    resolved = Path(file_path).resolve()
    if roots and not _within_roots(resolved, roots):
        raise MultisourceSecurityError("Local source path is outside allowed roots.")
    if resolved.suffix.lower() not in _NETCDF_SUFFIXES:
        # A link named *.nc must not expose a non-NetCDF target.
        raise MultisourceSecurityError(
            f"Unsupported source extension {resolved.suffix!r}; expected .nc/.nc4/.cdf"
        )
    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"Local NetCDF source file not found: {Path(file_path).name}")
    return resolved


class MultisourceCache:
    """
    Checksum-verified, isolated file cache for non-NOAA ocean observing sources.
    Stored under `<sources_dir>/tenants/<tenant_id>/<source_system>/` when tenant-scoped,
    or `<sources_dir>/<source_system>/` for explicit un-tenanted callers.
    """

    def __init__(
        self,
        source_subdir: str,
        cache_dir: Optional[Path] = None,
        max_download_bytes: int = DEFAULT_MAX_DOWNLOAD_BYTES,
        tenant_id: Optional[str] = None,
    ):
        safe_sub = sanitize_cache_key(source_subdir)
        self.tenant_id: Optional[str] = validate_multisource_tenant_id(tenant_id) if tenant_id is not None else None
        if cache_dir is not None:
            base_dir = Path(cache_dir)
        elif self.tenant_id is not None:
            base_dir = get_sources_dir() / "tenants" / self.tenant_id / safe_sub
        else:
            base_dir = get_sources_dir() / safe_sub
        assert_sources_cache_isolated(base_dir)
        self.cache_dir = base_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.cache_dir / "source_cache_manifest.json"
        self.max_download_bytes = int(max_download_bytes)
        self._lock = _get_dir_rlock(self.cache_dir)

    def _empty_manifest(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"schema_version": "sources-cache-v1", "files": {}}
        if self.tenant_id is not None:
            payload["tenant_id"] = self.tenant_id
        return payload

    def _load_manifest(self) -> Dict[str, Any]:
        if not self.manifest_path.exists():
            return self._empty_manifest()
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("files"), dict):
                return data
        except Exception as exc:
            logger.warning(f"Corrupted source cache manifest {self.manifest_path}: {exc}")
        return self._empty_manifest()

    def _save_manifest(self, manifest: Dict[str, Any]) -> None:
        if self.tenant_id is not None:
            manifest["tenant_id"] = self.tenant_id
        manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        fd, tmp_name = tempfile.mkstemp(prefix=".manifest_", suffix=".json", dir=str(self.cache_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, self.manifest_path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.remove(tmp_name)
                except OSError:
                    pass

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=2,
            backoff_factor=0.6,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.headers.update({"User-Agent": "OceanX-Research-Client/4B.1"})
        return session

    def get_cached_file(self, cache_key: str, *, tenant_id: Optional[str] = None) -> Optional[Tuple[Path, str]]:
        """Return (path, sha256) if cached file exists, passes ownership checks, and matches SHA-256."""
        expected_tenant: Optional[str] = self.tenant_id
        if tenant_id is not None:
            req_tenant = validate_multisource_tenant_id(tenant_id)
            if expected_tenant is not None and req_tenant != expected_tenant:
                raise MultisourceSecurityError(
                    f"Cross-tenant cache access denied: cache owned by '{expected_tenant}', requested by '{req_tenant}'."
                )
            expected_tenant = req_tenant

        safe_name = sanitize_cache_key(cache_key)
        target = (self.cache_dir / safe_name).resolve()
        norm_target = Path(os.path.normcase(str(target)))
        norm_cache = Path(os.path.normcase(str(self.cache_dir.resolve())))
        if not norm_target.is_relative_to(norm_cache):
            raise MultisourceSecurityError("Cache path traversal detected.")
        if not target.exists():
            return None

        with self._lock:
            manifest = self._load_manifest()
            if expected_tenant is not None:
                manifest_owner = manifest.get("tenant_id")
                if manifest_owner is not None and manifest_owner != expected_tenant:
                    logger.warning(
                        f"Rejecting cache hit for '{safe_name}': manifest owner mismatch ({manifest_owner!r} != {expected_tenant!r})."
                    )
                    return None
                entry = manifest.get("files", {}).get(safe_name)
                if not isinstance(entry, dict) or entry.get("tenant_id") != expected_tenant:
                    logger.warning(
                        f"Rejecting cache hit for '{safe_name}': missing or mismatched tenant ownership metadata."
                    )
                    return None
                if not entry.get("sha256"):
                    logger.warning(f"Rejecting cache hit for '{safe_name}': missing SHA-256 verification digest.")
                    return None
            else:
                entry = manifest.get("files", {}).get(safe_name)

            actual_sha = compute_sha256_file(target)
            if entry and entry.get("sha256") and entry["sha256"] != actual_sha:
                logger.warning(f"SHA-256 mismatch for cached source file {safe_name}; ignoring corrupt cache.")
                return None
            return target, actual_sha

    def download_and_cache(
        self,
        url: str,
        cache_key: str,
        force_refresh: bool = False,
        timeout_sec: Tuple[float, float] = (15.0, 45.0),
        extra_allowed_hosts: Optional[Set[str]] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[Path, str, bool]:
        """
        Download a validated official NetCDF/JSON file atomically and verify SHA-256.
        Returns (local_path, sha256_hex, cache_hit).
        """
        expected_tenant: Optional[str] = self.tenant_id
        if tenant_id is not None:
            req_tenant = validate_multisource_tenant_id(tenant_id)
            if expected_tenant is not None and req_tenant != expected_tenant:
                raise MultisourceSecurityError(
                    f"Cross-tenant cache write denied: cache owned by '{expected_tenant}', requested by '{req_tenant}'."
                )
            expected_tenant = req_tenant

        validated_url = validate_official_source_url(url, extra_allowed_hosts=extra_allowed_hosts)
        safe_name = sanitize_cache_key(cache_key)
        target = (self.cache_dir / safe_name).resolve()

        if not force_refresh:
            cached = self.get_cached_file(safe_name, tenant_id=expected_tenant)
            if cached is not None:
                return cached[0], cached[1], True

        session = self._build_session()
        fd, tmp_name = tempfile.mkstemp(prefix=".dl_", suffix=".tmp", dir=str(self.cache_dir))
        os.close(fd)
        total_bytes = 0
        hasher = hashlib.sha256()

        try:
            # Validate every redirect hop before connecting to avoid SSRF via open redirects
            current_url = validated_url
            resp = None
            for _hop in range(6):
                resp = session.get(current_url, stream=True, timeout=timeout_sec, allow_redirects=False)
                if getattr(resp, "status_code", None) in (301, 302, 303, 307, 308):
                    hdrs = getattr(resp, "headers", None) or {}
                    location = hdrs.get("Location") or hdrs.get("location")
                    resp.close()
                    if not location:
                        raise MultisourceDownloadError(f"HTTP {resp.status_code} redirect missing Location header.")
                    next_url = urljoin(current_url, str(location))
                    current_url = validate_official_source_url(next_url, extra_allowed_hosts=extra_allowed_hosts)
                    continue
                break
            else:
                raise MultisourceDownloadError(f"Exceeded maximum redirect hops fetching {validated_url}")

            if getattr(resp, "url", None):
                validate_official_source_url(str(resp.url), extra_allowed_hosts=extra_allowed_hosts)
            if resp.status_code != 200:
                raise MultisourceDownloadError(
                    f"HTTP {resp.status_code} from {validated_url}: {resp.text[:250]}"
                )

            with open(tmp_name, "wb") as out_f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > self.max_download_bytes:
                        raise MultisourceDownloadError(
                            f"Download exceeded byte cap ({total_bytes} > {self.max_download_bytes})."
                        )
                    hasher.update(chunk)
                    out_f.write(chunk)

            if total_bytes == 0:
                raise MultisourceDownloadError(f"Empty response payload from {validated_url}.")

            sha256_hex = hasher.hexdigest()
            with self._lock:
                os.replace(tmp_name, target)
                manifest = self._load_manifest()
                entry_payload: Dict[str, Any] = {
                    "filename": safe_name,
                    "url": validated_url,
                    "final_url": resp.url,
                    "sha256": sha256_hex,
                    "bytes": total_bytes,
                    "cached_at_utc": datetime.now(timezone.utc).isoformat(),
                }
                if expected_tenant is not None:
                    entry_payload["tenant_id"] = expected_tenant
                manifest.setdefault("files", {})[safe_name] = entry_payload
                self._save_manifest(manifest)
            return target, sha256_hex, False
        except (MultisourceSecurityError, MultisourceDownloadError):
            raise
        except requests.RequestException as exc:
            raise MultisourceDownloadError(f"Network error downloading {validated_url}: {exc}") from exc
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.remove(tmp_name)
                except OSError:
                    pass
