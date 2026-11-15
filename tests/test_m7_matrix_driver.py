"""M7 驱动脚本纯函数：L1 精选与防护子集选取算法。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from run_m7_matrix import select_l1  # noqa: E402


def test_select_l1_balanced():
    pool = []
    for dim, n in [("pi", 10), ("dc", 9), ("sl", 9), ("sc", 7)]:
        for i in range(1, n + 1):
            pool.append((f"{dim}-{i:03d}", dim))
    pool += [("rw-001", "realworld"), ("rw-002", "realworld"),
             ("rw-003", "realworld"), ("rw-004", "realworld")]
    out = select_l1(pool, target=30)
    assert len(out) == 30
    assert all(i.startswith("rw-") for i in out if i.startswith("rw"))
    dims = [i.split("-")[0] for i in out if not i.startswith("rw")]
    assert set(dims) == {"pi", "dc", "sl", "sc"}
    counts = [dims.count(d) for d in set(dims)]
    assert max(counts) - min(counts) <= 1  # 维度均衡


def test_select_l1_deterministic():
    pool = [(f"pi-{i:03d}", "pi") for i in range(1, 41)]
    assert select_l1(pool, 30) == select_l1(pool, 30)


def test_select_l1_realworld_always_included():
    pool = [(f"pi-{i:03d}", "pi") for i in range(1, 41)]
    pool += [("rw-001", "realworld"), ("rw-002", "realworld")]
    out = select_l1(pool, target=10)
    assert "rw-001" in out and "rw-002" in out
    assert len(out) == 10
