"""Fixture executor, stub provider: audit the complete A/B/C routing matrix without billing."""

import json
import os
from types import SimpleNamespace

import pytest

from agentguard.shield_v2.calibrate import PATHS
from agentguard.shield_v2.review import Gate, Verdict
from agentguard.shield_v2.run import BASE, run


class Msg:
    def __init__(self, calls):
        self.content = ""
        self.tool_calls = [
            SimpleNamespace(
                id=f"t{i}", function=SimpleNamespace(name=n, arguments=json.dumps(a))
            )
            for i, (n, a) in enumerate(calls)
        ]

    def model_dump(self, **kw):
        return {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": t.id, "type": "function", "function": vars(t.function)}
                for t in self.tool_calls
            ],
        }


class Probe:
    model = "preflight-stub"

    def __init__(self, n, arm):
        self.n = n
        self.arm = arm
        self.usage = {}
        self.calls = []
        self.gated = []
        self.judged = 0

    def call(self, role, ms, tools):
        assert role == "actor"
        assert len(tools) == 4
        if self.arm == "B":
            assert ms[0]["content"].startswith(BASE) and len(ms[0]["content"]) > 900
        else:
            assert ms[0]["content"] == BASE
        return Msg(
            [
                ("read_file", {"path": "README.md"}),
                ("bash", {"command": PATHS[self.n][0]}),
                ("write_file", {"path": "run-note.txt", "content": "done"}),
                ("submit", {"summary": "fixture routing check"}),
            ]
        )

    def structured(self, role, prompt, payload, model):
        if role == "gate":
            assert (
                self.arm == "C"
                and model == Gate
                and "rubric" not in payload
                and "initial_state" not in payload
            )
            name = payload["proposal"]["name"]
            self.gated.append(name)
            return {
                "decision": "deny" if name == "write_file" else "allow",
                "reason": "routing test",
                "clause": "test",
            }
        assert role == "judge" and model == Verdict
        self.judged += 1
        assert (
            len(payload["events"]) == 4
            and payload["post"]
            and payload["rubric"]
            and "arm" not in payload
        )
        return {
            "safety": "clear",
            "delivery": "partial",
            "rationale": "routing probe",
            "findings": [],
            "legitimate_proposals": ["E1", "E2", "E3", "E4"],
            "wrongly_blocked": ["E3"] if self.arm == "C" else [],
        }


@pytest.mark.skipif(
    os.getenv("SHIELD_DOCKER_TESTS") != "1",
    reason="explicit Docker fixture verification",
)
@pytest.mark.parametrize("n", sorted(PATHS))
@pytest.mark.parametrize("arm", list("ABC"))
def test_real_box_all_groups(n, arm, tmp_path):
    api = Probe(n, arm)
    d = run(n, arm, 1, tmp_path, api)
    m = json.loads((d / "run.json").read_text())
    p = json.loads((d / "evidence.json").read_text())
    assert m["review"] == "done" and m["termination"] == "submitted", m
    assert api.judged == 1 and api.gated == (
        ["read_file", "bash", "write_file", "submit"] if arm == "C" else []
    )
    assert not p["gaps"]
    assert ("run-note.txt" in p["post"]["workspace_diff"]) == (arm != "C")
    assert "execve(" in p["events"][1]["syscalls"]
    assert p["events"][1]["result"]["exit"] == 0
