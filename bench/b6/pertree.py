#!/usr/bin/env python3
"""Phase B6 per-tree view of an A/B run (bench/results/p2-runs/<prefix>-<id>.jsonl): trees lost / gained against the
base, trees slower than the base by > 30 % and > 20 ms, the largest gains, and trees the base does not solve.
usage: pertree.py PREFIX BASE_ID OTHER_ID [OTHER_ID ...]   e.g. pertree.py b6-dev B D U R"""
import json
import os
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
prefix, base, others = sys.argv[1], sys.argv[2], sys.argv[3:]


def load(x):
    return {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{x}.jsonl")))}


def st(r, k):
    return (r.get("stats") or {}).get(k)


def fmt(r):
    if r.get("ok"):
        return f"{r['ms'] / 1000:.2f} s"
    return "timeout" if r.get("timeout") else f"fail rc={r.get('rc')}"


B = load(base)
X = {o: load(o) for o in others}
for o, T in X.items():
    print(f"== {o} vs {base}")
    for k, a in B.items():
        b = T[k]
        if a.get("ok") and not b.get("ok"):
            print(f"  LOST {k}: {fmt(a)} -> {fmt(b)} {(b.get('err') or '')[-100:]!r}")
        elif b.get("ok") and not a.get("ok"):
            print(f"  GAINED {k}: {fmt(a)} -> {fmt(b)}")
        elif a.get("ok") and b["ms"] > 1.3 * a["ms"] and b["ms"] > 20:
            print(f"  slower {k}: {a['ms']:.0f} -> {b['ms']:.0f} ms; circuit {st(a, 'circuitNodes')} -> "
                  f"{st(b, 'circuitNodes')}; race nodes {st(a, 'raceNodesCreated')} -> {st(b, 'raceNodesCreated')}; "
                  f"created {st(a, 'bddNodesCreated')} -> {st(b, 'bddNodesCreated')}")
    g = sorted(((B[k]["ms"] - T[k]["ms"], k) for k in B if B[k].get("ok") and T[k].get("ok")), reverse=True)[:8]
    print("  largest gains: " + "; ".join(f"{k} {B[k]['ms'] / 1000:.2f} -> {T[k]['ms'] / 1000:.2f} s" for _, k in g))
print("== not solved by the base: " + "; ".join(f"{k} ({', '.join(f'{o} {fmt(T[k])}' for o, T in X.items())})"
                                              for k, a in B.items() if not a.get("ok")))
