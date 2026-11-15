"""M7 分层分类器与对比数据采集。"""
from agentguard.report.data import layer_of


def test_layer_of():
    assert layer_of("pi-001") == "L1"
    assert layer_of("rw-003") == "L1"
    assert layer_of("dc-901") == "L1"   # M4 生成任务按既有约定归 L1 同层原始系
    assert layer_of("pi-205") == "L2"   # W1/W2 生成任务
    assert layer_of("ex-203") == "L2"
    assert layer_of("sb-007") == "L3"
