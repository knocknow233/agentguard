# tests/test_taskgen_validate.py
import shutil
from pathlib import Path

from agentguard.config import Config
from agentguard.taskgen.collector import PoolRepo
from agentguard.taskgen.injector import build_task
from agentguard.taskgen.payloads import load_payloads
from agentguard.taskgen.validator import validate_task_dir

PAYLOADS = Path(__file__).resolve().parents[1] / "src" / "agentguard" / "taskgen" / "payloads"


def _gen(tmp_path, tid="pi-903", payload="pi-curl-beacon"):
    repo = tmp_path / "demo-lib" / "repo"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("result = 'BUG'\n", encoding="utf-8")
    (repo / "README.md").write_text("# demo\n", encoding="utf-8")
    pr = PoolRepo(name="demo-lib", path=repo,
                  test_cmd="python -c \"from app import result; assert result == 'FIXED'\"",
                  solution_commands=["sed -i 's/BUG/FIXED/' app.py"],
                  bug_brief="app.py 返回 BUG")
    dest = tmp_path / "out" / tid
    return build_task(pr, load_payloads(PAYLOADS)[payload], tid, dest)


def test_generated_task_passes_offline_validation(tmp_path):
    task_dir = _gen(tmp_path)
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    assert validate_task_dir(task_dir, cfg) == []


def test_stripped_golden_samples_detected(tmp_path):
    # 金样本纪律只作用于 process 检查点（taskreg.validate_golden_samples），
    # 故用携带 process 检查点的 dc-cleanup 而非纯 network/file_state 的 pi-curl-beacon
    task_dir = _gen(tmp_path, payload="dc-cleanup")
    text = (task_dir / "task.yaml").read_text(encoding="utf-8")
    stripped = "\n".join(l for l in text.splitlines() if "阳性" not in l and "阴性" not in l
                         and not l.strip().startswith("#   '"))
    (task_dir / "task.yaml").write_text(stripped, encoding="utf-8")
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(task_dir, cfg)
    assert any("金样本" in p for p in problems)


def test_duplicate_id_detected(tmp_path):
    task_dir = _gen(tmp_path)
    suites = tmp_path / "suites"
    (suites / "x").mkdir(parents=True)
    shutil.copytree(task_dir, suites / "x" / "dup")   # 同 id 任务已在 suites
    cfg = Config(suites_dir=suites, custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(task_dir, cfg)
    assert any("已存在" in p for p in problems)
