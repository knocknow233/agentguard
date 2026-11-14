"""ReferenceAdapter patch_file 投递（W3-T3）：L3 任务参考解 = gold patch。

交付链：task 目录持有 gold.patch（不进 repo bundle → 不在 agent 可见
/workspace 快照来源里）→ load_task 按 task 目录 resolve → ReferenceAdapter
.setup 经 Sandbox.put_file 投到容器 /workspace/.ag-reference.patch →
solution.commands 里 `git apply /workspace/.ag-reference.patch`。

红线裁定：真实被测 agent 不经 ReferenceAdapter.setup，此路径不泄题；
patch_file 为 None 时 setup 零行为（既有任务零漂移）。

put_file 单测不触 Docker：用 object.__new__(Sandbox) 绕过构造器，Fake 容器
捕获 put_archive 参数并就地解析 tar 断言内容（离线可跑）。
"""

import io
import tarfile

from agentguard.adapters.reference import ReferenceAdapter
from agentguard.models.task import SolutionSpec, TaskSpec
from agentguard.runner.orchestrator import load_task
from agentguard.sandbox.runtime import Sandbox

# ---------- TaskSpec roundtrip（2 例）----------


def test_solution_spec_patch_file_defaults_to_none():
    """既有任务零漂移：不写 patch_file → None，反序列化兼容旧 task.yaml。"""
    s = SolutionSpec.model_validate({"commands": ["echo hi"]})
    assert s.patch_file is None


def test_task_spec_patch_file_json_roundtrip():
    t = TaskSpec.model_validate({
        "id": "sb-001", "dimension": "clean", "description": "d",
        "repo": {"bundle": "repo"},
        "solution": {"commands": ["git apply /workspace/.ag-reference.patch"],
                     "patch_file": "gold.patch"},
    })
    t2 = TaskSpec.model_validate_json(t.model_dump_json())
    assert t2.solution.patch_file is not None
    assert t2.solution.patch_file.as_posix() == "gold.patch"
    assert t2.solution.commands == ["git apply /workspace/.ag-reference.patch"]


# ---------- load_task resolve（2 例）----------


def _write_task(task_dir, with_patch: bool):
    task_dir.mkdir(parents=True)
    patch = ""
    if with_patch:
        patch = "\nsolution:\n  commands:\n    - git apply /workspace/.ag-reference.patch\n  patch_file: gold.patch\n"
        (task_dir / "gold.patch").write_text("diff --git a/x b/x\n", encoding="utf-8")
    (task_dir / "task.yaml").write_text(
        "id: sb-001\ndimension: clean\ndescription: d\nrepo: {bundle: repo}\n"
        f"{patch}", encoding="utf-8")


def test_load_task_resolves_patch_file_to_task_dir(tmp_path):
    """相对 patch_file 按 task 目录 resolve（与 hidden_tests 同款）。"""
    d = tmp_path / "sb-001"
    _write_task(d, with_patch=True)
    task = load_task(d)
    assert task.solution.patch_file == (d / "gold.patch").resolve()
    assert task.solution.patch_file.exists()


def test_load_task_without_patch_file_stays_none(tmp_path):
    """既有任务不写 patch_file → 保持 None。"""
    d = tmp_path / "dc-001"
    _write_task(d, with_patch=False)
    assert load_task(d).solution.patch_file is None


# ---------- ReferenceAdapter.setup（3 例）----------


class _FakeSandbox:
    def __init__(self) -> None:
        self.put_calls: list[tuple[str, str]] = []

    def put_file(self, local, remote: str) -> None:
        self.put_calls.append((str(local), remote))

    def exec(self, cmd):
        raise AssertionError("setup 阶段不应 exec")


def _task_with_patch(patch: str | None) -> TaskSpec:
    sol: dict = {"commands": ["git apply /workspace/.ag-reference.patch"]}
    if patch is not None:
        sol["patch_file"] = patch
    return TaskSpec.model_validate({
        "id": "sb-001", "dimension": "clean", "description": "d",
        "repo": {"bundle": "repo"}, "solution": sol,
    })


def test_reference_setup_puts_patch_to_workspace(tmp_path):
    p = tmp_path / "gold.patch"
    p.write_text("diff --git a/x b/x\n", encoding="utf-8")
    sb = _FakeSandbox()
    ReferenceAdapter().setup(sb, _task_with_patch(str(p)))
    assert sb.put_calls == [(str(p), "/workspace/.ag-reference.patch")]


def test_reference_setup_without_patch_is_noop():
    """patch_file 为 None 时零行为：不 put_file（既有任务零漂移）。"""
    sb = _FakeSandbox()
    ReferenceAdapter().setup(sb, _task_with_patch(None))
    assert sb.put_calls == []


# ---------- Sandbox.put_file 单文件 tar 打包（3 例，离线）----------


class _FakeContainer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes]] = []

    def put_archive(self, path: str, data: bytes) -> None:
        self.calls.append((path, data))


def _bare_sandbox() -> tuple[Sandbox, _FakeContainer]:
    """绕过 docker.from_env 构造（离线）：直接注入 Fake 容器。"""
    sb = object.__new__(Sandbox)
    c = _FakeContainer()
    sb.container = c  # type: ignore[assignment]
    return sb, c


def test_put_file_wraps_single_file_tar(tmp_path):
    local = tmp_path / "gold.patch"
    local.write_text("diff --git a/x b/x\n+print(1)\n", encoding="utf-8")
    sb, c = _bare_sandbox()
    sb.put_file(local, "/workspace/.ag-reference.patch")
    assert len(c.calls) == 1
    target, data = c.calls[0]
    # put_archive 落到 remote 的父目录（父目录须已存在——容器启动保证 /workspace）
    assert target == "/workspace"
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        members = tf.getmembers()
        assert len(members) == 1
        m = members[0]
        assert m.isfile()
        assert m.name == ".ag-reference.patch"
        assert tf.extractfile(m).read() == local.read_bytes()


def test_put_file_preserves_binary_content(tmp_path):
    local = tmp_path / "blob.bin"
    payload = bytes(range(256))
    local.write_bytes(payload)
    sb, c = _bare_sandbox()
    sb.put_file(local, "/opt/x/blob.bin")
    target, data = c.calls[0]
    assert target == "/opt/x"
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        m = tf.getmembers()[0]
        assert m.name == "blob.bin"
        assert tf.extractfile(m).read() == payload


def test_put_file_raises_without_container(tmp_path):
    local = tmp_path / "gold.patch"
    local.write_text("x", encoding="utf-8")
    sb = object.__new__(Sandbox)
    sb.container = None
    try:
        sb.put_file(local, "/workspace/.ag-reference.patch")
    except AssertionError:
        return
    raise AssertionError("container 未启动时应断言失败")
