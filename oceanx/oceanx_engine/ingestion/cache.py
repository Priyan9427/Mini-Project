"""
Local NetCDF cache manager with deterministic naming, checksum verification,
atomic file replacement, and manifest corruption recovery.
"""

from contextlib import contextmanager
import gc
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Union

if os.name == "nt":
    import msvcrt
else:
    import fcntl

import xarray as xr
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK

from oceanx.oceanx_engine.config.settings import BoundingBox

logger = logging.getLogger(__name__)


def _safe_unlink(filepath: Path, max_retries: int = 4, delay: float = 0.1) -> bool:
    """Safely unlink a file on Windows with bounded retries and garbage collection."""
    if not filepath.exists():
        return True
    for attempt in range(max_retries):
        try:
            filepath.unlink(missing_ok=True)
            return True
        except (PermissionError, OSError) as e:
            gc.collect()
            time.sleep(delay * (2 ** attempt))
    if filepath.exists():
        logger.warning(f"Failed to remove temporary file after {max_retries} retries: {filepath}")
        return False
    return True


# Windows: "access is denied" and "used by another process". Both are raised when the
# destination is open elsewhere, and both clear once the other handle is closed.
_SHARING_WINERRORS = frozenset({5, 32})
_REPLACE_RETRY_DELAYS = (0.02, 0.04, 0.08, 0.16, 0.25, 0.25)


def _replace_with_retry(src: Path, dst: Path) -> None:
    """os.replace with a short bounded retry (about 0.8 s) for Windows sharing errors only."""
    for delay in _REPLACE_RETRY_DELAYS:
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in _SHARING_WINERRORS:
                raise
        time.sleep(delay)
    os.replace(src, dst)


_CACHE_THREAD_LOCKS_GUARD = threading.Lock()
_CACHE_THREAD_LOCKS: Dict[str, threading.RLock] = {}
_CACHE_LOCK_DEPTH = threading.local()


def _get_cache_thread_lock(cache_dir: Path) -> tuple[str, threading.RLock]:
    norm = os.path.normcase(str(cache_dir.resolve()))
    with _CACHE_THREAD_LOCKS_GUARD:
        lock = _CACHE_THREAD_LOCKS.get(norm)
        if lock is None:
            lock = threading.RLock()
            _CACHE_THREAD_LOCKS[norm] = lock
        return norm, lock


class CacheCorruptionError(Exception):
    """Raised when a cached NetCDF file is corrupted, truncated, unreadable, or fails checksum verification."""
    pass


class NetCDFCache:
    """
    Deterministic local cache manager for NetCDF datasets.
    
    Guarantees:
    - Atomic writes: Files are written to temporary files and replaced atomically.
    - Checksum verification: SHA-256 hashes are verified against manifest on cache hits.
    - Manifest recovery: Corrupted manifests are safely quarantined and rebuilt.
    - Integrity verification: Datasets are opened and verified before marking as valid.
    - Provenance tracking: Source metadata, SHA-256 checksums, and timestamps are recorded.
    - Thread + cross-process concurrency safety: Serialized read-modify-write manifest updates.

    Lock order: NETCDF_IO_LOCK first, then the cache lock. ``dataset_assembly`` reads
    manifest metadata while holding NETCDF_IO_LOCK, so taking them the other way
    round could deadlock.
    """

    def __init__(self, cache_dir: Union[str, Path] = "data/cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_file = self.cache_dir / "cache_manifest.json"
        self._lock_file = self.cache_dir / ".cache_manifest.lock"
        self._lock_key, self._thread_lock = _get_cache_thread_lock(self.cache_dir)
        self._manifest_mtime_ns: Optional[int] = None
        with self._acquire_cache_lock():
            self.cleanup_orphaned_temporary_files()
            self._manifest: Dict[str, Dict[str, Any]] = self._load_manifest()

    @contextmanager
    def _acquire_cache_lock(self, timeout_seconds: float = 15.0) -> Iterator[None]:
        """Acquire re-entrant per-directory thread lock followed by cross-process advisory file lock."""
        depths: Dict[str, int] = getattr(_CACHE_LOCK_DEPTH, "depths", None)
        if depths is None:
            depths = {}
            _CACHE_LOCK_DEPTH.depths = depths

        with self._thread_lock:
            cur_depth = depths.get(self._lock_key, 0)
            if cur_depth > 0:
                depths[self._lock_key] = cur_depth + 1
                try:
                    yield
                finally:
                    depths[self._lock_key] -= 1
                return

            self.cache_dir.mkdir(parents=True, exist_ok=True)
            fd = os.open(str(self._lock_file), os.O_CREAT | os.O_RDWR)
            locked = False
            deadline = time.monotonic() + max(0.5, float(timeout_seconds))
            try:
                while True:
                    try:
                        if os.name == "nt":
                            os.lseek(fd, 0, os.SEEK_SET)
                            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        else:
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        locked = True
                        break
                    except (OSError, BlockingIOError) as exc:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                f"Timed out acquiring cache manifest lock for '{self.cache_dir}': {exc}"
                            ) from exc
                        time.sleep(0.01)
                depths[self._lock_key] = 1
                try:
                    yield
                finally:
                    depths[self._lock_key] = 0
            finally:
                if locked:
                    try:
                        if os.name == "nt":
                            os.lseek(fd, 0, os.SEEK_SET)
                            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                        else:
                            fcntl.flock(fd, fcntl.LOCK_UN)
                    except OSError:
                        pass
                try:
                    os.close(fd)
                except OSError:
                    pass

    def _stat_manifest_mtime_ns(self) -> Optional[int]:
        try:
            return self.manifest_file.stat().st_mtime_ns
        except FileNotFoundError:
            return None

    def _read_manifest_file_unlocked(self) -> Optional[Dict[str, Dict[str, Any]]]:
        """Read and validate manifest JSON on disk with short retries on transient replace locks."""
        if not self.manifest_file.exists():
            return None
        last_exc: Optional[Exception] = None
        for attempt in range(4):
            try:
                with open(self.manifest_file, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                if isinstance(manifest, dict):
                    self._manifest_mtime_ns = self._stat_manifest_mtime_ns()
                    return manifest
                logger.warning("Manifest content is not a dictionary. Quarantining.")
                break
            except PermissionError as exc:
                last_exc = exc
                time.sleep(0.01 * (attempt + 1))
            except Exception as exc:
                last_exc = exc
                logger.warning(f"Failed to read cache manifest: {exc}. Quarantining corrupted manifest.")
                break

        if last_exc is not None and isinstance(last_exc, PermissionError):
            raise last_exc

        quarantine_path = self.cache_dir / f"cache_manifest.corrupted.{uuid.uuid4().hex[:8]}.json"
        try:
            if self.manifest_file.exists():
                shutil.move(self.manifest_file, quarantine_path)
                logger.info(f"Quarantined corrupted manifest to {quarantine_path}")
        except Exception:
            pass
        self._manifest_mtime_ns = None
        return None

    def cleanup_orphaned_temporary_files(self, max_age_seconds: float = 1800) -> List[Path]:
        """
        Scan cache_dir for orphaned temporary files (*.tmp.*.nc, *.tmp, manifest.tmp.*)
        and remove any that are older than max_age_seconds.

        Fresh zero-byte temporary files are deliberately preserved. A concurrent
        writer creates its temporary file before writing the first chunk, so a
        zero-byte file may be a live stream rather than an orphan. Age is the only
        safe orphan signal; deleting by size alone can corrupt an in-flight write.
        Idempotent and safe: never touches verified manifest entries.
        """
        now = time.time()
        removed = []
        for tmp_file in list(self.cache_dir.glob("*.tmp*")):
            if not (".tmp." in tmp_file.name or tmp_file.name.endswith(".tmp") or "manifest.tmp" in tmp_file.name):
                continue
            if not tmp_file.is_file():
                continue
            try:
                stat = tmp_file.stat()
                age = now - stat.st_mtime
                if age > max_age_seconds:
                    if _safe_unlink(tmp_file):
                        logger.info(f"Cleaned up orphaned temporary file: {tmp_file.name} (age={age:.1f}s, size={stat.st_size}b)")
                        removed.append(tmp_file)
            except Exception as e:
                logger.warning(f"Could not inspect or clean candidate orphan {tmp_file}: {e}")
        return removed

    def _load_manifest(self) -> Dict[str, Dict[str, Any]]:
        """
        Load the cache manifest from disk under lock.
        If corrupted or invalid JSON, quarantine the corrupted file and rebuild from disk.
        """
        with self._acquire_cache_lock():
            loaded = self._read_manifest_file_unlocked()
            if loaded is not None:
                return loaded
            return self._rebuild_manifest_from_disk()

    def _rebuild_manifest_from_disk(self) -> Dict[str, Dict[str, Any]]:
        """Rebuild manifest index by inspecting existing .nc files in cache directory."""
        rebuilt = {}
        for nc_file in self.cache_dir.glob("*.nc"):
            if ".tmp." in nc_file.name:
                continue
            try:
                size_bytes = nc_file.stat().st_size
                if size_bytes == 0:
                    nc_file.unlink()
                    continue
                sha256 = self._calculate_sha256(nc_file)
                rebuilt[nc_file.name] = {
                    "key": nc_file.name,
                    "filename": nc_file.name,
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "source_url": None,
                    "rebuilt": True,
                    "checksum_verified": False,
                    "netcdf_readable": False,
                    "verified": False,
                }
            except Exception as e:
                logger.warning(f"Could not index existing file {nc_file}: {e}")
        return rebuilt

    def _write_manifest_atomic_unlocked(self, manifest: Dict[str, Dict[str, Any]]) -> None:
        """Atomically persist the supplied manifest dict to disk (caller holds _acquire_cache_lock)."""
        tmp_manifest = self.cache_dir / f"manifest.tmp.{uuid.uuid4().hex}.json"
        try:
            with open(tmp_manifest, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(4):
                try:
                    os.replace(tmp_manifest, self.manifest_file)
                    break
                except PermissionError:
                    if attempt == 3:
                        raise
                    time.sleep(0.01 * (attempt + 1))
            self._manifest_mtime_ns = self._stat_manifest_mtime_ns()
        finally:
            if tmp_manifest.exists():
                _safe_unlink(tmp_manifest)

    def _sync_manifest_unlocked(self) -> Dict[str, Dict[str, Any]]:
        """Reload manifest from disk if modified externally (caller holds _acquire_cache_lock)."""
        disk_mtime = self._stat_manifest_mtime_ns()
        if disk_mtime is not None and disk_mtime != self._manifest_mtime_ns:
            disk_manifest = self._read_manifest_file_unlocked()
            if disk_manifest is not None:
                self._manifest = disk_manifest
        return self._manifest

    def _mutate_manifest(
        self,
        mutator: Callable[[Dict[str, Dict[str, Any]]], bool],
    ) -> None:
        """
        Thread- and process-safe read-modify-write update of the manifest.
        Reloads the latest on-disk manifest under lock before applying `mutator`
        so concurrent writers cannot overwrite each other with stale state.
        """
        with self._acquire_cache_lock():
            if self.manifest_file.exists():
                loaded = self._read_manifest_file_unlocked()
                base = dict(loaded) if loaded is not None else self._rebuild_manifest_from_disk()
            else:
                base = dict(self._manifest)
            should_save = bool(mutator(base))
            if should_save:
                self._write_manifest_atomic_unlocked(base)
                self._manifest = base
            else:
                self._manifest = base

    def _save_manifest(self) -> None:
        """Atomically persist the in-memory cache manifest to disk under lock."""
        with self._acquire_cache_lock():
            snapshot = dict(self._manifest)
            try:
                self._write_manifest_atomic_unlocked(snapshot)
            except Exception as e:
                logger.error(f"Failed to write cache manifest: {e}")
                # Restore consistent in-memory view from intact disk manifest if present
                disk_manifest = self._read_manifest_file_unlocked()
                if disk_manifest is not None:
                    self._manifest = disk_manifest
                raise

    @staticmethod
    def _normalize_key(key: str) -> str:
        """Normalize cache key to guarantee .nc extension."""
        return key if key.endswith(".nc") else f"{key}.nc"

    def get_path(self, key: str) -> Path:
        """
        Return the resolved path for a cache key (ending with .nc) within the cache directory.
        Raises ValueError if key attempts directory traversal outside the cache directory.

        Keys are validated against both POSIX ('/') and Windows ('\\') separator
        conventions regardless of host platform. On POSIX a backslash is a legal
        filename character, so a key such as '..\\..\\secret.nc' would otherwise
        resolve inside the cache directory and bypass the containment check.
        """
        if not isinstance(key, str) or not key or "\x00" in key:
            raise ValueError(f"Invalid cache key: {key!r}")

        # Normalize separators for validation only. The original key is preserved
        # for the actual filename so legitimate POSIX names containing backslashes
        # retain their existing behavior.
        portable = key.replace("\\", "/")
        if portable.startswith("/") or re.match(r"^[A-Za-z]:", portable):
            raise ValueError(
                f"Path traversal detected: '{key}' is an absolute or drive-qualified path."
            )
        if any(part == ".." for part in portable.split("/")):
            raise ValueError(
                f"Path traversal detected: '{key}' contains a parent-directory component."
            )

        filename = self._normalize_key(key)
        base_dir = self.cache_dir.resolve()
        candidate = Path(filename)
        if candidate.is_absolute():
            resolved = candidate.resolve()
        else:
            resolved = (base_dir / candidate).resolve()

        if not resolved.is_relative_to(base_dir):
            raise ValueError(f"Path traversal detected: '{key}' resolves outside cache directory '{base_dir}'.")
        return resolved

    def _recheck_or_remove(self, norm_key: str) -> bool:
        """
        Decide under both locks whether an entry that just failed a check is really bad.

        Readers check files without holding the cache lock, so a save can swap the file
        between a reader's steps. That makes a valid entry look corrupt. Returns True if
        the entry is usable now; removes it only if it is still bad with writers excluded.
        """
        target_path = self.get_path(norm_key)
        with NETCDF_IO_LOCK:
            with self._acquire_cache_lock():
                if not target_path.exists():
                    return False
                entry = self._sync_manifest_unlocked().get(norm_key)
                expected_sha256 = entry.get("sha256") if entry else None
                try:
                    usable = target_path.stat().st_size > 0 and (
                        not expected_sha256 or self._calculate_sha256(target_path) == expected_sha256
                    )
                except PermissionError as e:
                    logger.warning(f"Cache entry {norm_key} is in use by another process: {e}. Keeping it.")
                    return False
                if usable:
                    try:
                        with xr.open_dataset(target_path, engine="netcdf4") as ds:
                            _ = ds.dims
                        return True
                    except Exception as e:
                        logger.warning(f"Cache entry {norm_key} is still unreadable: {e}. Invalidating.")
                self.remove(norm_key)
                return False

    def _hash_or_none(self, path: Path) -> Optional[str]:
        """Digest of a file, or None if it vanished or could not be opened."""
        try:
            return self._calculate_sha256(path)
        except OSError:
            return None

    def has_valid(self, key: str, verify_checksum: bool = True) -> bool:
        """
        Check if a cache key exists and points to a readable and/or checksum-verified NetCDF file.
        Maintains netcdf_readable and checksum_verified as distinct states.
        A missing checksum cannot be treated as a verified checksum.
        """
        norm_key = self._normalize_key(key)
        target_path = self.get_path(norm_key)
        if not target_path.exists():
            return False

        if target_path.stat().st_size == 0:
            logger.warning(f"Cache entry {norm_key} has 0 bytes.")
            if not self._recheck_or_remove(norm_key):
                return False

        # NetCDF readability verification: If file on disk is unreadable or truncated NetCDF, invalidate immediately
        try:
            with NETCDF_IO_LOCK, xr.open_dataset(target_path, engine="netcdf4") as ds:
                _ = ds.dims
        except Exception as e:
            logger.warning(f"Cache entry {norm_key} could not be read: {e}.")
            if not self._recheck_or_remove(norm_key):
                return False

        # Checksum verification stage
        with self._acquire_cache_lock():
            manifest = self._sync_manifest_unlocked()
            entry = manifest.get(norm_key)

        if verify_checksum:
            if entry is None:
                logger.warning(f"Cache entry '{norm_key}' is not in manifest; cannot verify checksum.")
                return False
            expected_sha256 = entry.get("sha256")
            if not expected_sha256:
                logger.warning(
                    f"Cache entry '{norm_key}' has no recorded checksum in manifest. "
                    f"A missing checksum cannot be treated as a verified checksum."
                )
                return False
            actual_sha256 = self._hash_or_none(target_path)
            if actual_sha256 != expected_sha256:
                logger.warning(
                    f"Checksum mismatch for cache entry '{norm_key}': expected {expected_sha256[:8]}..., "
                    f"got {str(actual_sha256)[:8]}..."
                )
                if not self._recheck_or_remove(norm_key):
                    return False

        # Update manifest verification states atomically under lock
        if entry is not None or not verify_checksum:
            computed_sha = self._calculate_sha256(target_path) if (entry is None and not verify_checksum) else None
            file_sz = target_path.stat().st_size if (entry is None and not verify_checksum) else None
            fname = target_path.name

            def _update_flags(m: Dict[str, Dict[str, Any]]) -> bool:
                if norm_key in m:
                    m[norm_key]["netcdf_readable"] = True
                    if verify_checksum:
                        m[norm_key]["checksum_verified"] = True
                        m[norm_key]["verified"] = True
                    return True
                if not verify_checksum and computed_sha is not None and file_sz is not None:
                    m[norm_key] = {
                        "key": norm_key,
                        "filename": fname,
                        "size_bytes": file_sz,
                        "sha256": computed_sha,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "source_url": None,
                        "rebuilt": True,
                        "checksum_verified": False,
                        "netcdf_readable": True,
                        "verified": False,
                    }
                    return True
                return False

            self._mutate_manifest(_update_flags)
        return True

    def validate_cached_subset_config(
        self,
        key: str,
        expected_bbox: BoundingBox,
        expected_res: float = 0.25,
    ) -> bool:
        """
        Verify that cached metadata matches the requested bounding box and resolution.
        """
        meta = self.get_metadata(key)
        if meta and "bbox" in meta:
            cached_bbox = meta["bbox"]
            if (
                cached_bbox.get("lat_min") == expected_bbox.lat_min
                and cached_bbox.get("lat_max") == expected_bbox.lat_max
                and cached_bbox.get("lon_min") == expected_bbox.lon_min
                and cached_bbox.get("lon_max") == expected_bbox.lon_max
                and meta.get("spatial_res") == expected_res
            ):
                return True
            logger.warning(f"Cached subset {key} bounding box {cached_bbox} does not match expected {expected_bbox}")
            return False

        # If metadata is missing bbox (e.g. manifest rebuilt from disk), inspect file directly
        target_path = self.get_path(key)
        if target_path.exists():
            try:
                from oceanx.oceanx_engine.ingestion.validation import validate_spatial_subset
                with NETCDF_IO_LOCK, xr.open_dataset(target_path, engine="netcdf4") as ds:
                    validate_spatial_subset(ds, bbox=expected_bbox, expected_res=expected_res)
                # Verified! Update manifest entry atomically so subsequent checks are instant
                norm_key = self._normalize_key(key)
                bbox_dump = expected_bbox.model_dump()

                def _patch_bbox(m: Dict[str, Dict[str, Any]]) -> bool:
                    if norm_key in m:
                        m[norm_key]["bbox"] = bbox_dump
                        m[norm_key]["spatial_res"] = expected_res
                        return True
                    return False

                self._mutate_manifest(_patch_bbox)
                return True
            except Exception as e:
                logger.warning(f"Cached subset {key} failed coordinate validation: {e}")
                return False

        return False

    def open_dataset(self, key: str, verify_checksum: bool = True, **kwargs) -> xr.Dataset:
        """
        Open a cached NetCDF dataset with checksum verification.
        Raises FileNotFoundError or CacheCorruptionError.
        """
        norm_key = self._normalize_key(key)
        target_path = self.get_path(norm_key)
        if not target_path.exists():
            raise FileNotFoundError(f"Cache entry '{norm_key}' not found at {target_path}")

        # Checksum verification
        if verify_checksum:
            with self._acquire_cache_lock():
                manifest = self._sync_manifest_unlocked()
                entry = manifest.get(norm_key)
            if entry is None:
                raise CacheCorruptionError(
                    f"Cannot verify checksum for '{norm_key}': entry is missing from manifest."
                )
            expected_sha256 = entry.get("sha256")
            if not expected_sha256:
                raise CacheCorruptionError(
                    f"Cannot verify checksum for '{norm_key}': manifest contains no recorded checksum. "
                    f"A missing checksum cannot be treated as a verified checksum."
                )
            actual_sha256 = self._hash_or_none(target_path)
            if actual_sha256 != expected_sha256 and not self._recheck_or_remove(norm_key):
                raise CacheCorruptionError(
                    f"Checksum verification failed for '{norm_key}': expected {expected_sha256}, got {actual_sha256}"
                )

        def _mark_opened(m: Dict[str, Dict[str, Any]]) -> bool:
            if norm_key not in m:
                return False
            changed = False
            if not m[norm_key].get("netcdf_readable"):
                m[norm_key]["netcdf_readable"] = True
                changed = True
            if verify_checksum:
                if not m[norm_key].get("checksum_verified"):
                    m[norm_key]["checksum_verified"] = True
                    changed = True
                if not m[norm_key].get("verified"):
                    m[norm_key]["verified"] = True
                    changed = True
            return changed

        def _load() -> xr.Dataset:
            # Materialize the data while holding the lock and release the file
            # handle. A lazily backed dataset would perform native HDF5 reads
            # later (``.values``/``.load()`` in callers) outside the lock, racing
            # other threads' NetCDF I/O. Cached OISST files are small (global
            # daily ~16 MB decoded, regional subsets far smaller).
            with NETCDF_IO_LOCK:
                with xr.open_dataset(target_path, engine="netcdf4", **kwargs) as src:
                    ds = src.load()
            self._mutate_manifest(_mark_opened)
            return ds

        try:
            try:
                return _load()
            except Exception as e:
                logger.warning(f"Could not open cached dataset {norm_key}: {e}")
                if not self._recheck_or_remove(norm_key):
                    raise
            return _load()
        except Exception as e:
            logger.error(f"Failed to open cached dataset {norm_key}: {e}")
            raise CacheCorruptionError(f"Corrupted cache entry '{norm_key}' at {target_path}: {e}") from e

    def atomic_save_dataset(
        self,
        key: str,
        ds: xr.Dataset,
        source_url: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        encoding: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """
        Write an xarray.Dataset to the cache atomically via a temporary file.
        Guarantees cleanup of temporary files upon any failure.
        """
        norm_key = self._normalize_key(key)
        target_path = self.get_path(norm_key)
        tmp_path = self.cache_dir / f"{target_path.stem}.tmp.{uuid.uuid4().hex}.nc"

        try:
            logger.debug(f"Writing dataset to temporary file {tmp_path}")
            with NETCDF_IO_LOCK:
                ds.to_netcdf(tmp_path, engine="netcdf4", encoding=encoding)

                # Verify the written file can be opened
                test_ds = xr.open_dataset(tmp_path, engine="netcdf4")
                has_dims = len(test_ds.dims) > 0
                test_ds.close()
                del test_ds
            gc.collect()

            if not has_dims:
                raise CacheCorruptionError(f"Temporary file {tmp_path} produced empty dims.")

            # Compute sha256
            sha256 = self._calculate_sha256(tmp_path)
            size_bytes = tmp_path.stat().st_size

            # Atomic swap + locked manifest update (heavy I/O and hashing already completed outside lock)
            metadata = {
                "key": norm_key,
                "filename": target_path.name,
                "size_bytes": size_bytes,
                "sha256": sha256,
                "source_url": source_url,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "rebuilt": False,
                "verified": True,
            }
            if extra_metadata:
                metadata.update(extra_metadata)

            def _record_entry(m: Dict[str, Dict[str, Any]]) -> bool:
                _replace_with_retry(tmp_path, target_path)
                m[norm_key] = metadata
                return True

            # No reader in this process may have the target open during the swap.
            with NETCDF_IO_LOCK:
                self._mutate_manifest(_record_entry)
            logger.info(f"Successfully cached dataset '{norm_key}' ({size_bytes} bytes, sha256={sha256[:8]}...)")
            return target_path

        except Exception as e:
            logger.error(f"Failed to write dataset to cache for key '{norm_key}': {e}")
            raise
        finally:
            if tmp_path.exists():
                _safe_unlink(tmp_path)

    def atomic_save_stream(
        self,
        key: str,
        stream_generator,
        source_url: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """
        Write streamed chunks to a temporary file and atomically replace upon complete verification.
        Guarantees cleanup of temporary files upon any failure.
        """
        norm_key = self._normalize_key(key)
        target_path = self.get_path(norm_key)
        tmp_path = self.cache_dir / f"{target_path.stem}.tmp.{uuid.uuid4().hex}.nc"
        hasher = hashlib.sha256()

        try:
            with open(tmp_path, "wb") as f:
                for chunk in stream_generator:
                    if chunk:
                        f.write(chunk)
                        hasher.update(chunk)

            # Verify it's a valid NetCDF file with explicit handle closure for Windows locking safety
            with NETCDF_IO_LOCK:
                test_ds = xr.open_dataset(tmp_path, engine="netcdf4")
                _ = test_ds.dims
                test_ds.close()
                del test_ds
            gc.collect()

            sha256 = hasher.hexdigest()
            size_bytes = tmp_path.stat().st_size

            metadata = {
                "key": norm_key,
                "filename": target_path.name,
                "size_bytes": size_bytes,
                "sha256": sha256,
                "source_url": source_url,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "rebuilt": False,
                "verified": True,
            }
            if extra_metadata:
                metadata.update(extra_metadata)

            def _record_stream_entry(m: Dict[str, Dict[str, Any]]) -> bool:
                _replace_with_retry(tmp_path, target_path)
                m[norm_key] = metadata
                return True

            with NETCDF_IO_LOCK:
                self._mutate_manifest(_record_stream_entry)
            return target_path

        except Exception as e:
            raise CacheCorruptionError(f"Stream download failed or produced corrupted file for {norm_key}: {e}") from e
        finally:
            if tmp_path.exists():
                _safe_unlink(tmp_path)

    def import_files(
        self,
        files: Dict[str, Dict[str, Any]],
        keep_existing: Optional[Callable[[str, Path], bool]] = None,
        batch_size: int = 50,
    ) -> List[str]:
        """
        Copy already validated NetCDF files into the cache and record them.

        ``files`` maps a cache key to ``{"source": Path, "sha256": str, "metadata": dict}``.
        Each file is copied to a temporary name, then swapped in and recorded under the
        same locks as every other save. A cached file that differs from the source is kept
        if its own manifest digest matches and ``keep_existing(key, path)`` approves it;
        otherwise it is replaced. Returns the keys whose file was written.
        """
        with self._acquire_cache_lock():
            known = {k: dict(v) for k, v in self._sync_manifest_unlocked().items()}

        written: List[str] = []
        keys = sorted(files)
        for start in range(0, len(keys), batch_size):
            batch: List[Dict[str, Any]] = []
            try:
                for key in keys[start : start + batch_size]:
                    norm_key = self._normalize_key(key)
                    target = self.get_path(norm_key)
                    source_sha256 = files[key]["sha256"]
                    metadata = files[key]["metadata"]
                    entry = known.get(norm_key) or {}
                    current = self._hash_or_none(target)

                    item = {"key": norm_key, "target": target, "tmp": None, "seen": entry.get("sha256"),
                            "sha256": source_sha256, "metadata": metadata}
                    if current == source_sha256:
                        if entry.get("sha256") == current and all(entry.get(k) == v for k, v in metadata.items()):
                            continue
                    else:
                        if (
                            current is not None
                            and entry.get("sha256") == current
                            and keep_existing is not None
                            and keep_existing(norm_key, target)
                        ):
                            continue
                        item["tmp"] = self.cache_dir / f"{target.stem}.tmp.{uuid.uuid4().hex}.nc"
                    batch.append(item)
                    if item["tmp"] is not None:
                        shutil.copy2(files[key]["source"], item["tmp"])
                        if self._calculate_sha256(item["tmp"]) != source_sha256:
                            raise CacheCorruptionError(f"Copy of '{norm_key}' does not match its source.")

                if not batch:
                    continue
                batch_written: List[str] = []

                def _record_batch(m: Dict[str, Dict[str, Any]]) -> bool:
                    changed = False
                    for item in batch:
                        # Another writer recorded this key since it was inspected; theirs stands.
                        if (m.get(item["key"]) or {}).get("sha256") != item["seen"]:
                            continue
                        if item["tmp"] is not None:
                            try:
                                _replace_with_retry(item["tmp"], item["target"])
                            except PermissionError as e:
                                logger.warning(f"Could not import '{item['key']}', file in use: {e}")
                                continue
                        digest = self._hash_or_none(item["target"])
                        if digest != item["sha256"]:
                            logger.warning(f"Not recording '{item['key']}': file changed during import.")
                            continue
                        m[item["key"]] = {
                            "key": item["key"],
                            "filename": item["target"].name,
                            "size_bytes": item["target"].stat().st_size,
                            "sha256": digest,
                            "created_at": datetime.now(timezone.utc).isoformat(),
                            **item["metadata"],
                        }
                        changed = True
                        if item["tmp"] is not None:
                            batch_written.append(item["key"])
                    return changed

                with NETCDF_IO_LOCK:
                    self._mutate_manifest(_record_batch)
                written.extend(batch_written)
            finally:
                for item in batch:
                    if item["tmp"] is not None and item["tmp"].exists():
                        _safe_unlink(item["tmp"])
        return written

    def get_metadata(self, key: str) -> Optional[Dict[str, Any]]:
        """Retrieve manifest metadata for a cached key (synchronizing with disk updates under lock)."""
        norm_key = self._normalize_key(key)
        with self._acquire_cache_lock():
            manifest = self._sync_manifest_unlocked()
            entry = manifest.get(norm_key)
            return dict(entry) if entry is not None else None

    def remove(self, key: str) -> bool:
        """Remove an entry from disk and the manifest atomically under lock."""
        norm_key = self._normalize_key(key)
        target_path = self.get_path(norm_key)
        was_removed = [False]

        def _del_entry(m: Dict[str, Dict[str, Any]]) -> bool:
            # Unlink under the lock, or a concurrent save could lose its new entry.
            if target_path.exists():
                try:
                    target_path.unlink()
                    was_removed[0] = True
                except Exception as e:
                    logger.warning(f"Could not delete {target_path}: {e}")
            if norm_key in m:
                del m[norm_key]
                was_removed[0] = True
                return True
            return False

        with NETCDF_IO_LOCK:
            self._mutate_manifest(_del_entry)
        return was_removed[0]

    def clear(self) -> int:
        """Clear all cached NetCDF files and reset manifest atomically under lock."""
        count = 0
        for p in self.cache_dir.glob("*.nc"):
            try:
                p.unlink()
                count += 1
            except Exception:
                pass

        def _clear_all(m: Dict[str, Dict[str, Any]]) -> bool:
            m.clear()
            return True

        self._mutate_manifest(_clear_all)
        return count

    @staticmethod
    def _calculate_sha256(path: Path) -> str:
        """Compute SHA-256 hash of a file."""
        hasher = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
