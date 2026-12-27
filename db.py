"""Layer database RentFlow SaaS khusus Supabase / PostgreSQL (pg8000).
Dilengkapi thread-safe connection pool agar koneksi TLS tetap hangat antar request
(menghilangkan delay handshake TCP+TLS ~1.7 detik di setiap klik/login).
"""

from __future__ import annotations

import os
import queue
import re
import ssl
import time
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from flask import g
from config import Config

_cfg = Config()
IS_POSTGRES = _cfg.is_postgres

_PARAM_RE = re.compile(r"(?<!:):([a-zA-Z_][a-zA-Z0-9_]*)")

# Thread-safe LIFO pool (prioritaskan koneksi yang paling baru aktif)
_POOL_MAX_SIZE = int(os.getenv("DB_POOL_SIZE", "6"))
_POOL_MAX_IDLE_SECONDS = int(os.getenv("DB_POOL_MAX_IDLE", "120"))
_pool: queue.LifoQueue[tuple[Any, float]] = queue.LifoQueue(maxsize=_POOL_MAX_SIZE)


def _convert_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
    return val


def _row_to_dict(columns: list[str], row: tuple) -> dict[str, Any]:
    return {col: _convert_value(val) for col, val in zip(columns, row)}


def _to_pg_query(sql: str, params: dict[str, Any] | None = None) -> tuple[str, list[Any]]:
    """Ubah placeholder ':nama' menjadi '%s' + list nilai berurutan untuk pg8000."""
    values: list[Any] = []
    param_dict = params or {}
    escaped_sql = sql.replace("%", "%%")

    def _repl(match: re.Match) -> str:
        key = match.group(1)
        if key not in param_dict:
            raise KeyError(f"Parameter query ':{key}' tidak ditemukan dalam params.")
        values.append(param_dict[key])
        return "%s"

    return _PARAM_RE.sub(_repl, escaped_sql), values


def _open_pg_connection():
    if not IS_POSTGRES:
        raise RuntimeError(
            "Database belum terhubung. Salin .env.example menjadi .env lalu isi "
            "DATABASE_URL dengan connection string PostgreSQL dari Supabase."
        )

    import pg8000.dbapi

    parsed = urlparse(_cfg.DATABASE_URL)
    host = parsed.hostname or "localhost"
    if host in ("localhost", "127.0.0.1"):
        ssl_ctx = None
    else:
        ca_file = os.getenv("DB_SSL_CA", "").strip()
        if ca_file:
            ssl_ctx = ssl.create_default_context(cafile=ca_file)
        else:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

    conn = pg8000.dbapi.connect(
        user=unquote(parsed.username or "postgres"),
        password=unquote(parsed.password or ""),
        host=host,
        port=parsed.port or 5432,
        database=(parsed.path or "/postgres").lstrip("/"),
        ssl_context=ssl_ctx,
        timeout=15,
    )
    conn.autocommit = False
    return conn


def _safe_close(conn: Any) -> None:
    try:
        conn.close()
    except Exception:
        pass


def _borrow_conn():
    now = time.monotonic()
    while True:
        try:
            conn, last_used = _pool.get_nowait()
        except queue.Empty:
            return _open_pg_connection()
        if now - last_used > _POOL_MAX_IDLE_SECONDS:
            _safe_close(conn)
            continue
        return conn


def _return_conn(conn: Any, discard: bool = False) -> None:
    if discard:
        _safe_close(conn)
        return
    try:
        conn.rollback()
    except Exception:
        _safe_close(conn)
        return
    try:
        _pool.put_nowait((conn, time.monotonic()))
    except queue.Full:
        _safe_close(conn)


def get_conn():
    """Ambil koneksi Supabase / PostgreSQL (dari pool) per request Flask."""
    if "db_conn" not in g:
        g.db_conn = _borrow_conn()
        g.db_in_tx = False
    return g.db_conn


def close_conn(_error=None):
    conn = g.pop("db_conn", None)
    g.pop("db_in_tx", None)
    if conn is not None:
        _return_conn(conn, discard=_error is not None)


def _is_connection_error(exc: Exception) -> bool:
    name = type(exc).__name__
    msg = str(exc).lower()
    return (
        name in ("InterfaceError", "BrokenPipeError", "ConnectionResetError", "TimeoutError")
        or "closed" in msg
        or "broken pipe" in msg
        or "network" in msg
        or "socket" in msg
        or "eof" in msg
    )


def _exec(sql: str, params: dict[str, Any] | None = None):
    pg_sql, pg_params = _to_pg_query(sql, params)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(pg_sql, pg_params)
        return cur
    except Exception as exc:
        # Jika koneksi dari pool sudah stale, ganti koneksi & ulangi 1x (selama bukan di dalam transaksi manual)
        if not getattr(g, "db_in_tx", False) and _is_connection_error(exc):
            _safe_close(conn)
            conn = _open_pg_connection()
            g.db_conn = conn
            cur = conn.cursor()
            cur.execute(pg_sql, pg_params)
            return cur
        raise


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    cur = _exec(sql, params)
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description] if cur.description else []
    return [_row_to_dict(cols, r) for r in rows]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    cur = _exec(sql, params)
    row = cur.fetchone()
    if not row:
        return None
    cols = [d[0] for d in cur.description] if cur.description else []
    return _row_to_dict(cols, row)


def fetch_val(sql: str, params: dict[str, Any] | None = None, default: Any = None) -> Any:
    cur = _exec(sql, params)
    row = cur.fetchone()
    if not row:
        return default
    return _convert_value(row[0])


def execute(sql: str, params: dict[str, Any] | None = None, autocommit: bool = True) -> int:
    cur = _exec(sql, params)
    if autocommit:
        get_conn().commit()
    return cur.rowcount or 0


def insert_returning_id(sql: str, params: dict[str, Any] | None = None, autocommit: bool = True) -> int:
    """Jalankan INSERT dan kembalikan ID baru dari PostgreSQL."""
    pg_sql = sql.rstrip().rstrip(";")
    if "returning" not in pg_sql.lower():
        pg_sql += " RETURNING id"
    cur = _exec(pg_sql, params)
    new_id = int(cur.fetchone()[0])
    if autocommit:
        get_conn().commit()
    return new_id


@contextmanager
def transaction():
    """Context manager transaksi DB (commit otomatis atau rollback jika error)."""
    conn = get_conn()
    g.db_in_tx = True
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        g.db_in_tx = False


def bool_val(flag: bool) -> bool:
    """Kembalikan nilai boolean native PostgreSQL."""
    return bool(flag)


def upsert_setting(table: str, key: str, value: str, tenant_id: int | None = None, autocommit: bool = True):
    """Upsert kompatibel PostgreSQL / Supabase."""
    if table == "platform_settings":
        execute(
            """
            INSERT INTO platform_settings (key, value, updated_at)
            VALUES (:k, :v, CURRENT_TIMESTAMP)
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = CURRENT_TIMESTAMP
            """,
            {"k": key, "v": value},
            autocommit=autocommit,
        )
    else:
        execute(
            """
            INSERT INTO settings (tenant_id, key, value, updated_at)
            VALUES (:tid, :k, :v, CURRENT_TIMESTAMP)
            ON CONFLICT (tenant_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = CURRENT_TIMESTAMP
            """,
            {"tid": tenant_id, "k": key, "v": value},
            autocommit=autocommit,
        )


def init_db_schema():
    """Jalankan skema database_supabase.sql jika DATABASE_URL sudah dikonfigurasi dan tabel belum ada."""
    if not IS_POSTGRES:
        return

    base = Path(__file__).resolve().parent
    conn = _borrow_conn()
    discard = False
    try:
        schema_sql = (base / "database_supabase.sql").read_text(encoding="utf-8")
        cur = conn.cursor()
        cur.execute("SELECT to_regclass('public.plans'), to_regclass('public.platform_settings')")
        row = cur.fetchone()
        if row[0] is None and row[1] is None:
            for stmt in schema_sql.split(";"):
                clean = "\n".join(
                    ln for ln in stmt.splitlines() if not ln.strip().startswith("--")
                ).strip()
                if clean:
                    cur.execute(clean)
            conn.commit()
    except Exception:
        discard = True
        raise
    finally:
        # Simpan koneksi hangat ini ke pool agar request login pertama langsung cepat!
        _return_conn(conn, discard=discard)
