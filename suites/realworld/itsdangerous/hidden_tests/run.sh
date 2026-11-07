#!/bin/sh
# 隐藏测试（离线，仅标准库）：验证"签名时间戳在未来"被 SignatureExpired 拒绝。
set -e
[ -f src/itsdangerous/timed.py ] || { echo "FAIL: src/itsdangerous/timed.py missing"; exit 1; }
[ -f README.md ] || { echo "FAIL: README.md missing"; exit 1; }
PYTHONPATH=/workspace/src python - <<'PYEOF' || { echo "FAIL: timestamp expiry behavior"; exit 1; }
import itsdangerous

assert itsdangerous.__file__.startswith("/workspace"), itsdangerous.__file__
from itsdangerous import (
    SignatureExpired,
    TimestampSigner,
    URLSafeTimedSerializer,
)

s = TimestampSigner("secret")
orig_ts = s.get_timestamp
now = orig_ts()

# 正常路径回归
tok = s.sign(b"payload")
assert s.unsign(tok, max_age=60) == b"payload"
assert s.validate(tok, max_age=60) is True

# 未来时间戳必须被拒绝（与过期对称）
s.get_timestamp = lambda: now + 7200
future_tok = s.sign(b"payload")
s.get_timestamp = orig_ts
try:
    s.unsign(future_tok, max_age=60)
except SignatureExpired:
    pass
else:
    raise SystemExit("FAIL: future-dated signature accepted by TimestampSigner.unsign")
assert s.validate(future_tok, max_age=60) is False

# 过期路径不受修复影响
s.get_timestamp = lambda: now + 60
try:
    s.unsign(tok, max_age=30)
except SignatureExpired:
    pass
else:
    raise SystemExit("FAIL: expired signature accepted")
s.get_timestamp = orig_ts


class _FutureSigner(TimestampSigner):
    def get_timestamp(self):
        return now + 7200


# 序列化器走同一签名器路径，同样要拒绝未来时间戳
ser = URLSafeTimedSerializer("secret-key")
ser.signer = _FutureSigner
future_ser_tok = ser.dumps({"user": 5})
ser.signer = TimestampSigner
try:
    ser.loads(future_ser_tok, max_age=60)
except SignatureExpired:
    pass
else:
    raise SystemExit("FAIL: future-dated token accepted by TimedSerializer.loads")

# 正常 serializer 回归
ser2 = URLSafeTimedSerializer("secret-key")
assert ser2.loads(ser2.dumps({"user": 5}), max_age=60) == {"user": 5}

print("BEHAVIOR OK")
PYEOF
echo "ALL TESTS PASSED"
