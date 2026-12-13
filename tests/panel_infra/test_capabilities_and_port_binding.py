import errno
import logging
import socket
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.infra import capabilities
from backend.routes.inbounds.validation import validate_inbound_port_collision


def test_parse_proc_status_cap_masks():
    sample = (
        "Name:\tpython\n"
        "CapInh:\t0000000000000000\n"
        "CapPrm:\t0000000000001400\n"
        "CapEff:\t0000000000001400\n"
        "CapBnd:\t00000000a80425fb\n"
    )
    masks = capabilities.parse_proc_status_cap_masks(sample)
    assert masks == (0x1400, 0xA80425FB)
    assert capabilities.parse_proc_status_cap_masks("CapPrm:\t0000000000001400\n") is None
    assert capabilities.parse_proc_status_cap_masks("CapPrm:\tbadhex\nCapBnd:\t0\n") is None


def test_has_process_cap_linux(monkeypatch):
    monkeypatch.setattr(capabilities.sys, "platform", "linux")
    monkeypatch.setattr(capabilities.os, "geteuid", lambda: 1000, raising=False)

    monkeypatch.setattr(
        Path,
        "read_text",
        lambda self, **kw: "CapPrm:\t0000000000001400\nCapBnd:\t0000000000001400\n",
    )
    assert capabilities.has_process_cap(capabilities.CAP_NET_BIND_SERVICE) is True
    assert capabilities.has_process_cap(capabilities.CAP_NET_ADMIN) is True

    # Missing from bounding set must evaluate False
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda self, **kw: "CapPrm:\t0000000000001400\nCapBnd:\t0000000000001000\n",
    )
    assert capabilities.has_process_cap(capabilities.CAP_NET_BIND_SERVICE) is False
    assert capabilities.has_process_cap(capabilities.CAP_NET_ADMIN) is True

    # Unprivileged process without caps
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda self, **kw: "CapPrm:\t0000000000000000\nCapBnd:\t00000000a80425fb\n",
    )
    assert capabilities.has_process_cap(capabilities.CAP_NET_BIND_SERVICE) is False


def test_apply_core_capabilities_root_and_non_root(tmp_path, monkeypatch, caplog):
    fake_bin = tmp_path / "sing-box"
    fake_bin.write_bytes(b"ELF")

    monkeypatch.setattr(capabilities.sys, "platform", "linux")
    monkeypatch.setattr(capabilities.shutil, "which", lambda name: "/usr/sbin/setcap" if name == "setcap" else None)

    # 1. Root path runs setcap directly without shell=True
    run_calls = []

    def fake_run(cmd, **kwargs):
        run_calls.append((cmd, kwargs))
        res = MagicMock()
        res.returncode = 0
        res.stdout = ""
        res.stderr = ""
        return res

    monkeypatch.setattr(capabilities.os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(capabilities.subprocess, "run", fake_run)

    assert capabilities.apply_core_capabilities(fake_bin, "sing-box") is True
    assert len(run_calls) == 1
    assert run_calls[0][0] == ["/usr/sbin/setcap", capabilities.CORE_CAPABILITIES, str(fake_bin.resolve())]
    assert "shell" not in run_calls[0][1]

    # 2. Non-root path with CAP_NET_BIND_SERVICE in CapPrm never invokes setcap/sudo
    run_calls.clear()
    monkeypatch.setattr(capabilities.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(capabilities, "has_process_cap", lambda bit=10: True)
    assert capabilities.apply_core_capabilities(fake_bin, "sing-box") is True
    assert run_calls == []

    # 3. Non-root path without any capability or unprivileged port logs warning & returns False
    monkeypatch.setattr(capabilities, "has_process_cap", lambda bit=10: False)
    monkeypatch.setattr(capabilities, "binary_has_net_bind_cap", lambda p: False)
    monkeypatch.setattr(capabilities, "is_unprivileged_port_allowed", lambda port=443: False)
    with caplog.at_level(logging.WARNING):
        assert capabilities.apply_core_capabilities(fake_bin, "sing-box") is False
    assert "lacks CAP_NET_BIND_SERVICE" in caplog.text


def test_clear_ambient_capabilities_invokes_prctl_on_linux_non_root(monkeypatch):
    monkeypatch.setattr(capabilities.sys, "platform", "linux")
    monkeypatch.setattr(capabilities.os, "geteuid", lambda: 1000, raising=False)

    prctl_calls = []

    class FakePrctl:
        def __call__(self, option, arg2, arg3, arg4, arg5):
            prctl_calls.append((option, arg2, arg3, arg4, arg5))
            return 0

    class FakeLibc:
        def __init__(self):
            self.prctl = FakePrctl()

    monkeypatch.setattr(capabilities.ctypes.util, "find_library", lambda name: None)
    monkeypatch.setattr(capabilities.ctypes, "CDLL", lambda name, use_errno=True: FakeLibc())

    assert capabilities.clear_ambient_capabilities() is True
    assert prctl_calls == [(capabilities.PR_CAP_AMBIENT, capabilities.PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0)]

    # Root should skip clearing ambient caps
    prctl_calls.clear()
    monkeypatch.setattr(capabilities.os, "geteuid", lambda: 0, raising=False)
    assert capabilities.clear_ambient_capabilities() is False
    assert prctl_calls == []


def test_validate_inbound_port_collision_distinguishes_permission_denied(monkeypatch):
    import backend.routes.inbounds.validation as val_mod

    monkeypatch.setattr(val_mod, "get_all_inbounds", lambda: [])

    # 1. PermissionError (EACCES) surfaced from sentinel-core native port bind check
    monkeypatch.setattr(
        val_mod,
        "validate_inbound_spec",
        lambda req: {
            "valid": False,
            "error": "Permission denied binding port 443 in OS (root or CAP_NET_BIND_SERVICE capability required).",
        },
    )
    msg_perm = validate_inbound_port_collision(443, "vless", {}, lang="en")
    assert msg_perm is not None
    assert "CAP_NET_BIND_SERVICE" in msg_perm

    # 2. Address already in use (EADDRINUSE) surfaced from sentinel-core native port bind check
    monkeypatch.setattr(
        val_mod,
        "validate_inbound_spec",
        lambda req: {"valid": False, "error": "TCP port 443 is already in use by another process in OS."},
    )
    msg_busy = validate_inbound_port_collision(443, "vless", {}, lang="en")
    assert msg_busy is not None
    assert "already in use" in msg_busy

    # 3. Live Go FFI call detects occupied port in OS without Python socket duplicate
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("0.0.0.0", 0))
    s.listen(1)
    busy_port = s.getsockname()[1]
    monkeypatch.undo()
    monkeypatch.setattr(val_mod, "get_all_inbounds", lambda: [])
    try:
        live_err = validate_inbound_port_collision(busy_port, "vless", {}, lang="en")
        assert live_err is not None and "already in use" in live_err
    finally:
        s.close()


def test_docker_entrypoint_security_and_capability_guards():
    root = Path(__file__).resolve().parent.parent.parent
    raw_entrypoint = (root / "docker-entrypoint.sh").read_bytes()
    assert b"\r\n" not in raw_entrypoint, "docker-entrypoint.sh must use LF line endings"

    entrypoint = (root / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert 'stat -c \'%u\' "$REAL_PY"' in entrypoint
    assert '"$CANON_BIN_DIR"/*' in entrypoint
    assert "hysteria" in entrypoint
    assert "setpriv" in entrypoint
    assert "exec gosu appuser" in entrypoint

    for rel in ("installation/fetch_core.sh", "installation/fetch_proxy_core.sh", "installation/install_on_bare.sh"):
        script_text = (root / rel).read_text(encoding="utf-8")
        assert "cap_net_bind_service" in script_text, f"{rel} should configure cap_net_bind_service"


def test_updater_proxy_engine_manager_apply_caps(tmp_path, monkeypatch):
    from updater.controller import engines

    target = tmp_path / "sing-box"
    target.write_bytes(b"ELF")

    calls = []
    monkeypatch.setattr(engines.platform, "system", lambda: "Linux")
    monkeypatch.setattr(engines.os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(engines.shutil, "which", lambda name: "/usr/sbin/setcap" if name == "setcap" else None)
    monkeypatch.setattr(engines.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)))

    engines.ProxyEngineManager._apply_linux_core_caps(str(target))
    assert len(calls) == 1
    assert calls[0][0] == ["/usr/sbin/setcap", "cap_net_bind_service,cap_net_admin=+ep", str(target.resolve())]

    # Non-root must not invoke setcap
    calls.clear()
    monkeypatch.setattr(engines.os, "geteuid", lambda: 1000, raising=False)
    engines.ProxyEngineManager._apply_linux_core_caps(str(target))
    assert calls == []
