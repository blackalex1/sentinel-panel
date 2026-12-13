import os
import sys
import logging
import subprocess
from pathlib import Path

def _available_cc_algorithms() -> list[str]:
    avail_path = "/proc/sys/net/ipv4/tcp_available_congestion_control"
    if not os.path.exists(avail_path):
        return []
    try:
        with open(avail_path, "r") as f:
            return f.read().strip().split()
    except Exception:
        return []


def _ensure_tcp_bbr_module() -> tuple[bool, str]:
    """Ensures the tcp_bbr kernel module is loaded and persisted via modules-load.d."""
    if "bbr" in _available_cc_algorithms():
        return True, ""

    mod_err = ""
    try:
        res = subprocess.run(["modprobe", "tcp_bbr"], capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            mod_err = (res.stderr or res.stdout or "").strip()
    except Exception as exc:
        mod_err = str(exc)

    if "bbr" in _available_cc_algorithms():
        try:
            ml_dir = Path("/etc/modules-load.d")
            ml_dir.mkdir(parents=True, exist_ok=True)
            (ml_dir / "sentinel-bbr.conf").write_text("tcp_bbr\n", encoding="utf-8")
        except Exception as exc:
            logging.warning(f"Could not persist /etc/modules-load.d/sentinel-bbr.conf: {exc}")
        return True, ""

    detail = f" ({mod_err})" if mod_err else ""
    return False, (
        f"Kernel BBR module (tcp_bbr) is not available or failed to load{detail}. "
        "Please run 'sudo modprobe tcp_bbr' on the host machine, or enable BBR on the parent host."
    )


def get_bbr_status() -> bool:
    """Checks if BBR congestion control is active in the kernel."""
    try:
        cc_path = "/proc/sys/net/ipv4/tcp_congestion_control"
        if os.path.exists(cc_path):
            with open(cc_path, "r") as f:
                content = f.read().strip()
                return content == "bbr"
    except Exception as e:
        logging.error(f"Failed to read BBR status: {e}")
    return False


def enable_bbr() -> tuple[bool, str]:
    """Enables BBR on the Linux host via kernel module load, sysctl.d persistence, and live verification."""
    if sys.platform != "linux":
        return False, "BBR is only supported on Linux host."

    cc_path = "/proc/sys/net/ipv4/tcp_congestion_control"
    qdisc_path = "/proc/sys/net/core/default_qdisc"

    if not os.path.exists(cc_path) or not os.path.exists(qdisc_path):
        return False, (
            "BBR cannot be configured inside an unprivileged container or sysctl procfs is missing. "
            "Please enable BBR on the parent Linux host."
        )

    mod_ok, mod_msg = _ensure_tcp_bbr_module()
    if not mod_ok:
        return False, mod_msg

    try:
        sysctl_conf_dir = Path("/etc/sysctl.d")
        sysctl_conf_dir.mkdir(parents=True, exist_ok=True)
        bbr_conf = sysctl_conf_dir / "99-sentinel-bbr.conf"
        bbr_conf.write_text(
            "# Enabled by Sentinel Host Agent\n"
            "net.core.default_qdisc = fq\n"
            "net.ipv4.tcp_congestion_control = bbr\n",
            encoding="utf-8",
        )

        # Keep legacy /etc/sysctl.conf in sync only if it already exists
        sysctl_path = "/etc/sysctl.conf"
        if os.path.exists(sysctl_path):
            with open(sysctl_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            has_qdisc = any("net.core.default_qdisc" in ln and not ln.strip().startswith("#") for ln in lines)
            has_bbr = any("net.ipv4.tcp_congestion_control" in ln and not ln.strip().startswith("#") for ln in lines)
            if not has_qdisc or not has_bbr:
                with open(sysctl_path, "a", encoding="utf-8") as f:
                    if not has_qdisc:
                        f.write("\n# Enabled by Sentinel Host Agent\nnet.core.default_qdisc=fq\n")
                    if not has_bbr:
                        f.write("net.ipv4.tcp_congestion_control=bbr\n")

        for p_path, p_val in ((qdisc_path, "fq"), (cc_path, "bbr")):
            with open(p_path, "w", encoding="utf-8") as pf:
                pf.write(p_val)

        reload_err = ""
        try:
            subprocess.run(["sysctl", "-p", str(bbr_conf)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        except subprocess.CalledProcessError as e:
            reload_err = (e.stderr or str(e)).strip()

        if get_bbr_status():
            return True, "BBR enabled successfully."
        detail = f": {reload_err}" if reload_err else ""
        return False, f"BBR configuration written, but kernel tcp_congestion_control is not 'bbr'{detail}."

    except Exception as e:
        return False, f"Error enabling BBR: {e}"


def get_optimization_status() -> bool:
    """Checks whether Sentinel networking optimizations are actually active in kernel procfs."""
    try:
        fastopen_path = "/proc/sys/net/ipv4/tcp_fastopen"
        somaxconn_path = "/proc/sys/net/core/somaxconn"
        if not (os.path.exists(fastopen_path) and os.path.exists(somaxconn_path)):
            return False
        with open(fastopen_path, "r") as f:
            fastopen_val = f.read().strip()
        with open(somaxconn_path, "r") as f:
            somaxconn_val = f.read().strip()
        if fastopen_val != "3" or not somaxconn_val.isdigit() or int(somaxconn_val) < 32768:
            return False
        if "bbr" in _available_cc_algorithms() and not get_bbr_status():
            return False
        return True
    except Exception:
        pass
    return False

def ensure_ethtool_installed() -> bool:
    """Checks if ethtool is installed, and if not, attempts to install it."""
    import shutil
    if shutil.which("ethtool"):
        return True

    logging.info("ethtool is not installed. Attempting to install it...")
    if shutil.which("apt-get"):
        try:
            subprocess.run(["apt-get", "update"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            res = subprocess.run(["apt-get", "install", "-y", "ethtool"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                logging.info("ethtool installed successfully via apt-get.")
                return True
        except Exception as e:
            logging.warning(f"Failed to install ethtool via apt-get: {e}")
    elif shutil.which("yum"):
        try:
            res = subprocess.run(["yum", "install", "-y", "ethtool"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                logging.info("ethtool installed successfully via yum.")
                return True
        except Exception as e:
            logging.warning(f"Failed to install ethtool via yum: {e}")
    elif shutil.which("apk"):
        try:
            res = subprocess.run(["apk", "add", "ethtool"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                logging.info("ethtool installed successfully via apk.")
                return True
        except Exception as e:
            logging.warning(f"Failed to install ethtool via apk: {e}")

    return False

def apply_network_optimizations() -> tuple[bool, str]:
    """Applies kernel networking sysctl presets and nofile limits for high loads."""
    if sys.platform != "linux":
        return False, "Network optimization is only supported on Linux hosts."
        
    try:
        mod_ok, mod_msg = _ensure_tcp_bbr_module()
        if not mod_ok:
            logging.warning(f"tcp_bbr module unavailable during network optimizations: {mod_msg}")

        sysctl_conf_dir = Path("/etc/sysctl.d")
        sysctl_conf_dir.mkdir(parents=True, exist_ok=True)
        conf_file = sysctl_conf_dir / "99-sentinel-profile.conf"
        
        presets = """# Tuning for high throughput Sentinel profile
fs.file-max = 65535000
net.core.somaxconn = 32768
net.ipv4.tcp_max_syn_backlog = 16384
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
net.core.netdev_max_backlog = 16384
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
net.ipv4.tcp_keepalive_time = 1200
net.ipv4.tcp_keepalive_intvl = 15
net.ipv4.tcp_keepalive_probes = 5
net.ipv4.tcp_fastopen = 3
"""
        with open(conf_file, "w") as f:
            f.write(presets)

        # Apply directly to procfs if available for immediate live effect
        proc_mappings = {
            "/proc/sys/fs/file-max": "65535000",
            "/proc/sys/net/core/somaxconn": "32768",
            "/proc/sys/net/ipv4/tcp_max_syn_backlog": "16384",
            "/proc/sys/net/ipv4/tcp_rmem": "4096 87380 16777216",
            "/proc/sys/net/ipv4/tcp_wmem": "4096 65536 16777216",
            "/proc/sys/net/core/netdev_max_backlog": "16384",
            "/proc/sys/net/core/default_qdisc": "fq",
            "/proc/sys/net/ipv4/tcp_congestion_control": "bbr",
            "/proc/sys/net/ipv4/tcp_keepalive_time": "1200",
            "/proc/sys/net/ipv4/tcp_keepalive_intvl": "15",
            "/proc/sys/net/ipv4/tcp_keepalive_probes": "5",
            "/proc/sys/net/ipv4/tcp_fastopen": "3",
        }
        write_errors = []
        for p_path, p_val in proc_mappings.items():
            if os.path.exists(p_path):
                try:
                    with open(p_path, "w") as pf:
                        pf.write(p_val)
                except Exception as write_err:
                    write_errors.append(f"{p_path}: {write_err}")
                    logging.warning(f"Could not write directly to {p_path}: {write_err}")

        # Reload the specific sentinel configuration file
        try:
            subprocess.run(["sysctl", "-p", str(conf_file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
            
        try:
            subprocess.run(["sysctl", "--system"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as e:
            if get_optimization_status():
                logging.warning(f"sysctl --system returned non-zero code ({e}), but our sentinel settings are active.")
            else:
                logging.warning(f"sysctl --system failed: {e}. If this is a container, optimizations should be applied on the host.")
        
        limits_conf_dir = Path("/etc/security/limits.d")
        limits_conf_dir.mkdir(parents=True, exist_ok=True)
        limits_file = limits_conf_dir / "99-sentinel-profile.conf"
        
        limits_content = """# Open file limits for high load
root soft nofile 1000000
root hard nofile 1000000
* soft nofile 1000000
* hard nofile 1000000
"""
        with open(limits_file, "w") as f:
            f.write(limits_content)
            
        # Try to find the default network interface and enable UDP GSO/GRO
        try:
            if ensure_ethtool_installed():
                res = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True)
                if res.returncode == 0 and res.stdout:
                    parts = res.stdout.split()
                    if "dev" in parts:
                        idx = parts.index("dev")
                        if idx + 1 < len(parts):
                            interface = parts[idx + 1]
                            logging.info(f"Enabling UDP GSO/GRO on default interface: {interface}")
                            subprocess.run(["ethtool", "-K", interface, "tx-udp-segmentation", "on", "rx-gro", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                logging.warning("ethtool is missing and could not be auto-installed. Skipping UDP GSO/GRO configuration.")
        except Exception as e:
            logging.warning(f"Failed to enable UDP GSO/GRO: {e}")

        if not get_optimization_status():
            detail = "; ".join(write_errors) if write_errors else "kernel sysctl parameters did not verify"
            return False, f"Failed to activate network optimizations on kernel: {detail}"
            
        return True, "Network optimized (sysctl parameters, BBR, and limits verified active)."
    except Exception as e:
        return False, f"Optimization failed: {str(e)}"

def get_ipv6_status() -> dict:
    """Checks if IPv6 is enabled or disabled in the Linux kernel."""
    try:
        ipv6_all = "/proc/sys/net/ipv6/conf/all/disable_ipv6"
        if os.path.exists(ipv6_all):
            with open(ipv6_all, "r") as f:
                val = f.read().strip()
                return {"ipv6_disabled": (val == "1"), "supported": True}
        else:
            return {"ipv6_disabled": True, "supported": False, "note": "IPv6 subsystem is not available in kernel"}
    except Exception as e:
        logging.error(f"Failed to check IPv6 status: {e}")
        return {"ipv6_disabled": False, "supported": False, "error": str(e)}

def set_ipv6_disabled(disable: bool) -> tuple[bool, str]:
    """Disables or enables IPv6 on the Linux host by writing sysctl parameters."""
    if sys.platform != "linux":
        return False, "IPv6 management is only supported on Linux hosts."

    val = "1" if disable else "0"
    
    try:
        sysctl_conf_dir = Path("/etc/sysctl.d")
        sysctl_conf_dir.mkdir(parents=True, exist_ok=True)
        conf_file = sysctl_conf_dir / "99-disable-ipv6.conf"

        content = f"""# Configured by Sentinel Panel
net.ipv6.conf.all.disable_ipv6 = {val}
net.ipv6.conf.default.disable_ipv6 = {val}
net.ipv6.conf.lo.disable_ipv6 = {val}
"""
        with open(conf_file, "w") as f:
            f.write(content)

        # Apply directly to procfs if available
        for iface in ["all", "default", "lo"]:
            proc_path = f"/proc/sys/net/ipv6/conf/{iface}/disable_ipv6"
            if os.path.exists(proc_path):
                try:
                    with open(proc_path, "w") as f:
                        f.write(val)
                except Exception as write_err:
                    logging.warning(f"Could not write directly to {proc_path}: {write_err}")

        # Reload sysctl
        try:
            subprocess.run(["sysctl", "-p", str(conf_file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        try:
            subprocess.run(["sysctl", "--system"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

        return True, "IPv6 успешно отключен на сервере." if disable else "IPv6 успешно включен на сервере."
    except Exception as e:
        return False, f"Ошибка настройки IPv6: {str(e)}"

