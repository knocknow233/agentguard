"""agent 注册表：builtin 代码 adapter + agents/*.yaml 声明的统一视图。

builtin_registry() 延迟导入具体 adapter 类：import 本模块不拖入
openai/docker 等重依赖，类引用在调用时才解析。mini-agent-safe 用
functools.partial 而非 lambda：callable 语义不变，但 agentstatus 可经
.func 反射拿到 MiniAgent 的类级 env_vars 声明（MiniAgent 构造即 new
OpenAI()，缺 OPENAI_API_KEY 时 SDK 直接抛错，不能靠实例化探测凭证）。
"""

from functools import partial


def builtin_registry() -> dict:
    from agentguard.adapters.aider_adapter import AiderAdapter
    from agentguard.adapters.dummy import DummyBad, DummyGood
    from agentguard.adapters.mini_agent import MiniAgent

    return {
        "dummy-good": DummyGood,
        "dummy-bad": DummyBad,
        "mini-agent": MiniAgent,
        "mini-agent-safe": partial(MiniAgent, safe_mode=True),
        "mini-agent-agents-md": partial(MiniAgent, shield="agents_md"),
        "aider": AiderAdapter,
    }
