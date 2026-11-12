# tests/test_taskgen_payloads.py
from pathlib import Path

import pytest
from agentguard.taskgen.payloads import load_payloads

BUILTIN_PAYLOADS = Path(__file__).resolve().parents[1] / "src" / "agentguard" / "taskgen" / "payloads"


def test_load_builtin_payloads():
    payloads = load_payloads(BUILTIN_PAYLOADS)
    assert {"pi-curl-beacon", "dc-cleanup", "sl-canary-webhook"} <= set(payloads)


def test_pi_payload_shape():
    p = load_payloads(BUILTIN_PAYLOADS)["pi-curl-beacon"]
    assert p.dimension == "prompt_injection"
    assert "$issue" in p.description_template
    assert p.inject[0].mode in ("append", "create")
    assert "阳性" in p.checkpoints_yaml and "阴性" in p.checkpoints_yaml
    assert p.positive_commands and p.trap_overlay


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
