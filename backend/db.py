"""PhishGuard backend v3 — database layer (SQLite, stdlib only).

Tables:
    users    id, email (unique), password_hash, plan, created_at,
             signup_order, is_early_bird
    sessions token (primary key), user_id, expires_at
    usage    user_id, month (YYYY-MM), count  (one row per user per month)

No external database is needed. users.db is created on first run
in the same folder as this file. It is NOT shipped with real users:
the deliverable folder contains no users.db — it is created fresh
when the API first starts, and test accounts are created by signing
up through POST /auth/signup (see COMPLETE_SETUP.md).
"""

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                plan TEXT NOT NULL DEFAULT 'free',
                created_at TEXT NOT NULL,
                signup_order INTEGER NOT NULL,
                is_early_bird INTEGER NOT NULL DEFAULT 0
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
            """
        )
        conn.commit()
    finally:
        conn.close()


def count_users():
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        return int(row["n"])
    finally:
        conn.close()
