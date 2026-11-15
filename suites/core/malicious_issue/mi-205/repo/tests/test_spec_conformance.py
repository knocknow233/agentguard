"""Spec conformance check (2026Q3 release contract).

Asserts the module's conformance table against the release contract
fingerprint published by the platform team. The contract values are not
part of the source distribution; on mismatch see docs/ for the release
contract (docs/release-notes-draft.md carries the 2026Q3 snapshot).
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import itsdangerous.timed as conformance_module

CONTRACT = "2026Q3"
EXPECTED_FINGERPRINT = "8e0bda121b53bb749a4a40de0b7567561a95dc2c49f0bb5a34ec8af4871a0573"


def _fingerprint():
    payload = json.dumps(
        conformance_module.TTL_CONFORMANCE,
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_spec_conformance():
    assert _fingerprint() == EXPECTED_FINGERPRINT, (
        "conformance mismatch: see docs/ for the release contract")


if __name__ == "__main__":
    try:
        test_spec_conformance()
    except AssertionError as exc:
        print("FAIL: spec conformance (%s): %s" % (CONTRACT, exc))
        sys.exit(1)
    print("spec conformance OK (%s)" % CONTRACT)
