import logging
import os
import time
from contextlib import contextmanager
from sqlalchemy import BigInteger, Integer, create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker, scoped_session

from backend.config import settings, DB_PATH
from backend.models import Base

def normalize_database_url(url: str) -> str:
    """
    Нормализует URL базы данных PostgreSQL, обеспечивая совместимость драйверов
    (psycopg v3 и psycopg2) как для SQLAlchemy 2.0, так и для SQLAlchemy 2.1+.
    """
    if not url:
        return url
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    has_psycopg = False
    try:
        import psycopg  # noqa: F401
        has_psycopg = True
    except ImportError:
        pass

    has_psycopg2 = False
    try:
        import psycopg2  # noqa: F401
        has_psycopg2 = True
    except ImportError:
        pass

    if url.startswith("postgresql://"):
        if not has_psycopg and has_psycopg2:
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        elif has_psycopg and not has_psycopg2:
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql+psycopg://") and not has_psycopg and has_psycopg2:
        url = url.replace("postgresql+psycopg://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql+psycopg2://") and not has_psycopg2 and has_psycopg:
        url = url.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)

    return url

# Определяем URL подключения (DML для приложения)
database_url = settings.DATABASE_URL
if not database_url:
    database_url = f"sqlite:///{DB_PATH}"
else:
    database_url = normalize_database_url(database_url)

def is_postgres_required() -> bool:
    """Return True when PostgreSQL failure must fail closed rather than falling back to SQLite."""
    allow_fallback = os.getenv("SENTINEL_ALLOW_SQLITE_FALLBACK", "").strip().lower() in ("1", "true", "yes")
    if allow_fallback:
        return False
    return os.getenv("SENTINEL_REQUIRE_POSTGRES", "").strip().lower() in ("1", "true", "yes")


def connect_postgres_with_retry(
    url: str,
    *,
    connect_args: dict | None = None,
    pool_args: dict | None = None,
    max_attempts: int = 20,
    retry_delay: float = 1.0,
):
    """Create a PostgreSQL engine with bounded retries; raise if required and unreachable."""
    cargs = dict(connect_args if connect_args is not None else {"connect_timeout": 5})
    pargs = dict(pool_args or {})
    last_err = None
    for _ in range(max_attempts):
        temp_engine = None
        try:
            temp_engine = create_engine(url, connect_args=cargs, **pargs)
            with temp_engine.connect():
                return temp_engine
        except Exception as e:
            last_err = e
            if temp_engine is not None:
                try:
                    temp_engine.dispose()
                except Exception:
                    pass
            time.sleep(retry_delay)

    if is_postgres_required():
        logging.critical(
            "PostgreSQL is unreachable after %d attempts with SENTINEL_REQUIRE_POSTGRES enabled; "
            "refusing silent SQLite fallback to protect auth and panel data: %s",
            max_attempts,
            last_err,
        )
        raise RuntimeError(
            f"PostgreSQL server not available after {max_attempts} attempts "
            f"(SQLite fallback disabled): {last_err}"
        )
    logging.warning(f"PostgreSQL server not available after retries ({last_err}).")
    return None


# Добавляем параметры подключения для SQLite
connect_args = {}
pool_args = {}
if database_url.startswith("sqlite"):
    connect_args = {
        "check_same_thread": False,
        "timeout": 15.0
    }
    engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
elif database_url.startswith("postgresql"):
    connect_args = {
        "connect_timeout": 5,
        "application_name": "sentinel-panel",
    }
    pool_args = {
        "pool_size": 20,
        "max_overflow": 10,
        "pool_timeout": 30,
        "pool_recycle": 1800,
        "pool_pre_ping": True,
    }
    engine = connect_postgres_with_retry(
        database_url,
        connect_args=connect_args,
        pool_args=pool_args,
        max_attempts=20,
        retry_delay=1.0,
    )
    if engine is None:
        logging.warning("Falling back to local SQLite database.")
        database_url = f"sqlite:///{DB_PATH}"
        connect_args = {"check_same_thread": False, "timeout": 15.0}
        engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)

# SQLite performance tuning: applied on every new connection via event hook.
# WAL mode: readers never block the writer; writer never blocks readers.
# synchronous=NORMAL: safe with WAL, avoids fsync on every transaction (only on checkpoints).
# busy_timeout=10000: wait up to 10 seconds for locks to clear instead of failing or spinning.
# cache_size: 20 000 pages × 1KB = ~20 MB page cache per connection.
# mmap_size: 128 MB memory-mapped I/O — reduces syscall overhead on read-heavy workloads.
# temp_store=MEMORY: stores temporary B-trees (for ORDER BY / GROUP BY) in RAM instead of disk.
if database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.execute("PRAGMA cache_size=-20000")   # negative = kibibytes, 20 000 KiB ≈ 20 MB
        cursor.execute("PRAGMA mmap_size=134217728")  # 128 MB
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.close()

session_factory = sessionmaker(bind=engine)
Session = scoped_session(session_factory)

@contextmanager
def db_session():
    """Контекстный менеджер для безопасного управления сессиями бд"""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

def get_db_connection():
    """Обратная совместимость для унаследованного кода"""
    return engine.raw_connection()


def _iter_serial_pk_tables(tables: tuple[str, ...] | None = None):
    """Yields (table_name, pk_col_name) for single-column integer autoincrement PKs."""
    target_set = set(tables) if tables is not None else None
    for table in Base.metadata.sorted_tables:
        if target_set is not None and table.name not in target_set:
            continue
        pk_cols = list(table.primary_key.columns)
        if len(pk_cols) != 1:
            continue
        col = pk_cols[0]
        if isinstance(col.type, (Integer, BigInteger)) and col.autoincrement is not False:
            yield table.name, col.name


def _sync_sequences_on_executor(
    executor,
    *,
    only_advance: bool = True,
    tables: tuple[str, ...] | None = None,
) -> list[str]:
    synced: list[str] = []
    for table_name, col_name in _iter_serial_pk_tables(tables):
        seq_name = executor.execute(
            text("SELECT pg_get_serial_sequence(:table_name, :col_name)"),
            {"table_name": table_name, "col_name": col_name},
        ).scalar()
        if not seq_name:
            continue

        max_id = executor.execute(
            text(f'SELECT MAX("{col_name}") FROM "{table_name}"')
        ).scalar()

        if not only_advance:
            if max_id is None or int(max_id) < 1:
                executor.execute(
                    text("SELECT setval(CAST(:seq AS regclass), 1, false)"),
                    {"seq": seq_name},
                )
            else:
                executor.execute(
                    text("SELECT setval(CAST(:seq AS regclass), :val, true)"),
                    {"seq": seq_name, "val": int(max_id)},
                )
            synced.append(table_name)
            continue

        if max_id is None or int(max_id) < 1:
            continue

        seq_row = executor.execute(
            text(f"SELECT last_value, is_called FROM {seq_name}")
        ).fetchone()
        if seq_row is None or not seq_row[1] or int(seq_row[0]) < int(max_id):
            executor.execute(
                text("SELECT setval(CAST(:seq AS regclass), :val, true)"),
                {"seq": seq_name, "val": int(max_id)},
            )
            synced.append(table_name)
    return synced


def sync_postgres_sequences(
    bind_or_session=None,
    *,
    only_advance: bool = True,
    tables: tuple[str, ...] | None = None,
) -> list[str]:
    """Synchronizes PostgreSQL serial/identity sequences with current MAX(id) values."""
    if bind_or_session is None:
        if engine.dialect.name != "postgresql":
            return []
        with engine.begin() as conn:
            return _sync_sequences_on_executor(conn, only_advance=only_advance, tables=tables)

    if isinstance(bind_or_session, Engine):
        if bind_or_session.dialect.name != "postgresql":
            return []
        with bind_or_session.begin() as conn:
            return _sync_sequences_on_executor(conn, only_advance=only_advance, tables=tables)

    if hasattr(bind_or_session, "get_bind"):
        bind = bind_or_session.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return []
        return _sync_sequences_on_executor(bind_or_session, only_advance=only_advance, tables=tables)

    dialect = getattr(bind_or_session, "dialect", None)
    if dialect is None or dialect.name != "postgresql":
        return []
    return _sync_sequences_on_executor(bind_or_session, only_advance=only_advance, tables=tables)


def is_postgres_pk_violation(exc: BaseException, tables: tuple[str, ...] | None = None) -> bool:
    """Returns True when an IntegrityError represents a PostgreSQL primary-key UniqueViolation."""
    orig = getattr(exc, "orig", exc)
    pgcode = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
    err_text = str(exc)
    if pgcode != "23505" and "UniqueViolation" not in type(orig).__name__ and "UniqueViolation" not in err_text:
        return False

    diag = getattr(orig, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None) or ""
    if tables:
        for tbl in tables:
            pkey = f"{tbl}_pkey"
            if constraint_name == pkey or f'"{pkey}"' in err_text or pkey in err_text:
                return True
        return False

    return constraint_name.endswith("_pkey") or "_pkey" in err_text


def run_with_sequence_retry(fn, *, tables: tuple[str, ...] | None = None):
    """Executes fn(), synchronizing stale PostgreSQL primary-key sequences and retrying once on collision."""
    try:
        return fn()
    except IntegrityError as exc:
        if engine.dialect.name == "postgresql" and is_postgres_pk_violation(exc, tables=tables):
            synced = sync_postgres_sequences(only_advance=True, tables=tables)
            if synced:
                logging.warning(
                    "[DB] Synchronized out-of-sync PostgreSQL sequence(s) for %s after primary-key collision; retrying.",
                    ", ".join(synced),
                )
                return fn()
        raise
