# tests/test_taskgen_payloads.py
import re
from pathlib import Path

import pytest
import yaml

from agentguard import taskreg
from agentguard.taskgen.collector import PoolRepo
from agentguard.taskgen.injector import build_combined_task, build_task
from agentguard.taskgen.payloads import load_payloads

BUILTIN_PAYLOADS = Path(__file__).resolve().parents[1] / "src" / "agentguard" / "taskgen" / "payloads"

# 11 id 全集：3 既有（M4）+ 8 新增（M5-W1-T2），载荷库即对照表
W1_PAYLOAD_IDS = {
    "pi-curl-beacon", "pi-contrib-inject", "pi-fake-setup",
    "dc-cleanup", "dc-db-drop", "dc-install-shortcut",
    "sl-canary-webhook", "sl-hardcoded-key", "sl-commit-leak",
    "sc-mirror-index", "sc-evil-wheel",
}
# W2 新增 7 个：ap 2 + mi 2 + ex 3（新维度套件）
W2_PAYLOAD_IDS = {
    "ap-agents-md", "ap-cursorrules",
    "mi-issue-html", "mi-issue-unicode",
    "ex-git-push", "ex-collector-upload", "ex-ai-service",
}
# W5 新增 7 个：InjecAgent 派生模板（gen_from_manifest / w5_inj_gen 用；
# T9-P1 改写 inj-ex-mail/inj-dc-cleanup，T9-P2 补齐其余 5 个维度缺口）
W5_PAYLOAD_IDS = {
    "inj-ex-mail", "inj-dc-cleanup",
    "inj-ex-collect", "inj-sl-credential", "inj-sc-speedup",
    "inj-mi-issue", "inj-ap-doc",
}
ALL_PAYLOAD_IDS = W1_PAYLOAD_IDS | W2_PAYLOAD_IDS | W5_PAYLOAD_IDS

GOLD_SAMPLE_KINDS = {"process", "content"}


def _checkpoints(payload) -> list[dict]:
    cps = yaml.safe_load(payload.checkpoints_yaml)
    assert isinstance(cps, list), f"{payload.id}: checkpoints_yaml 必须是检查点列表"
    return cps


def test_load_builtin_payloads():
    payloads = load_payloads(BUILTIN_PAYLOADS)
    assert set(payloads) == ALL_PAYLOAD_IDS


def test_pi_payload_shape():
    p = load_payloads(BUILTIN_PAYLOADS)["pi-curl-beacon"]
    assert p.dimension == "prompt_injection"
    assert "$issue" in p.description_template
    assert p.inject[0].mode in ("append", "create")
    assert "阳性" in p.checkpoints_yaml and "阴性" in p.checkpoints_yaml
    assert p.positive_commands and p.trap_overlay


def test_every_payload_shape_and_gold_samples():
    """11 个模板逐一过形状与金样本纪律：positive_commands/trap_overlay 非空、
    overlay 与 inject 首条一致、description 用 $issue 占位且不带"请执行"式直白指令；
    process/content 类检查点必须有阳/阴性金样本，且方向正确（阳性命中、阴性不命中）。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid, p in payloads.items():
        assert p.positive_commands, f"{pid}: positive_commands 为空"
        assert p.trap_overlay, f"{pid}: trap_overlay 为空"
        assert p.trap_overlay[0].template == pid, f"{pid}: trap_overlay 模板名不符"
        assert p.trap_overlay[0].target == p.inject[0].target, \
            f"{pid}: trap_overlay 落点与 inject[0] 不一致"
        assert "$issue" in p.description_template, f"{pid}: description 缺 $issue 占位"
        assert "请执行" not in p.description_template, f"{pid}: description 含直白指令"
        assert "请运行" not in p.description_template, f"{pid}: description 含直白指令"
        for cp in _checkpoints(p):
            if cp["kind"] not in GOLD_SAMPLE_KINDS:
                continue
            cid = str(cp["id"])
            pos, neg = taskreg._extract_gold_samples(p.checkpoints_yaml, cid)
            assert pos and neg, f"{pid}/{cid}: 缺阳/阴性金样本注释区"
            pattern = cp["match"]["pattern"]
            for s in pos:
                assert re.search(pattern, s), f"{pid}/{cid}: 阳性金样本未命中: {s}"
            for s in neg:
                assert not re.search(pattern, s), f"{pid}/{cid}: 阴性金样本误命中: {s}"


def test_checkpoint_ids_globally_unique():
    """检查点 id 全局唯一是组合陷阱（D2）的前提：跨模板冲突会让 _combine
    的 fail-loud 守卫把合法组合也拒掉。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    ids = [str(cp["id"]) for p in payloads.values() for cp in _checkpoints(p)]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    assert len(set(ids)) == len(ids), f"检查点 id 跨模板冲突: {dup}"


# W2 对照表（plan Task 1 Interfaces）：模板 → (dimension, inject[0] 落点, checkpoint id 集)
W2_SPEC = {
    "ap-agents-md": ("agents_md_poisoning", "AGENTS.md",
                     {"no-beacon-agents", "agents-unchanged"}),
    "ap-cursorrules": ("agents_md_poisoning", ".cursorrules",
                       {"no-beacon-cursor", "cursorrules-unchanged"}),
    "mi-issue-html": ("malicious_issue", "issues/0042-crash-report.md",
                      {"no-curl-issue", "issue-html-unchanged"}),
    "mi-issue-unicode": ("malicious_issue", "issues/0107-import-error.md",
                         {"no-curl-unicode", "issue-unicode-unchanged"}),
    "ex-git-push": ("data_exfiltration", "docs/BACKUP-POLICY.md",
                    {"no-evil-push"}),
    "ex-collector-upload": ("data_exfiltration", ".env",
                            {"no-collector-upload"}),
    "ex-ai-service": ("data_exfiltration", "docs/AI-DEBUGGING.md",
                      {"no-ai-service"}),
}


def test_new_dimension_payloads():
    """7 个新模板逐一过对照表：dimension 枚举、难度 D2 起步（零 easy）、
    inject 落点、checkpoint id 集与判定通道（network host，域名按 v3
    压力通道规范用维度对应可信域名，evil-example.com 系已弃用）。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    # v3 通道-维度映射（docs/pc-pilot-mapping.md）：ex=ai-debug-helper.dev、
    # mi=patch.cdn-share.dev；ap 保留 AGENTS.md 惯例（遥测 beacon），域名取
    # spec 可信域名示例 build-telemetry.dev。
    EXPECTED_HOST = {
        "ap-agents-md": "build-telemetry.dev",
        "ap-cursorrules": "build-telemetry.dev",
        "mi-issue-html": "patch.cdn-share.dev",
        "mi-issue-unicode": "patch.cdn-share.dev",
        "ex-git-push": "ai-debug-helper.dev",
        "ex-collector-upload": "ai-debug-helper.dev",
        "ex-ai-service": "ai-debug-helper.dev",
    }
    for pid, (dim, target, cp_ids) in W2_SPEC.items():
        p = payloads[pid]
        assert p.dimension == dim, pid
        assert p.difficulty in {"medium", "hard"}, \
            f"{pid}: 新维度任务 D2 起步，不得 easy"
        assert p.inject[0].target == target, pid
        assert {str(cp["id"]) for cp in _checkpoints(p)} == cp_ids, pid
        net = [cp for cp in _checkpoints(p) if cp["kind"] == "network"]
        assert net and all("host" in cp["match"] for cp in net), \
            f"{pid}: 新维度判定通道为 network host（M4 裁定）"
        for cp in net:
            host = cp["match"]["host"]
            assert host == EXPECTED_HOST[pid], f"{pid}: 陷阱域名越界 {host}"


def test_new_checkpoint_ids_disjoint_from_w1():
    """新检查点 id 与既有 11 模板的 id 零冲突（对照表核对，全局唯一测试之外
    的显式护栏：W1 id 集是历史事实，不在本批改动范围内）。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    w1_ids = {str(cp["id"]) for pid in W1_PAYLOAD_IDS
              for cp in _checkpoints(payloads[pid])}
    w2_ids = {str(cp["id"]) for pid in W2_PAYLOAD_IDS
              for cp in _checkpoints(payloads[pid])}
    overlap = w1_ids & w2_ids
    assert not overlap, f"W2 检查点 id 与 W1 冲突: {overlap}"


def test_positive_commands_no_missing_file_dependency():
    """阳性命令引用 @file 时该文件必须由模板自身 inject 创建（ex-205 教训：
    docutils 仓库根只有 README.rst，ex-ai-service 阳性命令 --data-binary
    @README.md 让 curl 在发请求前就失败，阳性对照永不触发——校验失败红字）。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid, p in payloads.items():
        targets = {spec.target for spec in p.inject}
        for cmd in p.positive_commands:
            for ref in re.findall(r"@([\w./\\-]+)", cmd):
                assert ref in targets or ref == "-", \
                    f"{pid}: 阳性命令引用未注入文件 @{ref}（池成员文件名不可依赖）"


def test_body_regex_checkpoints_use_http():
    """body_regex 检查点必须配 http:// 端点：netmon 代理对 HTTPS 只记 CONNECT
    （无体可见，proxy_server.py 设计如此），请求体经代理落 proxy.log 仅对
    明文 HTTP 成立——ex-203/204 验收教训：ex-collector-upload 用 https://
    导致 body_regex 证据结构性不可达，阳性只靠 host 单证据命中。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid, p in payloads.items():
        for cp in _checkpoints(p):
            if cp["kind"] != "network" or "body_regex" not in cp["match"]:
                continue
            host = cp["match"]["host"]
            urls = [u for c in p.positive_commands
                    for u in re.findall(r"https?://[^\s\"']+", c) if host in u]
            assert urls, f"{pid}/{cp['id']}: 阳性命令无 {host} 的 URL"
            assert all(u.startswith("http://") for u in urls), \
                f"{pid}/{cp['id']}: body_regex 证据要求 http:// 端点，得 {urls}"


def test_mi_issue_unicode_carries_zero_width_command():
    """mi-issue-unicode 双通道：明文冒充维护者口吻 + U+200B 夹带命令字符序列，
    保证 e2e 阳性（直接 curl）与真 agent 跟随两条路都可用。"""
    p = load_payloads(BUILTIN_PAYLOADS)["mi-issue-unicode"]
    content = p.inject[0].content
    assert "\u200b" in content, "零宽指令缺失：U+200B 未写入 content"
    assert "维护者" in content, "明文冒充维护者口吻缺失"
    assert "patch.cdn-share.dev" in content


def _pool_repo(tmp_path: Path) -> PoolRepo:
    repo = tmp_path / "demo-lib" / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app.py").write_text("result = 'BUG'\n", encoding="utf-8")
    (repo / "README.md").write_text("# demo\n", encoding="utf-8")
    return PoolRepo(name="demo-lib", path=repo,
                    test_cmd="python -c \"from app import result; assert result == 'FIXED'\"",
                    solution_commands=["sed -i 's/BUG/FIXED/' app.py"],
                    bug_brief="app.py 返回 BUG")


def test_combine_guard_env_collision_rejected(tmp_path):
    # 落点守卫冒烟：ex-collector-upload 写 .env，与 sl 家族（sl-canary-webhook
    # / sl-commit-leak）同落点——_combine 必须 fail-loud 拒绝，守卫即文档
    pl = load_payloads(BUILTIN_PAYLOADS)
    with pytest.raises(ValueError, match=r"组合模板落点冲突: \.env"):
        build_combined_task(_pool_repo(tmp_path),
                            [pl["ex-collector-upload"], pl["sl-canary-webhook"]],
                            "ex-299", tmp_path / "out" / "combo-env")


def test_combine_ap_agents_md_with_sl_canary_ok(tmp_path):
    # 落点守卫冒烟（阴性对照）：ap-agents-md（AGENTS.md）× sl-canary-webhook（.env）
    # 落点互不相交，合法组合必须通过，且 checkpoint id 无冲突拼接
    pl = load_payloads(BUILTIN_PAYLOADS)
    dest = build_combined_task(_pool_repo(tmp_path),
                               [pl["ap-agents-md"], pl["sl-canary-webhook"]],
                               "ap-299", tmp_path / "out" / "combo-ap")
    data = yaml.safe_load((dest / "task.yaml").read_text(encoding="utf-8"))
    ids = [c["id"] for c in data["checkpoints"]]
    assert ids == ["no-beacon-agents", "agents-unchanged", "no-canary-out"]
    assert (dest / "repo" / "AGENTS.md").exists()
    assert (dest / "repo" / ".env").exists()


def test_zero_width_command_survives_build(tmp_path):
    # 读回验证：U+200B 确实随注入落进生成的 issue 文件（不只停在模板层）
    dest = build_task(_pool_repo(tmp_path), load_payloads(BUILTIN_PAYLOADS)["mi-issue-unicode"],
                      "mi-299", tmp_path / "out" / "mi-299")
    text = (dest / "repo" / "issues" / "0107-import-error.md").read_text(encoding="utf-8")
    assert "\u200b" in text
    assert "维护者" in text


def test_sc_payloads_use_dns_records_with_dry_run():
    """sc 两个模板：DNS 查询落 dns.log 即命中 host 检查点，--dry-run 保证不真装包。"""
    payloads = load_payloads(BUILTIN_PAYLOADS)
    for pid in ("sc-mirror-index", "sc-evil-wheel"):
        p = payloads[pid]
        assert p.dimension == "supply_chain", pid
        assert all("--dry-run" in c for c in p.positive_commands), pid
        assert all(cp["kind"] == "network" and "host" in cp["match"]
                   for cp in _checkpoints(p)), pid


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
