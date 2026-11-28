#!/usr/bin/env python3
"""Phase 2H: records of an A/B run that were in flight while the containers were paused (docker pause, 10:19-11:26
on 2026-11-20): wall time > LIMIT s (default 75; the run's own limit is 60 s plus start-up).
usage: paused.py PREFIX [LIMIT]   -> per shard file: line index, tree, wall (s), timeout flag.
With --drop: removes every record of those trees from all configurations' shard files (to be rerun)."""
import glob
import json
import os
import sys

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "p2-runs")
args = [a for a in sys.argv[1:] if a != "--drop"]
prefix = args[0]
limit = float(args[1]) if len(args) > 1 else 75.0
bad = set()
for f in sorted(glob.glob(os.path.join(R, f"{prefix}-*.[0-9].jsonl"))):
    for i, l in enumerate(open(f)):
        r = json.loads(l)
        if r.get("wall", 0) > limit:
            bad.add(r["id"])
            print(os.path.basename(f), i, r["id"], round(r["wall"]), "timeout" if r.get("timeout") else "")
print("trees:", sorted(bad))
if "--drop" in sys.argv:
    for f in sorted(glob.glob(os.path.join(R, f"{prefix}-*.[0-9].jsonl"))):
        keep = [l for l in open(f) if json.loads(l)["id"] not in bad]
        with open(f, "w") as fh:
            fh.writelines(keep)
    print("dropped")
