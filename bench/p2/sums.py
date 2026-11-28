#!/usr/bin/env python3
"""Sums of the timing parts over the trees solved by all given runs: sums.py RUN..."""
import json
import os
import sys

R = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")
runs = {n: {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(R, n + ".jsonl")) if l.strip()} for n in sys.argv[1:]}
ids = [i for i in next(iter(runs.values())) if all(r.get(i, {}).get("ok") for r in runs.values())]
print(f"{len(ids)} trees solved by all")
for n, r in runs.items():
    def s(k):
        return sum(r[i]["t"].get(k, 0) for i in ids) / 1e3
    print(f"{n:28s} compute {s('analysis'):8.2f} s  preprocess {s('preprocess'):7.2f}  race {s('race'):7.2f}  "
          f"build {s('bddBuild'):8.2f}  retry {s('retry'):6.2f}")
