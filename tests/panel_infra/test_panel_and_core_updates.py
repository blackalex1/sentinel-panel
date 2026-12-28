import os
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.infra.version import PANEL_VERSION
from backend.routes.system.settings_routes.update import _detect_installed_core_version, _get_bin_dir

@pytest.fixture
def client():
    return TestClient(app)

def test_panel_update_check(client, monkeypatch):
    # Mock authenticated user
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    
    resp = client.get("/api/system/settings/update/check?force=true")
    assert resp.status_code == 200
    data = resp.json()
    assert "current_version" in data
    assert data["current_version"] == PANEL_VERSION
    assert "latest_version" in data
    assert "has_update" in data

def test_core_update_check(client, monkeypatch):
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    
    resp = client.get("/api/system/settings/update/core/check?force=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "current_version" in data
    assert "latest_version" in data
    assert "releases" in data
    assert isinstance(data["releases"], list)
    assert "has_update" in data

def test_core_update_apply_dry(client, monkeypatch):
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    monkeypatch.setattr("backend.routes.system.settings_routes.update._query_host_agent", lambda payload, timeout=3.0: None)
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update.helpers.download_core_artifact",
        lambda target, bd, **kw: {"success": True, "version": kw.get("version") or "v0.0.15", "msg": "OK"},
    )

    resp = client.post("/api/system/settings/update/core/apply", json={"version": "v0.0.15", "force": True})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["version"] == "v0.0.15"
    assert "успешно" in data["msg"]


def test_core_update_standalone_fallback(client, monkeypatch):
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    monkeypatch.setattr("backend.routes.system.settings_routes.update._query_host_agent", lambda payload, timeout=3.0: None)
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update._standalone_download_core_sync",
        lambda bin_dir, tag, force, channel="stable": {"success": True, "version": tag or "v0.0.15", "msg": f"Sentinel-Core {tag} успешно установлен."},
    )

    resp = client.post("/api/system/settings/update/core/apply", json={"version": "v0.0.15", "force": True})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["version"] == "v0.0.15"
    assert "успешно" in data["msg"]

def test_detect_installed_core_version():
    bin_dir = _get_bin_dir()
    is_inst, ver = _detect_installed_core_version(bin_dir)
    assert isinstance(is_inst, bool)
    assert isinstance(ver, str)

def test_core_update_progress_endpoint(client, monkeypatch):
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    resp = client.get("/api/system/settings/update/core/progress")
    assert resp.status_code == 200
    data = resp.json()
    assert "active" in data
    assert "percent" in data
    assert "stage" in data
    assert "downloaded_bytes" in data
    assert "total_bytes" in data


def test_docker_manager_cleanup_build_artifacts(monkeypatch):
    from updater.panel.docker import DockerManager
    executed_commands = []

    def mock_run_command(cmd, **kwargs):
        executed_commands.append(cmd)
        return None

    monkeypatch.setattr("updater.panel.docker.run_command", mock_run_command)
    mgr = DockerManager(project_dir="/tmp/test")
    mgr.cleanup_build_artifacts()

    assert any(cmd == ["docker", "image", "prune", "-f"] for cmd in executed_commands)
    assert any("builder" in cmd and "prune" in cmd for cmd in executed_commands)




def test_dynamic_panel_version_resolution(tmp_path, monkeypatch):
    from backend.infra.version import _resolve_panel_version

    # 1. Test environment variable priority
    monkeypatch.setenv("PANEL_VERSION", "v2.5.0")
    assert _resolve_panel_version() == "2.5.0"

    # 2. Test VERSION file detection
    monkeypatch.delenv("PANEL_VERSION", raising=False)
    fake_version_file = tmp_path / "VERSION"
    fake_version_file.write_text("3.1.4\n")

    monkeypatch.setattr(
        "backend.infra.version.Path.is_file",
        lambda p: str(p).endswith("VERSION"),
    )
    monkeypatch.setattr(
        "backend.infra.version.Path.read_text",
        lambda p, **kwargs: "3.1.4\n",
    )
    assert _resolve_panel_version() == "3.1.4"


def test_dockerfile_does_not_hardcode_stale_panel_version_env():
    from pathlib import Path
    dockerfile = (Path(__file__).resolve().parent.parent.parent / "Dockerfile").read_text(encoding="utf-8")
    assert 'ARG PANEL_VERSION="0.0.' not in dockerfile
    assert "ENV PANEL_VERSION=" not in dockerfile


def test_semver_sort_and_prerelease_detection():
    from backend.routes.system.settings_routes import update as update_routes

    assert update_routes._is_prerelease_tag("v0.0.26") is False
    assert update_routes._is_prerelease_tag("v0.0.26-beta") is True
    assert update_routes._is_prerelease_tag("0.0.26-rc.1") is True
    assert update_routes._is_prerelease_tag("v0.0.26", prerelease_flag=True) is True

    assert update_routes._is_newer_version("v0.0.26", "v0.0.26-beta") is True
    assert update_routes._is_newer_version("v0.0.26-beta.2", "v0.0.26-beta.1") is True
    assert update_routes._is_newer_version("v0.0.26-beta", "v0.0.25") is True
    assert update_routes._is_newer_version("v0.0.25", "v0.0.26-beta") is False
    assert update_routes._is_newer_version("v0.0.26-beta", "v0.0.26-beta") is False
    assert update_routes._is_newer_version("v0.0.26-beta", "v0.0.26") is False


def test_update_channel_endpoint_and_filtering(client, monkeypatch):
    from backend.routes.system.settings_routes import update as update_routes

    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    store = {"update_channel": "stable"}
    monkeypatch.setattr(
        "backend.database.crud.settings.get_setting",
        lambda key, default="": store.get(key, default),
    )
    monkeypatch.setattr(
        "backend.database.crud.settings.set_setting",
        lambda key, value: store.__setitem__(key, value),
    )

    update_routes._invalidate_update_caches()

    # Default channel is stable
    r_get = client.get("/api/system/settings/update/channel")
    assert r_get.status_code == 200
    assert r_get.json()["channel"] == "stable"

    # Reject unknown channel
    r_bad = client.post("/api/system/settings/update/channel", json={"channel": "nightly"})
    assert r_bad.status_code == 400

    # Mock Go artifact bridge release check cleanly across both panel and core
    def fake_check_release(target, **kw):
        ch = kw.get("channel", "stable")
        curr = kw.get("current_version", "")
        loaded = kw.get("loaded_version", "")
        if target == "sentinel-panel":
            if ch == "beta":
                return {
                    "success": True, "channel": "beta", "current_version": curr or "0.0.25",
                    "latest_version": "0.0.26-beta", "is_prerelease": True, "has_update": True, "releases": [],
                }
            return {
                "success": True, "channel": "stable", "current_version": curr or "0.0.25",
                "latest_version": "0.0.25", "is_prerelease": False, "has_update": False, "releases": [],
            }
        # sentinel-core
        beta_rel = {"tag": "v0.0.26-beta", "name": "Beta Core", "prerelease": True, "is_prerelease": True}
        stable_rel = {"tag": "v0.0.25", "name": "Stable Core", "prerelease": False, "is_prerelease": False}
        latest_ver = "v0.0.26-beta" if ch == "beta" else "v0.0.25"
        has_upd = update_routes._is_newer_version(latest_ver, curr) or (str(curr).strip().lower() == "dev")
        restart_req = update_routes._is_restart_required(True, curr, loaded or None)
        return {
            "success": True,
            "channel": ch,
            "is_installed": True,
            "current_version": curr,
            "latest_version": latest_ver,
            "latest_is_prerelease": ch == "beta",
            "has_update": has_upd,
            "loaded_version": loaded or None,
            "restart_required": restart_req,
            "releases": [beta_rel, stable_rel] if ch == "beta" else [stable_rel],
        }

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.check_release_update", fake_check_release)
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.PANEL_VERSION", "0.0.25")
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.detect_installed_core_version", lambda bd: (True, "v0.0.25"))
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.get_loaded_core_version_safe", lambda: "0.0.25")

    panel_stable = client.get("/api/system/settings/update/check?force=true").json()
    assert panel_stable["channel"] == "stable"
    assert panel_stable["has_update"] is False
    assert panel_stable["latest_version"] == "0.0.25"

    core_stable = client.get("/api/system/settings/update/core/check?force=true").json()
    assert core_stable["channel"] == "stable"
    assert core_stable["has_update"] is False
    assert core_stable["latest_version"] == "v0.0.25"
    assert [r["tag"] for r in core_stable["releases"]] == ["v0.0.25"]

    r_set = client.post("/api/system/settings/update/channel", json={"channel": "beta"})
    assert r_set.status_code == 200
    assert r_set.json()["channel"] == "beta"
    assert store["update_channel"] == "beta"

    panel_beta = client.get("/api/system/settings/update/check").json()
    assert panel_beta["channel"] == "beta"
    assert panel_beta["has_update"] is True
    assert panel_beta["latest_version"] == "0.0.26-beta"
    assert panel_beta["is_prerelease"] is True

    core_beta = client.get("/api/system/settings/update/core/check").json()
    assert core_beta["channel"] == "beta"
    assert core_beta["has_update"] is True
    assert core_beta["latest_version"] == "v0.0.26-beta"
    assert core_beta["latest_is_prerelease"] is True
    assert [r["tag"] for r in core_beta["releases"]] == ["v0.0.26-beta", "v0.0.25"]

    client.post("/api/system/settings/update/channel", json={"channel": "stable"})
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.detect_installed_core_version", lambda bd: (True, "v0.0.26-beta"))
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.get_loaded_core_version_safe", lambda: "0.0.26-beta")
    core_after_beta = client.get("/api/system/settings/update/core/check?force=true").json()
    assert core_after_beta["has_update"] is False
    assert core_after_beta["restart_required"] is False
    assert [r["tag"] for r in core_after_beta["releases"]] == ["v0.0.25"]

    client.post("/api/system/settings/update/channel", json={"channel": "beta"})
    core_beta_installed = client.get("/api/system/settings/update/core/check?force=true").json()
    assert core_beta_installed["has_update"] is False
    assert [r["tag"] for r in core_beta_installed["releases"]] == ["v0.0.26-beta", "v0.0.25"]

    client.post("/api/system/settings/update/channel", json={"channel": "stable"})
    assert update_routes._is_newer_version("v0.0.29", "v0.0.30-dev") is False
    assert update_routes._is_newer_version("v0.0.30", "v0.0.30-dev") is True
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.detect_installed_core_version", lambda bd: (True, "v0.0.30-dev"))
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.get_loaded_core_version_safe", lambda: "v0.0.30-dev")
    core_newer_dev = client.get("/api/system/settings/update/core/check?force=true").json()
    assert core_newer_dev["has_update"] is False

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.detect_installed_core_version", lambda bd: (True, "dev"))
    core_bare_dev = client.get("/api/system/settings/update/core/check?force=true").json()
    assert core_bare_dev["has_update"] is True


def test_core_restart_required_detection_and_restart_endpoint(client, monkeypatch):
    from backend.routes.system.settings_routes import update as update_routes

    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    update_routes._invalidate_update_caches()
    monkeypatch.setattr("backend.database.crud.settings.get_setting", lambda k, d="": "stable")
    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.detect_installed_core_version", lambda bd: (True, "v0.0.26-beta"))

    def fake_check(target, **kw):
        loaded = kw.get("loaded_version") or None
        curr = kw.get("current_version", "v0.0.26-beta")
        return {
            "success": True,
            "channel": "stable",
            "is_installed": True,
            "current_version": curr,
            "latest_version": "v0.0.25",
            "has_update": False,
            "loaded_version": loaded,
            "restart_required": update_routes._is_restart_required(True, curr, loaded),
            "releases": [{"tag": "v0.0.25", "prerelease": False}],
        }

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.check_release_update", fake_check)

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.get_loaded_core_version_safe", lambda: "0.0.25")
    resp = client.get("/api/system/settings/update/core/check?force=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["loaded_version"] == "0.0.25"
    assert data["restart_required"] is True

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.get_loaded_core_version_safe", lambda: None)
    resp_none = client.get("/api/system/settings/update/core/check")
    assert resp_none.json()["restart_required"] is False

    calls = []
    monkeypatch.setattr("backend.infra.runtime.schedule_panel_restart", lambda delay_seconds=1.0, reason="": calls.append((delay_seconds, reason)) or True)
    r_restart = client.post("/api/system/settings/panel/restart")
    assert r_restart.status_code == 200
    assert r_restart.json()["restarting"] is True
    assert len(calls) == 1


def test_core_apply_respects_channel_triggers_restart_and_stale_hostagent_fallback(client, monkeypatch):
    from backend.routes.system.settings_routes import update as update_routes

    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    store = {"update_channel": "stable"}
    monkeypatch.setattr("backend.database.crud.settings.get_setting", lambda k, d="": store.get(k, d))

    downloaded = []

    def fake_dl(target, bd, **kw):
        ver = kw.get("version") or ("v0.0.26-beta" if kw.get("channel") == "beta" else "v0.0.25")
        downloaded.append((ver, kw.get("channel")))
        return {"success": True, "version": ver, "msg": f"Sentinel-Core {ver} installed"}

    monkeypatch.setattr("backend.routes.system.settings_routes.update.helpers.download_core_artifact", fake_dl)

    restart_calls = []
    monkeypatch.setattr("backend.infra.runtime.schedule_panel_restart", lambda delay_seconds=1.2, reason="": restart_calls.append(reason) or True)
    monkeypatch.setattr("backend.routes.system.settings_routes.update.core_routes.get_loaded_core_version_safe", lambda: "0.0.24")

    r1 = client.post("/api/system/settings/update/core/apply", json={"version": "", "force": False})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["success"] is True
    assert downloaded[-1][0] == "v0.0.25"
    assert d1["restarting"] is True
    assert d1["restart_required"] is True
    assert len(restart_calls) == 1

    host_agent_calls = []
    monkeypatch.setattr(
        update_routes,
        "_query_host_agent",
        lambda payload, timeout=3.0: (host_agent_calls.append(payload) or {"success": True, "version": "v0.0.25", "msg": "old agent"}),
    )
    monkeypatch.setattr(update_routes, "_detect_installed_core_version", lambda bin_dir: (True, "v0.0.25"))

    r2 = client.post("/api/system/settings/update/core/apply", json={"version": "v0.0.26-beta", "force": True, "channel": "beta"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["success"] is True
    assert len(host_agent_calls) == 1
    assert host_agent_calls[0]["channel"] == "beta"
    assert downloaded[-1][0] == "v0.0.26-beta"


def test_atomic_staging_and_sha256_verification(tmp_path, monkeypatch):
    import hashlib
    import platform as _plat
    from updater.core.sentinel_core import SentinelCoreManager
    from backend.routes.system.settings_routes import update as update_routes

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    system = _plat.system().lower()
    machine = _plat.machine().lower()
    os_name = "windows" if "windows" in system else ("darwin" if "darwin" in system else "linux")
    arch = "arm64" if ("arm64" in machine or "aarch64" in machine) else ("armv7" if "arm" in machine else "amd64")
    lib_ext = ".dll" if os_name == "windows" else (".dylib" if "darwin" in system else ".so")
    exe_ext = ".exe" if os_name == "windows" else ""

    target_lib = bin_dir / f"libsentinel-core{lib_ext}"
    target_lib.write_bytes(b"ORIGINAL_WORKING_CORE")

    lib_asset = f"libsentinel-core-{os_name}-{arch}{lib_ext}"
    cli_asset = f"sentinel-core-{os_name}-{arch}{exe_ext}"
    new_lib_bytes = b"NEW_CORE_V0_0_26_BETA_BINARY"
    new_cli_bytes = b"NEW_CLI_BINARY"
    good_sha = hashlib.sha256(new_lib_bytes).hexdigest()
    cli_sha = hashlib.sha256(new_cli_bytes).hexdigest()

    mgr = SentinelCoreManager(bin_dir=str(bin_dir), auto_mode=True, force=True)

    def fake_dl_bad(asset_url, dest_path, **kw):
        with open(dest_path, "wb") as f:
            f.write(b"CORRUPTED_BYTES" if lib_asset in asset_url else new_cli_bytes)
        return True

    monkeypatch.setattr(mgr.downloader, "download_file_with_mirrors", fake_dl_bad)
    monkeypatch.setattr(
        mgr,
        "_fetch_release_metadata",
        lambda tag: (
            {lib_asset: good_sha, cli_asset: cli_sha},
            {lib_asset: len(new_lib_bytes), cli_asset: len(new_cli_bytes)},
        ),
    )

    assert mgr.download_core("v0.0.26-beta") is False
    assert target_lib.read_bytes() == b"ORIGINAL_WORKING_CORE"

    def fake_dl_good(asset_url, dest_path, **kw):
        with open(dest_path, "wb") as f:
            f.write(new_lib_bytes if lib_asset in asset_url else new_cli_bytes)
        return True

    monkeypatch.setattr(mgr.downloader, "download_file_with_mirrors", fake_dl_good)
    assert mgr.download_core("v0.0.26-beta") is True
    assert target_lib.read_bytes() == new_lib_bytes
    assert (bin_dir / f"sentinel-core{lib_ext}").exists()
    assert (bin_dir / f"sentinel-core{exe_ext}").read_bytes() == new_cli_bytes

    # Bridge delegation returns structured result cleanly
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update.helpers.download_core_artifact",
        lambda target, bd, **kw: {"success": False, "error": "SHA-256 mismatch"},
    )
    res_bad = update_routes._standalone_download_core_sync(str(bin_dir), "v0.0.26-beta", force=True, channel="beta")
    assert res_bad["success"] is False
    assert "SHA-256" in res_bad["error"]


def test_runtime_restart_skips_under_pytest_and_ffi_tracks_loaded_version(monkeypatch):
    import sys as _sys
    from backend.infra import runtime as rt
    from backend.sentinel_core_bridge import ffi

    # Never terminates pytest
    assert rt.schedule_panel_restart(delay_seconds=0.1, reason="test") is False

    monkeypatch.setattr(_sys, "orig_argv", ["python3", "-m", "backend.main", "--port", "8443"], raising=False)
    assert rt.build_exec_argv() == [_sys.executable, "-m", "backend.main", "--port", "8443"]

    class DummyCFunc:
        def __call__(self):
            return b"0.0.26-beta"

    class DummyLib:
        SentinelGetEngineVersion = DummyCFunc()

    prev_lib = ffi._SENTINEL_LIB
    prev_tried = ffi._SENTINEL_LIB_TRIED
    prev_ver = ffi._SENTINEL_LOADED_VERSION
    prev_path = ffi._SENTINEL_LIB_PATH
    try:
        ffi.set_sentinel_lib(DummyLib(), lib_path="/opt/sentinel-panel/bin/libsentinel-core.so")
        assert ffi.get_loaded_core_version() == "v0.0.26-beta"
        assert ffi.get_loaded_core_path() == "/opt/sentinel-panel/bin/libsentinel-core.so"
    finally:
        ffi._SENTINEL_LIB = prev_lib
        ffi._SENTINEL_LIB_TRIED = prev_tried
        ffi._SENTINEL_LOADED_VERSION = prev_ver
        ffi._SENTINEL_LIB_PATH = prev_path


def test_git_manager_forces_fetch_and_ignores_filemode(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import updater.core.git as git_mod

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(git_mod.shutil, "which", lambda name: "/usr/bin/git" if name == "git" else None)

    recorded_cmds = []
    rev_parse_calls = {"head": 0}

    def fake_run_command(cmd, cwd=None, env=None, capture=False, check=False, timeout=None):
        recorded_cmds.append(list(cmd))
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return SimpleNamespace(returncode=0, stdout=" M update.sh\n", stderr="")
        if cmd[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return SimpleNamespace(returncode=0, stdout="main\n", stderr="")
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            rev_parse_calls["head"] += 1
            sha = "1111111\n" if rev_parse_calls["head"] == 1 else "2222222\n"
            return SimpleNamespace(returncode=0, stdout=sha, stderr="")
        if "fetch" in cmd:
            if "--tags" in cmd:
                return SimpleNamespace(returncode=1, stdout="", stderr=" ! [rejected] v0.0.1 -> v0.0.1 (would clobber existing tag)")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[:4] == ["git", "-c", "safe.directory=*", "describe"]:
            return SimpleNamespace(returncode=0, stdout="v0.0.27\n", stderr="")
        if cmd[:3] == ["git", "stash", "pop"]:
            return SimpleNamespace(returncode=1, stdout="", stderr="CONFLICT (content): Merge conflict in update.sh")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(git_mod, "run_command", fake_run_command)

    mgr = git_mod.GitManager(str(tmp_path))
    assert git_mod.OFFICIAL_REPO_URL in mgr._get_candidate_remotes()

    ok = mgr.update_codebase(silent_if_uptodate=True)
    assert ok is True
    assert ["git", "config", "core.filemode", "false"] in recorded_cmds
    assert any("--tags" in c and "--force" in c for c in recorded_cmds if "fetch" in c)
    assert any("fetch" in c and "--force" in c and "--tags" not in c for c in recorded_cmds)
    assert ["git", "reset", "--hard", "FETCH_HEAD"] in recorded_cmds
    assert ["git", "reset", "--hard", "HEAD"] in recorded_cmds
    assert (tmp_path / "VERSION").read_text(encoding="utf-8").strip() == "0.0.27"


def test_update_dom_select_id_does_not_collide_with_xray():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(base_dir, "frontend", "themes", "default", "components", "xray.html"), "r", encoding="utf-8") as f:
        xray_html = f.read()
    with open(os.path.join(base_dir, "frontend", "themes", "default", "components", "settings", "update.html"), "r", encoding="utf-8") as f:
        update_html = f.read()
    with open(os.path.join(base_dir, "frontend", "js", "modules", "settings", "update.js"), "r", encoding="utf-8") as f:
        update_js = f.read()

    assert 'id="core-version-select"' in xray_html
    assert 'id="core-version-select"' not in update_html
    assert 'id="sentinel-core-version-select"' in update_html
    assert '"sentinel-core-version-select"' in update_js
    assert '"core-version-select"' not in update_js


def test_resolve_panel_core_channel_from_version_file(tmp_path):
    from updater.core.sentinel_core import resolve_panel_core_channel

    (tmp_path / "VERSION").write_text("0.0.12-beta\n", encoding="utf-8")
    assert resolve_panel_core_channel(str(tmp_path)) == "beta"

    (tmp_path / "VERSION").write_text("0.0.12\n", encoding="utf-8")
    assert resolve_panel_core_channel(str(tmp_path)) == "stable"


def test_updater_sentinel_core_semver_sorting_and_beta_selection(monkeypatch, tmp_path):
    from updater.core.downloader import Downloader
    from updater.core.sentinel_core import SentinelCoreManager

    unsorted_releases = [
        {"tag_name": "v0.0.29", "prerelease": False, "draft": False},
        {"tag_name": "v0.0.30-beta.2", "prerelease": True, "draft": False},
        {"tag_name": "v0.0.30-beta.10", "prerelease": True, "draft": False},
        {"tag_name": "v0.0.28", "prerelease": False, "draft": False},
    ]
    monkeypatch.setattr(Downloader, "fetch_github_api", lambda self, url, timeout=5.0: unsorted_releases)

    mgr = SentinelCoreManager(bin_dir=str(tmp_path), auto_mode=True, force=False)
    stable_ver, pre_ver, latest_any = mgr.fetch_releases()
    assert stable_ver == "v0.0.29"
    assert pre_ver == "v0.0.30-beta.10"
    assert latest_any == "v0.0.30-beta.10"

    monkeypatch.setattr(mgr, "get_installed_version", lambda: (True, "v0.0.29"))
    assert mgr.select_version(channel="beta") == "v0.0.30-beta.10"

    monkeypatch.setattr(mgr, "get_installed_version", lambda: (True, "v0.0.30-beta.10"))
    assert mgr.select_version(channel="beta") is None


def test_panel_update_lock_prevents_concurrent_runs(tmp_path, monkeypatch):
    import subprocess
    import sys
    from updater.panel.lock import PanelUpdateLock, is_panel_update_active

    lock_path = tmp_path / "panel_update.lock"
    monkeypatch.setenv("SENTINEL_UPDATE_LOCK_PATH", str(lock_path))
    monkeypatch.delenv("_SENTINEL_UPDATE_LOCKED", raising=False)
    monkeypatch.delenv("_SENTINEL_UPDATE_LOCK_FD", raising=False)

    assert is_panel_update_active() is False

    child_code = (
        "import sys; "
        "from updater.panel.lock import PanelUpdateLock; "
        "lk = PanelUpdateLock(); "
        "ok = lk.acquire(inherit_env=False); "
        "print('ACQUIRED' if ok else 'BUSY', flush=True); "
        "sys.stdin.readline(); "
        "lk.release()"
    )
    panel_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    proc = subprocess.Popen(
        [sys.executable, "-c", child_code],
        cwd=panel_dir,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        status_line = proc.stdout.readline().strip()
        assert status_line == "ACQUIRED"
        assert is_panel_update_active() is True
        competing = PanelUpdateLock()
        assert competing.acquire(inherit_env=False) is False
    finally:
        if proc.stdin:
            proc.stdin.write("\n")
            proc.stdin.flush()
        proc.wait(timeout=10)

    assert is_panel_update_active() is False

    # Same-process lock + simulated exec inheritance succeeds cleanly
    local_lock = PanelUpdateLock()
    assert local_lock.acquire(inherit_env=False) is True
    try:
        inherited_lock = PanelUpdateLock()
        assert inherited_lock.acquire(inherit_env=True) is True
    finally:
        local_lock.release()
    assert is_panel_update_active() is False


def test_panel_update_status_and_already_running_apply(client, monkeypatch):
    monkeypatch.setattr("backend.routes.system.settings_routes.update.check_auth", lambda req: True)
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update._check_github_release",
        lambda force=False, channel=None: {"success": True, "current_version": "0.0.14", "latest_version": "0.0.15", "has_update": True},
    )

    def mock_agent(payload, timeout=3.0):
        act = payload.get("action")
        if act == "get_panel_update_status":
            return {"success": True, "active": True}
        if act == "trigger_panel_update":
            return {"success": True, "already_running": True, "active": True, "msg": "busy"}
        return None

    monkeypatch.setattr("backend.routes.system.settings_routes.update._query_host_agent", mock_agent)

    popen_calls = []
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update.panel_routes.subprocess.Popen",
        lambda *a, **kw: popen_calls.append(a),
    )

    res_check = client.get("/api/system/settings/update/check?force=true")
    assert res_check.status_code == 200
    assert res_check.json()["update_in_progress"] is True

    res_status = client.get("/api/system/settings/update/status")
    assert res_status.status_code == 200
    assert res_status.json() == {"success": True, "active": True}

    res_apply = client.post("/api/system/settings/update/apply")
    assert res_apply.status_code == 200
    body = res_apply.json()
    assert body["success"] is True
    assert body["already_running"] is True
    assert popen_calls == []


def test_docker_compose_db_healthcheck_and_db_recovery(monkeypatch):
    from types import SimpleNamespace
    from updater.panel.docker import DockerManager

    panel_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(panel_dir, "docker-compose.yml"), "r", encoding="utf-8") as f:
        compose_txt = f.read()

    assert "pg_isready" in compose_txt
    assert "condition: service_healthy" in compose_txt
    assert "SENTINEL_REQUIRE_POSTGRES=1" in compose_txt

    ran_cmds = []

    def fake_sub_run(cmd, **kwargs):
        if cmd[:2] == ["docker", "inspect"]:
            return SimpleNamespace(returncode=0, stdout="false\n", stderr="")
        if "pg_isready" in cmd:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("updater.panel.docker.subprocess.run", fake_sub_run)
    monkeypatch.setattr("updater.panel.docker.run_command", lambda cmd, **kw: ran_cmds.append(cmd))

    mgr = DockerManager(project_dir="/tmp/test")
    mgr._ensure_db_service_running(["docker", "compose"])
    assert ["docker", "compose", "up", "-d", "db"] in ran_cmds
