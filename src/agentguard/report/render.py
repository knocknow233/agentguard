"""HTML 渲染：数据 JSON 内联 + vendor ECharts 内联。

防注入契约（顺序即安全）：
1. 先替换 ``__DATA_JSON__`` —— json.dumps(ensure_ascii=False) 后把 ``</`` 转义为
   ``<\\/``（JSON 合法转义，JS 里还原为 ``</``），数据内容无法提前闭合 <script>；
2. 再替换 ``__ECHARTS_JS__``（vendor 源码，可信）；
3. 最后替换 ``__RUN_SET__``（仅出现在 <title>）。
先替换数据意味着数据中的占位符字面（如 netmon_tail 恰为 "__DATA_JSON__"）不会被
二次替换。
"""

import json
from pathlib import Path

from agentguard.report.template import REPORT_TEMPLATE


def load_echarts_js() -> str | None:
    p = Path(__file__).parent / "vendor" / "echarts.min.js"
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return None


def render_html(data: dict, echarts_js: str | None) -> str:
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = REPORT_TEMPLATE.replace("__DATA_JSON__", data_json)
    html = html.replace("__ECHARTS_JS__", echarts_js or "")
    html = html.replace("__RUN_SET__", str(data.get("run_set", "")))
    return html
