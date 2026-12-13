import ctypes
import json
import logging
import os
import platform
import re
import subprocess
import sys
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

_SENTINEL_LIB: Optional[ctypes.CDLL] = None
_SENTINEL_LIB_TRIED: bool = False
_SENTINEL_LIB_PATH: Optional[str] = None
_SENTINEL_LOADED_VERSION: Optional[str] = None


def _detect_arch() -> str:
    machine = platform.machine().lower()
    if "arm64" in machine or "aarch64" in machine:
        return "arm64"
    if "arm" in machine:
        return "armv7"
    return "amd64"


def _get_sentinel_core_bin() -> str:
    """Finds the sentinel-core binary on Windows, macOS, or Linux."""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    bin_dir = os.path.join(base_dir, "bin")

    is_windows = sys.platform == "win32" or os.name == "nt"
    is_darwin = sys.platform == "darwin"
    os_name = "windows" if is_windows else ("darwin" if is_darwin else "linux")
    arch = _detect_arch()
    exe_ext = ".exe" if is_windows else ""

    candidates = [
        f"sentinel-core{exe_ext}",
        f"sentinel-core-{os_name}-{arch}{exe_ext}",
    ]
    for name in candidates:
        bin_path = os.path.join(bin_dir, name)
        if os.path.isfile(bin_path):
            return bin_path

    # Fallback to PATH
    return f"sentinel-core{exe_ext}"


def _find_sentinel_core_lib_path() -> Optional[str]:
    """Finds the sentinel-core shared library (.dll, .so, .dylib) on Windows, Linux, or macOS."""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    bin_dir = os.path.join(base_dir, "bin")

    is_windows = sys.platform == "win32" or os.name == "nt"
    is_darwin = sys.platform == "darwin"
    arch = _detect_arch()

    if is_windows:
        candidates = [
            os.path.join(bin_dir, "libsentinel-core.dll"),
            os.path.join(bin_dir, f"libsentinel-core-windows-{arch}.dll"),
            os.path.join(bin_dir, "libsentinel-core-windows-amd64.dll"),
            os.path.join(bin_dir, "sentinel-core.dll"),
            "libsentinel-core.dll",
            "sentinel-core.dll",
        ]
    elif is_darwin:
        candidates = [
            os.path.join(bin_dir, "libsentinel-core.dylib"),
            os.path.join(bin_dir, f"libsentinel-core-darwin-{arch}.dylib"),
            os.path.join(bin_dir, "sentinel-core.dylib"),
            "libsentinel-core.dylib",
        ]
    else:
        candidates = [
            os.path.join(bin_dir, "libsentinel-core.so"),
            os.path.join(bin_dir, f"libsentinel-core-linux-{arch}.so"),
            os.path.join(bin_dir, "libsentinel-core-linux-amd64.so"),
            os.path.join(bin_dir, "libsentinel-core-linux-arm64.so"),
            os.path.join(bin_dir, "sentinel-core.so"),
            "libsentinel-core.so",
            "sentinel-core.so",
        ]

    for cand in candidates:
        if os.path.isabs(cand) and os.path.isfile(cand):
            return cand

    # Try finding in system paths via ctypes.util
    try:
        from ctypes.util import find_library
        sys_lib = find_library("sentinel-core") or find_library("libsentinel-core")
        if sys_lib:
            return sys_lib
    except Exception:
        pass

    return None


def _init_sentinel_lib(lib: Any) -> Any:
    """Configures argtypes and restype for all exported Sentinel C-FFI functions."""
    if hasattr(lib, "SentinelFreeString"):
        try:
            lib.SentinelFreeString.argtypes = [ctypes.c_void_p]
            lib.SentinelFreeString.restype = None
        except (AttributeError, TypeError):
            pass

    func_signatures = [
        ("SentinelBuildConfig", [ctypes.c_char_p]),
        ("SentinelBuildServerConfig", [ctypes.c_char_p]),
        ("SentinelParseURI", [ctypes.c_char_p]),
        ("SentinelGenerateURI", [ctypes.c_char_p]),
        ("SentinelGenerateX25519Keys", []),
        ("SentinelGenerateWireGuardKeys", []),
        ("SentinelGetCoresStatus", []),
        ("SentinelGetUnifiedTraffic", []),
        ("SentinelGetRealtimeTraffic", [ctypes.c_char_p]),
        ("SentinelResetRealtimeTraffic", []),
        ("SentinelKickClient", [ctypes.c_char_p]),
        ("SentinelGetCoreLogs", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelPing", [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]),
        ("SentinelBatchPing", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelProxyPing", [ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]),
        ("SentinelGetPublicIP", [ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]),
        ("SentinelFetchCertPinSHA256", [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]),
        ("SentinelCertPinFromPEM", [ctypes.c_char_p]),
        ("SentinelEncrypt", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelDecrypt", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelListPresets", []),
        ("SentinelGetPreset", [ctypes.c_char_p]),
        ("SentinelGetConfigurationSchema", [ctypes.c_char_p]),
        ("SentinelOptimizeRules", [ctypes.c_char_p]),
        ("SentinelRunHealthCheck", [ctypes.c_int, ctypes.c_int, ctypes.c_char_p]),
        ("SentinelStartCore", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelStopCore", [ctypes.c_char_p]),
        ("SentinelRestartCore", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelValidateCore", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelGenerateVlessEncKeys", []),
        ("SentinelRegisterHysteriaPort", [ctypes.c_int]),
        ("SentinelConfigureSupervisor", [ctypes.c_char_p]),
        ("SentinelGetEngineVersion", []),
        ("SentinelGetCoreVersion", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelPopLogLine", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelGetInMemoryLogs", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelClearInMemoryLogs", [ctypes.c_char_p]),
        ("SentinelPushLogLine", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelConfigureSingBoxFailover", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelEnsureSingBoxFailover", [ctypes.c_char_p]),
        ("SentinelStepSingBoxFailover", []),
        ("SentinelGetSecuritySchema", [ctypes.c_char_p]),
        ("SentinelGetDefaultSecurityConfig", []),
        ("SentinelValidateSecurityConfig", [ctypes.c_char_p]),
        ("SentinelConfigureSecurityPolicy", [ctypes.c_char_p]),
        ("SentinelGetSecurityPolicy", []),
        ("SentinelFindXrayClientEmail", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]),
        ("SentinelFindHysteriaClientEmail", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]),
        ("SentinelFindClientIPForEmail", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]),
        ("SentinelGetActiveSessions", []),
        ("SentinelGetOnlineEmails", []),
        ("SentinelGetRecentSessionEvents", [ctypes.c_longlong, ctypes.c_int]),
        ("SentinelRegisterExternalConnect", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelSetLanguage", [ctypes.c_char_p]),
        ("SentinelGetLanguage", []),
        ("SentinelLoadLocalesDir", [ctypes.c_char_p]),
        ("SentinelParseSubscription", [ctypes.c_char_p]),
        ("SentinelBatchCheckProxies", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]),
        ("SentinelFindFastestProxy", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]),
        ("SentinelBuildFailoverClientConfig", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p]),
        ("SentinelGenerateShadowsocksKey", [ctypes.c_char_p]),
        ("SentinelGenerateMLDSA65Keys", []),
        ("SentinelGenerateECHKeys", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelEnsureSelfSignedCert", [ctypes.c_char_p]),
        ("SentinelInspectCertStatus", [ctypes.c_char_p]),
        ("SentinelDetectBestEngine", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelDetectInboundCore", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelResolveDNSSpec", [ctypes.c_char_p]),
        ("SentinelIngestPanelOutbound", [ctypes.c_char_p]),
        ("SentinelCompilePanelOutbound", [ctypes.c_char_p]),
        ("SentinelCompilePanelServerConfig", [ctypes.c_char_p]),
        ("SentinelExtractSingBoxFailoverGroups", [ctypes.c_char_p]),
        ("SentinelSyncCustomXrayConfig", [ctypes.c_char_p]),
        ("SentinelValidateInbound", [ctypes.c_char_p]),
        ("SentinelValidateOutbound", [ctypes.c_char_p]),
        ("SentinelPickFreePort", [ctypes.c_char_p]),
        ("SentinelParseHopPorts", [ctypes.c_char_p]),
        ("SentinelSummarizeCoreConfig", [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelBuildClientShare", [ctypes.c_char_p]),
        ("SentinelLookupGeoIP", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelPingICMP", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelInspectGeoFiles", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelTestOutboundTransit", [ctypes.c_char_p]),
        ("SentinelListReleases", [ctypes.c_char_p]),
        ("SentinelCheckReleaseUpdate", [ctypes.c_char_p]),
        ("SentinelDownloadCoreArtifact", [ctypes.c_char_p]),
        ("SentinelGetDownloadProgress", [ctypes.c_char_p]),
        ("SentinelInvalidateReleaseCache", []),
        ("SentinelDownloadGeoFiles", [ctypes.c_char_p]),
        ("SentinelGetGeoFilesStatus", [ctypes.c_char_p]),
        ("SentinelCompareVersions", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelIsPrereleaseTag", [ctypes.c_char_p, ctypes.c_int]),
        ("SentinelRotatorStart", [ctypes.c_char_p]),
        ("SentinelRotatorStartNode", [ctypes.c_char_p]),
        ("SentinelRotatorStop", []),
        ("SentinelRotatorStatus", []),
        ("SentinelRotatorRefreshCache", [ctypes.c_char_p]),
        ("SentinelRotatorProbeProxy", [ctypes.c_char_p]),
        ("SentinelRegisterWARP", []),
        ("SentinelCertMatchesDomain", [ctypes.c_char_p, ctypes.c_char_p]),
        ("SentinelPlanPanelReconcile", [ctypes.c_char_p]),
        ("SentinelValidateRoutingRule", [ctypes.c_char_p]),
        ("SentinelGetUnifiedTrafficDeltas", []),
        ("SentinelResetTrafficBaseline", []),
        ("SentinelSyncClientTrafficBaseline", [ctypes.c_char_p]),
        ("SentinelComputeTrafficDeltas", [ctypes.c_char_p]),
    ]

    for name, argtypes in func_signatures:
        if hasattr(lib, name):
            try:
                func = getattr(lib, name)
                func.argtypes = argtypes
                func.restype = ctypes.c_void_p
            except (AttributeError, TypeError):
                pass

    return lib


def _normalize_engine_version(raw_ver: Optional[str]) -> Optional[str]:
    """Normalizes raw SentinelGetEngineVersion output to vX.Y.Z format when present."""
    if not raw_ver:
        return None
    clean = str(raw_ver).strip()
    if not clean:
        return None
    if re.match(r"^\d+\.\d+", clean):
        return f"v{clean}"
    return clean


def _read_engine_version_from_lib(lib: Any) -> Optional[str]:
    """Queries SentinelGetEngineVersion directly from an already-loaded CDLL handle."""
    if lib is None or not hasattr(lib, "SentinelGetEngineVersion"):
        return None
    try:
        func = getattr(lib, "SentinelGetEngineVersion")
        try:
            func.argtypes = []
            func.restype = ctypes.c_void_p
        except (AttributeError, TypeError):
            pass
        ptr = func()
        if not ptr:
            return None
        if isinstance(ptr, bytes):
            return _normalize_engine_version(ptr.decode("utf-8", errors="replace"))
        if isinstance(ptr, str):
            return _normalize_engine_version(ptr)
        try:
            raw_bytes = ctypes.cast(ctypes.c_void_p(ptr) if isinstance(ptr, int) else ptr, ctypes.c_char_p).value
            decoded = raw_bytes.decode("utf-8", errors="replace") if raw_bytes else None
            return _normalize_engine_version(decoded)
        finally:
            if hasattr(lib, "SentinelFreeString"):
                try:
                    lib.SentinelFreeString(ctypes.c_void_p(ptr) if isinstance(ptr, int) else ptr)
                except Exception:
                    pass
    except Exception as e:
        logger.debug("Failed to read SentinelGetEngineVersion from loaded lib: %s", e)
        return None


def get_sentinel_lib() -> Optional[ctypes.CDLL]:
    """Returns the loaded ctypes.CDLL instance for sentinel-core, or None if unavailable."""
    global _SENTINEL_LIB, _SENTINEL_LIB_TRIED, _SENTINEL_LIB_PATH, _SENTINEL_LOADED_VERSION
    if _SENTINEL_LIB is not None:
        return _SENTINEL_LIB
    if _SENTINEL_LIB_TRIED:
        return None

    _SENTINEL_LIB_TRIED = True
    lib_path = _find_sentinel_core_lib_path()
    if not lib_path:
        return None

    try:
        lib = ctypes.CDLL(lib_path)
        _init_sentinel_lib(lib)
        _SENTINEL_LIB = lib
        _SENTINEL_LIB_PATH = lib_path
        _SENTINEL_LOADED_VERSION = _read_engine_version_from_lib(lib)
        _sync_panel_locale_into_lib(lib)
        logger.info("Loaded sentinel-core shared library from %s (version=%s)", lib_path, _SENTINEL_LOADED_VERSION or "unknown")
        return _SENTINEL_LIB
    except Exception as e:
        logger.warning("Failed to load sentinel-core shared library (%s): %s", lib_path, e)
        return None


def _get_panel_locales_dir() -> str:
    """Returns panel/locales directory path if it exists."""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    locales_dir = os.path.join(base_dir, "locales")
    return locales_dir if os.path.isdir(locales_dir) else ""


def _resolve_panel_locale() -> str:
    """Resolves active panel language from DB setting first, then env vars, defaulting to 'ru'."""
    try:
        from backend.database import get_setting
        val = str(get_setting("language", "") or "").strip().lower()
        if val:
            return val
    except Exception:
        pass
    for env_key in ("SENTINEL_LANGUAGE", "SENTINEL_LANG", "PANEL_LANG"):
        env_val = os.environ.get(env_key, "").strip().lower()
        if env_val:
            return env_val
    return "ru"


def _invoke_lib_utf8_noop(lib: Any, func_name: str, arg: str) -> None:
    """Calls a single-string Go FFI entrypoint and frees its returned C string."""
    if lib is None or not hasattr(lib, func_name):
        return
    try:
        func = getattr(lib, func_name)
        ptr = func(arg.encode("utf-8"))
        if ptr and hasattr(lib, "SentinelFreeString"):
            try:
                lib.SentinelFreeString(ctypes.c_void_p(ptr) if isinstance(ptr, int) else ptr)
            except Exception:
                pass
    except Exception as e:
        logger.debug("FFI %s error during panel locale sync: %s", func_name, e)


def _sync_panel_locale_into_lib(lib: Any) -> None:
    """Loads panel/locales/*.json core overrides and sets active panel language inside Go pkg/i18n."""
    if lib is None:
        return
    locales_dir = _get_panel_locales_dir()
    if locales_dir:
        _invoke_lib_utf8_noop(lib, "SentinelLoadLocalesDir", locales_dir)
    lang = _resolve_panel_locale()
    if lang:
        _invoke_lib_utf8_noop(lib, "SentinelSetLanguage", lang)


def set_sentinel_lib(lib: Optional[ctypes.CDLL], lib_path: Optional[str] = None) -> None:
    """Explicitly sets or resets the CDLL instance (useful for testing or runtime injection)."""
    global _SENTINEL_LIB, _SENTINEL_LIB_TRIED, _SENTINEL_LIB_PATH, _SENTINEL_LOADED_VERSION
    if lib is not None:
        _init_sentinel_lib(lib)
        _SENTINEL_LIB_PATH = lib_path
        _SENTINEL_LOADED_VERSION = _read_engine_version_from_lib(lib)
        _sync_panel_locale_into_lib(lib)
    else:
        _SENTINEL_LIB_PATH = None
        _SENTINEL_LOADED_VERSION = None
    _SENTINEL_LIB = lib
    _SENTINEL_LIB_TRIED = (lib is not None)


def get_loaded_core_version() -> Optional[str]:
    """Returns the Sentinel-Core engine version currently loaded in process RAM, or None if not loaded."""
    if _SENTINEL_LIB is None:
        return None
    if _SENTINEL_LOADED_VERSION:
        return _SENTINEL_LOADED_VERSION
    return _read_engine_version_from_lib(_SENTINEL_LIB)


def get_loaded_core_path() -> Optional[str]:
    """Returns the filesystem path from which the active Sentinel-Core library was loaded."""
    return _SENTINEL_LIB_PATH


def _ffi_call_str(func_name: str, *args) -> Optional[str]:
    """Calls a C-FFI function returning a Go allocated string, decodes utf-8, and frees memory via SentinelFreeString."""
    lib = get_sentinel_lib()
    if not lib or not hasattr(lib, func_name):
        return None

    func = getattr(lib, func_name)
    try:
        func.restype = ctypes.c_void_p
    except (AttributeError, TypeError):
        pass

    c_args = []
    for i, a in enumerate(args):
        if isinstance(a, str):
            c_args.append(a.encode("utf-8"))
        elif isinstance(a, int):
            if hasattr(func, "argtypes") and func.argtypes and i < len(func.argtypes):
                expected_t = func.argtypes[i]
                c_args.append(expected_t(a))
            else:
                c_args.append(ctypes.c_longlong(a) if a > 2147483647 or a < -2147483648 else ctypes.c_int(a))
        elif isinstance(a, bytes):
            c_args.append(a)
        elif a is None:
            c_args.append(None)
        else:
            c_args.append(a)

    try:
        ptr = func(*c_args)
    except Exception as e:
        logger.debug("FFI call %s failed: %s", func_name, e)
        return None

    if not ptr:
        return None
    try:
        raw_bytes = ctypes.cast(ctypes.c_void_p(ptr) if isinstance(ptr, int) else ptr, ctypes.c_char_p).value
        if raw_bytes is None:
            return None
        return raw_bytes.decode("utf-8", errors="replace")
    finally:
        if hasattr(lib, "SentinelFreeString"):
            try:
                lib.SentinelFreeString(ctypes.c_void_p(ptr))
            except Exception:
                pass


def _ffi_call_json(func_name: str, *args) -> Optional[Any]:
    """Calls a C-FFI function and parses its JSON output."""
    raw = _ffi_call_str(func_name, *args)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"raw": raw}


def run_core_command(
    args: List[str],
    input_data: Optional[str] = None,
    parse_json: bool = True,
    lang: Optional[str] = None,
) -> Any:
    """Executes sentinel-core CLI with given args and returns parsed JSON output or raw string."""
    import shutil
    bin_path = _get_sentinel_core_bin()
    if not os.path.isabs(bin_path) and not os.path.exists(bin_path):
        which_p = shutil.which(bin_path)
        if which_p:
            bin_path = which_p

    if not os.path.exists(bin_path) and not shutil.which(bin_path):
        logger.debug("sentinel-core binary not found at '%s', skipping command", bin_path)
        return {"error": f"sentinel-core binary not found at '{bin_path}'"}

    cmd = [bin_path] + args
    env = os.environ.copy()
    eff_lang = str(lang or _resolve_panel_locale() or "ru").strip().lower() or "ru"
    env["SENTINEL_LANGUAGE"] = eff_lang
    env["SENTINEL_LANG"] = eff_lang
    env["PANEL_LANG"] = eff_lang
    locales_dir = _get_panel_locales_dir()
    if locales_dir:
        env["SENTINEL_LOCALES_DIR"] = locales_dir
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if input_data else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        stdout, stderr = proc.communicate(input=input_data, timeout=10)
        output = (stdout or "").strip()
        if output:
            if not parse_json:
                return output
            try:
                return json.loads(output)
            except json.JSONDecodeError:
                return output

        if proc.returncode != 0:
            err_msg = (stderr or "").strip() or f"Process exited with code {proc.returncode}"
            logger.error("sentinel-core exited with code %d: %s", proc.returncode, err_msg)
            return {"error": err_msg}

        return {"raw": output}
    except Exception as e:
        logger.exception("Failed to execute sentinel-core CLI: %s", e)
        return {"error": str(e)}
