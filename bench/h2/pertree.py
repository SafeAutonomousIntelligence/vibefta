#!/usr/bin/env python3
"""Phase 2H: per-tree outcomes of an A/B run (bench/results/p2-runs/<PREFIX>-<ID>.jsonl).
usage: pertree.py PREFIX ID [ID ...] [--only-diff]
One line per tree: compute time in s (or timeout / killed / failed), circuit nodes and fallback builds."""
import json
import os
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
args = sys.argv[1:]
only_diff = "--only-diff" in args
args = [a for a in args if a != "--only-diff"]
prefix, ids = args[0], args[1:]
runs = {i: {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{i}.jsonl")))} for i in ids}


def cell(r):
    if r is None:
        return "-"
    if r.get("ok"):
        st = r.get("stats") or {}
        fb = st.get("fallbackBuilds", 0)
        return f"{r['ms'] / 1000:7.2f} s c{st.get('circuitNodes', 0) / 1e6:5.2f}M" + (f" fb{fb}" if fb else "")
    if r.get("timeout"):
        return "timeout"
    if r.get("rc") == -9:
        return "killed (3 GB)"
    if "budget" in (r.get("err") or "").lower():
        return "budget exceeded"
    return "failed: " + (r.get("err") or "")[-60:].replace("\n", " ")


trees = sorted(set().union(*[set(d) for d in runs.values()]))
print("tree".ljust(30) + "".join(i.rjust(30) for i in ids))
for t in trees:
    cells = [cell(runs[i].get(t)) for i in ids]
    oks = [bool(runs[i].get(t, {}).get("ok")) for i in ids]
    if only_diff and len(set(oks)) == 1:
        continue
    print(t.ljust(30) + "".join(c.rjust(30) for c in cells))
