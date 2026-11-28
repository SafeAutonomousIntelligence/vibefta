#!/usr/bin/env python3
"""Cost of the exact search (inside a container on one otherwise idle core, /work = checkout).

usage: exact_cost.py MODULES.txt [MEM_MB] [TIME_S]
For every module record of MODULES.txt (selected by hand: the modules with n in 16..24 whose best known size is
farthest above the lower bound), runs ordereval --exact with the best known size as upper bound ("pruned") and
without it ("no bound"). Writes bench/orderstudy/results/exact_cost.jsonl.gz."""
import gzip
import json
import subprocess
import sys

src = sys.argv[1]
mem = sys.argv[2] if len(sys.argv) > 2 else "2400"
tcap = sys.argv[3] if len(sys.argv) > 3 else "1200"
recs = [r + "end\n" for r in open(src).read().split("end\n") if r.strip()]
recs.sort(key=lambda r: int(r.split("inputs ")[1].split()[0]))
out = []
for rec in recs:
    for label, extra in (("pruned", []), ("no bound", ["--exact-noub"])):
        p = subprocess.run(["bench/orderstudy/bin/ordereval", "--sift", "--exact", "30", "--exact-mem", mem,
                            "--exact-time", tcap] + extra, input=rec, capture_output=True, text=True)
        d = json.loads(p.stdout) if p.stdout.strip() else {"key": rec.split()[1], "error": p.stderr[-300:]}
        d.pop("orders", None)
        d["label"] = label
        print(d.get("n"), label, json.dumps(d.get("exact")), flush=True)
        out.append(d)
with gzip.open("bench/orderstudy/results/exact_cost.jsonl.gz", "wt") as f:
    for d in out:
        f.write(json.dumps(d) + "\n")
