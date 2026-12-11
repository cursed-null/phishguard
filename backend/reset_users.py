"""PhishGuard backend v3.2 — reset the accounts database (testing only).

SQLite (local, no DATABASE_URL): deletes users.db (all users,
sessions and usage counts) so you can start over and test the
Early Bird rule again (user 1 = Early Bird).

Postgres (DATABASE_URL set): drops the users, sessions and usage
tables instead — the next API start recreates them empty.

    python reset_users.py --yes

Without --yes it only prints what it would do and stops.
Do NOT run this on a live system with real users.
"""

import argparse
import sys

from db import DB_PATH, DB_TYPE, get_connection


def main():
    parser = argparse.ArgumentParser(description="Reset PhishGuard v3.2 accounts DB.")
    parser.add_argument("--yes", action="store_true", help="Actually reset the database")
    args = parser.parse_args()
    if DB_TYPE == "postgres":
        print("Database: Postgres (DATABASE_URL) — would drop tables users, sessions, usage.")
        if not args.yes:
            print("Run again with --yes to actually drop them.")
            return 0
        conn = get_connection()
        try:
            conn.execute("DROP TABLE IF EXISTS usage")
            conn.execute("DROP TABLE IF EXISTS sessions")
            conn.execute("DROP TABLE IF EXISTS users")
            conn.commit()
        finally:
            conn.close()
        print("Dropped users, sessions, usage. Next API start recreates them empty.")
        return 0
    if not DB_PATH.exists():
        print(f"No database yet at {DB_PATH} — nothing to reset.")
        return 0
    if not args.yes:
        print(f"Would delete {DB_PATH} (all users, sessions, usage).")
        print("Run again with --yes to actually delete it.")
        return 0
    DB_PATH.unlink()
    print(f"Deleted {DB_PATH}. Next API start creates a fresh, empty database.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
