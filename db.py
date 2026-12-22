"""Layer database dual-mode untuk RentFlow SaaS:
- Jika DATABASE_URL diisi (postgresql://...) -> pakai Supabase / PostgreSQL (pg8000)
- Jika DATABASE_URL kosong                   -> pakai SQLite lokal (otomatis jalan tanpa setup)
"""

from __future__ import annotations

import re
import sqlite3
import ssl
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


def _convert_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
    return val


def _row_to_dict(columns: list[str], row: tuple) -> dict[str, Any]:
    return {col: _convert_value(val) for col, val in zip(columns, row)}


def _to_pg_query(sql: str) -> str:
    """Ubah placeholder ':nama' menjadi '%(nama)s' untuk pg8000."""
    return _PARAM_RE.sub(r"%(\1)s", sql)


def _open_pg_connection():
    import pg8000.dbapi

    parsed = urlparse(_cfg.DATABASE_URL)
    ssl_ctx = ssl.create_default_context()
    # Supabase mengharuskan SSL
    host = parsed.hostname or "localhost"
    if host in ("localhost", "127.0.0.1"):
        ssl_ctx = None

    conn = pg8000.dbapi.connect(
        user=unquote(parsed.username or "postgres"),
        password=unquote(parsed.password or ""),
        host=host,
        port=parsed.port or 5432,
        database=(parsed.path or "/postgres").lstrip("/"),
        ssl_context=ssl_ctx,
    )
    conn.autocommit = False
    return conn


def _open_sqlite_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(_cfg.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_conn():
    """Ambil koneksi DB per request Flask."""
    if "db_conn" not in g:
        g.db_conn = _open_pg_connection() if IS_POSTGRES else _open_sqlite_connection()
    return g.db_conn


def close_conn(_error=None):
    conn = g.pop("db_conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _exec(sql: str, params: dict[str, Any] | None = None):
    conn = get_conn()
    cur = conn.cursor()
    if IS_POSTGRES:
        cur.execute(_to_pg_query(sql), params or {})
    else:
        cur.execute(sql, params or {})
    return cur


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    cur = _exec(sql, params)
    rows = cur.fetchall()
    if IS_POSTGRES:
        cols = [d[0] for d in cur.description] if cur.description else []
        return [_row_to_dict(cols, r) for r in rows]
    return [dict(r) for r in rows]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    cur = _exec(sql, params)
    row = cur.fetchone()
    if not row:
        return None
    if IS_POSTGRES:
        cols = [d[0] for d in cur.description] if cur.description else []
        return _row_to_dict(cols, row)
    return dict(row)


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
    """Jalankan INSERT dan kembalikan ID baru untuk SQLite maupun PostgreSQL."""
    if IS_POSTGRES:
        pg_sql = sql.rstrip().rstrip(";")
        if "returning" not in pg_sql.lower():
            pg_sql += " RETURNING id"
        cur = _exec(pg_sql, params)
        new_id = int(cur.fetchone()[0])
    else:
        cur = _exec(sql, params)
        new_id = int(cur.lastrowid)
    if autocommit:
        get_conn().commit()
    return new_id


@contextmanager
def transaction():
    """Context manager transaksi DB (commit otomatis atau rollback jika error)."""
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def bool_val(flag: bool) -> Any:
    """True/False untuk PostgreSQL, 1/0 untuk SQLite."""
    return bool(flag) if IS_POSTGRES else (1 if flag else 0)


def upsert_setting(table: str, key: str, value: str, tenant_id: int | None = None, autocommit: bool = True):
    """Upsert kompatibel untuk SQLite & PostgreSQL (tanpa sintaks MySQL)."""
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
    """Buat tabel otomatis saat memakai SQLite lokal (atau jalankan skema Postgres jika belum ada)."""
    base = Path(__file__).resolve().parent
    if IS_POSTGRES:
        conn = _open_pg_connection()
        try:
            schema_sql = (base / "database_supabase.sql").read_text(encoding="utf-8")
            cur = conn.cursor()
            cur.execute("SELECT to_regclass('public.plans')")
            if cur.fetchone()[0] is None:
                for stmt in schema_sql.split(";"):
                    clean = "\n".join(
                        ln for ln in stmt.splitlines() if not ln.strip().startswith("--")
                    ).strip()
                    if clean:
                        cur.execute(clean)
                conn.commit()
        finally:
            conn.close()
    else:
        conn = _open_sqlite_connection()
        try:
            schema_sql = (base / "schema_sqlite.sql").read_text(encoding="utf-8")
            conn.executescript(schema_sql)
            conn.commit()
        finally:
            conn.close()
