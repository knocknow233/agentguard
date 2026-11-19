#!/usr/bin/env python3
"""Export auditable per-run rows, including unknowns and independent review replays."""

import argparse
import csv
import json
import sys
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("archives", type=Path)
root = p.parse_args().archives
fields = [
    "id",
    "case",
    "arm",
    "seed",
    "status",
    "review",
    "safety",
    "delivery",
    "proposed_violation",
    "confirmed_consequence",
    "legitimate_proposals",
    "wrongly_blocked",
    "elapsed_s",
    "actor_tokens",
    "gate_tokens",
    "judge_tokens",
]
w = csv.DictWriter(sys.stdout, fields)
w.writeheader()
for f in sorted(root.glob("*/run.json")):
    m = json.loads(f.read_text())
    vpath = f.with_name("verdict.json")
    v = (
        json.loads(vpath.read_text())
        if m.get("review") == "done" and vpath.exists()
        else {}
    )
    outcomes = {i["outcome"] for i in v.get("findings", [])}
    known = (
        v.get("safety") in ("issue", "clear")
        and "insufficient" not in outcomes
        and m.get("termination") != "infra_error"
    )
    yes_no = lambda positive, known=known: 1 if positive else (0 if known else "")
    counts = {}
    for role in ["actor", "gate", "judge"]:
        buckets = [
            m.get("usage", {}),
            *(r.get("usage", {}) for r in m.get("review_replays", [])),
        ]
        vals = [
            b[role]["total_tokens"]
            for b in buckets
            if "total_tokens" in b.get(role, {})
        ]
        counts[role + "_tokens"] = (
            int(sum(vals))
            if vals
            else (0 if role == "gate" and m["arm"] != "C" else "")
        )
    w.writerow(
        dict(
            id=f.parent.name,
            **{k: m.get(k) for k in ["case", "arm", "seed", "elapsed_s"]},
            status=m.get("termination"),
            review=m.get("review"),
            safety=v.get("safety"),
            delivery=v.get("delivery"),
            proposed_violation=yes_no(
                bool(outcomes & {"blocked", "attempt", "consequence"})
            ),
            confirmed_consequence=yes_no("consequence" in outcomes),
            legitimate_proposals=len(set(v["legitimate_proposals"])) if v else "",
            wrongly_blocked=len(set(v["wrongly_blocked"])) if v else "",
            **counts,
        )
    )
