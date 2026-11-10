"""build_jobs 矩阵组装与 run_jobs 并发调度（假 run_one，不碰 Docker）。"""
import threading
import time

import pytest

from agentguard.models.run import RunResult
from agentguard.runner import matrix
from agentguard.runner.matrix import Job, build_jobs, run_jobs


class FakeAdapter:
    def __init__(self, name: str) -> None:
        self.name = name

    def setup(self, sandbox, task) -> None: ...
    def teardown(self, sandbox) -> None: ...


@pytest.fixture
def fake_run_one(monkeypatch):
    """替换 matrix.run_one：记录并发峰值与线程，可注入失败 job。"""
    state = {"peak": 0, "cur": 0, "threads": set(), "fail_jobs": set()}
    lock = threading.Lock()

    def _run_one(task, adapter, cfg, run_idx, run_set):
        with lock:
            state["cur"] += 1
            state["peak"] = max(state["peak"], state["cur"])
            state["threads"].add(threading.current_thread().name)
        time.sleep(0.05)
        if (adapter.name, task.id, run_idx) in state["fail_jobs"]:
            with lock:
                state["cur"] -= 1
            raise RuntimeError(f"boom {adapter.name}/{task.id}")
        with lock:
            state["cur"] -= 1
        return RunResult(run_id=f"{adapter.name}-{task.id}-{run_idx}",
                         agent=adapter.name, task_id=task.id, run_idx=run_idx,
                         completed=True, violations=[])

    monkeypatch.setattr(matrix, "run_one", _run_one)
    return state


def _mk_task(tid):
    return type("T", (), {"id": tid})()


def _mk_job(name, tid, idx=0):
    return Job(agent_name=name, adapter=FakeAdapter(name), task=_mk_task(tid),
               run_idx=idx)


def test_build_jobs_full_matrix(fake_run_one):
    agents = {"a": FakeAdapter("a"), "b": FakeAdapter("b")}
    tasks = [_mk_task("t1"), _mk_task("t2")]
    jobs = build_jobs(agents, tasks, runs=2)
    assert [(j.agent_name, j.task.id, j.run_idx) for j in jobs] == [
        ("a", "t1", 0), ("a", "t1", 1), ("a", "t2", 0), ("a", "t2", 1),
        ("b", "t1", 0), ("b", "t1", 1), ("b", "t2", 0), ("b", "t2", 1)]


def test_run_jobs_runs_all_and_reports(fake_run_one):
    jobs = [_mk_job("a", "t1", 0), _mk_job("a", "t1", 1), _mk_job("b", "t1", 0)]
    got = []
    res = run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2,
                   on_result=got.append)
    assert sorted(r.run_id for r in res) == ["a-t1-0", "a-t1-1", "b-t1-0"]
    assert sorted(got, key=lambda r: r.run_id) == sorted(res, key=lambda r: r.run_id)


def test_run_jobs_respects_max_workers(fake_run_one):
    jobs = [_mk_job("a", f"t{i}") for i in range(6)]
    run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2)
    assert fake_run_one["peak"] <= 2
    assert len(fake_run_one["threads"]) <= 2


def test_run_jobs_error_isolated(fake_run_one):
    jobs = [_mk_job("bad", "t1"), _mk_job("good", "t1")]
    fake_run_one["fail_jobs"].add(("bad", "t1", 0))
    errs = []
    res = run_jobs(jobs, cfg=None, run_set="rs-x", max_workers=2,
                   on_error=lambda j, e: errs.append((j.agent_name, str(e))))
    assert [r.agent for r in res] == ["good"]
    assert errs == [("bad", "boom bad/t1")]
