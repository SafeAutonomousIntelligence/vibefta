#!/usr/bin/env python3
"""Phase 2H: tree lists for race-debug runs (bench/p2/dbg_shards.sh), from an A/B run.
usage: mk_lists.py PREFIX BASE_ID OTHER_ID SAMPLE.tsv OUTPREFIX [NSHARDS] [--all]
Selects the trees OTHER does not solve, or solves > 1.3x slower than BASE (> 20 ms); --all: every tree.
Writes OUTPREFIX<i>.txt (paths, round-robin shards)."""
import json
import os
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
args = [a for a in sys.argv[1:] if a != "--all"]
everything = "--all" in sys.argv
prefix, base, other, sample, out = args[:5]
n = int(args[5]) if len(args) > 5 else 6
B = {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{base}.jsonl")))}
U = {r["id"]: r for r in map(json.loads, open(os.path.join(R, f"{prefix}-{other}.jsonl")))}
rows = [l.rstrip("\n").split("\t") for l in open(sample) if l.strip() and not l.startswith("#")]
paths = {r[0]: r[8] for r in rows[1:]}
sel = [t for t in sorted(U) if everything or not U[t].get("ok") or
       (B.get(t, {}).get("ok") and B[t]["ms"] > 20 and U[t]["ms"] > 1.3 * B[t]["ms"])]
print(len(sel), "trees")
for i in range(n):
    with open(f"{out}{i}.txt", "w") as f:
        f.write("".join(paths[t] + "\n" for t in sel[i::n]))
