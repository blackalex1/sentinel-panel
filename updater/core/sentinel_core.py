"""Sentinel-Core Binary, Shared Library and Header Manager."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from typing import Any, Dict, Optional, Tuple

from .common import (
    BOLD,
    CYAN,
    DARK_GRAY,
    DIM,
    GREEN,
    RED,
    RESET,
    WHITE,
    YELLOW,
    log_banner,
    log_error,
    log_info,
    log_success,
    log_warn,
    ut,
)
from .downloader import Downloader


class SentinelCoreManager:
    """Manages Sentinel-Core GitHub releases, binary/library downloading, and digest verification."""

    REPO = "blackalex1/sentinel-core"

    def __init__(
        self,
        bin_dir: str,
        proxy_url: Optional[str] = None,
        auto_mode: bool = False,
        force: bool = False,
        progress_callback: Optional[Any] = None,
    ) -> None:
        self.bin_dir = bin_dir
        self.proxy_url = proxy_url
        self.auto_mode = auto_mode
        self.force = force
        self.progress_callback = progress_callback
        self.downloader = Downloader(proxy_url=proxy_url, progress_callback=progress_callback)

        os.makedirs(self.bin_dir, exist_ok=True)

    def _get_platform_info(self) -> Tuple[str, str, str]:
        """Detects OS, Arch, and dynamic library extension."""
        system = platform.system().lower()
        machine = platform.machine().lower()

        os_name = "linux"
        if "darwin" in system:
            os_name = "darwin"
        elif "windows" in system:
            os_name = "windows"

        arch = "amd64"
        if "aarch64" in machine or "arm64" in machine:
            arch = "arm64"
        elif "arm" in machine:
            arch = "armv7"
        elif "x86_64" in machine or "amd64" in machine:
            arch = "amd64"

        ext = ".so"
        if os_name == "windows":
            ext = ".dll"
        elif os_name == "darwin":
            ext = ".dylib"

        return os_name, arch, ext

    def get_installed_version(self) -> Tuple[bool, str]:
        """Detects currently installed core version via C-shared library ctypes FFI or binary CLI."""
        _, _, ext = self._get_platform_info()
        so_path = os.path.join(self.bin_dir, f"libsentinel-core{ext}")
        if not os.path.isfile(so_path):
            so_path = os.path.join(self.bin_dir, "libsentinel-core.so")

        if os.path.isfile(so_path):
            try:
                ffi_cmd = [
                    sys.executable,
                    "-c",
                    'import ctypes, re, sys; lib = ctypes.CDLL(sys.argv[1]); lib.SentinelGetEngineVersion.restype = ctypes.c_char_p; v = lib.SentinelGetEngineVersion().decode("utf-8").strip(); print("v" + v if re.match(r"^\\d+\\.\\d+", v) else v)',
                    so_path,
                ]
                v_out = subprocess.check_output(ffi_cmd, stderr=subprocess.DEVNULL, timeout=2).decode().strip()
                if v_out and v_out != "dev":
                    return True, v_out
            except Exception:
                pass

        exe_path = os.path.join(self.bin_dir, "sentinel-core")
        if platform.system() == "Windows":
            exe_path += ".exe"

        if os.path.isfile(exe_path):
            if platform.system() != "Windows":
                try:
                    # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
                    os.chmod(exe_path, 0o755)
                except Exception:
                    pass
            for arg in ["version", "--version", "-v"]:
                try:
                    out = subprocess.check_output([exe_path, arg], stderr=subprocess.STDOUT, timeout=3).decode().strip()
                    match = re.search(r"v\d+\.\d+(\.\d+)?(-[a-zA-Z0-9.]+)?", out)
                    if match:
                        return True, match.group(0)
                    if out:
                        return True, out
                except Exception:
                    continue

        if os.path.isfile(so_path):
            return True, ut("core_status_installed_so")

        return False, ut("core_status_not_installed")


    def fetch_releases(self) -> Tuple[str, str, str]:
        """Queries GitHub API (via proxy or mirrors) and returns (stable_ver, prerelease_ver, latest_any)."""
        log_info(f"{ut('core_querying_github')} {BOLD}{self.REPO}{RESET}...")

        data = self.downloader.fetch_github_api(f"https://api.github.com/repos/{self.REPO}/releases", timeout=5.0)
        if isinstance(data, list) and len(data) > 0:
            non_drafts = [r for r in data if isinstance(r, dict) and not r.get("draft") and r.get("tag_name")]
            if non_drafts:
                def _is_pre(r: dict) -> bool:
                    tag_l = str(r.get("tag_name", "")).lower()
                    return bool(r.get("prerelease")) or any(x in tag_l for x in ("-beta", "-alpha", "-rc", "-pre", "-dev"))

                stable = next((r["tag_name"] for r in non_drafts if not _is_pre(r)), "")
                prerelease = next((r["tag_name"] for r in non_drafts if _is_pre(r)), "")
                latest_any = non_drafts[0]["tag_name"]
                return stable, prerelease, latest_any

        # Fallback to git ls-remote
        if shutil.which("git"):
            remotes = [
                f"https://github.com/{self.REPO}.git",
                f"https://ghfast.top/https://github.com/{self.REPO}.git",
                f"https://gh-proxy.com/https://github.com/{self.REPO}.git",
            ]
            for remote in remotes:
                try:
                    cmd = ["git", "-c", "http.connectTimeout=4", "-c", "http.timeout=8", "ls-remote", "--tags", remote]
                    env = os.environ.copy()
                    if self.proxy_url:
                        env["http_proxy"] = self.proxy_url
                        env["https_proxy"] = self.proxy_url
                        env["all_proxy"] = self.proxy_url
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0, env=env)
                    if res.returncode == 0 and res.stdout.strip():
                        tags = []
                        for line in res.stdout.splitlines():
                            parts = line.strip().split()
                            if len(parts) == 2 and "refs/tags/" in parts[1]:
                                raw_t = parts[1].split("refs/tags/")[1]
                                if not raw_t.endswith("^{}"):
                                    tags.append(raw_t)
                        if tags:
                            def _ver_key(v: str):
                                nums = [int(x) for x in re.findall(r"\d+", v)]
                                return nums or [0]
                            tags.sort(key=_ver_key, reverse=True)
                            stable = next((t for t in tags if not any(x in t.lower() for x in ["beta", "alpha", "rc", "dev", "pre"])), "")
                            prerelease = next((t for t in tags if any(x in t.lower() for x in ["beta", "alpha", "rc", "dev", "pre"])), "")
                            latest_any = tags[0]
                            return stable, prerelease, latest_any
                except Exception:
                    continue

        return "", "", ""

    def select_version(self, channel: str = "stable") -> Optional[str]:
        """Interactive or automated version selector."""
        is_installed, current_ver = self.get_installed_version()
        stable_ver, prerelease_ver, latest_any = self.fetch_releases()

        current_tag_match = re.search(r"v\d+\.\d+(\.\d+)?(-[a-zA-Z0-9.]+)?", current_ver)
        current_tag = current_tag_match.group(0) if current_tag_match else ""

        if not sys.stdin.isatty() or self.auto_mode:
            if str(channel).strip().lower() == "beta":
                target = latest_any or prerelease_ver or stable_ver
            else:
                target = stable_ver or (latest_any if not prerelease_ver else "")
            if not target:
                log_warn(ut("core_auto_detect_failed"))
                return None
            if not self.force and is_installed and current_tag and target == current_tag:
                log_info(ut("core_already_uptodate", current=current_ver, target=target))
                return None
            return target

        log_banner(ut("core_select_banner_title"), ut("core_select_banner_sub"))
        print(f"  📌 {ut('core_cur_ver_label')}              {BOLD}{current_ver}{RESET}")
        print(f"  🟢 {ut('core_latest_stable_label')} {GREEN}{stable_ver or ut('core_undefined')}{RESET}")
        print(f"  🟡 {ut('core_prerelease_label')} {YELLOW}{prerelease_ver or ut('core_absent')}{RESET}\n")

        is_up_to_date = bool(is_installed and stable_ver and current_tag == stable_ver)

        if prerelease_ver and stable_ver:
            default_choice = "3" if is_up_to_date else "1"
            print(f"  {CYAN}1){RESET} 🟢 {ut('core_opt_install_stable', ver=stable_ver)}")
            print(f"  {CYAN}2){RESET} 🟡 {ut('core_opt_install_pre', ver=prerelease_ver)}")
            print(f"  {CYAN}3){RESET} ⏹️  {ut('core_opt_keep_skip')}")
            print(f"  {CYAN}4){RESET} ✏️  {ut('core_opt_custom_tag')}\n")

            while True:
                try:
                    raw = input(f"  {BOLD}{ut('prompt_choose_1_4')}{RESET} ({ut('default_word')} {default_choice}): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("")
                    raw = default_choice
                choice = re.sub(r"[^1-4]", "", raw) or default_choice
                if choice == "1":
                    return stable_ver
                elif choice == "2":
                    return prerelease_ver
                elif choice == "3":
                    log_info(ut("core_update_skipped"))
                    return None
                elif choice == "4":
                    while True:
                        custom_tag = input(ut("core_enter_custom_tag")).strip()
                        if custom_tag:
                            if not custom_tag.startswith("v"):
                                custom_tag = "v" + custom_tag
                            return custom_tag
        else:
            active_ver = stable_ver or latest_any
            if active_ver:
                default_choice = "2" if is_up_to_date else "1"
                print(f"  {CYAN}1){RESET} 🟢 {ut('core_opt_install_ver', ver=active_ver)}")
                print(f"  {CYAN}2){RESET} ⏹️  {ut('core_opt_keep_skip')}")
                print(f"  {CYAN}3){RESET} ✏️  {ut('core_opt_custom_tag')}\n")

                while True:
                    try:
                        raw = input(f"  {BOLD}{ut('prompt_choose_1_3')}{RESET} ({ut('default_word')} {default_choice}): ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print("")
                        raw = default_choice
                    choice = re.sub(r"[^1-3]", "", raw) or default_choice
                    if choice == "1":
                        return active_ver
                    elif choice == "2":
                        log_info(ut("core_update_skipped"))
                        return None
                    elif choice == "3":
                        while True:
                            custom_tag = input(ut("core_enter_custom_tag")).strip()
                            if custom_tag:
                                if not custom_tag.startswith("v"):
                                    custom_tag = "v" + custom_tag
                                return custom_tag
            else:
                print(f"  {CYAN}1){RESET} ✏️  {ut('core_opt_custom_tag')}")
                print(f"  {CYAN}2){RESET} ⏹️  {ut('core_opt_skip')}\n")
                while True:
                    try:
                        raw = input(f"  {BOLD}{ut('prompt_choose_1_2')}{RESET} ({ut('default_word')} 1): ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print("")
                        raw = "1"
                    choice = re.sub(r"[^1-2]", "", raw) or "1"
                    if choice == "1":
                        while True:
                            custom_tag = input(ut("core_enter_custom_tag")).strip()
                            if custom_tag:
                                if not custom_tag.startswith("v"):
                                    custom_tag = "v" + custom_tag
                                return custom_tag
                    elif choice == "2":
                        log_info(ut("core_update_skipped"))
                        return None

    def _fetch_release_metadata(self, tag: str) -> Tuple[Dict[str, str], Dict[str, int]]:
        """Fetches SHA-256 digests and asset sizes from GitHub release metadata."""
        endpoint = f"https://api.github.com/repos/{self.REPO}/releases/tags/{tag}"
        if tag == "latest":
            endpoint = f"https://api.github.com/repos/{self.REPO}/releases/latest"

        data = self.downloader.fetch_github_api(endpoint)
        checksum_map: Dict[str, str] = {}
        size_map: Dict[str, int] = {}
        if isinstance(data, dict):
            for a in data.get("assets", []):
                name = a.get("name")
                digest = a.get("digest", "")
                size = a.get("size", 0)
                if name:
                    if size:
                        size_map[name] = size
                    if digest:
                        if ":" in digest:
                            digest = digest.split(":", 1)[1]
                        checksum_map[name] = digest
        if not checksum_map:
            cs_url = (
                f"https://github.com/{self.REPO}/releases/latest/download/checksums.txt"
                if tag == "latest"
                else f"https://github.com/{self.REPO}/releases/download/{tag}/checksums.txt"
            )
            raw_cs = self.downloader.download_bytes_with_mirrors(cs_url, label_for_log="checksums.txt")
            if raw_cs:
                for line in raw_cs.decode("utf-8", errors="ignore").splitlines():
                    parts = line.strip().split()
                    if len(parts) >= 2 and len(parts[0]) == 64:
                        fname = os.path.basename(parts[1].lstrip("*"))
                        if fname:
                            checksum_map.setdefault(fname, parts[0].lower())
        return checksum_map, size_map

    @staticmethod
    def _atomic_replace_file(src_tmp: str, dest: str) -> None:
        """Atomically swaps staging file onto destination path (safe for mapped .so on Linux)."""
        os.replace(src_tmp, dest)

    @staticmethod
    def _refresh_lib_alias(target_lib: str, alt_lib: str, os_name: str) -> None:
        """Atomically refreshes the secondary sentinel-core.{so,dll,dylib} alias."""
        if not os.path.exists(target_lib):
            return
        try:
            if os_name != "windows":
                tmp_link = f"{alt_lib}.link.{os.getpid()}"
                if os.path.lexists(tmp_link):
                    os.unlink(tmp_link)
                os.symlink(target_lib, tmp_link)
                os.replace(tmp_link, alt_lib)
            else:
                tmp_copy = f"{alt_lib}.tmp.{os.getpid()}"
                shutil.copy2(target_lib, tmp_copy)
                os.replace(tmp_copy, alt_lib)
        except Exception as e:
            log_warn(ut("core_symlink_warn", name=os.path.basename(alt_lib), error=e))

    def download_core(self, tag: str) -> bool:
        """Downloads and atomically swaps C-shared library and CLI binary after SHA-256 verification."""
        log_info(f"{ut('core_installing_prefix')} {BOLD}{tag}{RESET} {ut('core_in_dir')} {self.bin_dir}...")

        os_name, arch, lib_ext = self._get_platform_info()
        base_release_url = f"https://github.com/{self.REPO}/releases/download/{tag}"
        checksum_map, size_map = self._fetch_release_metadata(tag)

        lib_candidates = [
            f"libsentinel-core-{os_name}-{arch}{lib_ext}",
            f"sentinel-core-{os_name}-{arch}{lib_ext}",
        ]
        lib_asset = next((c for c in lib_candidates if c in size_map or c in checksum_map), lib_candidates[0])
        target_lib = os.path.join(self.bin_dir, f"libsentinel-core{lib_ext}")
        staging_lib = f"{target_lib}.staging.{os.getpid()}"

        if self.progress_callback:
            try:
                self.progress_callback({
                    "stage": ut("core_stage_preparing", asset=lib_asset),
                    "percent": 0,
                    "downloaded_bytes": 0,
                    "total_bytes": size_map.get(lib_asset, 0),
                    "filename": lib_asset,
                    "finished": False,
                })
            except Exception:
                pass

        try:
            # Download Shared Library into staging file first
            lib_ok = self.downloader.download_file_with_mirrors(
                f"{base_release_url}/{lib_asset}",
                staging_lib,
                filename_for_log=lib_asset,
                expected_size=size_map.get(lib_asset, 0),
            )
            if not lib_ok:
                log_error(ut("core_lib_dl_failed", asset=lib_asset))
                return False

            if os_name != "windows":
                try:
                    # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
                    os.chmod(staging_lib, 0o755)
                except Exception:
                    pass

            if not checksum_map or lib_asset not in checksum_map:
                log_error(ut("core_sha_missing", asset=lib_asset))
                return False

            if self.progress_callback:
                try:
                    self.progress_callback({
                        "stage": ut("core_stage_verifying_sha", asset=lib_asset),
                        "percent": 90,
                        "filename": lib_asset,
                        "finished": False,
                    })
                except Exception:
                    pass
            actual = Downloader.compute_sha256(staging_lib)
            if actual.lower() != checksum_map[lib_asset].lower():
                log_error(ut("core_sha_mismatch", asset=lib_asset))
                return False
            log_success(ut("core_sha_verified", prefix=actual[:16]))

            self._atomic_replace_file(staging_lib, target_lib)
        finally:
            if os.path.lexists(staging_lib):
                try:
                    os.remove(staging_lib)
                except Exception:
                    pass

        # Download CLI Binary if present in release assets
        exe_ext = ".exe" if os_name == "windows" else ""
        cli_asset = f"sentinel-core-{os_name}-{arch}{exe_ext}"
        target_cli = os.path.join(self.bin_dir, f"sentinel-core{exe_ext}")
        staging_cli = f"{target_cli}.staging.{os.getpid()}"
        if cli_asset in size_map or cli_asset in checksum_map:
            try:
                if self.progress_callback:
                    try:
                        self.progress_callback({
                            "stage": ut("core_stage_dl_cli", asset=cli_asset),
                            "percent": 92,
                            "filename": cli_asset,
                            "finished": False,
                        })
                    except Exception:
                        pass
                cli_ok = self.downloader.download_file_with_mirrors(
                    f"{base_release_url}/{cli_asset}",
                    staging_cli,
                    filename_for_log=cli_asset,
                    expected_size=size_map.get(cli_asset, 0),
                )
                if cli_ok and os.path.exists(staging_cli):
                    if cli_asset not in checksum_map:
                        log_warn(ut("core_cli_sha_missing", asset=cli_asset))
                        cli_ok = False
                    else:
                        cli_hash = Downloader.compute_sha256(staging_cli)
                        if cli_hash.lower() != checksum_map[cli_asset].lower():
                            log_warn(ut("core_cli_sha_mismatch", asset=cli_asset))
                            cli_ok = False
                    if cli_ok:
                        if os_name != "windows":
                            try:
                                # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
                                os.chmod(staging_cli, 0o755)
                            except Exception:
                                pass
                        self._atomic_replace_file(staging_cli, target_cli)
            finally:
                if os.path.lexists(staging_cli):
                    try:
                        os.remove(staging_cli)
                    except Exception:
                        pass

        # Atomically refresh alias in project bin (sentinel-core.dll/so <-> libsentinel-core.dll/so)
        alt_lib = os.path.join(self.bin_dir, f"sentinel-core{lib_ext}")
        self._refresh_lib_alias(target_lib, alt_lib, os_name)

        # Also download sentinel-core.h if present
        h_asset = "sentinel-core.h"
        target_h = os.path.join(self.bin_dir, h_asset)
        if h_asset in size_map or h_asset in checksum_map:
            self.downloader.download_file_with_mirrors(
                f"{base_release_url}/{h_asset}",
                target_h,
                filename_for_log=h_asset,
                expected_size=size_map.get(h_asset, 0),
            )

        if self.progress_callback:
            try:
                self.progress_callback({
                    "stage": ut("core_stage_installed"),
                    "percent": 100,
                    "finished": True,
                    "success": True,
                })
            except Exception:
                pass

        return True

