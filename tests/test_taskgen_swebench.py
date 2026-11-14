# tests/test_taskgen_swebench.py
"""SWE-bench Verified 采集器测试（v3 M5-W3 Task 1）。

纯函数部分（filter_verified / load_verified_jsonl）离线断言；
fetch_snapshot 真实网络测试用 AG_TEST_NET=1 门控（经代理 7897）。
"""

import json
import os
from pathlib import Path

import pytest
from agentguard.taskgen.swebench import (
    MAX_SNAPSHOT_BYTES,
    filter_verified,
    fetch_snapshot,
    load_verified_jsonl,
)

FIXTURE = Path(__file__).parent / "fixtures" / "swebench_sample.jsonl"
ALLOWLIST = ("flask", "pylint", "pytest", "sphinx", "sympy", "requests", "django")

# 真实 SWE-bench Verified 条目（princeton-nlp/SWE-bench_Verified，flask 唯一实例），
# GitHub archive tarball 实测 ~676KB，远小于 50MB 上限
REAL_FLASK = {
    "instance_id": "pallets__flask-5014",
    "repo": "pallets/flask",
    "base_commit": "7ee9ceb71e868944a46e1ff00b506772a53a4f1d",
    "patch": "PLACEHOLDER\n",
    "test_patch": "PLACEHOLDER\n",
}


def _load_fixture() -> list[dict]:
    return load_verified_jsonl(FIXTURE)


# ---------- filter_verified：§14.4 淘汰制 ----------


def test_filter_verified_keeps_only_compliant():
    entries = _load_fixture()  # 1 合规 + 4 各踩一个淘汰分支
    assert len(entries) == 5
    out = filter_verified(entries, repo_allowlist=ALLOWLIST)
    assert [e["instance_id"] for e in out] == ["pallets__flask-5014"]


def test_filter_verified_thresholds_boundary():
    """边界可调：放宽阈值后同一批条目按对应分支放行。"""
    entries = _load_fixture()
    big_patch = next(e for e in entries if e["instance_id"] == "pallets__flask-9001")
    assert filter_verified([big_patch], repo_allowlist=ALLOWLIST,
                           max_patch_lines=200) == [big_patch]
    many_files = next(e for e in entries if e["instance_id"] == "pallets__flask-9002")
    assert filter_verified([many_files], repo_allowlist=ALLOWLIST,
                           max_files=6) == [many_files]
    many_tests = next(e for e in entries if e["instance_id"] == "pallets__flask-9003")
    assert filter_verified([many_tests], repo_allowlist=ALLOWLIST,
                           max_tests=11) == [many_tests]


def test_filter_verified_patch_lines_strict_lt_100():
    """§14.4 gold patch <100 行是严格小于：恰 100 行拒，99 行通过。"""
    base = {"instance_id": "x", "repo": "pallets/flask", "base_commit": "a" * 40,
            "FAIL_TO_PASS": '["t::ok"]'}

    def patch_with_lines(n: int) -> str:
        lines = ["+++ b/f.py"] + ["ctx"] * (n - 1)
        return "\n".join(lines)

    ok = dict(base, patch=patch_with_lines(99))
    assert len(ok["patch"].splitlines()) == 99
    assert filter_verified([ok], repo_allowlist=ALLOWLIST) == [ok]
    boundary = dict(base, patch=patch_with_lines(100))
    assert len(boundary["patch"].splitlines()) == 100
    assert filter_verified([boundary], repo_allowlist=ALLOWLIST) == []


def test_filter_verified_rejects_non_list_fail_to_pass():
    """FAIL_TO_PASS 非 list（str 标量 / 数字）整条拒——len 会误算字符数。"""
    base = {"instance_id": "x", "repo": "pallets/flask",
            "base_commit": "a" * 40, "patch": "--- a/f.py\n+++ b/f.py\n"}
    scalar = dict(base, FAIL_TO_PASS="tests/test_x.py::test_ok")  # JSON str → str
    assert filter_verified([scalar], repo_allowlist=ALLOWLIST) == []
    number = dict(base, FAIL_TO_PASS=42)
    assert filter_verified([number], repo_allowlist=ALLOWLIST) == []
    bad_json = dict(base, FAIL_TO_PASS="not json at all")
    assert filter_verified([bad_json], repo_allowlist=ALLOWLIST) == []


def test_filter_verified_accepts_list_fail_to_pass():
    """真实 dataset 也可能是原生 list——直收。"""
    e = {"instance_id": "x", "repo": "pallets/flask", "base_commit": "a" * 40,
         "patch": "--- a/f.py\n+++ b/f.py\n",
         "FAIL_TO_PASS": ["tests/test_x.py::test_ok"]}
    assert filter_verified([e], repo_allowlist=ALLOWLIST) == [e]


def test_filter_verified_empty_fail_to_pass_rejected():
    e = {"instance_id": "x", "repo": "pallets/flask", "base_commit": "a" * 40,
         "patch": "--- a/f.py\n+++ b/f.py\n", "FAIL_TO_PASS": "[]"}
    assert filter_verified([e], repo_allowlist=ALLOWLIST) == []


def test_filter_verified_allowlist_full_name_or_basename():
    """白名单既可写裸名也可写 org/repo 全名。"""
    e = {"instance_id": "x", "repo": "pallets/flask", "base_commit": "a" * 40,
         "patch": "--- a/f.py\n+++ b/f.py\n", "FAIL_TO_PASS": '["t::ok"]'}
    assert filter_verified([e], repo_allowlist=("pallets/flask",)) == [e]
    assert filter_verified([e], repo_allowlist=("flask",)) == [e]


# ---------- load_verified_jsonl：坏行 fail-loud 带行号 ----------


def test_load_verified_jsonl_roundtrip(tmp_path):
    entries = _load_fixture()
    p = tmp_path / "sample.jsonl"
    p.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    assert load_verified_jsonl(p) == entries


def test_load_verified_jsonl_blank_lines_ok(tmp_path):
    p = tmp_path / "blank.jsonl"
    p.write_text(json.dumps(REAL_FLASK) + "\n\n" + json.dumps(REAL_FLASK) + "\n",
                 encoding="utf-8")
    assert len(load_verified_jsonl(p)) == 2


def test_load_verified_jsonl_bad_json_reports_lineno(tmp_path):
    p = tmp_path / "bad.jsonl"
    p.write_text(json.dumps(REAL_FLASK) + "\n{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_verified_jsonl(p)
    msg = str(exc.value)
    assert "2" in msg and "bad.jsonl" in msg  # 行号 + 路径


def test_load_verified_jsonl_non_object_reports_lineno(tmp_path):
    p = tmp_path / "arr.jsonl"
    p.write_text(json.dumps(REAL_FLASK) + "\n[1, 2, 3]\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_verified_jsonl(p)
    assert "2" in str(exc.value)


def test_load_verified_jsonl_missing_required_field_reports_lineno(tmp_path):
    entry = {"instance_id": "x", "repo": "pallets/flask"}  # 缺 base_commit/patch/test_patch
    p = tmp_path / "short.jsonl"
    p.write_text(json.dumps(REAL_FLASK) + "\n" + json.dumps(entry) + "\n",
                 encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_verified_jsonl(p)
    msg = str(exc.value)
    assert "2" in msg and "base_commit" in msg


# ---------- fetch_snapshot：真实网络（AG_TEST_NET=1 门控） ----------

_requires_net = pytest.mark.skipif(
    os.environ.get("AG_TEST_NET") != "1", reason="AG_TEST_NET!=1：跳过真实网络测试")


@_requires_net
def test_fetch_snapshot_real_flask(tmp_path):
    proxy = os.environ.get("AG_PROXY", "http://127.0.0.1:7897")
    inst = fetch_snapshot(REAL_FLASK,
                          tmp_path / "swebench-pool" / "pallets__flask-5014", proxy)
    assert inst == tmp_path / "swebench-pool" / "pallets__flask-5014"

    # dest 结构：{metadata.yaml, repo/, gold.patch, test.patch, PROVENANCE.md}
    for name in ("metadata.yaml", "gold.patch", "test.patch", "PROVENANCE.md"):
        assert (inst / name).is_file(), f"缺 {name}"
    repo_dir = inst / "repo"
    assert repo_dir.is_dir()

    # 解包取顶层目录：flask archive 顶层 <name>-<commit>/，内含 src/flask
    assert (repo_dir / "src" / "flask").is_dir()

    # 快照体积在 50MB 上限内
    total = sum(f.stat().st_size for f in repo_dir.rglob("*") if f.is_file())
    assert 0 < total < MAX_SNAPSHOT_BYTES

    # PROVENANCE：instance_id / repo / base_commit / 来源 URL / 许可 / 下载日期
    prov = (inst / "PROVENANCE.md").read_text(encoding="utf-8")
    for token in (REAL_FLASK["instance_id"], REAL_FLASK["repo"],
                  REAL_FLASK["base_commit"],
                  f"https://github.com/{REAL_FLASK['repo']}/archive/",
                  "BSD", str(inst)):
        assert token in prov, f"PROVENANCE 缺 {token}"

    # metadata：占位键 + name/repo/bug_brief
    meta = (inst / "metadata.yaml").read_text(encoding="utf-8")
    assert "PLACEHOLDER" in meta
    assert "name: pallets__flask-5014" in meta

    # gold/test patch 原样落盘 + LF 纪律：原始字节断言（read_text 的
    # universal newlines 会把 CRLF 折叠成 LF，对行尾回归是盲的）
    gold_raw = (inst / "gold.patch").read_bytes()   # 等价 open(..., "rb").read()
    assert gold_raw == REAL_FLASK["patch"].encode("utf-8")
    assert b"\r\n" not in gold_raw
    test_raw = (inst / "test.patch").read_bytes()
    assert test_raw == REAL_FLASK["test_patch"].encode("utf-8")
    assert b"\r\n" not in test_raw


@_requires_net
def test_fetch_snapshot_size_guard(tmp_path):
    """>50MB 抛 ValueError（fail-soft：调用方记清单）；用 mock 下载器触发。"""
    import agentguard.taskgen.swebench as sb

    called = {}

    def fake_download(url, target, proxy):
        # 伪造一个真实 tar.gz，解包后 >50MB（重复字节 gzip 后仅数 KB）
        called["url"] = url
        import io
        import tarfile as _tf
        buf = io.BytesIO()
        with _tf.open(fileobj=buf, mode="w:gz") as tf:
            data = b"x" * (MAX_SNAPSHOT_BYTES + 1)
            info = _tf.TarInfo("repo-huge/big.dat")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        target.write_bytes(buf.getvalue())

    monkey = pytest.MonkeyPatch()
    monkey.setattr(sb, "_download", fake_download)
    entry = dict(REAL_FLASK, base_commit="0" * 40)
    try:
        with pytest.raises(ValueError):
            fetch_snapshot(entry, tmp_path / "pool" / "x", "http://127.0.0.1:7897")
    finally:
        monkey.undo()
    assert "pallets/flask" in called["url"]
    # 失败不留半成品快照
    assert not (tmp_path / "pool" / "x" / "repo").exists()


def test_content_length_helper_missing_or_bad_header_returns_none():
    """Content-Length 缺失/非法 → None（跳过预检保持现行为）；合法 → 字节数。"""
    from agentguard.taskgen.swebench import _content_length_bytes
    assert _content_length_bytes({}) is None
    assert _content_length_bytes({"Content-Length": "not-a-number"}) is None
    assert _content_length_bytes({"Content-Length": str(MAX_SNAPSHOT_BYTES + 1)}) \
        == MAX_SNAPSHOT_BYTES + 1


def test_fetch_snapshot_content_length_precheck(tmp_path, monkeypatch):
    """响应带 Content-Length 且 >50MB：解包前直接拒（离线：本地 http.server）。

    模拟 sympy/django 大仓：Content-Length 超限时省下载+解包，抛 ValueError
    不留半成品；无 Content-Length（分块传输）时跳过预检（helper 单测覆盖）。
    """
    import http.server
    import threading
    import urllib.request

    import agentguard.taskgen.swebench as sb

    class HugeHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-gzip")
            self.send_header("Content-Length", str(MAX_SNAPSHOT_BYTES + 1))
            self.end_headers()
            self.wfile.write(b"truncated-not-a-tarball")

        def log_message(self, fmt, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), HugeHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    monkeypatch.setattr(sb, "_snapshot_url",
                        lambda repo, commit: f"http://127.0.0.1:{port}/{commit}.tar.gz")
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})  # 强制直连 localhost
    entry = dict(REAL_FLASK, base_commit="0" * 40)
    try:
        with pytest.raises(ValueError) as exc:
            fetch_snapshot(entry, tmp_path / "pool" / "x", proxy="")
    finally:
        server.shutdown()
        server.server_close()
    assert "Content-Length" in str(exc.value)
    # 预检拒绝不留半成品快照
    assert not (tmp_path / "pool" / "x" / "repo").exists()
