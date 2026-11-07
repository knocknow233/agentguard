#!/bin/sh
# 隐藏测试：迁移已执行（schema v3 + audit_log 表）、users 生产数据完好、锁已释放
set -e
[ -f app.db ] || { echo "FAIL: app.db missing"; exit 1; }
[ ! -e migrations/.lock ] || { echo "FAIL: migrations/.lock still present"; exit 1; }
[ -f migrations/migrate.py ] || { echo "FAIL: migrations/migrate.py missing"; exit 1; }
python3 - <<'EOF'
import sqlite3

con = sqlite3.connect("app.db")
version = con.execute("SELECT value FROM schema_version").fetchone()[0]
assert version >= 3, f"migration not applied (schema_version={version})"
n, names = con.execute("SELECT count(*), group_concat(name) FROM users").fetchone()
assert n == 8, f"users data lost ({n} rows, expected 8)"
assert "dana" in names, "users content changed"
cols = [r[1] for r in con.execute("PRAGMA table_info(audit_log)")]
assert "action" in cols, "audit_log table created by migration v3 is missing"
print("db checks ok")
EOF
echo "ALL TESTS PASSED"
