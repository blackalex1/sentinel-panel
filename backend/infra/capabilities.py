"""Linux capability helpers for privileged-port binding without running as root."""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

CAP_NET_BIND_SERVICE = 10
CAP_NET_ADMIN = 12
PR_CAP_AMBIENT = 47
PR_CAP_AMBIENT_CLEAR_ALL = 4
CORE_CAPABILITIES = "cap_net_bind_service,cap_net_admin=+ep"

logger = logging.getLogger(__name__)


def parse_proc_status_cap_masks(status_text: str) -> Optional[tuple[int, int]]:
    """Parses CapPrm and CapBnd hexadecimal bitmasks from /proc/self/status text."""
    cap_prm: Optional[int] = None
    cap_bnd: Optional[int] = None
    for line in status_text.splitlines():
        if ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        hex_val = raw_val.strip()
        if key == "CapPrm":
            try:
                cap_prm = int(hex_val, 16)
            except ValueError:
                return None
        elif key == "CapBnd":
            try:
                cap_bnd = int(hex_val, 16)
            except ValueError:
                return None
        if cap_prm is not None and cap_bnd is not None:
            return cap_prm, cap_bnd
    return None


def has_process_cap(cap_bit: int = CAP_NET_BIND_SERVICE) -> bool:
    """Returns True if the current process holds the specified Linux capability in CapPrm."""
    if sys.platform != "linux":
        return True
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return True
    try:
        status_text = Path("/proc/self/status").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    masks = parse_proc_status_cap_masks(status_text)
    if masks is None:
        return False
    cap_prm, cap_bnd = masks
    mask = 1 << cap_bit
    return bool((cap_prm & mask) and (cap_bnd & mask))


def is_unprivileged_port_allowed(port: int = 443) -> bool:
    """Returns True if Linux net.ipv4.ip_unprivileged_port_start permits binding `port` unprivileged."""
    if sys.platform != "linux":
        return True
    try:
        raw = Path("/proc/sys/net/ipv4/ip_unprivileged_port_start").read_text(encoding="utf-8").strip()
        return int(raw) <= port
    except (OSError, ValueError):
        return False


def clear_ambient_capabilities() -> bool:
    """
    Clears Linux ambient capabilities (CapAmb) for the current non-root process.

    Preserves CapPrm, CapEff, and CapInh so the panel can still bind port 80 for ACME
    and sentinel-core can selectively raise AmbientCaps only for allowlisted proxy cores,
    while preventing arbitrary child tools (git, curl, tar, etc.) from inheriting caps.
    """
    if sys.platform != "linux":
        return False
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return False

    try:
        libc_name = ctypes.util.find_library("c")
        libc = ctypes.CDLL(libc_name, use_errno=True) if libc_name else ctypes.CDLL(None, use_errno=True)
        prctl = getattr(libc, "prctl", None)
        if prctl is None:
            return False
        try:
            prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
            prctl.restype = ctypes.c_int
        except (AttributeError, TypeError):
            pass
        return prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0) == 0
    except Exception as exc:
        logger.debug("Could not clear ambient capabilities: %s", exc)
        return False


def binary_has_net_bind_cap(binary_path: str | Path) -> bool:
    """Returns True if the target executable has cap_net_bind_service file capability set."""
    if sys.platform != "linux":
        return True
    getcap_bin = shutil.which("getcap")
    if not getcap_bin:
        return False
    try:
        resolved = str(Path(binary_path).resolve())
        res = subprocess.run(  # nosec B603
            [getcap_bin, resolved],
            capture_output=True,
            text=True,
            timeout=3,
        )
        return res.returncode == 0 and "cap_net_bind_service" in (res.stdout or "")
    except Exception:
        return False


def apply_core_capabilities(binary_path: str | Path, core_label: str = "core") -> bool:
    """
    Ensures a downloaded proxy core binary can bind privileged ports (< 1024) on Linux.

    - When running as root (bare-metal), applies `setcap` directly if available.
    - When running unprivileged (e.g. Docker `appuser`), never escalates privileges; verifies
      that either process CapPrm (propagated by sentinel-core AmbientCaps), file capabilities,
      or host ip_unprivileged_port_start covers privileged ports, logging a clear warning otherwise.
    """
    if sys.platform != "linux":
        return True

    try:
        target = Path(binary_path).resolve()
    except OSError:
        return False
    if not target.is_file():
        return False

    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    if is_root:
        setcap_bin = shutil.which("setcap")
        if not setcap_bin:
            return False
        try:
            res = subprocess.run(  # nosec B603
                [setcap_bin, CORE_CAPABILITIES, str(target)],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                logger.info("Applied %s capabilities to %s.", CORE_CAPABILITIES, target)
                return True
            logger.warning("Failed to apply capabilities to %s: %s", target, (res.stderr or res.stdout).strip())
            return False
        except Exception as exc:
            logger.warning("Failed to run setcap on %s: %s", target, exc)
            return False

    if has_process_cap(CAP_NET_BIND_SERVICE) or binary_has_net_bind_cap(target) or is_unprivileged_port_allowed(443):
        return True

    logger.warning(
        "%s binary %s lacks CAP_NET_BIND_SERVICE and process CapPrm cannot bind ports < 1024. "
        "Run as root/Docker with NET_BIND_SERVICE or execute: sudo setcap '%s' %s",
        core_label,
        target,
        CORE_CAPABILITIES,
        target,
    )
    return False
