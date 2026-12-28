"""Cross-process OS file lock preventing concurrent Sentinel Panel updates."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import IO, Optional

DEFAULT_LOCK_DIR = Path("/var/run/sentinel")
DEFAULT_LOCK_FILENAME = "panel_update.lock"


def resolve_panel_update_lock_path(*, writable: bool = True) -> Path:
    """Resolve the lock file path for Sentinel Panel updates."""
    override = os.environ.get("SENTINEL_UPDATE_LOCK_PATH", "").strip()
    if override:
        return Path(override)

    default_path = DEFAULT_LOCK_DIR / DEFAULT_LOCK_FILENAME
    if DEFAULT_LOCK_DIR.is_dir():
        if not writable and default_path.exists():
            return default_path
        if writable and os.access(str(DEFAULT_LOCK_DIR), os.W_OK):
            return default_path
    return Path(tempfile.gettempdir()) / "sentinel_panel_update.lock"


def _try_flock(fobj: IO[bytes]) -> bool:
    """Attempt a non-blocking exclusive advisory lock on an open binary file object."""
    try:
        if sys.platform == "win32":
            import msvcrt

            fobj.seek(0)
            msvcrt.locking(fobj.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fobj.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except (BlockingIOError, OSError, PermissionError):
        return False


def _release_flock(fobj: IO[bytes]) -> None:
    """Release an advisory lock held by fobj without raising."""
    try:
        if sys.platform == "win32":
            import msvcrt

            fobj.seek(0)
            msvcrt.locking(fobj.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fobj.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass


def is_panel_update_active(lock_path: Optional[Path] = None) -> bool:
    """Return True if another process currently holds the panel update lock."""
    path = Path(lock_path) if lock_path else resolve_panel_update_lock_path(writable=False)
    if not path.is_file():
        return False

    mode = "r+b" if sys.platform == "win32" else "rb"
    try:
        with open(path, mode) as fobj:
            if not _try_flock(fobj):
                return True
            _release_flock(fobj)
            return False
    except PermissionError:
        return False
    except OSError:
        return False


class PanelUpdateLock:
    """Process-lifetime exclusive lock that survives execv re-exec across updater stages."""

    def __init__(self, lock_path: Optional[Path] = None) -> None:
        self.lock_path = Path(lock_path) if lock_path else resolve_panel_update_lock_path(writable=True)
        self._fobj: Optional[IO[bytes]] = None
        self._inherited_fd: Optional[int] = None

    def acquire(self, *, inherit_env: bool = True) -> bool:
        """Acquire the lock or inherit an already-locked FD passed across exec."""
        if inherit_env and os.environ.get("_SENTINEL_UPDATE_LOCKED") == "1":
            raw_fd = os.environ.get("_SENTINEL_UPDATE_LOCK_FD", "").strip()
            if raw_fd.isdigit():
                fd = int(raw_fd)
                try:
                    os.fstat(fd)
                    os.set_inheritable(fd, True)
                    self._inherited_fd = fd
                    return True
                except OSError:
                    pass

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fobj = open(self.lock_path, "a+b")
        if not _try_flock(fobj):
            fobj.close()
            return False

        try:
            fobj.seek(0)
            fobj.truncate(0)
            fobj.write(f"{os.getpid()}\n".encode("ascii"))
            fobj.flush()
            try:
                os.chmod(self.lock_path, 0o644)
            except OSError:
                pass
            fd = fobj.fileno()
            os.set_inheritable(fd, True)
            os.environ["_SENTINEL_UPDATE_LOCKED"] = "1"
            os.environ["_SENTINEL_UPDATE_LOCK_FD"] = str(fd)
            self._fobj = fobj
            return True
        except Exception:
            _release_flock(fobj)
            fobj.close()
            raise

    def release(self) -> None:
        """Release the lock (including inherited FD when exiting the updater)."""
        expected_fd = None
        if self._fobj is not None:
            expected_fd = str(self._fobj.fileno())
        elif self._inherited_fd is not None:
            expected_fd = str(self._inherited_fd)

        if expected_fd and os.environ.get("_SENTINEL_UPDATE_LOCK_FD") == expected_fd:
            os.environ.pop("_SENTINEL_UPDATE_LOCKED", None)
            os.environ.pop("_SENTINEL_UPDATE_LOCK_FD", None)

        if self._fobj is not None:
            _release_flock(self._fobj)
            try:
                self._fobj.close()
            except Exception:
                pass
            self._fobj = None

        if self._inherited_fd is not None:
            try:
                if sys.platform != "win32":
                    import fcntl

                    fcntl.flock(self._inherited_fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                os.close(self._inherited_fd)
            except Exception:
                pass
            self._inherited_fd = None
