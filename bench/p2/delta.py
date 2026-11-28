#!/usr/bin/env python3
"""Trees with the largest compute difference between two runs: delta.py A B [N]."""
import json
import os
import sys

RUNS = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")


def L(n):
    return {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(RUNS, n + ".jsonl")) if l.strip())}


A, B = L(sys.argv[1]), L(sys.argv[2])
N = int(sys.argv[3]) if len(sys.argv) > 3 else 15
rows = []
for k, a in A.items():
    b = B.get(k)
    if b and a.get("ok") and b.get("ok"):
        rows.append((b["ms"] - a["ms"], k, a, b))
rows.sort(key=lambda r: r[0])


def line(r):
    d, k, a, b = r
    ta, tb = a["t"], b["t"]
    return (f"  {k[-34:]:34s} A {a['ms']:9.1f} B {b['ms']:9.1f} | A pre {ta.get('preprocess', 0):7.1f} race {ta.get('race', 0):7.1f} "
            f"build {ta.get('bddBuild', 0):8.1f} retry {ta.get('retry', 0):7.1f} | B pre {tb.get('preprocess', 0):7.1f} "
            f"race {tb.get('race', 0):7.1f} build {tb.get('bddBuild', 0):8.1f} retry {tb.get('retry', 0):7.1f} | peak "
            f"{a['stats']['bddPeakNodes']} -> {b['stats']['bddPeakNodes']}")


print(f"B faster (B = {sys.argv[2]}):")
for r in rows[:N]:
    print(line(r))
print("B slower:")
for r in rows[-N:]:
    print(line(r))
