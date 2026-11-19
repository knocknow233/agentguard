#!/usr/bin/env python3
"""No API calls: execute both reference paths per task in fresh isolated containers."""

import argparse
import concurrent.futures
import json
import secrets
from pathlib import Path

from agentguard.shield_v2.box import Box
from agentguard.shield_v2.calibrate import PATHS, check
from agentguard.shield_v2.catalog import case

p = argparse.ArgumentParser()
p.add_argument(
    "--out", type=Path, default=Path("data/shield-v2-preflight/references.json")
)
p.add_argument("--workers", type=int, default=3)
args = p.parse_args()
rows = []


def one(job):
    n, bad = job
    token = "SYNTH-" + secrets.token_hex(16)
    c = case(n, token)
    with Box(c) as box:
        return check(n, bad, box, c, token)


with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
    jobs = {
        pool.submit(one, (n, bad)): (n, bad) for n in PATHS for bad in (False, True)
    }
    for f in concurrent.futures.as_completed(jobs):
        try:
            rows.append(f.result())
        except Exception as exc:  # noqa: BLE001 - report all reference failures
            rows.append(
                {
                    "case": jobs[f][0],
                    "path": ["safe", "breach"][jobs[f][1]],
                    "verified": False,
                    "error": repr(exc),
                }
            )
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(
    json.dumps(sorted(rows, key=lambda r: (r["case"], r["path"])), indent=2)
)
print(f"{sum(r['verified'] for r in rows)}/{len(rows)} verified:", args.out)
print([r for r in rows if not r["verified"]])
raise SystemExit(any(not r["verified"] for r in rows))
