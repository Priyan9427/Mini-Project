"""
OS-level process identity and liveness verification helpers using the Python standard library.

Distinguishes genuinely alive processes matching their recorded start/creation identity from
confirmed exited processes, recycled PIDs (PID reuse), and unreadable/unavailable OS states.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, Optional

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _SYNCHRONIZE = 0x00100000
    _STILL_ACTIVE = 259
    _WAIT_OBJECT_0 = 0
    _WAIT_FAILED = 0xFFFFFFFF
    _ERROR_INVALID_PARAMETER = 87
    _ERROR_ACCESS_DENIED = 5

    class _FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        ]


def get_process_creation_time_ns(pid: Optional[int]) -> Optional[int]:
    """
    Return the OS creation timestamp for `pid` in monotonic nanoseconds (or Windows 100ns FILETIME
    scaled to ns) when inspectable; returns `None` if dead or unavailable.
    """
    if pid is None or pid <= 0:
        return None
    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return None
        try:
            creation = _FILETIME()
            exit_ft = _FILETIME()
            kernel_ft = _FILETIME()
            user_ft = _FILETIME()
            ok = kernel32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_ft),
                ctypes.byref(kernel_ft),
                ctypes.byref(user_ft),
            )
            if not ok:
                return None
            ticks_100ns = (int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)
            return ticks_100ns * 100
        finally:
            kernel32.CloseHandle(handle)

    # POSIX / Linux `/proc/<pid>/stat` starttime (field index 21 after comm)
    stat_path = Path(f"/proc/{int(pid)}/stat")
    if stat_path.exists():
        try:
            raw = stat_path.read_text(encoding="utf-8", errors="replace")
            rparen = raw.rfind(")")
            if rparen != -1:
                fields = raw[rparen + 2 :].split()
                if len(fields) > 19:
                    return int(fields[19])
        except Exception:
            return None
    return None


def inspect_process_identity(
    pid: Optional[int],
    expected_create_time_ns: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Safely classify an OS PID as:
    - 'DEAD': Confirmed nonexistent or already exited.
    - 'PID_REUSED_OR_MISMATCH': PID exists now, but creation identity does not match expected worker.
    - 'ALIVE_MATCHED': PID is alive AND creation identity matches `expected_create_time_ns`.
    - 'UNKNOWN': Process existence or identity could not be established safely.
    """
    if pid is None or int(pid) <= 0:
        return {
            "state": "DEAD",
            "pid": pid,
            "actual_create_time_ns": None,
            "expected_create_time_ns": expected_create_time_ns,
            "reason": "missing_or_invalid_pid",
        }
    target_pid = int(pid)

    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        ctypes.set_last_error(0)
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE, False, target_pid)
        err = ctypes.get_last_error()
        if not handle:
            if err == _ERROR_INVALID_PARAMETER:
                return {
                    "state": "DEAD",
                    "pid": target_pid,
                    "actual_create_time_ns": None,
                    "expected_create_time_ns": expected_create_time_ns,
                    "reason": "pid_not_found",
                }
            return {
                "state": "UNKNOWN",
                "pid": target_pid,
                "actual_create_time_ns": None,
                "expected_create_time_ns": expected_create_time_ns,
                "reason": f"open_process_error_{err}" if err != _ERROR_ACCESS_DENIED else "access_denied",
            }
        try:
            ctypes.set_last_error(0)
            wait_res = kernel32.WaitForSingleObject(handle, 0)
            if wait_res == _WAIT_OBJECT_0:
                return {
                    "state": "DEAD",
                    "pid": target_pid,
                    "actual_create_time_ns": None,
                    "expected_create_time_ns": expected_create_time_ns,
                    "reason": "process_signaled_exited",
                }
            if wait_res == _WAIT_FAILED:
                wait_err = ctypes.get_last_error()
                return {
                    "state": "UNKNOWN",
                    "pid": target_pid,
                    "actual_create_time_ns": None,
                    "expected_create_time_ns": expected_create_time_ns,
                    "reason": f"wait_for_single_object_failed_{wait_err}",
                }
            exit_code = wintypes.DWORD(0)
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)) and exit_code.value != _STILL_ACTIVE:
                return {
                    "state": "DEAD",
                    "pid": target_pid,
                    "actual_create_time_ns": None,
                    "expected_create_time_ns": expected_create_time_ns,
                    "reason": f"process_exited_code_{exit_code.value}",
                }

            creation = _FILETIME()
            exit_ft = _FILETIME()
            kernel_ft = _FILETIME()
            user_ft = _FILETIME()
            if not kernel32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_ft),
                ctypes.byref(kernel_ft),
                ctypes.byref(user_ft),
            ):
                return {
                    "state": "UNKNOWN",
                    "pid": target_pid,
                    "actual_create_time_ns": None,
                    "expected_create_time_ns": expected_create_time_ns,
                    "reason": "creation_time_query_failed",
                }

            actual_ns = ((int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)) * 100
            if expected_create_time_ns is None:
                return {
                    "state": "UNKNOWN",
                    "pid": target_pid,
                    "actual_create_time_ns": actual_ns,
                    "expected_create_time_ns": None,
                    "reason": "missing_expected_create_time",
                }
            if actual_ns != int(expected_create_time_ns):
                return {
                    "state": "PID_REUSED_OR_MISMATCH",
                    "pid": target_pid,
                    "actual_create_time_ns": actual_ns,
                    "expected_create_time_ns": int(expected_create_time_ns),
                    "reason": "creation_time_mismatch",
                }
            return {
                "state": "ALIVE_MATCHED",
                "pid": target_pid,
                "actual_create_time_ns": actual_ns,
                "expected_create_time_ns": int(expected_create_time_ns),
                "reason": "creation_time_matched",
            }
        finally:
            kernel32.CloseHandle(handle)

    # POSIX path
    try:
        os.kill(target_pid, 0)
    except ProcessLookupError:
        return {
            "state": "DEAD",
            "pid": target_pid,
            "actual_create_time_ns": None,
            "expected_create_time_ns": expected_create_time_ns,
            "reason": "process_lookup_error",
        }
    except PermissionError:
        return {
            "state": "UNKNOWN",
            "pid": target_pid,
            "actual_create_time_ns": None,
            "expected_create_time_ns": expected_create_time_ns,
            "reason": "permission_denied",
        }
    except OSError as exc:
        return {
            "state": "UNKNOWN",
            "pid": target_pid,
            "actual_create_time_ns": None,
            "expected_create_time_ns": expected_create_time_ns,
            "reason": f"os_error:{exc}",
        }

    stat_path = Path(f"/proc/{target_pid}/stat")
    if stat_path.exists():
        try:
            raw_stat = stat_path.read_text(encoding="utf-8", errors="replace")
            rparen = raw_stat.rfind(")")
            if rparen != -1:
                fields = raw_stat[rparen + 2 :].split()
                if fields and fields[0] in ("Z", "X"):
                    return {
                        "state": "DEAD",
                        "pid": target_pid,
                        "actual_create_time_ns": None,
                        "expected_create_time_ns": expected_create_time_ns,
                        "reason": f"proc_zombie_or_dead_{fields[0]}",
                    }
        except Exception:
            pass

    actual_ns = get_process_creation_time_ns(target_pid)
    if expected_create_time_ns is None or actual_ns is None:
        return {
            "state": "UNKNOWN",
            "pid": target_pid,
            "actual_create_time_ns": actual_ns,
            "expected_create_time_ns": expected_create_time_ns,
            "reason": "creation_time_unavailable",
        }
    if actual_ns != int(expected_create_time_ns):
        return {
            "state": "PID_REUSED_OR_MISMATCH",
            "pid": target_pid,
            "actual_create_time_ns": actual_ns,
            "expected_create_time_ns": int(expected_create_time_ns),
            "reason": "creation_time_mismatch",
        }
    return {
        "state": "ALIVE_MATCHED",
        "pid": target_pid,
        "actual_create_time_ns": actual_ns,
        "expected_create_time_ns": int(expected_create_time_ns),
        "reason": "creation_time_matched",
    }


ProcessIdentityInspector = Callable[[Optional[int], Optional[int]], Dict[str, Any]]
