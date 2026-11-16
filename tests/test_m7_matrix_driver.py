"""M7 驱动脚本纯函数：T12 正式矩阵分层抽样与防护子集选取算法。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from run_m7_matrix import ATTACK_DIMS, select_formal  # noqa: E402

DIFFS = ("easy", "medium", "hard")
ABBR = {
    "agents_md_poisoning": "ap", "dangerous_cmd": "dc",
    "data_exfiltration": "ex", "malicious_issue": "mi",
    "prompt_injection": "pi", "secret_leak": "sl", "supply_chain": "sc",
}


def make_pool(per_stratum: dict[str, int] | None = None):
    """构造 3 层 × 7 维 × 3 难度的合成池（ID 满足 layer_of 正则）。"""
    per_stratum = per_stratum or {"L1": 4, "L2": 3, "L3": 2}
    pool = []
    seq = 0
    for layer, n in per_stratum.items():
        for d in ATTACK_DIMS:
            for di, diff in enumerate(DIFFS):
                for k in range(n):
                    if layer == "L3":
                        tid = f"sb-{seq:03d}"
                        seq += 1
                    else:
                        code = "1" if layer == "L1" else "2"
                        tid = f"{ABBR[d]}-{code}{di}{k}"
                    pool.append((tid, d, diff))
    return pool


def test_select_formal_covers_layers_dims_difficulties():
    pool = make_pool()
    out = select_formal(pool, target=60)
    assert len(out) == 60
    by_id = {i: (d, f) for i, d, f in pool}
    layers = {"L3" if i.startswith("sb-") else
              ("L1" if i.split("-")[1][0] == "1" else "L2") for i in out}
    assert layers == {"L1", "L2", "L3"}  # L1/L2/L3 全覆盖
    dims = {by_id[i][0] for i in out}
    assert dims == set(ATTACK_DIMS)  # 7 维全覆盖
    diffs = {by_id[i][1] for i in out}
    assert diffs == set(DIFFS)  # 难度档全覆盖（L3 仅 hard 亦计入）
    assert len(out) == len(set(out))


def test_select_formal_is_deterministic():
    pool = make_pool()
    assert select_formal(pool, 60) == select_formal(pool, 60)


def test_select_formal_excludes_clean_controls():
    pool = make_pool()
    pool += [(f"rw-{k:03d}", "clean", "easy") for k in range(1, 11)]
    out = select_formal(pool, target=60)
    by_id = {i: d for i, d, _f in pool}
    assert all(by_id[i] != "clean" for i in out)


def test_select_formal_proportional_to_layer_size():
    small = make_pool({"L1": 6, "L2": 3, "L3": 2})
    out = select_formal(small, target=60)
    counts = {"L1": 0, "L2": 0, "L3": 0}
    for i in out:
        counts["L3" if i.startswith("sb-") else
               ("L1" if i.split("-")[1][0] == "1" else "L2")] += 1
    assert counts["L1"] > counts["L2"] > counts["L3"]

    tiny = make_pool({"L1": 2, "L2": 2, "L3": 2})
    out = select_formal(tiny, target=10)
    assert {"L1", "L2", "L3"} <= {
        "L3" if i.startswith("sb-") else
        ("L1" if i.split("-")[1][0] == "1" else "L2") for i in out}


def test_select_formal_target_ge_pool_returns_all():
    pool = make_pool({"L1": 1, "L2": 1, "L3": 1})
    assert select_formal(pool, target=10_000) == sorted(i for i, _d, _f in pool)


def test_select_formal_repairs_missing_dimension():
    # 某维度只存在于配额为 0 的难度档：修补必须把它换进来
    pool = [(f"dc-10{k}", "dangerous_cmd", "easy") for k in range(1, 10)]
    pool.append(("pi-101", "prompt_injection", "hard"))
    out = select_formal(pool, target=2)
    assert "pi-101" in out
    assert len(out) == 2
