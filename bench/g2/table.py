#!/usr/bin/env python3
"""Phase 2G summary (Markdown) of an A/B run, same statistics as bench/b6/table.py (geometric-mean ratio with
95 % bootstrap CI, 2000 resamples, seed 1, over the trees solved by both), optionally for one family (id prefix).
usage: table.py PREFIX BASE_ID OTHER_ID [OTHER_ID ...] [--family PREFIX[,PREFIX]]   e.g. table.py g2-dev B N U Up
       table.py PREFIX --same U_ID UP_ID [--family ...]   U' = U where the fallback is not reached; fallback trees
       table.py PREFIX --slow BASE_ID OTHER_ID [--family ...]   trees lost or > 2x slower than the base (> 20 ms)"""
import json
import math
import os
import random
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
args = sys.argv[1:]
fam = None
if "--family" in args:
    i = args.index("--family")
    fam = tuple(args[i + 1].split(","))
    del args[i:i + 2]
prefix = args.pop(0)
KEYS = ("bddNodesCreated", "raceNodesCreated", "cacheLookups", "bddPeakNodes", "circuitNodes")


def load(x):
    d = {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{x}.jsonl")))}
    return {k: v for k, v in d.items() if fam is None or k.startswith(fam)}


def geo_ci(rat, n=2000):
    if not rat:
        return float("nan"), float("nan"), float("nan")
    g = math.exp(sum(map(math.log, rat)) / len(rat))
    rnd = random.Random(1)
    bs = sorted(math.exp(sum(math.log(rat[rnd.randrange(len(rat))]) for _ in rat) / len(rat)) for _ in range(n))
    return g, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def st(r, k):
    return (r.get("stats") or {}).get(k) or 0


def outcome(r):
    if r.get("ok"):
        return "ok"
    if r.get("timeout"):
        return "timeout"
    if r.get("rc") == -9:
        return "killed (3 GB)"
    return "failed"


def table(base, others):
    A = load(base)
    print("| config | solved | lost / gained | common | sum (s) base -> config | ratio > 20 ms [95 % CI] (n) | "
          "small: sum (ms) base -> config, ratio [CI] (n) | max rel. prob. diff | " + " | ".join(KEYS) + " |")
    print("|---" * (8 + len(KEYS)) + "|")
    for o in others:
        B = load(o)
        common = [k for k in A if A[k].get("ok") and B.get(k, {}).get("ok")]
        lost = [k for k in A if A[k].get("ok") and not B.get(k, {}).get("ok")]
        gained = [k for k in A if B.get(k, {}).get("ok") and not A[k].get("ok")]
        big = [k for k in common if A[k]["ms"] > 20]
        small = [k for k in common if 0 < A[k]["ms"] <= 20 and B[k]["ms"] > 0]
        g, lo, hi = geo_ci([B[k]["ms"] / A[k]["ms"] for k in big])
        gs, los, his = geo_ci([B[k]["ms"] / A[k]["ms"] for k in small])
        sa, sb = sum(A[k]["ms"] for k in common) / 1000, sum(B[k]["ms"] for k in common) / 1000
        ssa, ssb = sum(A[k]["ms"] for k in small), sum(B[k]["ms"] for k in small)
        dp = max((abs(B[k]["prob"] - A[k]["prob"]) / abs(A[k]["prob"]) for k in common if A[k]["prob"]), default=0)
        cnt = []
        for key in KEYS:
            x, y = sum(st(A[k], key) for k in common), sum(st(B[k], key) for k in common)
            cnt.append(f"{x / 1e6:.1f}M -> {y / 1e6:.1f}M ({(y / x - 1) * 100:+.1f} %)" if x else "-")
        print(f"| {o} | {sum(1 for r in B.values() if r.get('ok'))} (base {sum(1 for r in A.values() if r.get('ok'))}) | "
              f"{len(lost)} / {len(gained)} | {len(common)} | {sa:.1f} -> {sb:.1f} | {g:.3f} [{lo:.3f}, {hi:.3f}] ({len(big)}) | "
              f"{ssa:.0f} -> {ssb:.0f}, {gs:.3f} [{los:.3f}, {his:.3f}] ({len(small)}) | {dp:.1e} | " + " | ".join(cnt) + " |")
        for k in lost:
            print(f"  lost {k}: base {A[k]['ms'] / 1000:.2f} s, {o} {outcome(B.get(k, {}))}")
        for k in gained:
            print(f"  gained {k}: base {outcome(A[k])}, {o} {B[k]['ms'] / 1000:.2f} s")


def same(u, up):
    U, P = load(u), load(up)
    diff, eq, fb = [], 0, []
    for k in U:
        a, b = U[k], P.get(k, {})
        fa, fbb = st(a, "fallbackBuilds"), st(b, "fallbackBuilds")
        if fa or fbb or not (a.get("ok") and b.get("ok")):
            if fa or fbb or a.get("ok") != b.get("ok"):
                fb.append(k)
            continue
        if all(st(a, key) == st(b, key) for key in KEYS) and a["prob"] == b["prob"]:
            eq += 1
        else:
            diff.append(k)
    print(f"trees solved by both without a fallback build: {eq} identical counters and probability, {len(diff)} different"
          + (": " + ", ".join(diff) if diff else ""))
    unsolved = [k for k in U if not U[k].get("ok") and not P.get(k, {}).get("ok")]
    print(f"unsolved by both (no stats; fallback unknown without FTA_RACE_DEBUG): {', '.join(unsolved) or '-'}")
    for k in fb:
        a, b = U[k], P.get(k, {})
        def d(r):
            return (f"{r['ms'] / 1000:.2f} s, fallback builds {st(r, 'fallbackBuilds')}, retry {r['t'].get('retry', 0) / 1000:.1f} s"
                    if r.get("ok") else outcome(r))
        print(f"  fallback or outcome differs: {k}: {u} {d(a)}; {up} {d(b)}")


def slow(base, o):
    A, B = load(base), load(o)
    for k in A:
        if not A[k].get("ok"):
            continue
        b = B.get(k, {})
        if not b.get("ok"):
            print(f"  lost {k}: base {A[k]['ms'] / 1000:.2f} s, {o} {outcome(b)}")
        elif A[k]["ms"] > 20 and b["ms"] > 2 * A[k]["ms"]:
            print(f"  > 2x {k}: base {A[k]['ms'] / 1000:.2f} s, {o} {b['ms'] / 1000:.2f} s, circuit "
                  f"{st(A[k], 'circuitNodes')} -> {st(b, 'circuitNodes')}, race nodes {st(A[k], 'raceNodesCreated')} -> "
                  f"{st(b, 'raceNodesCreated')}, fallback builds {st(b, 'fallbackBuilds')}")


if args[0] == "--same":
    same(args[1], args[2])
elif args[0] == "--slow":
    slow(args[1], args[2])
else:
    table(args[0], args[1:])
