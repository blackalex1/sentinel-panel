"""Sentinel Panel Update Runner Orchestrator."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
from typing import Optional

from ..ui import (
    BOLD,
    CYAN,
    GREEN,
    RESET,
    WHITE,
    YELLOW,
    check_root,
    ensure_unencrypted_dns,
    log_banner,
    log_error,
    log_info,
    log_step,
    log_success,
    log_warn,
    run_command,
    ut,
)
from ..core.git import GitManager
from ..core.network import NetworkManager
from ..core.sentinel_core import SentinelCoreManager, resolve_panel_core_channel
from .docker import DockerManager
from .lock import PanelUpdateLock
from .service import ServiceManager


class PanelRunner:
    """Orchestrates the entire update lifecycle for Sentinel Panel."""

    def __init__(
        self,
        project_dir: str,
        proxy_arg: Optional[str] = None,
        no_proxy: bool = False,
        auto_mode: bool = False,
        core_version: Optional[str] = None,
        force_core: bool = False,
        skip_git: bool = False,
        skip_docker: bool = False,
        bootstrapped: bool = False,
    ) -> None:
        self.project_dir = project_dir
        self.proxy_arg = proxy_arg
        self.no_proxy = no_proxy
        self.auto_mode = auto_mode
        self.core_version = core_version
        self.force_core = force_core
        self.skip_git = skip_git
        self.skip_docker = skip_docker
        self.bootstrapped = bootstrapped

    def run(self) -> int:
        """Executes panel update pipeline."""
        check_root()
        os.chdir(self.project_dir)

        update_lock = PanelUpdateLock()
        if not update_lock.acquire(inherit_env=True):
            log_warn(ut("panel_update_already_running"))
            return 0

        try:
            return self._run_locked(update_lock)
        finally:
            update_lock.release()

    def _run_locked(self, update_lock: PanelUpdateLock) -> int:
        log_banner(ut("panel_banner_title"), ut("runner_banner_sub"))

        # Display current git revision info
        try:
            head_proc = subprocess.run(
                ["git", "-c", "safe.directory=*", "rev-parse", "--short", "HEAD"],
                cwd=self.project_dir,
                capture_output=True,
                text=True,
            )
            if head_proc.returncode == 0 and head_proc.stdout.strip():
                print(f"  📌 {ut('panel_rev_label')} {BOLD}{head_proc.stdout.strip()}{RESET}\n")
        except Exception:
            pass

        total_steps = 5

        # Step 1: Git Codebase Sync
        log_step(1, total_steps, ut("step_git_sync"))
        git_mgr = GitManager(
            project_dir=self.project_dir,
            repo_url="https://github.com/blackalex1/sentinel-panel.git",
            proxy_url=self.proxy_arg,
        )

        old_head_env = os.getenv("SENTINEL_OLD_HEAD")
        new_head_env = os.getenv("SENTINEL_NEW_HEAD")

        if old_head_env and new_head_env and old_head_env != new_head_env:
            log_success(f"{ut('git_updated_range')} {BOLD}{old_head_env[:7]} → {new_head_env[:7]}{RESET}")
            git_mgr.display_changelog(from_commit=old_head_env, to_commit=new_head_env)
        elif not self.skip_git and not self.bootstrapped:
            updated = git_mgr.update_codebase(silent_if_uptodate=False)
            if updated:
                old_c = git_mgr.last_old_commit
                new_c = git_mgr.last_new_commit
                if old_c:
                    os.environ["SENTINEL_OLD_HEAD"] = old_c
                if new_c:
                    os.environ["SENTINEL_NEW_HEAD"] = new_c

                # Check if updater logic itself (update.sh or updater/) was modified
                updater_diff = ""
                if old_c and new_c and old_c != new_c:
                    updater_diff = run_command(
                        ["git", "-c", "safe.directory=*", "diff", "--name-only", f"{old_c}..{new_c}", "--", "update.sh", "updater/"],
                        cwd=self.project_dir,
                        capture=True,
                        check=False,
                    ).stdout.strip()

                if updater_diff:
                    log_info(ut("runner_self_updated"))
                    os.environ["BOOTSTRAPPED"] = "1"
                    pass_args = [a for a in sys.argv[1:] if a not in ("--bootstrapped", "")]
                    update_sh = os.path.join(self.project_dir, "update.sh")
                    bash_bin = shutil.which("bash") or "/bin/bash"

                    if os.path.isfile(update_sh) and shutil.which("bash") and sys.platform != "win32":
                        os.execv(bash_bin, ["bash", update_sh, "--bootstrapped"] + pass_args)
                    else:
                        new_argv = [sys.executable, "-m", "updater.main", "--bootstrapped"] + pass_args
                        os.execv(sys.executable, new_argv)
                else:
                    log_success(ut("runner_code_updated"))
        else:
            log_success(ut("runner_code_uptodate"))
            git_mgr.display_changelog(max_commits=3)

        # Step 2: Network & Proxy Setup
        log_step(2, total_steps, ut("step_network"))
        network_mgr = NetworkManager(
            project_dir=self.project_dir,
            proxy_arg=self.proxy_arg,
            no_proxy=self.no_proxy,
            auto_mode=self.auto_mode,
            allow_env=False,
        )

        def _cleanup_signal(signum, frame):
            print(f"\n  {YELLOW}{ut('runner_interrupt')}{RESET}")
            network_mgr.cleanup()
            sys.exit(130)

        signal.signal(signal.SIGINT, _cleanup_signal)
        signal.signal(signal.SIGTERM, _cleanup_signal)

        try:
            network_mgr.show_menu()
            ensure_unencrypted_dns()
            active_proxy = network_mgr.setup_network()

            # Step 3: Sentinel-Core Binaries & Libraries
            log_step(3, total_steps, ut("step_core"))
            bin_dir = os.path.join(self.project_dir, "bin")
            core_mgr = SentinelCoreManager(
                bin_dir=bin_dir,
                proxy_url=active_proxy,
                auto_mode=self.auto_mode,
                force=self.force_core,
            )
            target_channel = resolve_panel_core_channel(self.project_dir)
            target_ver = self.core_version or core_mgr.select_version(channel=target_channel)
            if target_ver:
                core_mgr.download_core(target_ver)

            # Ensure proxy engines are also present
            fetch_proxy_sh = os.path.join(self.project_dir, "installation", "fetch_proxy_core.sh")
            if os.path.isfile(fetch_proxy_sh):
                sb_bin = os.path.join(bin_dir, "sing-box")
                xray_bin = os.path.join(bin_dir, "xray")
                if not os.path.isfile(sb_bin) and not os.path.isfile(sb_bin + ".exe") or not os.path.isfile(xray_bin) and not os.path.isfile(xray_bin + ".exe"):
                    log_info(ut("panel_checking_engines"))
                    proxy_cmd = ["bash", fetch_proxy_sh, bin_dir, "--auto"]
                    if active_proxy:
                        proxy_cmd.extend(["--proxy", active_proxy])
                    try:
                        subprocess.run(proxy_cmd, timeout=120)
                    except Exception as e:
                        log_warn(ut("panel_engines_warn", error=e))

            # Step 4: Docker Containers Build & Restart
            docker_mgr = DockerManager(project_dir=self.project_dir, proxy_url=active_proxy)
            if not self.skip_docker:
                log_step(4, total_steps, ut("step_docker"))
                docker_ok = docker_mgr.rebuild_and_restart()
                if not docker_ok:
                    log_error(ut("panel_docker_fail"))
                    return 1
            else:
                log_step(4, total_steps, ut("step_docker_skipped"))

            # Step 5: Systemd Service Registration & Restart
            log_step(5, total_steps, ut("step_service_panel"))
            service_mgr = ServiceManager(project_dir=self.project_dir)
            service_mgr.register_and_restart_service()

            # Success Banner
            log_banner(
                ut("panel_done_title"),
                ut("panel_done_sub"),
            )

            # Explicitly shut down VPN/Sing-box rotator tunnel and free ports before long-running log stream
            network_mgr.cleanup()
            update_lock.release()

            if sys.stdin.isatty() and not self.auto_mode and not self.skip_docker:
                print(f"  {CYAN}📡 {ut('logs_connecting')} ({BOLD}docker compose logs -f{RESET}{CYAN})...{RESET}")
                print(f"  {YELLOW}{ut('logs_ctrlc_hint')}{RESET}\n")
                docker_mgr.stream_live_logs()
                print(f"\n  {GREEN}✔{RESET} {ut('panel_logs_done')}\n")

            return 0

        except Exception as e:
            log_error(ut("panel_crit_err", error=e))
            return 1
        finally:
            network_mgr.cleanup()
