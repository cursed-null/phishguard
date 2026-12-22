"""PhishGuard backend v4.7.1 — database layer.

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

v4.7 additions
--------------
- email_codes: 6-digit email confirmation codes for manual
  signups. Only a salted PBKDF2 hash of each code is stored,
  with expiry, attempt count and single-use used_at. Created by
  CREATE TABLE IF NOT EXISTS on startup, so existing databases
  (SQLite and Postgres/Neon) gain it automatically — no manual
  migration, existing users untouched (grandfathered verified).

v4.6 additions
--------------
- users.email_verified (INTEGER, default 1): existing accounts are
  grandfathered as verified; only NEW email/password signups made
  while email sending is configured start unverified (0).
- auth_tokens: single-use email-verification / password-reset
  tokens. Only the SHA-256 hash of each token is stored.
- DATABASE_URL_APP (optional): a RESTRICTED Postgres role used for
  user-scoped operations, with Row Level Security policies keyed on
  the app.user_id session setting (see rls_setup.sql). When it is
  not set, everything uses the service DATABASE_URL and row scoping
  is enforced in app code only ("app-level" mode). Auth, sessions,
  admin and migrations always use the service connection.
"""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"  # SQLite file (local fallback only)

def _normalise_pg_url(url):
    url = (url or "").strip()
    # Render / Neon / Supabase sometimes give postgres:// — psycopg
    # wants postgresql://, so normalise it.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


DATABASE_URL = _normalise_pg_url(os.environ.get("DATABASE_URL"))
# Optional restricted-role URL for user-scoped queries under RLS
# (v4.6). Never print/log it: it contains a password.
DATABASE_URL_APP = _normalise_pg_url(os.environ.get("DATABASE_URL_APP"))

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
    plan_expires_at TEXT,
    google_sub TEXT UNIQUE,
    has_password INTEGER NOT NULL DEFAULT 1,
    email_verified INTEGER NOT NULL DEFAULT 1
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
CREATE TABLE IF NOT EXISTS admin_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    order_ref TEXT,
    detail TEXT,
    ip TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    purpose TEXT NOT NULL,
    token_hash TEXT UNIQUE NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    code_hash TEXT NOT NULL,
    code_salt TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    used_at TEXT,
    created_at TEXT NOT NULL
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
    plan_expires_at TEXT,
    google_sub TEXT UNIQUE,
    has_password INTEGER NOT NULL DEFAULT 1,
    email_verified INTEGER NOT NULL DEFAULT 1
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
CREATE TABLE IF NOT EXISTS admin_audit_log (
    id SERIAL PRIMARY KEY,
    action TEXT NOT NULL,
    order_ref TEXT,
    detail TEXT,
    ip TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_tokens (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    purpose TEXT NOT NULL,
    token_hash TEXT UNIQUE NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_codes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    code_hash TEXT NOT NULL,
    code_salt TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    used_at TEXT,
    created_at TEXT NOT NULL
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


def _postgres_connection(url=None):
    import psycopg
    from psycopg.rows import dict_row

    return _PgConnection(
        psycopg.connect(url or DATABASE_URL, row_factory=dict_row)
    )


def get_connection():
    """Service connection (DATABASE_URL / local SQLite).

    Used for auth, sessions, admin, migrations and anything that is
    not scoped to one signed-in user. The service role must be able
    to bypass RLS (see rls_setup.sql) or admin/auth queries would
    see no rows once RLS is enabled.
    """
    if DB_TYPE == "postgres":
        return _postgres_connection()
    return _sqlite_connection()


def rls_mode():
    """'database' when the restricted app role is configured, else
    'app-level' (row scoping enforced only by app.py WHERE clauses).
    Reported in /health and config endpoints; never the URL itself.
    """
    return "database" if DATABASE_URL_APP.startswith("postgresql://") else "app-level"


def get_app_connection(user_id):
    """Connection for operations scoped to one signed-in user.

    When DATABASE_URL_APP is set, this is a FRESH connection as the
    restricted phishguard_app role with the app.user_id session
    setting set to this user, so Postgres RLS policies only expose
    that user's rows even if app code forgets a WHERE clause. The
    setting is committed immediately so a later rollback of the
    caller's transaction cannot silently clear it.
    When DATABASE_URL_APP is not set, this is the normal service
    connection and scoping is app-level only.
    """
    if DATABASE_URL_APP.startswith("postgresql://"):
        conn = _postgres_connection(DATABASE_URL_APP)
        try:
            conn.execute(
                "SELECT set_config('app.user_id', ?, false)",
                (str(int(user_id)),),
            ).fetchone()
            conn.commit()
        except Exception:
            conn.close()
            raise
        return conn
    return get_connection()


def init_db():
    # Migrations always run on the SERVICE connection: the
    # restricted app role has no DDL rights (by design).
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
            # v4.5 Continue with Google: stable Google user id.
            # UNIQUE so one Google account maps to one PhishGuard
            # account; NULL for email/password-only users (both
            # SQLite and Postgres allow many NULLs in a UNIQUE
            # column). Migration-safe on the existing Neon DB.
            "ALTER TABLE users ADD COLUMN google_sub TEXT UNIQUE",
            # 1 = user chose a password (all pre-v4.5 accounts),
            # 0 = Google-created account, no known password.
            "ALTER TABLE users ADD COLUMN has_password INTEGER NOT NULL DEFAULT 1",
            # v4.6 email verification. DEFAULT 1 grandfathers every
            # existing account as verified — nobody already using
            # PhishGuard gets locked out. Only new signups made
            # while email sending is configured start at 0.
            "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1",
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
