import os
import sys
import time
import tempfile
import urllib.parse
from contextlib import ExitStack, contextmanager
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# 1. Setup Temporary Test Environment before importing backend code
temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
temp_path = Path(temp_dir.name)

# Patch configuration paths in sys.modules/backend.config
worker_id = os.environ.get("PYTEST_XDIST_WORKER", "master")
import backend.config
backend.config.DB_PATH = temp_path / f"test_panel_{worker_id}.db"
backend.config.XRAY_CONFIG_PATH = temp_path / f"config_{worker_id}.json"
backend.config.XRAY_LOG_PATH = temp_path / f"xray_{worker_id}.log"
backend.config.SINGBOX_CONFIG_PATH = temp_path / f"singbox_{worker_id}.json"
backend.config.SINGBOX_LOG_PATH = temp_path / f"singbox_{worker_id}.log"
backend.config.HYSTERIA_LOG_PATH = temp_path / f"hysteria_{worker_id}.log"
backend.config.ENV_FILE = temp_path / f".env_{worker_id}"
backend.config.settings.DATABASE_URL = f"sqlite:///{backend.config.DB_PATH}"

# Set test configuration settings
backend.config.settings.PANEL_PORT = 12345
backend.config.settings.PANEL_SECRET_PATH = "ui_test_secret"
backend.config.settings.API_TOKEN = "test_bearer_token"
backend.config.settings.ADMIN_USERNAME = "test_admin"
backend.config.settings.ADMIN_PASSWORD = "test_password"
backend.config.settings.LOGIN_FAIL_DELAY = 0.0

import backend.database.crud.auth
backend.database.crud.auth.PBKDF2_ITERATIONS = 1000


# --- Автоконфигурация тестовой базы данных PostgreSQL / SQLite ---
test_admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
test_app_url = os.getenv("TEST_DATABASE_URL")

if worker_id != "master":
    if test_app_url and not test_app_url.startswith("sqlite"):
        test_app_url = f"{test_app_url}_{worker_id}"
    if test_admin_url and not test_admin_url.startswith("sqlite"):
        test_admin_url = f"{test_admin_url}_{worker_id}"

def ensure_postgres_db_exists(admin_url: str):
    """Проверяет существование тестовой БД PostgreSQL и создает её при необходимости (IF NOT EXISTS)"""
    if not admin_url or not admin_url.startswith("postgresql"):
        return
        
    from sqlalchemy import create_engine, text
    from backend.database.connection import normalize_database_url
    admin_url = normalize_database_url(admin_url)
    parsed = urllib.parse.urlparse(admin_url)
    db_name = parsed.path.lstrip("/")
    
    # Подключаемся к системной БД postgres для выполнения DDL-команды создания базы
    postgres_parsed = parsed._replace(path="/postgres")
    postgres_url = normalize_database_url(urllib.parse.urlunparse(postgres_parsed))
    
    # Используем AUTOCOMMIT для выполнения CREATE DATABASE вне транзакции
    temp_engine = create_engine(postgres_url, isolation_level="AUTOCOMMIT")
    try:
        with temp_engine.connect() as conn:
            res = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :dbname"),
                {"dbname": db_name}
            ).fetchone()
            if not res:
                conn.execute(text(f'CREATE DATABASE "{db_name}"'))
                print(f"Created test database: {db_name}")
    except Exception as e:
        print(f"Warning: Failed to verify/create database {db_name}: {e}")
    finally:
        temp_engine.dispose()

    # Даем приложению (DML пользователю) права в тестовой базе
    try:
        app_user = "sentinel_app"
        if test_app_url:
            parsed_app = urllib.parse.urlparse(test_app_url)
            if parsed_app.username:
                app_user = parsed_app.username
                
        grant_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
        with grant_engine.connect() as conn:
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {app_user}"))
            conn.execute(text(f"GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {app_user}"))
            conn.execute(text(f"GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {app_user}"))
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON TABLES TO {app_user}"))
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON SEQUENCES TO {app_user}"))
            print(f"Granted database privileges to {app_user} in {db_name}")
    except Exception as e:
        print(f"Warning: Failed to grant database privileges in {db_name}: {e}")
    finally:
        if 'grant_engine' in locals():
            grant_engine.dispose()

if not test_app_url:
    # По умолчанию для тестов всегда используем SQLite, чтобы не требовать запущенного PostgreSQL.
    # Если разработчик явно хочет протестировать на PostgreSQL, он может задать TEST_DATABASE_URL.
    test_app_url = f"sqlite:///{backend.config.DB_PATH}"
    test_admin_url = f"sqlite:///{backend.config.DB_PATH}"

# Записываем тестовые URL подключения в настройки
backend.config.settings.DATABASE_URL = test_app_url
backend.config.settings.DATABASE_ADMIN_URL = test_admin_url

if test_admin_url.startswith("postgresql"):
    ensure_postgres_db_exists(test_admin_url)

# --- Удаление старых таблиц для чистоты тестов (клин-слейт) ---
if test_admin_url:
    from sqlalchemy import create_engine
    from backend.models import Base
    
    admin_conn_url = test_admin_url
    if admin_conn_url.startswith("postgres://"):
        admin_conn_url = admin_conn_url.replace("postgres://", "postgresql://", 1)
        
    connect_args = {}
    if admin_conn_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        
    temp_admin_engine = create_engine(admin_conn_url, connect_args=connect_args)
    try:
        Base.metadata.drop_all(temp_admin_engine)
        print("Dropped all tables in test database.")
    except Exception as e:
        print(f"Warning: Failed to clean up tables: {e}")
    finally:
        temp_admin_engine.dispose()

class CrossProcessCoreLock:
    def __init__(self):
        self.lock_path = os.path.join(tempfile.gettempdir(), "sentinel_real_core_test.lck")
        self.f = None

    def acquire(self):
        self.f = open(self.lock_path, "a+b")
        if sys.platform == "win32":
            import msvcrt
            start = time.time()
            while True:
                try:
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except (OSError, IOError, PermissionError):
                    time.sleep(0.05)
                    if time.time() - start > 120:
                        raise TimeoutError("Timed out acquiring CrossProcessCoreLock")
        else:
            import fcntl
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)

    def release(self):
        if self.f:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                self.f.close()
            except Exception:
                pass
            self.f = None


def _is_core_ops_test(request) -> bool:
    for marker in request.node.iter_markers("xdist_group"):
        name = marker.args[0] if marker.args else marker.kwargs.get("name", "default")
        if name == "core_ops":
            return True
    return False


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """
    Ensure pytest-xdist `--dist=loadgroup` honors `xdist_group` marks on pytest 9+.

    pytest 9 computes `item.nodeid` from `item._id` (`NodeId`) rather than `_nodeid`,
    so pytest-xdist 3.8's `WorkerInteractor` (`item._nodeid = ...`) leaves `item.nodeid`
    unchanged and `LoadGroupScheduling` scatters `core_ops` tests across workers.
    """
    if not getattr(config.option, "loadgroup", False):
        return
    try:
        from _pytest.nodes import coerce_node_id
    except ImportError:
        return
    for item in items:
        if not hasattr(item, "_id"):
            continue
        gnames = sorted(
            {
                str(mark.args[0] if mark.args else mark.kwargs.get("name", "default"))
                for mark in item.iter_markers("xdist_group")
            }
        )
        if not gnames:
            continue
        suffix = f"@{'_'.join(gnames)}"
        if not item.nodeid.endswith(suffix):
            item._id = coerce_node_id(f"{item.nodeid}{suffix}")


@pytest.fixture(scope="function", autouse=True)
def cleanup_real_core_processes(request):
    """
    Autouse fixture: serialize real proxy core tests and clean up processes afterwards.

    With `--dist=loadgroup` in pytest.ini, all tests marked `xdist_group("core_ops")`
    execute sequentially inside a single worker. `CrossProcessCoreLock` acts as an OS-level
    fallback mutex for `core_ops` tests if xdist is invoked with another `--dist` mode
    (while non-core tests never take the lock and remain fully parallel).
    """
    is_core = _is_core_ops_test(request)
    lock = CrossProcessCoreLock() if is_core else None
    if lock is not None:
        lock.acquire()
    try:
        yield
    finally:
        if is_core:
            import logging as _logging
            _logging.disable(_logging.CRITICAL)
            try:
                from backend.cores.xray import stop_xray
                stop_xray()
            except Exception:
                pass
            try:
                from backend.cores.singbox import stop_singbox
                stop_singbox()
            except Exception:
                pass
            try:
                from backend.cores.hysteria import stop_hysteria
                stop_hysteria()
            except Exception:
                pass
            _logging.disable(_logging.NOTSET)
        if lock is not None:
            lock.release()

# 2.5 Mock Host Client
import backend.infra.host_client
mock_opt_state = {"optimized": False}
def mock_send_command(action: str, params: dict = None, timeout: float = 3.0) -> dict:
    if action == "get_bbr_status":
        return {"success": True, "bbr_enabled": True}
    elif action == "enable_bbr":
        return {"success": True, "msg": "BBR enabled successfully"}
    elif action == "get_optimization_status":
        return {"success": True, "optimized": mock_opt_state["optimized"]}
    elif action == "apply_optimizations":
        mock_opt_state["optimized"] = True
        return {"success": True, "msg": "[Mock] Network optimized."}
    elif action == "get_system_stats":
        return {
            "success": True,
            "cpu": 12.5,
            "mem": {"current": 1000000000, "total": 4000000000},
            "swap": {"current": 500000000, "total": 2000000000, "percent": 25.0},
            "uptime": 7200,
            "netIO": {"up": 500000, "down": 1500000}
        }
    return backend.infra.host_client.host_client._mock_response(action, params)


backend.infra.host_client.host_client.send_command = mock_send_command

# Initialize the test database once
from backend.database import init_db, set_setting
init_db()
set_setting("telegram_bot_token", "123456:ABC-DEF1234ghIkl-zyx")
set_setting("telegram_admin_ids", "55555,66666")

@pytest.fixture(scope="function", autouse=True)
def clear_login_attempts():
    """Clear login rate-limiting attempts before each test."""
    try:
        from backend.routes.auth.login import LOGIN_ATTEMPTS
        LOGIN_ATTEMPTS.clear()
    except Exception:
        try:
            from backend.routes.auth import LOGIN_ATTEMPTS
            LOGIN_ATTEMPTS.clear()
        except Exception:
            pass


@pytest.fixture(scope="function")
def client(isolated_db):
    """FastAPI TestClient fixture backed by the test's isolated database."""
    from backend.main import app
    return TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def cleanup_db_connections():
    yield
    from backend.database import engine
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def reset_port_allocator():
    """
    Reset the shared port-counter file once per pytest session.

    In xdist parallel mode this session fixture runs once per *worker process*.
    If every worker reset the counter we'd get a race: a late-starting worker
    resets to 49000 while an early worker has already allocated and is using
    those ports, causing the next get_free_port() call to return a port that
    is already bound by xray.

    Fix: only the first worker (gw0) or sequential-mode master resets.
    """
    _worker_id = os.environ.get("PYTEST_XDIST_WORKER", "master")
    if _worker_id in ("master", "gw0"):
        try:
            from tests.core_verifier import reset_port_counter
            reset_port_counter()
        except Exception:
            pass  # Non-fatal: allocator will self-heal on first get_free_port() call
    yield



@pytest.fixture(scope="session", autouse=True)
def mock_restart_services_background():
    """
    Globally neutralize restart_services_background and _do_restart across all workers.

    Modules that use `from backend.infra.service_restart import restart_services_background`
    at import time bind the original function before session fixtures execute; patching both
    _do_restart and already-imported route bindings prevents daemon timer threads from firing
    StopCore/taskkill across xdist workers.
    """
    import unittest.mock as mock
    import backend.infra.service_restart as _restart_mod

    bound_callers = (
        "backend.routes.inbounds.crud",
        "backend.routes.routing.rules",
        "backend.routes.clients.crud",
        "backend.routes.routing.outbounds",
        "backend.routes.security.bans",
        "backend.routes.security.management",
        "backend.scheduler_jobs.limits",
    )
    with ExitStack() as stack:
        stack.enter_context(mock.patch.object(_restart_mod, "restart_services_background", return_value=None))
        stack.enter_context(mock.patch.object(_restart_mod, "_do_restart", return_value=None))
        for mod_name in bound_callers:
            mod = sys.modules.get(mod_name)
            if mod is not None and hasattr(mod, "restart_services_background"):
                stack.enter_context(mock.patch.object(mod, "restart_services_background", return_value=None))
        yield
        if _restart_mod._pending_timer is not None:
            _restart_mod._pending_timer.cancel()
            _restart_mod._pending_timer = None


@pytest.fixture(scope="function", autouse=True)
def isolate_non_core_tests_from_daemons(request, monkeypatch):
    """
    Prevent non-core_ops tests from spawning or killing real OS proxy core daemons.

    API routes (e.g. /api/settings/update, /api/inbounds/*, /api/system/backup/upload)
    synchronously call restart_xray/singbox/hysteria -> StopCore(), which issues
    OS-wide process kills (taskkill / pkill) when no child is tracked. Stubbing
    lifecycle calls for tests outside xdist_group("core_ops") keeps parallel xdist
    workers completely isolated from core_ops binary tests.
    """
    if _is_core_ops_test(request):
        return

    noop_true = lambda *args, **kwargs: True
    core_lifecycle_targets = (
        ("backend.main", ("start_xray", "stop_xray", "start_singbox", "stop_singbox", "start_hysteria", "stop_hysteria")),
        ("backend.cores.xray", ("start_xray", "stop_xray", "restart_xray")),
        ("backend.cores.xray.service", ("start_xray", "stop_xray", "restart_xray")),
        ("backend.cores.singbox", ("start_singbox", "stop_singbox", "restart_singbox")),
        ("backend.cores.singbox.service", ("start_singbox", "stop_singbox", "restart_singbox")),
        ("backend.cores.hysteria", ("start_hysteria", "stop_hysteria", "restart_hysteria")),
        ("backend.cores.hysteria.service", ("start_hysteria", "stop_hysteria", "restart_hysteria")),
        ("backend.infra.runtime", ("start_xray", "stop_xray", "restart_xray", "start_singbox", "stop_singbox", "restart_singbox", "start_hysteria", "stop_hysteria", "restart_hysteria")),
        ("backend.infra.service_restart", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.inbounds.crud", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.clients.crud", ("restart_xray", "restart_hysteria")),
        ("backend.routes.nodes.reporting", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.routing.outbounds", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.security.management", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.system.settings_routes.backups", ("restart_xray", "restart_singbox", "restart_hysteria")),
        ("backend.routes.system.warp", ("restart_xray", "restart_singbox")),
        ("backend.routes.xray.config", ("restart_xray",)),
        ("backend.routes.xray.control", ("start_xray", "stop_xray", "restart_xray", "restart_hysteria")),
        ("backend.routes.xray.geo", ("restart_xray",)),
        ("backend.routes.xray.version", ("start_xray", "stop_xray")),
        ("backend.routes.singbox", ("start_singbox", "stop_singbox", "restart_singbox")),
        ("backend.routes.singbox.config", ("restart_singbox",)),
        ("backend.routes.singbox.control", ("start_singbox", "stop_singbox", "restart_singbox")),
        ("backend.routes.singbox.version", ("start_singbox", "stop_singbox")),
        ("backend.routes.hysteria", ("start_hysteria", "stop_hysteria", "restart_hysteria")),
        ("backend.routes.hysteria.config", ("restart_hysteria",)),
        ("backend.routes.hysteria.control", ("start_hysteria", "stop_hysteria", "restart_hysteria")),
        ("backend.routes.hysteria.version", ("start_hysteria", "stop_hysteria")),
        ("backend.scheduler_jobs", ("restart_xray", "restart_singbox", "restart_hysteria")),
    )
    import importlib

    for mod_name, fn_names in core_lifecycle_targets:
        mod = sys.modules.get(mod_name)
        if mod is None and (mod_name == "backend.main" or mod_name.startswith("backend.cores.")):
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                mod = None
        if mod is None:
            continue
        for fn_name in fn_names:
            if hasattr(mod, fn_name):
                monkeypatch.setattr(mod, fn_name, noop_true)


@pytest.fixture(scope="function", autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """
    Give every test its own fresh SQLite database.

    Patches ONLY session_factory (+ engine / Session) in
    backend.database.connection.  The original db_session() function reads
    session_factory from that module's __dict__ at *call time*, so patching
    session_factory alone is sufficient to redirect all DB access.

    We intentionally do NOT patch db_session itself.  If we did, any module
    that lazily does `from backend.database import db_session` (e.g. backend.alerts.audit
    pulled in by backend.alerts.client_alerts during a test body) would permanently capture
    the per-test closure.  After teardown that module's local reference still points
    to the previous test's disposed engine, so the next test's log_action() silently
    writes to the dead engine while the test reads from the new one.
    """
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker, scoped_session
    import backend.database.connection as db_conn
    import backend.database as db_module
    from backend.models import Base
    from backend.database.seeding import init_db
    from backend.database import set_setting
    from backend.database.crud.settings import invalidate_settings_cache

    # Flush stale TTL-cached settings from any previous test before we switch engines.
    invalidate_settings_cache()

    db_file = tmp_path / "test_isolated.db"
    new_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15.0},
    )

    @event.listens_for(new_engine, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=10000")
        cur.close()

    Base.metadata.create_all(new_engine)
    new_factory = sessionmaker(bind=new_engine)
    new_scoped  = scoped_session(new_factory)

    # Patch engine + session_factory + Session — NOT db_session.
    monkeypatch.setattr(db_conn, "engine",          new_engine)
    monkeypatch.setattr(db_conn, "session_factory", new_factory)
    monkeypatch.setattr(db_conn, "Session",         new_scoped)

    monkeypatch.setattr(db_module, "engine",          new_engine)
    monkeypatch.setattr(db_module, "session_factory", new_factory)
    monkeypatch.setattr(db_module, "Session",         new_scoped)


    # Seed with standard data
    init_db()
    set_setting("telegram_bot_token", "123456:ABC-DEF1234ghIkl-zyx")
    set_setting("telegram_admin_ids",  "55555,66666")

    settings_keys = (
        "PANEL_SECRET_PATH",
        "PANEL_PORT",
        "API_TOKEN",
        "ADMIN_USERNAME",
        "ADMIN_PASSWORD",
        "LOGIN_FAIL_DELAY",
    )
    settings_snapshot = {k: getattr(backend.config.settings, k) for k in settings_keys}
    try:
        yield
    finally:
        for k, v in settings_snapshot.items():
            setattr(backend.config.settings, k, v)
        # Prevent stale TTL values from leaking into the next test.
        invalidate_settings_cache()
        new_scoped.remove()
        new_engine.dispose()


