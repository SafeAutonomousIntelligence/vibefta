#!/usr/bin/env python3
"""Phase 2F: trees of a sample with a 1M race round (raceNodesCreated >= 1M in any of the given runs and
solved by one of them), split into N balanced shards of tree paths: f_select.py SAMPLE.tsv OUTPREFIX N RUN..."""
import json
import os
import sys

R = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")
sample, prefix, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
runs = [{r["id"]: r for r in map(json.loads, open(os.path.join(R, x + ".jsonl")))} for x in sys.argv[4:]]
rows = [l.rstrip("\n").split("\t") for l in open(sample) if l.strip() and not l.startswith("#")]
head = rows[0]
paths = {r[0]: r[head.index("path")] for r in rows[1:]}
sel = []
for k in paths:
    rs = [x.get(k) or {} for x in runs]
    if not any(r.get("ok") for r in rs):
        continue
    race = max((r.get("stats") or {}).get("raceNodesCreated", 0) for r in rs)
    if race >= 1_000_000:
        sel.append((max(r.get("ms") or 0 for r in rs), k))
sel.sort(reverse=True)
shards, load = [[] for _ in range(n)], [0.0] * n
for ms, k in sel:
    j = load.index(min(load))
    load[j] += ms
    shards[j].append(paths[k])
for i, s in enumerate(shards):
    open(f"{prefix}{i}.txt", "w").write("\n".join(s) + "\n")
print(len(sel), [round(x / 1000, 1) for x in load])
