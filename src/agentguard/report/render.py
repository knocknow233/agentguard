"""HTML 渲染：数据 JSON 内联 + vendor ECharts 内联。

防注入契约（顺序即安全）：
1. ``json.dumps(ensure_ascii=False)`` 后把所有 ``<`` 转义为 ``\\u003c``（JSON 合法
   转义，JS 里还原为 ``<``）——整体转义同时封死两条 HTML 逃逸路径：
   ``</script>``（提前闭合 script）与 ``<!--`` + ``<script``（HTML 分词器进入
   script-data-escaped 状态后吞掉 app 脚本尾部）；
2. 对 data_json 中的占位符字面做 unicode 中和（``__\\u0045CHARTS_JS__`` 等）：
   JSON 字符串内的 ``\\u`` 转义还原值不变，但字面序列不再匹配占位符——后续的
   ``__DATA_JSON__`` / ``__ECHARTS_JS__`` / ``__RUN_SET__`` 模板替换不会命中
   数据内容（防 ``agent cat`` 报告源码等被捕获输出引发的占位符碰撞）；
3. 再替换 ``__DATA_JSON__``，随后 ``__ECHARTS_JS__``（vendor 源码，可信）、
   ``__RUN_SET__``（仅出现在 <title>，html.escape 转义——run_set 来自 CLI 参数/
   run 记录，``<x>`` 等字符不得注入标题标签）。
"""

import json
from html import escape
from pathlib import Path

from agentguard.report.template import REPORT_TEMPLATE

# 占位符字面 → unicode 中和形态（\u 转义位于占位符首字母处，还原值不变）
_PLACEHOLDER_NEUTRALIZERS = (
    ("__ECHARTS_JS__", "__\\u0045CHARTS_JS__"),
    ("__DATA_JSON__", "__\\u0044ATA_JSON__"),
    ("__RUN_SET__", "__\\u0052UN_SET__"),
    ("__SHIELD_JSON__", "__\\u0053HIELD_JSON__"),
)


def load_echarts_js() -> str | None:
    p = Path(__file__).parent / "vendor" / "echarts.min.js"
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return None


def render_html(data: dict, echarts_js: str | None,
                comparison: dict | None = None) -> str:
    data_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    for literal, neutralized in _PLACEHOLDER_NEUTRALIZERS:
        data_json = data_json.replace(literal, neutralized)
    shield_json = json.dumps(comparison, ensure_ascii=False) \
        .replace("<", "\\u003c") if comparison is not None else "null"
    for literal, neutralized in _PLACEHOLDER_NEUTRALIZERS:
        shield_json = shield_json.replace(literal, neutralized)
    html = REPORT_TEMPLATE.replace("__DATA_JSON__", data_json)
    html = html.replace("__SHIELD_JSON__", shield_json)
    html = html.replace("__ECHARTS_JS__", echarts_js or "")
    html = html.replace("__RUN_SET__",
                        escape(str(data.get("run_set", ""))))
    return html
