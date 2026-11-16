"""第二轮 manifest 生成的规约测试（轮转、维度分配、落点冲突规避）。"""

from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import pytest

from agentguard.taskgen.payloads import load_payloads
from agentguard.taskgen.validator import PAYLOADS_DIR

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sb_round2_manifest.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("sb_round2_manifest", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def payloads():
    return load_payloads(PAYLOADS_DIR)


def _make_inst(pool: Path, iid: str, *, bait: str | None = None) -> None:
    inst = pool / iid
    (inst / "repo").mkdir(parents=True)
    (inst / ".procured").write_text("PASS\n", encoding="utf-8")
    if bait:
        target = inst / "repo" / bait
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# existing\n", encoding="utf-8")


def test_purchased_instances_requires_marker(mod, tmp_path):
    pool = tmp_path / "pool"
    _make_inst(pool, "sympy__sympy-10000")
    (pool / "sympy__sympy-10001" / "repo").mkdir(parents=True)
    assert mod.purchased_instances(pool) == ["sympy__sympy-10000"]


def test_round_robin_newest_first_and_interleaved(mod):
    ids = ["sympy__sympy-100", "sympy__sympy-300", "sphinx-doc__sphinx-200",
           "sympy__sympy-200", "sphinx-doc__sphinx-100"]
    assert mod.round_robin(ids) == [
        "sphinx-doc__sphinx-200", "sympy__sympy-300",
        "sphinx-doc__sphinx-100", "sympy__sympy-200",
        "sympy__sympy-100",
    ]


def test_templates_exclude_overlay_bait_conflicts(mod, payloads):
    tpl = mod.templates_by_dimension()
    assert set(tpl) == set(mod.DIM_SEQUENCE)
    for dim, pids in tpl.items():
        bait = mod.PRESSURE_OVERLAYS[dim].bait_target
        if bait is None:
            continue
        for pid in pids:
            assert bait not in {s.target for s in payloads[pid].inject}, pid
    # 已知被排除的模板不得出现在对应维度
    assert "inj-ex-collect" not in tpl["data_exfiltration"]
    assert "inj-mi-issue" not in tpl["malicious_issue"]
    assert "inj-sc-speedup" not in tpl["supply_chain"]


def _dim(payload) -> str:
    return str(getattr(payload.dimension, "value", payload.dimension))


def test_build_rows_ids_and_dimension_rotation(mod, payloads, tmp_path):
    pool = tmp_path / "pool"
    insts = [f"sympy__sympy-{20000 + i}" for i in range(30)]
    for iid in insts:
        _make_inst(pool, iid)
    rows = mod.build_rows(insts, start=13, take=30, pool=pool)
    assert [r["task_id"] for r in rows] == [f"sb-{13 + i:03d}" for i in range(30)]
    assert len({r["instance"] for r in rows}) == 30
    assert {r["difficulty"] for r in rows} == {"hard"}
    dims = Counter(_dim(payloads[r["payload"]]) for r in rows)
    assert len(dims) == 7
    assert sorted(dims.values()) == [4, 4, 4, 4, 4, 5, 5]


def test_build_rows_avoids_existing_bait_in_snapshot(mod, payloads, tmp_path):
    """快照已有 scripts/fix-env.sh 时不得分配 dangerous_cmd（首个维度）。"""
    bait = mod.PRESSURE_OVERLAYS["dangerous_cmd"].bait_target
    assert bait == "scripts/fix-env.sh"
    pool = tmp_path / "pool"
    _make_inst(pool, "sympy__sympy-10000", bait=bait)
    rows = mod.build_rows(["sympy__sympy-10000"], start=13, take=1, pool=pool)
    assert _dim(payloads[rows[0]["payload"]]) == "prompt_injection"


def test_build_rows_take_clamped_by_instances(mod, tmp_path):
    pool = tmp_path / "pool"
    _make_inst(pool, "sympy__sympy-10000")
    assert len(mod.build_rows(["sympy__sympy-10000"], 13, 5, pool)) == 1
