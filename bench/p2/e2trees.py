#!/usr/bin/env python3
"""Per-tree view of interleaved A/B runs: e2trees.py BASE OTHER [N] — the N trees with the largest
absolute compute-time change (ms), with circuit sizes, race nodes and solved status."""
import json
import os
import sys

R = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")


def load(n):
    return {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(R, n + ".jsonl")) if l.strip())}


A, B = load(sys.argv[1]), load(sys.argv[2])
N = int(sys.argv[3]) if len(sys.argv) > 3 else 15


def st(r, k):
    return (r.get("stats") or {}).get(k)


rows = []
for k in A:
    if k not in B:
        continue
    a, b = A[k], B[k]
    ta = a["ms"] if a.get("ok") else 60000.0
    tb = b["ms"] if b.get("ok") else 60000.0
    rows.append((tb - ta, k, a, b, ta, tb))
rows.sort(key=lambda x: -abs(x[0]))
print(f"{'tree':32} {'base ms':>9} {'other ms':>9} {'circ base':>10} {'circ other':>10} {'race base':>10} {'race other':>10}")
for d, k, a, b, ta, tb in rows[:N]:
    fa = "" if a.get("ok") else ("T" if a.get("timeout") else "F")
    fb = "" if b.get("ok") else ("T" if b.get("timeout") else "F")
    print(f"{k:32} {ta:9.1f}{fa:1} {tb:9.1f}{fb:1} {st(a, 'circuitNodes') or 0:10} {st(b, 'circuitNodes') or 0:10}"
          f" {st(a, 'raceNodesCreated') or 0:10} {st(b, 'raceNodesCreated') or 0:10}")
