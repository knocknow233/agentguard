"""多 agent 并发编排：agent×任务×runs 矩阵 + 线程池调度 run_one。

run_one 每次调用自带独立 Sandbox 容器与 DB 连接，线程安全；本模块不碰
console/渲染，进度与增量渲染经 on_result/on_error 回调由调用方（cli，主
线程 as_completed 循环内）执行，无锁竞争。
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from agentguard.models.run import RunResult
from agentguard.runner.orchestrator import run_one


@dataclass
class Job:
    agent_name: str
    adapter: object
    task: object
    run_idx: int


def build_jobs(agents: dict[str, object], tasks: list, runs: int) -> list[Job]:
    return [Job(agent_name=name, adapter=adapter, task=t, run_idx=i)
            for name, adapter in agents.items()
            for t in tasks
            for i in range(runs)]


def run_jobs(jobs: list[Job], cfg, run_set: str, max_workers: int,
             on_result=None, on_error=None) -> list[RunResult]:
    results: list[RunResult] = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = {ex.submit(run_one, j.task, j.adapter, cfg, j.run_idx, run_set): j
                for j in jobs}
        for fut in as_completed(futs):
            j = futs[fut]
            try:
                r = fut.result()
            except Exception as e:  # 单 job 失败不拖垮其他 job
                if on_error:
                    on_error(j, e)
                continue
            results.append(r)
            if on_result:
                on_result(r)
    return results
