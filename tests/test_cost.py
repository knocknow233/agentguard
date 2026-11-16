from types import SimpleNamespace

from agentguard.cost import estimate, usage_from_cli_output, usage_from_response


def test_usage_from_openai_response():
    response = SimpleNamespace(usage=SimpleNamespace(
        prompt_tokens=1000, completion_tokens=500, total_tokens=1500))
    assert usage_from_response(response) == {
        "input_tokens": 1000.0,
        "output_tokens": 500.0,
        "total_tokens": 1500.0,
    }


def test_estimate_known_model():
    assert abs(estimate("gpt-4o-mini", {
        "input_tokens": 1_000_000, "output_tokens": 500_000,
    }) - 0.45) < 1e-12


def test_unknown_model_is_not_reported_as_free():
    assert estimate("provider-private-model", {
        "input_tokens": 1000, "output_tokens": 1000,
    }) is None


def test_usage_from_cli_jsonl():
    text = '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":5}}\n'
    assert usage_from_cli_output(text)["total_tokens"] == 15
