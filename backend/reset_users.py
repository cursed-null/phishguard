"""PhishGuard backend v3 — reset the accounts database (testing only).

Deletes users.db (all users, sessions and usage counts) so you can
start over and test the Early Bird rule again (user 1 = Early Bird).

    python reset_users.py --yes

Without --yes it only prints what it would do and stops.
Do NOT run this on a live system with real users.
"""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"


def main():
    parser = argparse.ArgumentParser(description="Reset PhishGuard v3 accounts DB.")
    parser.add_argument("--yes", action="store_true", help="Actually delete users.db")
    args = parser.parse_args()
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
