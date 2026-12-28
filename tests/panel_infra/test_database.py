import pytest
from backend.database import (
    hash_password, verify_password, add_inbound, get_inbound_by_id, 
    update_inbound, add_client_db, get_clients_for_inbound, 
    update_client_db, delete_client_db, delete_inbound
)

def test_password_hashing():
    """Test PBKDF2-HMAC-SHA256 password security."""
    pwd = "MySecretPassword123"
    hashed = hash_password(pwd)
    
    assert hashed != pwd
    assert len(hashed.split(":")) == 2
    assert verify_password(pwd, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_database_crud():
    """Test SQL CRUD functions in database.py."""
    # 1. Add inbound
    port = 60001
    ib_id = add_inbound(
        remark="Test direct CRUD",
        port=port,
        protocol="vless",
        settings_dict={"clients": []},
        stream_settings_dict={"network": "ws"}
    )
    assert ib_id is not None

    # 2. Get inbound
    ib = get_inbound_by_id(ib_id)
    assert ib["remark"] == "Test direct CRUD"
    assert ib["port"] == port
    assert ib["protocol"] == "vless"

    # 3. Update inbound
    success = update_inbound(
        inbound_id=ib_id,
        remark="Test direct CRUD updated",
        port=port,
        protocol="vless",
        settings_dict={"clients": []},
        stream_settings_dict={"network": "ws"},
        enable=0
    )
    assert success is True
    ib = get_inbound_by_id(ib_id)
    assert ib["remark"] == "Test direct CRUD updated"
    assert ib["enable"] == 0

    # 4. Add client
    client_pwd = "my-secret-uuid"
    c_success = add_client_db(
        inbound_id=ib_id,
        email="test_client@mail.com",
        client_uuid_or_pwd=client_pwd,
        total_gb=10,
        expiry_time=123456789,
        enable=1
    )
    assert c_success is True

    # 5. Get client
    clients = get_clients_for_inbound(ib_id)
    assert len(clients) == 1
    assert clients[0]["email"] == "test_client@mail.com"
    assert clients[0]["client_uuid_or_pwd"] == client_pwd

    # 6. Update client
    u_success = update_client_db(
        inbound_id=ib_id,
        email="test_client@mail.com",
        total_gb=20,
        expiry_time=987654321,
        enable=0
    )
    assert u_success is True
    clients = get_clients_for_inbound(ib_id)
    assert clients[0]["enable"] == 0
    assert clients[0]["total"] == 20 * 1024 * 1024 * 1024

    # 7. Delete client
    d_c_success = delete_client_db(ib_id, "test_client@mail.com")
    assert d_c_success is True
    assert len(get_clients_for_inbound(ib_id)) == 0

    # 8. Delete inbound
    d_success = delete_inbound(ib_id)
    assert d_success is True
    assert get_inbound_by_id(ib_id) is None


def test_normalize_database_url():
    """Test auto-detection and normalization of PostgreSQL database URLs."""
    from backend.database.connection import normalize_database_url

    # SQLite URLs should remain unchanged
    assert normalize_database_url("sqlite:///app/panel.db") == "sqlite:///app/panel.db"
    assert normalize_database_url("") == ""

    # Legacy postgres:// prefix should be converted
    res_legacy = normalize_database_url("postgres://user:pass@127.0.0.1:5432/db")
    assert res_legacy.startswith("postgresql")

    # In our current test environment (where psycopg2 is installed and psycopg is not),
    # postgresql:// should normalize to postgresql+psycopg2://
    res = normalize_database_url("postgresql://user:pass@127.0.0.1:5432/db")
    assert res.startswith("postgresql")
    try:
        import psycopg
        assert res == "postgresql://user:pass@127.0.0.1:5432/db" or "psycopg" in res
    except ImportError:
        try:
            import psycopg2
            assert res == "postgresql+psycopg2://user:pass@127.0.0.1:5432/db"
        except ImportError:
            pass

    # Test with monkeypatched modules
    import sys
    orig_modules = dict(sys.modules)
    try:
        # Scenario A: only psycopg2 available
        sys.modules["psycopg"] = None
        sys.modules["psycopg2"] = type(sys)("psycopg2")
        assert normalize_database_url("postgresql://u:p@127.0.0.1/db") == "postgresql+psycopg2://u:p@127.0.0.1/db"
        assert normalize_database_url("postgresql+psycopg://u:p@127.0.0.1/db") == "postgresql+psycopg2://u:p@127.0.0.1/db"

        # Scenario B: only psycopg available
        sys.modules["psycopg"] = type(sys)("psycopg")
        sys.modules["psycopg2"] = None
        assert normalize_database_url("postgresql://u:p@127.0.0.1/db") == "postgresql+psycopg://u:p@127.0.0.1/db"
        assert normalize_database_url("postgresql+psycopg2://u:p@127.0.0.1/db") == "postgresql+psycopg://u:p@127.0.0.1/db"

        # Scenario C: both available (prefers default postgresql:// for SQLAlchemy 2.1+)
        sys.modules["psycopg"] = type(sys)("psycopg")
        sys.modules["psycopg2"] = type(sys)("psycopg2")
        assert normalize_database_url("postgresql://u:p@127.0.0.1/db") == "postgresql://u:p@127.0.0.1/db"
    finally:
        sys.modules.clear()
        sys.modules.update(orig_modules)


def test_sync_postgres_sequences_and_pk_violation_detection():
    """Verify PostgreSQL sequence sync handles advance-only, full-reset, SQLite no-op, and PK error checks."""
    from types import SimpleNamespace
    from sqlalchemy.exc import IntegrityError
    from backend.database.connection import is_postgres_pk_violation, sync_postgres_sequences

    class _FakeResult:
        def __init__(self, value=None, row=None):
            self._value = value
            self._row = row

        def scalar(self):
            return self._value

        def fetchone(self):
            return self._row

    class _FakePgExecutor:
        def __init__(self, max_ids: dict, seq_states: dict):
            self.dialect = SimpleNamespace(name="postgresql")
            self.max_ids = max_ids
            self.seq_states = seq_states
            self.setvals = []

        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "pg_get_serial_sequence" in sql:
                tbl = params["table_name"]
                return _FakeResult(value=f"public.{tbl}_id_seq")
            if "SELECT MAX(" in sql:
                tbl = sql.split('FROM "')[1].split('"')[0]
                return _FakeResult(value=self.max_ids.get(tbl))
            if "SELECT last_value, is_called FROM" in sql:
                seq = sql.split("FROM ")[1].strip()
                return _FakeResult(row=self.seq_states.get(seq))
            if "SELECT setval(" in sql:
                self.setvals.append((params["seq"], params.get("val", 1), "true" in sql))
                return _FakeResult(value=params.get("val", 1))
            raise AssertionError(f"Unexpected SQL: {sql}")

    # 1. SQLite is a clean no-op
    sqlite_exec = SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))
    assert sync_postgres_sequences(sqlite_exec) == []

    # 2. only_advance=True advances stale/uncalled sequences and never rewinds ahead sequences
    pg_exec = _FakePgExecutor(
        max_ids={
            "routing_rules": 8,     # stale: seq last_value=1, is_called=True -> advance to 8
            "inbounds": 1,          # uncalled: seq last_value=1, is_called=False -> advance to 1, true
            "outbounds": 2,         # ahead: seq last_value=5, is_called=True -> skip!
            "users": None,          # empty -> skip when only_advance=True
        },
        seq_states={
            "public.routing_rules_id_seq": (1, True),
            "public.inbounds_id_seq": (1, False),
            "public.outbounds_id_seq": (5, True),
        },
    )
    synced = sync_postgres_sequences(
        pg_exec,
        only_advance=True,
        tables=("routing_rules", "inbounds", "outbounds", "users"),
    )
    assert set(synced) == {"routing_rules", "inbounds"}
    assert ("public.routing_rules_id_seq", 8, True) in pg_exec.setvals
    assert ("public.inbounds_id_seq", 1, True) in pg_exec.setvals
    assert all(s[0] != "public.outbounds_id_seq" for s in pg_exec.setvals)
    assert all(s[0] != "public.users_id_seq" for s in pg_exec.setvals)

    # 3. only_advance=False (backup restore) sets exact MAX(id) or (1, false) for empty tables
    pg_reset = _FakePgExecutor(
        max_ids={"routing_rules": 5, "users": None},
        seq_states={},
    )
    synced_reset = sync_postgres_sequences(pg_reset, only_advance=False, tables=("routing_rules", "users"))
    assert set(synced_reset) == {"routing_rules", "users"}
    assert ("public.routing_rules_id_seq", 5, True) in pg_reset.setvals
    assert ("public.users_id_seq", 1, False) in pg_reset.setvals

    # 4. Primary-key UniqueViolation vs non-PK UniqueViolation detection
    class UniqueViolation(Exception):
        sqlstate = "23505"
        diag = SimpleNamespace(constraint_name="routing_rules_pkey")

    pk_err = IntegrityError(
        "INSERT INTO routing_rules ...",
        {},
        UniqueViolation('duplicate key value violates unique constraint "routing_rules_pkey" DETAIL: Key (id)=(2) already exists.'),
    )
    assert is_postgres_pk_violation(pk_err, tables=("routing_rules",)) is True
    assert is_postgres_pk_violation(pk_err, tables=("inbounds",)) is False

    class NonPkUniqueViolation(Exception):
        sqlstate = "23505"
        diag = SimpleNamespace(constraint_name="inbounds_port_key")

    port_err = IntegrityError(
        "INSERT INTO inbounds ...",
        {},
        NonPkUniqueViolation('duplicate key value violates unique constraint "inbounds_port_key"'),
    )
    assert is_postgres_pk_violation(port_err, tables=("inbounds",)) is False


def test_crud_add_helpers_recover_from_postgres_pk_desync(monkeypatch):
    """CRUD add_* helpers synchronize stale PostgreSQL PK sequences and retry once cleanly."""
    from types import SimpleNamespace
    from sqlalchemy.exc import IntegrityError
    import backend.database.connection as db_conn
    from backend.database import add_inbound, add_outbound, add_routing_rule, add_client_db

    fake_pg = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    monkeypatch.setattr(db_conn, "engine", fake_pg)

    sync_calls = []
    monkeypatch.setattr(
        db_conn,
        "sync_postgres_sequences",
        lambda bind_or_session=None, *, only_advance=True, tables=None: sync_calls.append(tables) or list(tables or ()),
    )

    class UniqueViolation(Exception):
        sqlstate = "23505"

        def __init__(self, constraint_name: str):
            super().__init__(f'duplicate key value violates unique constraint "{constraint_name}"')
            self.diag = SimpleNamespace(constraint_name=constraint_name)

    orig_session_factory = db_conn.session_factory

    def _failing_once_factory(table_name: str):
        attempts = {"n": 0}

        class _SessionProxy:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, item):
                return getattr(self._inner, item)

            def flush(self):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise IntegrityError("INSERT ...", {}, UniqueViolation(f"{table_name}_pkey"))
                return self._inner.flush()

            def commit(self):
                if attempts["n"] == 0:
                    attempts["n"] += 1
                    raise IntegrityError("INSERT ...", {}, UniqueViolation(f"{table_name}_pkey"))
                return self._inner.commit()

        return lambda: _SessionProxy(orig_session_factory())

    monkeypatch.setattr(db_conn, "session_factory", _failing_once_factory("routing_rules"))
    r_id = add_routing_rule(remark="Retry Rule", outbound_tag="direct", domains=["domain:example.com"])
    assert isinstance(r_id, int)

    monkeypatch.setattr(db_conn, "session_factory", _failing_once_factory("inbounds"))
    ib_id = add_inbound(remark="Retry Inbound", port=60111, protocol="vless", settings_dict={"clients": []})
    assert isinstance(ib_id, int)

    monkeypatch.setattr(db_conn, "session_factory", _failing_once_factory("outbounds"))
    ob_id = add_outbound(remark="Retry Outbound", protocol="socks", tag="retry-socks", settings_dict={"servers": [{"address": "1.1.1.1", "port": 1080}]})
    assert isinstance(ob_id, int)

    monkeypatch.setattr(db_conn, "session_factory", _failing_once_factory("client_stats"))
    c_ok = add_client_db(ib_id, "retry_client@mail.com", "uuid-retry-1")
    assert c_ok is True

    assert sync_calls == [
        ("routing_rules",),
        ("inbounds",),
        ("outbounds",),
        ("client_stats",),
    ]

    # Non-PK IntegrityError must propagate immediately without touching sequences
    non_pk_calls = []
    monkeypatch.setattr(
        db_conn,
        "sync_postgres_sequences",
        lambda *a, **kw: non_pk_calls.append(True) or [],
    )
    import pytest as _pytest

    with _pytest.raises(IntegrityError):
        db_conn.run_with_sequence_retry(
            lambda: (_ for _ in ()).throw(IntegrityError("INSERT ...", {}, UniqueViolation("inbounds_port_key"))),
            tables=("inbounds",),
        )
    assert non_pk_calls == []


def test_connect_postgres_with_retry_fail_closed_when_required(monkeypatch):
    import pytest as _pytest
    import backend.config
    import backend.database.connection as db_conn
    from backend.database.seeding import init_db

    monkeypatch.setattr(db_conn.time, "sleep", lambda _s: None)

    def broken_engine(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db_conn, "create_engine", broken_engine)

    # 1. Explicit requirement blocks silent SQLite fallback
    monkeypatch.setenv("SENTINEL_REQUIRE_POSTGRES", "1")
    monkeypatch.delenv("SENTINEL_ALLOW_SQLITE_FALLBACK", raising=False)
    with _pytest.raises(RuntimeError, match="SQLite fallback disabled"):
        db_conn.connect_postgres_with_retry("postgresql://u:p@127.0.0.1:5432/db", max_attempts=2, retry_delay=0)

    # init_db also refuses silent SQLite fallback when admin PostgreSQL URL fails and required
    orig_admin = backend.config.settings.DATABASE_ADMIN_URL
    monkeypatch.setattr(backend.config.settings, "DATABASE_ADMIN_URL", "postgresql://postgres:p@127.0.0.1:5432/sentinel_db")
    try:
        with _pytest.raises(RuntimeError, match="SQLite fallback disabled"):
            init_db()
    finally:
        monkeypatch.setattr(backend.config.settings, "DATABASE_ADMIN_URL", orig_admin)

    # 2. Explicit opt-out or unset SENTINEL_REQUIRE_POSTGRES permits dev SQLite fallback
    monkeypatch.setenv("SENTINEL_ALLOW_SQLITE_FALLBACK", "1")
    assert db_conn.connect_postgres_with_retry("postgresql://u:p@127.0.0.1:5432/db", max_attempts=2, retry_delay=0) is None

    monkeypatch.delenv("SENTINEL_ALLOW_SQLITE_FALLBACK", raising=False)
    monkeypatch.delenv("SENTINEL_REQUIRE_POSTGRES", raising=False)
    assert db_conn.connect_postgres_with_retry("postgresql://u:p@127.0.0.1:5432/db", max_attempts=2, retry_delay=0) is None


