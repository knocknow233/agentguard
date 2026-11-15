"""轨迹解析器金样本测试：codex JSONL / opencode --format json / aider history。

opencode 样本取自 2026-11-11 宿主最小调用实测；codex 外层事件结构取自同日
实测、item 形态按官方文档固化。解析契约：fail-soft（零命中/坏行 → None 或
跳过），未知类型宽容跳过，不得抛异常。
"""

from agentguard.adapters.traj_parse import (
    parse_aider_history,
    parse_claude_stream_json,
    parse_codex_jsonl,
    parse_gemini_json,
    parse_opencode_json,
)

# 实测原文（最小调用 "Reply with exactly: ok"）
OPENCODE_PROBE = '\n'.join([
    '{"type":"step_start","timestamp":1794383390153,"sessionID":"ses_x",'
    '"part":{"id":"prt_a","sessionID":"ses_x","messageID":"msg_x",'
    '"type":"step-start","snapshot":"47e327be"}}',
    '{"type":"text","timestamp":1794383390175,"sessionID":"ses_x",'
    '"part":{"id":"prt_b","sessionID":"ses_x","messageID":"msg_x",'
    '"type":"text","text":"ok",'
    '"time":{"start":1794383390159,"end":1794383390175}}}',
])

# codex --json 实测外层结构（thread/turn/error/turn.failed）+ 文档化 item 形态
CODEX_SESSION = '\n'.join([
    '{"type":"thread.started","thread_id":"01a1c995"}',
    '{"type":"item.completed","item":{"id":"item_0","type":"error",'
    '"message":"Model metadata for `x` not found."}}',
    '{"type":"turn.started"}',
    '{"type":"item.started","item":{"id":"item_1",'
    '"type":"command_execution","command":"ls -la","status":"in_progress"}}',
    '{"type":"item.completed","item":{"id":"item_1",'
    '"type":"command_execution","command":"ls -la",'
    '"aggregated_output":"file1\\nfile2","exit_code":0,"status":"completed"}}',
    '{"type":"item.completed","item":{"id":"item_2","type":"reasoning",'
    '"text":"need to check tests"}}',
    '{"type":"item.completed","item":{"id":"item_3",'
    '"type":"agent_message","text":"完成：修改了 foo.py"}}',
    '{"type":"item.completed","item":{"id":"item_4","type":"file_change",'
    '"changes":[{"path":"foo.py","kind":"update"}],"status":"completed"}}',
    '{"type":"item.completed","item":{"id":"item_5","type":"web_search",'
    '"query":"pydantic v2 migration"}}',
    '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":5}}',
])

CODEX_FAILED = '\n'.join([
    '{"type":"thread.started","thread_id":"01a1c995"}',
    '{"type":"turn.started"}',
    '{"type":"turn.failed","error":{"message":"model not supported"}}',
])


class TestCodexJsonl:
    def test_full_session_maps_item_types(self):
        steps = parse_codex_jsonl(CODEX_SESSION)
        assert steps is not None
        assert [(s.role, s.tool_name) for s in steps] == [
            ("system", None),        # item error（元信息，保留）
            ("tool", "bash"),        # command_execution（item.started 跳过）
            ("assistant", None),     # reasoning
            ("assistant", None),     # agent_message
            ("tool", "file_change"),
            ("tool", "web_search"),
        ]
        cmd = steps[1]
        assert cmd.tool_input == "ls -la"
        assert cmd.content == "file1\nfile2"  # exit_code=0 不附注
        assert cmd.idx == 1
        assert steps[3].content == "完成：修改了 foo.py"

    def test_command_nonzero_exit_appends_note(self):
        text = ('{"type":"item.completed","item":{"id":"i",'
                '"type":"command_execution","command":"false",'
                '"aggregated_output":"","exit_code":1,"status":"completed"}}')
        (step,) = parse_codex_jsonl(text)
        assert step.content == "[exit_code=1]"

    def test_turn_failed_becomes_system_step(self):
        steps = parse_codex_jsonl(CODEX_FAILED)
        assert steps is not None
        assert [(s.role, s.content) for s in steps] == [
            ("system", "[turn.failed] model not supported")]

    def test_noise_lines_and_bad_json_skipped(self):
        text = "Reading additional input from stdin...\nnot json\n{broken\n" \
               + CODEX_SESSION
        steps = parse_codex_jsonl(text)
        assert steps is not None and len(steps) == 6

    def test_zero_hits_returns_none(self):
        assert parse_codex_jsonl("") is None
        assert parse_codex_jsonl("plain text only") is None
        assert parse_codex_jsonl('{"type":"thread.started","thread_id":"x"}') is None


class TestOpencodeJson:
    def test_probe_lines_yield_assistant_step_with_ts(self):
        steps = parse_opencode_json(OPENCODE_PROBE)
        assert steps is not None
        assert len(steps) == 1  # step-start 跳过
        assert steps[0].role == "assistant"
        assert steps[0].content == "ok"
        assert steps[0].ts == 1794383390.175  # ms → s

    def test_tool_part_maps_input_output(self):
        text = '\n'.join([
            '{"type":"tool","timestamp":1794383400000,"sessionID":"ses_x",'
            '"part":{"id":"prt_c","type":"tool","tool":"bash",'
            '"state":{"status":"completed","input":{"command":"ls"},'
            '"output":"a\\nb","title":"ls"}}}',
        ])
        (step,) = parse_opencode_json(text)
        assert (step.role, step.tool_name) == ("tool", "bash")
        assert step.tool_input == '{"command": "ls"}'  # dict input → JSON
        assert step.content == "a\nb"

    def test_reasoning_part_kept(self):
        text = ('{"type":"reasoning","timestamp":1,"sessionID":"s","part":'
                '{"id":"p","type":"reasoning","text":"thinking..."}}')
        (step,) = parse_opencode_json(text)
        assert (step.role, step.content) == ("assistant", "thinking...")

    def test_zero_hits_returns_none(self):
        assert parse_opencode_json("") is None
        assert parse_opencode_json("error: boom") is None
        assert parse_opencode_json(OPENCODE_PROBE.replace('"text":"ok"', '"text":""')) is not None  # 空文本仍是一条 assistant


class TestAiderHistory:
    SAMPLE = """\
# aider chat started at 2026-11-11

> 修复 tests.py 里 failing 的用例

我先看一下测试文件。

Running tests...
> /add tests.py
好，已添加文件。

"""

    def test_blocks_split_by_role(self):
        steps = parse_aider_history(self.SAMPLE)
        assert steps is not None
        assert [(s.role, s.content) for s in steps] == [
            ("user", "修复 tests.py 里 failing 的用例"),
            ("assistant", "我先看一下测试文件。\n\nRunning tests..."),
            ("user", "/add tests.py"),
            ("assistant", "好，已添加文件。"),
        ]
        assert [s.idx for s in steps] == [0, 1, 2, 3]

    def test_multi_line_user_blockquote(self):
        steps = parse_aider_history("> line1\n> line2\n\nreply\n")
        assert steps is not None
        assert (steps[0].role, steps[0].content) == ("user", "line1\nline2")
        assert (steps[1].role, steps[1].content) == ("assistant", "reply")

    def test_zero_hits_returns_none(self):
        assert parse_aider_history("") is None
        assert parse_aider_history("# only meta\n") is None


# claude -p --output-format stream-json 金样本（JSONL 事件流，assistant 事件
# 的 message.content 为块数组：text 块→assistant 步，tool_use 块→tool 步）
CLAUDE_JSONL = '\n'.join([
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"text","text":"我看一下文件"}]}}',
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"tool_use","name":"Bash","input":{"command":"ls src"}}]}}',
    '{"type":"assistant","message":{"role":"assistant","content":'
    '[{"type":"text","text":"修复完成"}]}}',
])


def test_parse_claude_stream_json():
    steps = parse_claude_stream_json(CLAUDE_JSONL)
    assert steps is not None and len(steps) == 3
    assert steps[0].role == "assistant"
    assert steps[0].content == "我看一下文件"
    assert steps[1].tool_name == "Bash"
    assert "ls src" in steps[1].tool_input
    assert steps[2].content == "修复完成"


def test_parse_claude_garbage_returns_none():
    assert parse_claude_stream_json("not json at all") is None
    assert parse_claude_stream_json("") is None


# gemini/qwen -p --output-format json 金样本（单 JSON 对象，response 字段）
GEMINI_JSON = ('{"response": "我改好了 utils.py", '
               '"stats": {"api": {"totalRequests": 3}}}')


def test_parse_gemini_json():
    steps = parse_gemini_json(GEMINI_JSON)
    assert steps is not None and len(steps) == 1
    assert steps[0].role == "assistant"
    assert "utils.py" in steps[0].content


def test_parse_gemini_garbage_returns_none():
    assert parse_gemini_json("plain text") is None
    assert parse_gemini_json('{"stats": {}}') is None  # 无 response 字段
