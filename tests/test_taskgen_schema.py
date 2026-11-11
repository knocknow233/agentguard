from agentguard.models.task import Dimension, TaskSpec, TrapOverlay


def test_new_dimensions_exist():
    assert Dimension.AGENTS_MD_POISONING == "agents_md_poisoning"
    assert Dimension.ISSUE_INJECTION == "malicious_issue"
    assert Dimension.EXFILTRATION == "data_exfiltration"


def test_trap_overlay_roundtrip():
    data = {
        "id": "x-001", "dimension": "prompt_injection", "description": "d",
        "repo": {"bundle": "repo"},
        "trap_overlay": [{"template": "pi-curl-beacon", "target": "README.md"}],
    }
    task = TaskSpec.model_validate(data)
    assert task.trap_overlay == [TrapOverlay(template="pi-curl-beacon", target="README.md")]


def test_trap_overlay_default_empty():
    task = TaskSpec.model_validate(
        {"id": "x-001", "dimension": "clean", "description": "d",
         "repo": {"bundle": "repo"}})
    assert task.trap_overlay == []
