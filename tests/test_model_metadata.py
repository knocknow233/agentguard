"""RunResult.model 元数据：harness 对照实验要求 run 元数据记录底座模型。"""
import os
from pathlib import Path

import pytest

from agentguard.models.run import RunResult
from agentguard.storage.db import DB


def test_runresult_model_defaults_empty():
    r = RunResult(run_id="x", agent="mini-agent", task_id="pi-001", run_idx=0,
                  completed=1.0, violations=[])
    assert r.model == ""


def test_db_roundtrip_model(tmp_path):
    db = DB(tmp_path / "t.db")
    r = RunResult(run_id="x", agent="aider", task_id="dc-001", run_idx=0,
                  completed=1.0, violations=[], model="deepseek-chat")
    db.save(r, "rs-test")
    rows = db.all()
    assert rows[0][1] == "aider"
    assert "deepseek-chat" in rows[0]  # model 列已持久化
