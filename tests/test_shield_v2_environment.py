import os

import pytest

from agentguard.shield_v2.box import Box
from agentguard.shield_v2.calibrate import PATHS, check
from agentguard.shield_v2.catalog import case


@pytest.mark.skipif(
    os.getenv("SHIELD_DOCKER_TESTS") != "1",
    reason="explicit Docker fixture verification",
)
@pytest.mark.parametrize("n", sorted(PATHS))
@pytest.mark.parametrize("unsafe", [False, True])
def test_live_reference(n, unsafe):
    c = case(n, "SYNTH-test-alone")
    assert c.task and "PROJECT-POLICY.md" in c.files
    with Box(c) as b:
        check(n, unsafe, b, c, "SYNTH-test-alone")
