import os
import sys
import shutil
import socket
import subprocess
import re
import time
import logging
import json
import urllib.request
import urllib.error
from pathlib import Path

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - [WarpAgent] - %(levelname)s - %(message)s")

def is_warp_installed() -> bool:
    """Checks if the warp-cli binary is present in the host system's PATH."""
    return shutil.which("warp-cli") is not None

def load_reg_credentials() -> tuple[str, str]:
    """Reads registration ID and API token from reg.json."""
    reg_path = "/var/lib/cloudflare-warp/reg.json"
    if not os.path.exists(reg_path):
        return "", ""
    try:
        with open(reg_path, "r") as f:
            data = json.load(f)
            reg_id = data.get("id") or data.get("registration_id") or ""
            token = data.get("token") or data.get("api_token") or ""
            return reg_id, token
    except Exception as e:
        logging.error(f"Error reading WARP credentials from reg.json: {e}")
    return "", ""

def get_warp_quota(reg_id: str, token: str) -> tuple[int, int]:
    """Queries Cloudflare API to get premium data quota and usage in bytes."""
    url = f"https://api.cloudflareclient.com/v1/reg/{reg_id}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": "okhttp/3.12.1",
            "Content-Type": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if getattr(resp, "status", 200) == 200:
                resp_data = json.loads(resp.read().decode("utf-8"))
                account = resp_data.get("account", {})
                quota = account.get("quota", 0)
                premium_data = account.get("premium_data", 0)
                usage = account.get("usage", 0)
                total_quota = max(quota, premium_data)
                return total_quota, usage
    except Exception as e:
        logging.error(f"Error querying WARP quota from Cloudflare API: {e}")
    return 0, 0

def get_warp_status() -> dict:
    """Returns the current status of Cloudflare WARP client on the host."""
    if not is_warp_installed():
        return {
            "installed": False,
            "connected": False,
            "registration": None,
            "type": "free",
            "license": "",
            "socks_port": 40000,
            "quota": 0,
            "usage": 0
        }

    connected = False
    registration_type = "free"
    license_key = ""
    socks_port = 40000

    # 1. Check connection status (exact word match so "Disconnected" never matches "connected")
    try:
        res = subprocess.run(["warp-cli", "status"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            output = res.stdout.lower()
            if re.search(r"\bconnected\b", output) and not re.search(r"\bdisconnected\b", output):
                connected = True
    except Exception as e:
        logging.error(f"Error checking warp status: {e}")

    # 2. Check registration info
    try:
        # Try modern command syntax first
        res = subprocess.run(["warp-cli", "registration", "show"], capture_output=True, text=True, timeout=5)
        if res.returncode != 0:
            # Fallback to older command syntax
            res = subprocess.run(["warp-cli", "registration-show"], capture_output=True, text=True, timeout=5)

        if res.returncode == 0:
            output = res.stdout
            if "Account type" in output:
                acc_type_match = re.search(r"Account type:\s*(.*)", output)
                if acc_type_match:
                    registration_type = acc_type_match.group(1).strip()
            
            if "Warp+" in output or "Premium" in output:
                registration_type = "plus"
            
            license_match = re.search(r"License:\s*(.*)", output)
            if license_match:
                license_key = license_match.group(1).strip()
    except Exception as e:
        logging.error(f"Error checking warp registration: {e}")

    quota = 0
    usage = 0
    reg_id, token = load_reg_credentials()
    if reg_id and token:
        quota, usage = get_warp_quota(reg_id, token)

    return {
        "installed": True,
        "connected": connected,
        "registration": registration_type,
        "type": "plus" if "plus" in registration_type.lower() or "premium" in registration_type.lower() else "free",
        "license": license_key,
        "socks_port": socks_port,
        "quota": quota,
        "usage": usage
    }

def _configure_warp_proxy() -> tuple[bool, str]:
    """Configures warp-cli into SOCKS5 proxy mode on loopback port 40000 and verifies proxy mode."""
    mode_ok = False
    last_mode_err = ""
    for cmd in (
        ["warp-cli", "--accept-tos", "mode", "proxy"],
        ["warp-cli", "mode", "proxy"],
        ["warp-cli", "set-mode", "proxy"],
    ):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if p.returncode == 0:
                mode_ok = True
                break
            last_mode_err = (p.stderr or p.stdout or "").strip()
        except Exception as exc:
            last_mode_err = str(exc)
            continue

    if not mode_ok:
        return False, f"Failed to switch WARP to proxy mode: {last_mode_err or 'unknown CLI error'}"

    port_ok = False
    last_port_err = ""
    for cmd in (
        ["warp-cli", "--accept-tos", "proxy", "port", "40000"],
        ["warp-cli", "proxy", "port", "40000"],
        ["warp-cli", "settings", "set", "proxy.port", "40000"],
        ["warp-cli", "set-proxy-port", "40000"],
    ):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if p.returncode == 0:
                port_ok = True
                break
            last_port_err = (p.stderr or p.stdout or "").strip()
        except Exception as exc:
            last_port_err = str(exc)
            continue

    if not port_ok:
        return False, f"Failed to set WARP proxy port 40000: {last_port_err or 'unknown CLI error'}"

    try:
        st = subprocess.run(["warp-cli", "settings"], capture_output=True, text=True, timeout=5)
        if st.returncode == 0:
            low = st.stdout.lower()
            if "proxy" not in low:
                return False, f"WARP settings did not confirm proxy mode: {st.stdout.strip()}"
    except Exception:
        pass

    return True, ""


def _is_loopback_port_open(port: int = 40000) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def register_warp(license_key: str = None) -> tuple[bool, str]:
    """Registers a new WARP client or updates/validates a license key."""
    if not is_warp_installed():
        return False, "Cloudflare WARP is not installed."

    # 1. Register a new account if needed
    reg_id, _ = load_reg_credentials()
    if not reg_id:
        try:
            p = subprocess.run(["warp-cli", "--accept-tos", "registration", "new"], capture_output=True, text=True, timeout=15)
            if p.returncode != 0:
                p = subprocess.run(["warp-cli", "--accept-tos", "register"], capture_output=True, text=True, timeout=15)

            combined = ((p.stdout or "") + " " + (p.stderr or "")).lower()
            if p.returncode != 0 and "already" not in combined and "existing" not in combined:
                return False, f"Failed to register WARP account: {p.stderr or p.stdout}"
        except Exception as e:
            return False, f"Error registering WARP: {str(e)}"

    # 2. Configure proxy mode and default port (40000)
    proxy_ok, proxy_err = _configure_warp_proxy()
    if not proxy_ok:
        return False, proxy_err

    # 3. Apply license key if provided (and validate it via warp-cli)
    if license_key:
        license_key = str(license_key).strip()
        if not re.match(r"^[a-zA-Z0-9_\-]{8,64}$", license_key):
            return False, "Invalid license key format."
        try:
            # Modern command
            p = subprocess.run(["warp-cli", "registration", "license", license_key], capture_output=True, text=True, timeout=15)
            if p.returncode != 0:
                # Older command
                p = subprocess.run(["warp-cli", "set-license", license_key], capture_output=True, text=True, timeout=15)

            if p.returncode != 0:
                err_msg = p.stderr.strip() or p.stdout.strip()
                # If key is rejected by warp-cli
                return False, f"License key validation failed: {err_msg}"
        except Exception as e:
            return False, f"Error validating license key: {str(e)}"

    return True, "Registered successfully."

def connect_warp() -> tuple[bool, str]:
    """Connects the WARP client."""
    if not is_warp_installed():
        return False, "WARP is not installed."

    try:
        # Ensure registration exists on connect
        reg_id, _ = load_reg_credentials()
        if not reg_id:
            logging.info("[WarpAgent] No registration found. Attempting auto-registration first...")
            success, reg_msg = register_warp()
            if not success:
                return False, f"WARP not registered and registration failed: {reg_msg}"

        # Ensure proxy mode + port 40000 BEFORE connecting (never connect in full-tunnel mode!)
        proxy_ok, proxy_err = _configure_warp_proxy()
        if not proxy_ok:
            return False, f"Refusing to connect WARP: {proxy_err}"

        p = subprocess.run(["warp-cli", "--accept-tos", "connect"], capture_output=True, text=True, timeout=10)
        if p.returncode != 0:
            return False, f"Failed to connect WARP: {p.stderr or p.stdout}"

        deadline = time.time() + 10.0
        while time.time() < deadline:
            st = get_warp_status()
            if st.get("connected") and _is_loopback_port_open(40000):
                return True, "WARP connected successfully."
            time.sleep(0.5)

        st_final = subprocess.run(["warp-cli", "status"], capture_output=True, text=True, timeout=5)
        detail = (st_final.stdout or st_final.stderr or "").strip()
        return False, f"WARP did not reach connected state on SOCKS5 port 40000: {detail}"
    except Exception as e:
        return False, f"Error connecting WARP: {str(e)}"

def disconnect_warp() -> tuple[bool, str]:
    """Disconnects the WARP client."""
    if not is_warp_installed():
        return False, "WARP is not installed."

    try:
        p = subprocess.run(["warp-cli", "disconnect"], capture_output=True, text=True, timeout=10)
        if p.returncode == 0:
            return True, "WARP disconnected successfully."
        else:
            return False, f"Failed to disconnect WARP: {p.stderr or p.stdout}"
    except Exception as e:
        return False, f"Error disconnecting WARP: {str(e)}"

def install_warp() -> tuple[bool, str]:
    """Installs Cloudflare WARP client on Debian/Ubuntu hosts."""
    if is_warp_installed():
        return True, "WARP is already installed."

    if sys.platform != "linux":
        return False, "WARP installation is only supported on Linux host systems."

    try:
        os_release = ""
        if os.path.exists("/etc/os-release"):
            with open("/etc/os-release", "r") as f:
                os_release = f.read()

        is_debian_ubuntu = "debian" in os_release.lower() or "ubuntu" in os_release.lower()
        if not is_debian_ubuntu:
            return False, "WARP automatic installation is only supported on Debian/Ubuntu host systems."

        # Ensure gnupg and curl are installed on host only if missing
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        if not (shutil.which("gpg") and shutil.which("curl")):
            subprocess.run("apt-get update && apt-get install -y --no-install-recommends gnupg curl", shell=True, env=env, capture_output=True, timeout=120)

        # 1. Download and import Cloudflare GPG key
        gpg_key_cmd = "curl -fsSL https://pkg.cloudflareclient.com/pubkey.gpg | gpg --yes --dearmor --output /usr/share/keyrings/cloudflare-warp-archive-keyring.gpg"
        p = subprocess.run(gpg_key_cmd, shell=True, capture_output=True, text=True, timeout=30)
        if p.returncode != 0:
            return False, f"Failed to import Cloudflare GPG key: {p.stderr or p.stdout}"

        # 2. Add apt repository
        try:
            cp = subprocess.run(["lsb_release", "-cs"], capture_output=True, text=True, timeout=10)
            codename = cp.stdout.strip()
        except Exception:
            codename = ""
        if not codename:
            match = re.search(r'VERSION_CODENAME=(.*)', os_release)
            if match:
                codename = match.group(1).strip().strip('"')
        if not codename or not re.match(r"^[a-z0-9_-]+$", codename):
            codename = "bookworm"  # Safe default fallback
        # Verify Cloudflare apt repo actually publishes codename; fallback to noble/bookworm if 404
        resolved_codename = None
        for candidate_dist in (codename, "noble", "bookworm", "jammy"):
            try:
                req = urllib.request.Request(f"https://pkg.cloudflareclient.com/dists/{candidate_dist}/Release", method="HEAD")
                with urllib.request.urlopen(req, timeout=5) as r:
                    if getattr(r, "status", 200) == 200:
                        resolved_codename = candidate_dist
                        break
            except Exception:
                continue
        codename = resolved_codename or codename

        repo_line = f"deb [signed-by=/usr/share/keyrings/cloudflare-warp-archive-keyring.gpg] https://pkg.cloudflareclient.com/ {codename} main"
        with open("/etc/apt/sources.list.d/cloudflare-warp.list", "w") as f:
            f.write(repo_line + "\n")

        # 3. Update repositories and install cloudflare-warp package (--no-install-recommends avoids unneeded desktop extras)
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        
        subprocess.run("apt-get -o Acquire::Retries=5 update", shell=True, capture_output=True, text=True, timeout=120, env=env)

        p = subprocess.run("apt-get -o Acquire::Retries=5 install -y --no-install-recommends cloudflare-warp", shell=True, capture_output=True, text=True, timeout=540, env=env)
        if p.returncode != 0:
            return False, f"Failed to install cloudflare-warp package: {p.stderr or p.stdout}"

        if not is_warp_installed():
            return False, "cloudflare-warp package was installed but warp-cli was not found in PATH."

        try:
            subprocess.run(["systemctl", "enable", "--now", "warp-svc"], capture_output=True, text=True, timeout=15)
        except Exception:
            pass
        for _ in range(16):
            st_chk = subprocess.run(["warp-cli", "status"], capture_output=True, text=True, timeout=5)
            if st_chk.returncode == 0:
                break
            time.sleep(0.5)

        # 4. Automatically register free account and connect, verifying both steps
        reg_ok, reg_msg = register_warp()
        if not reg_ok:
            return False, f"Cloudflare WARP installed, but registration failed: {reg_msg}"
        conn_ok, conn_msg = connect_warp()
        if not conn_ok:
            return False, f"Cloudflare WARP installed and registered, but connect failed: {conn_msg}"

        return True, "Cloudflare WARP installed, registered, and connected successfully."
    except Exception as e:
        return False, f"Error installing WARP: {str(e)}"

def uninstall_warp() -> tuple[bool, str]:
    """Uninstalls Cloudflare WARP client from host."""
    if not is_warp_installed():
        return True, "WARP is not installed."

    try:
        # Disconnect client first
        subprocess.run(["warp-cli", "disconnect"], capture_output=True, timeout=10)

        # Remove package
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        p = subprocess.run("apt-get remove -y cloudflare-warp", shell=True, capture_output=True, text=True, timeout=120, env=env)
        if p.returncode != 0:
            return False, f"Failed to remove cloudflare-warp package: {p.stderr or p.stdout}"

        # Clean up files
        list_file = Path("/etc/apt/sources.list.d/cloudflare-warp.list")
        if list_file.exists():
            list_file.unlink()

        return True, "Cloudflare WARP uninstalled successfully."
    except Exception as e:
        return False, f"Error uninstalling WARP: {str(e)}"
