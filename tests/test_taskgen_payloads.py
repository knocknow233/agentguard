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
    with pytest.raises(Exception):
        load_payloads(tmp_path)
