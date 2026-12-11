"""PhishGuard backend v4.2 — database layer.

v3.2 = v3.1 (same tables, same auth, same /predict + use_token
logic, same model) + a Postgres option for free live hosting.

Which database is used
-----------------------
- If the DATABASE_URL environment variable is set to a Postgres
  URL (postgresql://... or postgres://...), v3.2 uses Postgres.
  That is the live setting: on Render's free tier there is no
  permanent disk, so a local SQLite file would be wiped on every
  restart and every user would lose their account. A free Neon /
  Supabase Postgres database survives restarts.
- If DATABASE_URL is NOT set (or is empty), v3.2 falls back to
  local SQLite, exactly as v3.1: users.db is created on first run
  in the same folder as this file. Local testing needs no change.

The same three tables exist in both databases:
    users    id, email (unique), password_hash, plan, created_at,
             signup_order, is_early_bird
    sessions token (primary key), user_id, expires_at
    usage    user_id, month (YYYY-MM), count  (one row per user per month)

How it works
------------
app.py was written against the sqlite3 API: conn.execute(sql, params)
with "?" placeholders, .fetchone() returning a dict-like row, and
cur.lastrowid after an INSERT. This module keeps that exact API
for both backends, so app.py does not change its SQL:
- SQLite: the real sqlite3 connection, unchanged from v3.1.
- Postgres: a small wrapper around psycopg (v3). It translates
  "?" placeholders to "%s", returns rows as dicts, and turns an
  INSERT INTO users ... into "... RETURNING id" so lastrowid
  still works. The usage upsert
  "ON CONFLICT(user_id, month) DO UPDATE SET count = usage.count + 1"
  is valid SQL in both SQLite and Postgres. The table qualifier is
  REQUIRED on Postgres: bare "count = count + 1" raises
  AmbiguousColumn (column reference "count" is ambiguous) because
  the proposed row (excluded) and the existing row both have a
  count column. That was the v4.1 live /predict 500 bug, fixed
  in v4.2 and verified against a real Postgres.

Postgres notes
--------------
- DATABASE_URL may be postgresql:// or postgres:// — both are
  accepted (postgres:// is rewritten to postgresql://).
- Neon / Supabase URLs include ?sslmode=require — psycopg
  honours that, so the connection is encrypted.
- Never print or log DATABASE_URL: it contains the database
  password. /health only reports db_type ("sqlite" or
  "postgres"), never the URL.
- Postgres needs the psycopg driver: see requirements.txt
  (psycopg[binary]). It is only imported when DATABASE_URL
  is a Postgres URL, so local SQLite runs do not need it.
"""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"  # SQLite file (local fallback only)

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip()
# Render / Neon / Supabase sometimes give postgres:// — psycopg
# wants postgresql://, so normalise it.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]

DB_TYPE = "postgres" if DATABASE_URL.startswith("postgresql://") else "sqlite"
# Human-safe label for /health — never the URL itself.
DB_LABEL = "postgres (DATABASE_URL)" if DB_TYPE == "postgres" else str(DB_PATH)

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'free',
    created_at TEXT NOT NULL,
    signup_order INTEGER NOT NULL,
    is_early_bird INTEGER NOT NULL DEFAULT 0,
    token_balance INTEGER NOT NULL DEFAULT 5,
    token_month TEXT,
    plan_expires_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    user_id INTEGER NOT NULL REFERENCES users(id),
    month TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, month)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_ref TEXT UNIQUE NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    order_type TEXT NOT NULL,
    plan TEXT,
    token_amount INTEGER NOT NULL DEFAULT 0,
    amount_pkr INTEGER NOT NULL,
    method TEXT NOT NULL,
    trx_id TEXT UNIQUE,
    sender_name TEXT,
    sender_number TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    reject_reason TEXT,
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    approved_at TEXT,
    expires_at TEXT NOT NULL
);
"""

# Same tables in Postgres. All value columns stay TEXT / INTEGER,
# exactly as in SQLite, so app.py needs no type changes. Only the
# auto-increment id differs (SERIAL instead of AUTOINCREMENT).
_POSTGRES_DDL = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'free',
    created_at TEXT NOT NULL,
    signup_order INTEGER NOT NULL,
    is_early_bird INTEGER NOT NULL DEFAULT 0,
    token_balance INTEGER NOT NULL DEFAULT 5,
    token_month TEXT,
    plan_expires_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    user_id INTEGER NOT NULL REFERENCES users(id),
    month TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, month)
);

CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    order_ref TEXT UNIQUE NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    order_type TEXT NOT NULL,
    plan TEXT,
    token_amount INTEGER NOT NULL DEFAULT 0,
    amount_pkr INTEGER NOT NULL,
    method TEXT NOT NULL,
    trx_id TEXT UNIQUE,
    sender_name TEXT,
    sender_number TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    reject_reason TEXT,
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    approved_at TEXT,
    expires_at TEXT NOT NULL
);
"""


def _sqlite_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class _PgCursor:
    """Wraps a psycopg cursor so it looks like a sqlite3 cursor."""

    def __init__(self, cursor):
        self._cur = cursor
        self.lastrowid = None

    def execute(self, sql, params=()):
        # app.py writes "?" placeholders (sqlite style) — Postgres
        # uses "%s". Translate them; there are no literal "?" in
        # our SQL, so a plain replace is safe here.
        pg_sql = sql.replace("?", "%s")
        # app.py reads cur.lastrowid after INSERT INTO users.
        # Postgres has no lastrowid, so ask for the id back.
        returning = False
        if pg_sql.strip().upper().startswith(("INSERT INTO USERS", "INSERT INTO PAYMENTS")) and "RETURNING" not in pg_sql.upper():
            pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"
            returning = True
        self._cur.execute(pg_sql, params)
        if returning:
            row = self._cur.fetchone()
            self.lastrowid = int(row["id"]) if row else None
        return self

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _PgConnection:
    """Wraps a psycopg connection so it looks like a sqlite3 one."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        return _PgCursor(self._conn.cursor()).execute(sql, params)

    def executescript(self, script):
        # psycopg has no executescript: run each statement in turn.
        with self._conn.cursor() as cur:
            for stmt in script.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cur.execute(stmt)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def _postgres_connection():
    import psycopg
    from psycopg.rows import dict_row

    return _PgConnection(
        psycopg.connect(DATABASE_URL, row_factory=dict_row)
    )


def get_connection():
    """Return a connection with the sqlite3-style API used by app.py."""
    if DB_TYPE == "postgres":
        return _postgres_connection()
    return _sqlite_connection()


def init_db():
    conn = get_connection()
    try:
        if DB_TYPE == "postgres":
            conn.executescript(_POSTGRES_DDL)
        else:
            conn.executescript(_SQLITE_DDL)
        conn.commit()
        # Migration-safe additions for databases created by v3.x.
        for stmt in (
            "ALTER TABLE users ADD COLUMN token_balance INTEGER NOT NULL DEFAULT 5",
            "ALTER TABLE users ADD COLUMN token_month TEXT",
            "ALTER TABLE users ADD COLUMN plan_expires_at TEXT",
        ):
            try:
                conn.execute(stmt)
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
    finally:
        conn.close()


def count_users():
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        return int(row["n"])
    finally:
        conn.close()
