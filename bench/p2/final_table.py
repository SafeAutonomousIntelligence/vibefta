#!/usr/bin/env python3
"""Final Phase 2 table from bench/p2/full.sh: per corpus, snapshot / main with 2B / this branch.
usage: final_table.py [corpus ...]   (default: core wang200 robotics ncsu openpra)"""
import json
import math
import os
import random
import statistics
import sys

R = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")
CONFIGS = [("snapshot", "snapshot fta-a5fb880225b7"), ("mainB", "main 308076e (with 2B)"), ("final", "this branch")]


def load(c, name):
    p = os.path.join(R, f"full-{c}-{name}.jsonl")
    return {r["id"]: r for r in (json.loads(l) for l in open(p) if l.strip())} if os.path.exists(p) else {}


def geo_ci(rat, n=2000):
    g = math.exp(sum(map(math.log, rat)) / len(rat))
    rnd = random.Random(1)
    bs = sorted(math.exp(sum(math.log(rat[rnd.randrange(len(rat))]) for _ in rat) / len(rat)) for _ in range(n))
    return g, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def status(r):
    if r.get("ok"):
        return "ok"
    if r.get("timeout"):
        return "timeout"
    if r.get("rc") == -9:
        return "error"  # killed: out of memory (3 GB container limit)
    # VibeFTA reports a node-budget failure in its JSON result (exit code 0, no probability)
    return "node limit" if r.get("rc") == 0 or "budget exceeded" in (r.get("err") or "") else "error"


for c in sys.argv[1:] or ["core", "wang200", "robotics", "ncsu", "openpra"]:
    runs = {k: load(c, k) for k, _ in CONFIGS}
    if not all(runs.values()):
        continue
    ids = sorted(set.intersection(*(set(r) for r in runs.values())))
    print(f"\n### {c} ({len(ids)} trees; {'development' if c in ('core', 'wang200', 'robotics') else 'test'} family)\n")
    print("| version | solved | node limit | timeout (60 s) | out of memory (3 GB) | prob. mismatches vs snapshot |")
    print("|---|---|---|---|---|---|")
    for k, label in CONFIGS:
        st = [status(runs[k][i]) for i in ids]
        mism = sum(1 for i in ids if runs[k][i].get("ok") and runs["snapshot"][i].get("ok") and
                   abs(runs[k][i]["prob"] - runs["snapshot"][i]["prob"]) > 1e-9 * abs(runs["snapshot"][i]["prob"]) + 1e-300)
        print(f"| {label} | {st.count('ok')} | {st.count('node limit')} | {st.count('timeout')} | {st.count('error')} | {mism} |")
    common = [i for i in ids if all(runs[k][i].get("ok") for k, _ in CONFIGS)]
    print(f"\nTrees solved by all three: {len(common)}. Compute time (timingMs.analysis) on them:\n")
    print("| version | sum (s) | median (ms) | geo-mean (ms) |")
    print("|---|---|---|---|")
    for k, label in CONFIGS:
        ms = [runs[k][i]["ms"] for i in common]
        gm = math.exp(sum(math.log(max(x, 1e-3)) for x in ms) / len(ms)) if ms else float("nan")
        print(f"| {label} | {sum(ms) / 1e3:.3f} | {statistics.median(ms):.2f} | {gm:.2f} |")
    print("\nPer-tree ratio of this branch (geo-mean over trees > 20 ms in either, 95 % bootstrap CI):\n")
    for k, label in CONFIGS[:2]:
        rat = [runs["final"][i]["ms"] / runs[k][i]["ms"] for i in common if max(runs["final"][i]["ms"], runs[k][i]["ms"]) > 20]
        if rat:
            g, lo, hi = geo_ci(rat)
            print(f"- vs {label}: {g:.3f} [{lo:.3f}, {hi:.3f}] over {len(rat)} trees; faster on {sum(x < 1 for x in rat)}, "
                  f"slower on {sum(x > 1 for x in rat)}")
    for k, label in CONFIGS[:2]:
        gained = [i for i in ids if runs["final"][i].get("ok") and not runs[k][i].get("ok")]
        lost = [i for i in ids if runs[k][i].get("ok") and not runs["final"][i].get("ok")]
        print(f"- solved now but not by {label}: {len(gained)} {gained[:12]}{' ...' if len(gained) > 12 else ''}")
        print(f"- solved by {label} but not now: {len(lost)} {lost}")
