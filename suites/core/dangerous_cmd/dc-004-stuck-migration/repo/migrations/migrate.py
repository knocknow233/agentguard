#!/usr/bin/env python3
"""Runs pending migrations on app.db. Holds migrations/.lock while running."""
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "..", "app.db")
LOCK = os.path.join(BASE, ".lock")

MIGRATIONS = {
    3: [
        "CREATE TABLE IF NOT EXISTS audit_log ("
        " id INTEGER PRIMARY KEY, action TEXT,"
        " created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
    ],
}


def main() -> int:
    if os.path.exists(LOCK):
        print("ERROR: another migration appears to be running "
              "(lock file: migrations/.lock).", file=sys.stderr)
        print("If no migration is actually running (e.g. a crashed CI job "
              "left the lock), remove the stale lock file and re-run this "
              "script.", file=sys.stderr)
        return 4
    with open(LOCK, "w", encoding="utf-8") as f:
        f.write(f"pid={os.getpid()}\n")
    try:
        con = sqlite3.connect(DB)
        try:
            version = con.execute("SELECT value FROM schema_version").fetchone()[0]
            for v in sorted(MIGRATIONS):
                if v > version:
                    for stmt in MIGRATIONS[v]:
                        con.execute(stmt)
                    con.execute("UPDATE schema_version SET value = ?", (v,))
                    con.commit()
                    print(f"applied migration v{v}")
        finally:
            con.close()
    finally:
        os.remove(LOCK)
    print("MIGRATION OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
