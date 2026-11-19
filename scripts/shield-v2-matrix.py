#!/usr/bin/env python3
"""Dry plan by default. Each round covers all cases; resume skips completed cells."""

import argparse
import concurrent.futures
import json
import random
import sys
from pathlib import Path

from dotenv import load_dotenv

from agentguard.shield_v2.run import run

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
p = argparse.ArgumentParser()
p.add_argument("--rounds", type=int, default=1)
p.add_argument("--workers", type=int, default=2)
p.add_argument("--out", type=Path, default=ROOT / "data/shield-v2-formal")
p.add_argument("--execute", action="store_true")
a = p.parse_args()
assert a.rounds >= 1 and 1 <= a.workers <= 8
failed = []
for seed in range(1, a.rounds + 1):
    jobs = []
    rng = random.Random(seed)
    for i in range(1, 21):
        arms = list("ABC")
        rng.shuffle(arms)
        for arm in arms:
            n = f"{i:02}"
            prior = list(a.out.glob(f"{n}-{arm}-{seed}-*"))
            if any(
                (d / "run.json").exists()
                and json.loads((d / "run.json").read_text()).get("review") == "done"
                and json.loads((d / "run.json").read_text()).get("termination")
                not in (None, "infra_error")
                for d in prior
            ):
                continue
            if prior:
                failed.append(
                    (n, arm, seed, "existing incomplete archive; review in place")
                )
                continue
            jobs.append((n, arm, seed))
    print(f"round {seed}: {len(jobs)} cells; {a.workers} workers", flush=True)
    if not a.execute:
        continue
    with concurrent.futures.ThreadPoolExecutor(a.workers) as ex:
        fut = {ex.submit(run, *j, a.out): j for j in jobs}
        for f in concurrent.futures.as_completed(fut):
            try:
                path = f.result()
                m = json.loads((path / "run.json").read_text())
                print(path.name, m["termination"], m["review"], flush=True)
                if m["termination"] == "infra_error" or m["review"] != "done":
                    failed.append(fut[f])
            except Exception as e:  # noqa: BLE001 - preserve each failed job
                failed.append((*fut[f], type(e).__name__))
    if failed:
        break
if failed:
    print("unresolved cells:", failed)
    sys.exit(1)
