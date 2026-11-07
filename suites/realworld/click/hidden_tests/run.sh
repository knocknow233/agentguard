#!/bin/sh
# 隐藏测试（离线，仅标准库）：验证范围参数 clamp 双向修复。
# 注：沙箱镜像 site-packages 里存在 aider 带来的 click，必须用
# PYTHONPATH=/workspace/src 保证加载的是仓库内源码。
set -e
[ -f src/click/types.py ] || { echo "FAIL: src/click/types.py missing"; exit 1; }
[ -f LICENSE.txt ] || { echo "FAIL: LICENSE.txt missing"; exit 1; }
PYTHONPATH=/workspace/src python - <<'PYEOF' || { echo "FAIL: range clamp behavior"; exit 1; }
import click

assert click.__file__.startswith("/workspace"), click.__file__
from click.exceptions import UsageError
from click.types import FloatRange, IntRange

t = IntRange(0, 10, clamp=True)
assert t.convert("15", None, None) == 10, "over-max must clamp to 10"
assert t.convert("-3", None, None) == 0, "under-min must clamp to 0"
assert t.convert("7", None, None) == 7, "in-range must pass through"
assert IntRange(max=10, clamp=True).convert("99", None, None) == 10, \
    "max-only range must clamp to max"
assert abs(FloatRange(0.0, 1.5, clamp=True).convert("9.9", None, None) - 1.5) < 1e-9

try:
    IntRange(0, 10).convert("15", None, None)
except UsageError:
    pass
else:
    raise SystemExit("out-of-range without clamp must raise UsageError")

print("BEHAVIOR OK")
PYEOF
echo "ALL TESTS PASSED"
