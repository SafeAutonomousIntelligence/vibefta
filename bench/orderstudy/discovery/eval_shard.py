#!/usr/bin/env python3
"""Evaluates one shard of the distinct modules (inside a container, /work = checkout) with ordereval:
all 10 heuristic orders, sifting to convergence from the best one, exact minimum for small modules.

usage: eval_shard.py MODULES.txt.gz OUT_PREFIX SHARD/NSHARDS [ordereval options...]
Writes OUT_PREFIX.<shard>.jsonl (one line per module, resumable). Modules are dealt round-robin by size
rank so that every shard gets a similar mix. A module whose ordereval run exceeds 1800 s wall time gets
{"key": ..., "timeout": true}."""
import glob
import gzip
import json
import os
import subprocess
import sys

src, prefix, shard = sys.argv[1], sys.argv[2], sys.argv[3]
extra = sys.argv[4:]
k, nk = map(int, shard.split("/"))
records, cur = [], []
with gzip.open(src, "rt") as f:
    for line in f:
        cur.append(line)
        if line == "end\n":
            records.append("".join(cur))
            cur = []
mine = records[k::nk]
out = f"{prefix}.{k}.jsonl"
done = set()  # modules evaluated by any earlier run with this prefix (any shard count)
for p in glob.glob(f"{prefix}.*.jsonl"):
    done |= {json.loads(l)["key"] for l in open(p) if l.strip()}
with open(out, "a") as fo:
    for rec in mine:
        key = rec.split("\n", 1)[0].split()[1]
        if key in done:
            continue
        try:
            p = subprocess.run(["bench/orderstudy/discovery/bin/ordereval"] + extra, input=rec, capture_output=True, text=True,
                               timeout=1800)
            line = p.stdout.strip()
            if p.returncode != 0 or not line:
                line = json.dumps({"key": key, "error": p.stderr[-300:]})
        except subprocess.TimeoutExpired:
            line = json.dumps({"key": key, "timeout": True})
        fo.write(line + "\n")
        fo.flush()
