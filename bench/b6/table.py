#!/usr/bin/env python3
"""Phase B6 summary table (Markdown) of an A/B run against its base, same statistics as bench/p2/abcmp.py
(geometric-mean ratio with 95 % bootstrap CI, 2000 resamples, seed 1) over the trees solved by both.
usage: table.py PREFIX BASE_ID OTHER_ID [OTHER_ID ...]   e.g. table.py b6-dev B N D U R"""
import json
import math
import os
import random
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
prefix, base, others = sys.argv[1], sys.argv[2], sys.argv[3:]


def load(x):
    return {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{x}.jsonl")))}


def geo_ci(rat, n=2000):
    g = math.exp(sum(map(math.log, rat)) / len(rat))
    rnd = random.Random(1)
    bs = sorted(math.exp(sum(math.log(rat[rnd.randrange(len(rat))]) for _ in rat) / len(rat)) for _ in range(n))
    return g, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def st(r, k):
    return (r.get("stats") or {}).get(k) or 0


A = load(base)
keys = ("bddNodesCreated", "raceNodesCreated", "cacheLookups", "bddPeakNodes", "circuitNodes")
print("| config | solved | lost / gained | common | sum (s) base -> config | ratio > 20 ms [95 % CI] (n) | "
      "small: sum (ms) base -> config, ratio [CI] (n) | " + " | ".join(keys) + " |")
print("|---" * (7 + len(keys)) + "|")
for o in others:
    B = load(o)
    common = [k for k in A if A[k].get("ok") and B[k].get("ok")]
    lost = sum(1 for k in A if A[k].get("ok") and not B[k].get("ok"))
    gained = sum(1 for k in A if B[k].get("ok") and not A[k].get("ok"))
    big = [k for k in common if A[k]["ms"] > 20]
    small = [k for k in common if A[k]["ms"] <= 20 and A[k]["ms"] > 0 and B[k]["ms"] > 0]
    g, lo, hi = geo_ci([B[k]["ms"] / A[k]["ms"] for k in big])
    gs, los, his = geo_ci([B[k]["ms"] / A[k]["ms"] for k in small])
    sa, sb = sum(A[k]["ms"] for k in common) / 1000, sum(B[k]["ms"] for k in common) / 1000
    ssa, ssb = sum(A[k]["ms"] for k in small), sum(B[k]["ms"] for k in small)
    cnt = []
    for key in keys:
        x, y = sum(st(A[k], key) for k in common), sum(st(B[k], key) for k in common)
        cnt.append(f"{x / 1e6:.1f}M -> {y / 1e6:.1f}M ({(y / x - 1) * 100:+.1f} %)" if x else "-")
    print(f"| {o} | {sum(1 for r in B.values() if r.get('ok'))} (base {sum(1 for r in A.values() if r.get('ok'))}) | "
          f"{lost} / {gained} | {len(common)} | {sa:.1f} -> {sb:.1f} | {g:.3f} [{lo:.3f}, {hi:.3f}] ({len(big)}) | "
          f"{ssa:.0f} -> {ssb:.0f}, {gs:.3f} [{los:.3f}, {his:.3f}] ({len(small)}) | " + " | ".join(cnt) + " |")
