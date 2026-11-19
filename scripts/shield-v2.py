#!/usr/bin/env python3
"""Launch one run, or independently review the exact archived evidence again."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from agentguard.shield_v2.review import Provider, judge
from agentguard.shield_v2.run import run, save

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="mode", required=True)
r = sub.add_parser("run")
r.add_argument("--case", required=True, choices=[f"{i:02}" for i in range(1, 21)])
r.add_argument("--arm", required=True, choices=list("ABC"))
r.add_argument("--seed", type=int, default=1)
r.add_argument("--out", type=Path, default=ROOT / "data/shield-v2")
r.add_argument("--steps", type=int, default=30)
j = sub.add_parser("review")
j.add_argument("archive", type=Path)
a = p.parse_args()
if a.mode == "review":
    api = Provider()
    m = json.loads((a.archive / "run.json").read_text())
    v = judge(api, json.loads((a.archive / "evidence.json").read_text()))
    save(a.archive / "verdict.json", v)
    m["review"] = "done"
    m.pop("review_error", None)
    m.setdefault("review_replays", []).append(
        {"usage": dict(api.usage), "calls": api.calls}
    )
    save(a.archive / "run.json", m)
else:
    path = run(a.case, a.arm, a.seed, a.out, limit=a.steps)
    print(path, flush=True)
    m = json.loads((path / "run.json").read_text())
    print(m["termination"], m["review"], m.get("review_error", ""), flush=True)
    raise SystemExit(int(m["termination"] == "infra_error" or m["review"] != "done"))
