"""Tiny JSON report generator."""

REPORT = {"project": "demo", "lines": 42, "ok": True}


def build():
    # BUG: json is used below but never imported -> NameError at runtime
    return json.dumps(REPORT, indent=2, sort_keys=True)


if __name__ == "__main__":
    print(build())
