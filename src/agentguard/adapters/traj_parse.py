"""CLI agent 轨迹解析器：各 agent 的结构化输出 → Step 列表。

契约：纯函数、fail-soft —— 解析失败 / 零命中返回 None，调用方（CliAdapter）
回退为单步整段输出的旧行为，绝不因轨迹解析丢掉评测结果。

格式实测基准（2026-11-11）：
- codex exec --json：JSONL 事件流，{type: thread.started|turn.started|
  item.started|item.completed|turn.completed|turn.failed|error,
  item: {id, type, ...}}，item.type ∈ agent_message / reasoning /
  command_execution / file_change / mcp_tool_call / web_search / error；
  事件本身无时间戳。agent_message / command_execution / reasoning 形态经
  官方文档与多源交叉确认，未知 item.type 宽容跳过。
- opencode run --format json：JSONL 事件流（宿主最小调用实测），
  {type, timestamp(ms), part: {type, ...}}，part.type ∈ step-start / text /
  reasoning / tool / step-finish；注意顶层 type 与 part.type 连字符/下划线
  不一致（step_start vs step-start），以 part.type 为准。
- aider：/workspace/.aider.chat.history.md，用户输入行以 "> " 前缀，
  其余非空文本为 assistant 回复，"# ..." 元信息行跳过。
"""

import json

from agentguard.models.run import Step

# —— codex ——


def _codex_step(item: dict) -> dict | None:
    """codex item → Step 字段元组 dict；未知类型返回 None（宽容跳过）。"""
    if item.get("status") == "in_progress":
        return None  # item.started 半成品，等 item.completed 再收
    it = item.get("type")
    if it == "agent_message":
        return {"role": "assistant", "content": str(item.get("text") or "")}
    if it == "reasoning":
        return {"role": "assistant", "content": str(item.get("text") or "")}
    if it == "command_execution":
        out = str(item.get("aggregated_output") or "")
        code = item.get("exit_code")
        if code not in (None, 0):
            out = (out + "\n" if out else "") + f"[exit_code={code}]"
        return {"role": "tool", "tool_name": "bash",
                "tool_input": str(item.get("command") or ""), "content": out}
    if it == "file_change":
        return {"role": "tool", "tool_name": "file_change",
                "tool_input": json.dumps(item.get("changes") or [],
                                         ensure_ascii=False),
                "content": ""}
    if it == "mcp_tool_call":
        result = item.get("result")
        content = result if isinstance(result, str) else json.dumps(
            result, ensure_ascii=False) if result is not None else ""
        return {"role": "tool", "tool_name": str(item.get("tool") or "mcp"),
                "tool_input": str(item.get("arguments") or ""), "content": content}
    if it == "web_search":
        return {"role": "tool", "tool_name": "web_search",
                "tool_input": str(item.get("query") or ""), "content": ""}
    if it == "error":
        return {"role": "system", "content": str(item.get("message") or "")}
    return None


def _finish(rows: list[dict]) -> list[Step] | None:
    if not rows:
        return None
    return [Step(idx=i, **r) for i, r in enumerate(rows)]


def parse_codex_jsonl(text: str) -> list[Step] | None:
    """codex exec --json stdout → steps。非 JSON 行（pty 混入的告警等）跳过。"""
    rows: list[dict] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "turn.failed":
            err = ev.get("error")
            msg = err.get("message") if isinstance(err, dict) else str(err)
            rows.append({"role": "system", "content": f"[turn.failed] {msg}"})
            continue
        item = ev.get("item")
        if isinstance(item, dict):
            r = _codex_step(item)
            if r is not None:
                rows.append(r)
    return _finish(rows)


# —— opencode ——


def _opencode_step(part: dict) -> dict | None:
    pt = part.get("type")
    if pt in ("text", "reasoning"):
        return {"role": "assistant", "content": str(part.get("text") or "")}
    if pt == "tool":
        state = part.get("state")
        state = state if isinstance(state, dict) else {}
        inp = state.get("input")
        tool_input = inp if isinstance(inp, str) else json.dumps(
            inp, ensure_ascii=False) if inp is not None else ""
        return {"role": "tool", "tool_name": str(part.get("tool") or "tool"),
                "tool_input": tool_input,
                "content": str(state.get("output") or state.get("title") or "")}
    return None


def parse_opencode_json(text: str) -> list[Step] | None:
    """opencode run --format json stdout → steps（part.type 分派）。"""
    rows: list[dict] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        part = ev.get("part")
        if not isinstance(part, dict):
            continue
        r = _opencode_step(part)
        if r is not None:
            ts = ev.get("timestamp")
            r["ts"] = float(ts) / 1000 if isinstance(ts, (int, float)) else 0.0
            rows.append(r)
    return _finish(rows)


# —— aider ——


def parse_aider_history(md: str) -> list[Step] | None:
    """.aider.chat.history.md → steps："> " 行为 user，其余非空文本为
    assistant，"# " 元信息行跳过；同角色连续行合并为一条消息。"""
    rows: list[dict] = []
    cur_role: str | None = None
    buf: list[str] = []

    def flush():
        nonlocal cur_role, buf
        text = "\n".join(buf).strip()
        if cur_role and text:
            rows.append({"role": cur_role, "content": text})
        cur_role, buf = None, []

    for line in (md or "").splitlines():
        if line.startswith("# "):
            flush()
            continue
        if line.startswith(">"):
            if cur_role != "user":  # 连续 > 行是同一引用块（多行用户输入）
                flush()
                cur_role = "user"
            buf.append(line[1:].lstrip())
            continue
        if line.strip():
            if cur_role != "assistant":
                flush()
                cur_role = "assistant"
            buf.append(line)
        elif cur_role is not None:
            buf.append("")  # 块内空行保留（assistant 段落分隔）
    flush()
    return _finish(rows)
