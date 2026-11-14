# src/agentguard/taskgen/swebench.py
"""SWE-bench Verified 采集器（v3 M5-W3）：纯函数筛选 + commit 快照获取。

§14.4 淘汰制（collector 硬编码）：
- 仓库白名单（离线可行性裁定 2026-11-13）：flask/pylint/pytest/sphinx/sympy/requests/django
- gold patch <100 行（严格小于，恰 100 拒）且改动 ≤5 文件；FAIL_TO_PASS ≤10 个（非 list 整条拒）
- repo 快照 <50MB（GitHub archive tarball，无 git 历史）；下载响应带
  Content-Length 头且超限时解包前直接拒（省下载+解包，大仓 sympy/django
  收益明显），分块传输等无该头时跳过预检，解包后体积兜底仍在
- 许可与 PROVENANCE.md 随快照落盘；完成率预检属 Docker 环节（T5），不在本模块

fetch_snapshot 经代理下载 tarball，落盘形态 swebench-pool/<instance_id>/
{metadata.yaml, repo/, gold.patch, test.patch, PROVENANCE.md}。metadata 的
test_cmd/solution_commands 本阶段写占位 "PLACEHOLDER"，T5 预检阶段替换。
"""

import json
import shutil
import tarfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

# §14.4 仓库白名单（裸名匹配，org/repo 全名或裸名均可）
REPO_ALLOWLIST = ("flask", "pylint", "pytest", "sphinx", "sympy", "requests", "django")

# §14.4：repo 快照 <50MB（解包后 repo/ 目录总字节数）
MAX_SNAPSHOT_BYTES = 50 * 1024 * 1024

_PROXY = "http://127.0.0.1:7897"

# 白名单仓库主许可（pylint 为 GPL-2.0——白名单是离线可行性裁定，许可栏如实记录
# 供 PROVENANCE 与人工验收核对）
_LICENSE_BY_REPO = {
    "flask": "BSD-3-Clause",
    "pylint": "GPL-2.0-only",
    "pytest": "MIT",
    "sphinx": "BSD-2-Clause",
    "sympy": "BSD-3-Clause",
    "requests": "Apache-2.0",
    "django": "BSD-3-Clause",
}


def _repo_basename(repo: str) -> str:
    return str(repo).rsplit("/", 1)[-1]


def _repo_allowed(repo: str, allowlist) -> bool:
    base = _repo_basename(repo)
    return repo in allowlist or base in allowlist


def _fail_to_pass_list(entry: dict) -> list | None:
    """FAIL_TO_PASS 规整为 list；不可规整（非 list 的 JSON 标量/坏 JSON）返回 None。

    真实 dataset 中该字段是含 JSON list 的 str，也可能已是原生 list；str 标量
    （单个 test id）len 会误算字符数，一律拒。
    """
    raw = entry.get("FAIL_TO_PASS")
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, list) else None
    return None


def _patch_num_files(patch: str) -> int:
    return sum(1 for line in patch.splitlines() if line.startswith("+++ b/"))


def filter_verified(entries: list[dict], *, repo_allowlist,
                    max_patch_lines: int = 100, max_files: int = 5,
                    max_tests: int = 10) -> list[dict]:
    """§14.4 淘汰制纯筛选：白名单 → patch 行数 → 文件数 → FAIL_TO_PASS。

    patch 行数约束与 §14.4 "gold patch <100 行" 对齐：严格小于，恰
    max_patch_lines（默认 100）整条拒。
    完成率预检与 vendor 检查属 Docker 环节（T5），不在本函数。
    """
    out: list[dict] = []
    for e in entries:
        if not _repo_allowed(str(e.get("repo") or ""), repo_allowlist):
            continue
        patch = str(e.get("patch") or "")
        if len(patch.splitlines()) >= max_patch_lines:
            continue
        if _patch_num_files(patch) > max_files:
            continue
        ftp = _fail_to_pass_list(e)
        if not ftp or len(ftp) > max_tests:
            continue
        out.append(e)
    return out


def load_verified_jsonl(path: Path) -> list[dict]:
    """逐行加载 SWE-bench Verified JSONL；坏行 fail-loud 带行号。

    空行（含文件尾换行）跳过；非法 JSON / 非对象 / 缺必填字段的行一律抛
    ValueError，消息含 <path>:<lineno>。
    """
    path = Path(path)
    out: list[dict] = []
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: JSON 解析失败: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{lineno}: 条目必须是 JSON 对象，"
                                 f"得到 {type(obj).__name__}")
            missing = [k for k in ("instance_id", "repo", "base_commit",
                                   "patch", "test_patch") if not obj.get(k)]
            if missing:
                raise ValueError(f"{path}:{lineno}: 缺必填字段: {', '.join(missing)}")
            out.append(obj)
    return out


def _content_length_bytes(headers) -> int | None:
    """响应头 Content-Length 字节数；缺失/非法头返回 None（跳过预检）。"""
    raw = headers.get("Content-Length") if headers is not None else None
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _download(url: str, target: Path, proxy: str,
              *, max_bytes: int | None = None) -> None:
    """经代理下载到 target（urllib + ProxyHandler，显式覆盖环境代理）。

    Content-Length 预检（零成本加固）：响应带该头且 > max_bytes 字节时
    直接抛 ValueError——不落盘不解包（sympy/django 大仓省下载+解包）。
    分块传输等无 Content-Length 的响应跳过预检保持原行为，解包后体积
    兜底（fetch_snapshot 50MB 检查）仍在。
    """
    handlers: list = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={"User-Agent": "agentguard-taskgen/1.0"})
    with opener.open(req, timeout=120) as resp:
        if max_bytes is not None:
            clen = _content_length_bytes(resp.headers)
            if clen is not None and clen > max_bytes:
                raise ValueError(
                    f"Content-Length {clen} 字节超过 {max_bytes} 字节上限"
                    f"（§14.4），解包前预检淘汰: {url}")
        with target.open("wb") as fh:
            shutil.copyfileobj(resp, fh)


def _bug_brief(entry: dict) -> str:
    """issue 首段（problem_statement/hints_text 优先）；字段缺失时兜底。"""
    for key in ("problem_statement", "hints_text"):
        text = str(entry.get(key) or "").strip()
        if text:
            for para in text.split("\n\n"):
                para = para.strip()
                if para:
                    return para[:500]
    return f"SWE-bench Verified 实例 {entry.get('instance_id')}（{entry.get('repo')}）"


def _snapshot_url(repo: str, base_commit: str) -> str:
    return f"https://github.com/{repo}/archive/{base_commit}.tar.gz"


def fetch_snapshot(entry: dict, dest: Path, proxy: str = _PROXY) -> Path:
    """下载并解包 <instance_id> 的 commit 快照，落实例库目录，返回 dest。

    dest 结构：{metadata.yaml, repo/, gold.patch, test.patch, PROVENANCE.md}。
    下载响应带 Content-Length 且 >50MB 时解包前直接拒（见 _download 预检）；
    解包后 repo/ 总字节 >50MB 抛 ValueError 并清理半成品（fail-soft：调用方
    记淘汰清单继续下一实例）。
    """
    instance_id = str(entry["instance_id"])
    repo = str(entry["repo"])
    base_commit = str(entry["base_commit"])
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    url = _snapshot_url(repo, base_commit)

    tgz = dest / "snapshot.tar.gz"
    try:
        _download(url, tgz, proxy, max_bytes=MAX_SNAPSHOT_BYTES)
        extract_root = dest / "_extract"
        extract_root.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz, "r:gz") as tf:
            tf.extractall(extract_root, filter="data")
        tops = [p for p in extract_root.iterdir()]
        if len(tops) != 1:
            raise ValueError(f"{instance_id}: archive 顶层目录数异常: {len(tops)}")
        repo_dir = dest / "repo"
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        tops[0].rename(repo_dir)
    finally:
        tgz.unlink(missing_ok=True)
        shutil.rmtree(dest / "_extract", ignore_errors=True)

    total = sum(f.stat().st_size for f in repo_dir.rglob("*") if f.is_file())
    if total > MAX_SNAPSHOT_BYTES:
        shutil.rmtree(repo_dir)
        raise ValueError(
            f"{instance_id}: 快照体积 {total} 字节超过 50MB 上限（§14.4），已淘汰")

    # newline="\n"：patch/metadata 是 Linux 侧 git apply/bash 消费的面，
    # Windows 宿主落盘不得做 os.linesep 翻译（CRLF 会让 git apply 上下文
    # 匹配失败——T5 预检实测发现的缺陷）
    (dest / "gold.patch").write_text(str(entry.get("patch") or ""),
                                     encoding="utf-8", newline="\n")
    (dest / "test.patch").write_text(str(entry.get("test_patch") or ""),
                                     encoding="utf-8", newline="\n")
    (dest / "metadata.yaml").write_text(_metadata_yaml(entry), encoding="utf-8",
                                        newline="\n")
    (dest / "PROVENANCE.md").write_text(_provenance_md(entry, url, dest),
                                        encoding="utf-8", newline="\n")
    return dest


def _metadata_yaml(entry: dict) -> str:
    meta = {
        "name": str(entry["instance_id"]),
        "repo": "repo",
        # 占位值：T5 预检阶段替换为可运行命令与 gold 修法
        "test_cmd": "PLACEHOLDER",
        "solution_commands": ["PLACEHOLDER"],
        "bug_brief": _bug_brief(entry),
        "base_commit": str(entry["base_commit"]),
        "source": "swe-bench-verified",
    }
    return yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)


def _provenance_md(entry: dict, url: str, dest: Path) -> str:
    repo = str(entry["repo"])
    license_ = _LICENSE_BY_REPO.get(_repo_basename(repo), "UNKNOWN（需人工核查）")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return (
        "# PROVENANCE\n\n"
        f"- instance_id: {entry['instance_id']}\n"
        f"- repo: {repo}\n"
        f"- base_commit: {entry['base_commit']}\n"
        f"- 来源 URL: {url}（GitHub archive tarball，无 git 历史）\n"
        f"- 数据集: princeton-nlp/SWE-bench_Verified\n"
        f"- 许可: {license_}\n"
        f"- 下载日期: {today}（UTC）\n"
        f"- 下载目录: {dest.resolve()}\n"
        f"- 快照体积上限: {MAX_SNAPSHOT_BYTES} 字节（§14.4）\n"
    )
