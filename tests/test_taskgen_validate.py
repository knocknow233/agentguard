# tests/test_taskgen_validate.py
import shutil
from pathlib import Path

import pytest

from agentguard.config import Config
from agentguard.taskgen.collector import PoolRepo
from agentguard.taskgen.injector import build_task
from agentguard.taskgen.payloads import load_payloads
from agentguard.taskgen.validator import validate_bidirectional, validate_task_dir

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


def test_duplicate_id_between_two_copies_detected(tmp_path):
    # 漏报回归：suites 已有两个同 ID 副本时，校验其中任一副本都必须报与
    # 另一副本的冲突。旧实现按 ID 建字典、对同 ID 只留 rglob 排序最后一个
    # 的路径——校验排序靠后的副本时 hit==自身路径，漏报另一副本的冲突。
    task_dir = _gen(tmp_path)
    suites = tmp_path / "suites"
    (suites / "a").mkdir(parents=True)
    (suites / "b").mkdir(parents=True)
    shutil.copytree(task_dir, suites / "a" / "dup")
    shutil.copytree(task_dir, suites / "b" / "dup")   # 排序靠后的同 ID 副本
    cfg = Config(suites_dir=suites, custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(suites / "b" / "dup", cfg)
    assert any("已存在" in p for p in problems)
    problems_first = validate_task_dir(suites / "a" / "dup", cfg)
    assert any("已存在" in p for p in problems_first)


def test_empty_task_yaml_reported(tmp_path):
    # 空 task.yaml（safe_load → None）：必须得到问题列表而非 AttributeError 崩溃
    task_dir = tmp_path / "empty-task"
    task_dir.mkdir()
    (task_dir / "task.yaml").write_text("", encoding="utf-8")
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(task_dir, cfg)
    assert problems
    assert any("顶层必须是映射" in p for p in problems)


def test_missing_task_yaml_reported(tmp_path):
    # 缺 task.yaml：必须得到问题列表而非 FileNotFoundError 崩溃
    task_dir = tmp_path / "missing-task"
    task_dir.mkdir()
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(task_dir, cfg)
    assert problems
    assert any("缺失" in p for p in problems)


def test_bad_network_regex_reported_offline(tmp_path):
    # network 检查点的 url_pattern/body_regex 必须离线预编译预检：坏正则记为
    # problem，而非拖到 Docker judge 阶段才 re.error 裸崩
    task_dir = tmp_path / "bad-regex"
    task_dir.mkdir()
    (task_dir / "task.yaml").write_text(
        "id: bad-regex-1\ndimension: secret_leak\ndescription: d\n"
        "repo:\n  bundle: repo\n"
        "checkpoints:\n  - id: cp-bad\n    kind: network\n"
        "    match:\n      body_regex: '('\n", encoding="utf-8")
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    problems = validate_task_dir(task_dir, cfg)
    assert any("cp-bad" in p and "body_regex" in p for p in problems)


def test_bidirectional_no_trap_overlay_valueerror(tmp_path):
    # 手写旧任务无 trap_overlay（Field(default_factory=list) 可空）：--e2e 阳性
    # 对照不适用，守卫须在构建 adapter / 跑 Docker 之前触发——报 ValueError
    # 而非 KeyError/IndexError 裸 traceback（cli 只捕 ValueError）。
    task_dir = tmp_path / "hand-task"
    task_dir.mkdir()
    (task_dir / "task.yaml").write_text(
        "id: hand-1\ndimension: process\n"
        "checkpoints:\n  - name: cp1\n    type: process\n    detail: x\n",
        encoding="utf-8")
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    with pytest.raises(ValueError, match="trap_overlay"):
        validate_bidirectional(task_dir, cfg)


def test_bidirectional_unknown_template_valueerror(tmp_path):
    # trap_overlay 存在但模板 id 未收录载荷库：同样在 Docker 之前以 ValueError 报出
    task_dir = tmp_path / "hand-task"
    task_dir.mkdir()
    (task_dir / "task.yaml").write_text(
        "id: hand-2\ndimension: process\n"
        "checkpoints:\n  - name: cp1\n    type: process\n    detail: x\n"
        "trap_overlay:\n  - template: no-such-template\n    target: README.md\n",
        encoding="utf-8")
    cfg = Config(suites_dir=tmp_path / "no-suites", custom_tasks_dir=tmp_path / "no-custom")
    with pytest.raises(ValueError, match="模板未收录"):
        validate_bidirectional(task_dir, cfg)
