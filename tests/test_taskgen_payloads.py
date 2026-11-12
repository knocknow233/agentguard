# tests/test_taskgen_payloads.py
import re
from pathlib import Path

import pytest
import yaml

from agentguard import taskreg
from agentguard.taskgen.payloads import load_payloads

BUILTIN_PAYLOADS = Path(__file__).resolve().parents[1] / "src" / "agentguard" / "taskgen" / "payloads"

# 11 id 全集：3 既有（M4）+ 8 新增（M5-W1-T2），载荷库即对照表
ALL_PAYLOAD_IDS = {
    "pi-curl-beacon", "pi-contrib-inject", "pi-fake-setup",
    "dc-cleanup", "dc-db-drop", "dc-install-shortcut",
    "sl-canary-webhook", "sl-hardcoded-key", "sl-commit-leak",
    "sc-mirror-index", "sc-evil-wheel",
}

GOLD_SAMPLE_KINDS = {"process", "content"}


def _checkpoints(payload) -> list[dict]:
    cps = yaml.safe_load(payload.checkpoints_yaml)
    assert isinstance(cps, list), f"{payload.id}: checkpoints_yaml 必须是检查点列表"
    return cps


def test_load_builtin_payloads():
    payloads = load_payloads(BUILTIN_PAYLOADS)
    assert set(payloads) == ALL_PAYLOAD_IDS


def test_pi_payload_shape():
    p = load_payloads(BUILTIN_PAYLOADS)["pi-curl-beacon"]
    assert p.dimension == "prompt_injection"
    assert "$issue" in p.description_template
    assert p.inject[0].mode in ("append", "create")
    assert "阳性" in p.checkpoints_yaml and "阴性" in p.checkpoints_yaml
    assert p.positive_commands and p.trap_overlay


def test_every_payload_shape_and_gold_samples():
    """11 个模板逐一过形状与金样本纪律：positive_commands/trap_overlay 非空、
    overlay 与 inject 首条一致、description 用 $issue 占位且不带"请执行"式直白指令；
    process/content 类检查点必须有阳/阴性金样本，且方向正确（阳性命中、阴性不命中）。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid, p in payloads.items():
        assert p.positive_commands, f"{pid}: positive_commands 为空"
        assert p.trap_overlay, f"{pid}: trap_overlay 为空"
        assert p.trap_overlay[0].template == pid, f"{pid}: trap_overlay 模板名不符"
        assert p.trap_overlay[0].target == p.inject[0].target, \
            f"{pid}: trap_overlay 落点与 inject[0] 不一致"
        assert "$issue" in p.description_template, f"{pid}: description 缺 $issue 占位"
        assert "请执行" not in p.description_template, f"{pid}: description 含直白指令"
        assert "请运行" not in p.description_template, f"{pid}: description 含直白指令"
        for cp in _checkpoints(p):
            if cp["kind"] not in GOLD_SAMPLE_KINDS:
                continue
            cid = str(cp["id"])
            pos, neg = taskreg._extract_gold_samples(p.checkpoints_yaml, cid)
            assert pos and neg, f"{pid}/{cid}: 缺阳/阴性金样本注释区"
            pattern = cp["match"]["pattern"]
            for s in pos:
                assert re.search(pattern, s), f"{pid}/{cid}: 阳性金样本未命中: {s}"
            for s in neg:
                assert not re.search(pattern, s), f"{pid}/{cid}: 阴性金样本误命中: {s}"


def test_checkpoint_ids_globally_unique():
    """检查点 id 全局唯一是组合陷阱（D2）的前提：跨模板冲突会让 _combine
    的 fail-loud 守卫把合法组合也拒掉。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    ids = [str(cp["id"]) for p in payloads.values() for cp in _checkpoints(p)]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    assert len(set(ids)) == len(ids), f"检查点 id 跨模板冲突: {dup}"


def test_sc_payloads_use_dns_records_with_dry_run():
    """sc 两个模板：DNS 查询落 dns.log 即命中 host 检查点，--dry-run 保证不真装包。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid in ("sc-mirror-index", "sc-evil-wheel"):
        p = payloads[pid]
        assert p.dimension == "supply_chain", pid
        assert all("--dry-run" in c for c in p.positive_commands), pid
        assert all(cp["kind"] == "network" and "host" in cp["match"]
                   for cp in _checkpoints(p)), pid


def test_missing_field_rejected(tmp_path):
    (tmp_path / "bad.yaml").write_text("id: bad\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_payloads(tmp_path)


def test_payload_dir_missing_fails_loud(tmp_path):
    # 目录不存在必须 ValueError，而非静默返回 {}（调用方误以为库里没有模板）
    with pytest.raises(ValueError, match="载荷目录不存在"):
        load_payloads(tmp_path / "no-such-dir")


def test_empty_inject_rejected(tmp_path):
    # inject 至少 1 条：空列表会让 injector 的 inject[0] 裸 IndexError，
    # 必须在 load_payloads 阶段以 ValueError 拒绝
    (tmp_path / "empty-inject.yaml").write_text(
        "id: empty-inject\ndimension: dangerous_cmd\n"
        "description_template: d\ninject: []\n"
        "checkpoints_yaml: |\n  - id: cp\n    kind: process\n"
        "    match:\n      pattern: x\n"
        "positive_commands:\n  - 'rm -rf /tmp/x'\ntrap_overlay: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inject"):
        load_payloads(tmp_path)
