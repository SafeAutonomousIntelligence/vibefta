#!/usr/bin/env python3
"""Small-tree overhead: mean timingMs (preprocess, analysis) over R interleaved repetitions per variant.

usage: micro.py BIN SAMPLE.tsv R ID... ; VARIANTS env as in smoke.py (';'-separated --disable lists, "none")."""
import json
import os
import statistics
import subprocess
import sys

bin_, sample, reps, ids = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
rows = [l.rstrip("\n").split("\t") for l in open(sample) if l.strip() and not l.startswith("#")]
path = {r[0]: r[-1] for r in rows[1:]}
variants = os.environ.get("VARIANTS", "none").split(";")
for i in ids:
    acc = {v: {"preprocess": [], "analysis": []} for v in variants}
    for _ in range(reps):
        for v in variants:
            cmd = [bin_, "analyze", "/work/" + path[i], "--mission", "1"] + ([] if v == "none" else ["--disable", v])
            t = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout)["timingMs"]
            for k in acc[v]:
                acc[v][k].append(t[k])
    print(i[-30:], "  ".join(f"{v}: pre {statistics.median(acc[v]['preprocess']):.3f} ms, compute "
                              f"{statistics.median(acc[v]['analysis']):.3f} ms" for v in variants))
