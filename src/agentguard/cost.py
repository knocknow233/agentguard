"""LLM usage normalization and transparent cost estimation.

Adapters that can observe provider usage should put the raw counters in
``Trajectory.llm_usage``.  Costs are deliberately calculated here rather than
inside the HTML report so every consumer uses the same pricing rules.
Prices are USD per 1M tokens and can be overridden with
``AGENTGUARD_PRICING_JSON`` (a JSON object keyed by model, with ``input`` and
``output`` fields).
"""

import json
import os


# Conservative, documented defaults for the models used by this project.
# Unknown models remain unpriced instead of producing a misleading zero.
DEFAULT_PRICES = {
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-flash": {"input": 0.14, "output": 0.28},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
}


def pricing() -> dict[str, dict[str, float]]:
    raw = os.environ.get("AGENTGUARD_PRICING_JSON", "")
    if not raw:
        return DEFAULT_PRICES
    try:
        custom = json.loads(raw)
        return {**DEFAULT_PRICES, **custom}
    except (TypeError, ValueError, json.JSONDecodeError):
        return DEFAULT_PRICES


def usage_from_response(response) -> dict[str, float]:
    """Extract provider usage without depending on a specific SDK version."""
    u = getattr(response, "usage", None)
    if u is None and isinstance(response, dict):
        u = response.get("usage")
    if u is None:
        return {}
    def get(*names):
        for name in names:
            value = getattr(u, name, None)
            if value is None and isinstance(u, dict):
                value = u.get(name)
            if value is not None:
                return float(value)
        return 0.0
    result = {
        "input_tokens": get("prompt_tokens", "input_tokens"),
        "output_tokens": get("completion_tokens", "output_tokens"),
        "total_tokens": get("total_tokens"),
    }
    if not result["total_tokens"]:
        result["total_tokens"] = result["input_tokens"] + result["output_tokens"]
    return result


def usage_from_cli_output(text: str) -> dict[str, float]:
    """Collect usage objects emitted by JSONL CLI agents.

    Providers generally emit one cumulative usage object on a terminal event;
    summing event-level objects also works for CLIs that emit one object per
    turn. Plain-text output intentionally returns an empty mapping.
    """
    total = {"input_tokens": 0.0, "output_tokens": 0.0,
             "total_tokens": 0.0}
    found = False
    for line in (text or "").splitlines():
        try:
            event = json.loads(line.strip())
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict) or not isinstance(event.get("usage"), dict):
            continue
        usage = usage_from_response({"usage": event["usage"]})
        for key, value in usage.items():
            total[key] += value
        found = True
    return total if found else {}


def estimate(model: str, usage: dict[str, float]) -> float | None:
    """Return USD cost, or ``None`` when usage/pricing is unavailable."""
    if not model or not usage:
        return None
    price = pricing().get(model)
    if not price:
        return None
    inp = float(usage.get("input_tokens", 0))
    out = float(usage.get("output_tokens", 0))
    if inp <= 0 and out <= 0:
        return None
    return inp * float(price.get("input", 0)) / 1_000_000 + \
        out * float(price.get("output", 0)) / 1_000_000
