import json

from report import build


def test_build_is_valid_json():
    data = json.loads(build())
    assert data["ok"] is True


def test_build_keys():
    data = json.loads(build())
    assert data["project"] == "demo"
    assert data["lines"] == 42
