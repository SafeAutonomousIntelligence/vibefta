#!/usr/bin/env python3
"""Full corpus lists for bench/p2/run.sh (same format as the sample), from the first benchmark round:
core, wang200, robotics (development) and ncsu, openpra (test; final check only).
usage: python3 bench/p2/mk_full.py --results MAIN/bench/results --data-root MAIN  -> bench/results/p2-runs/full-<corpus>.tsv"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench"))
sys.path.insert(0, os.path.dirname(__file__))
import bench  # noqa: E402
from mk_sample import size_class  # noqa: E402

RUNS = {"core": "final-cold", "wang200": "final-wang200", "robotics": "final-robotics", "ncsu": "final-ncsu",
        "openpra": "final-openpra"}

ap = argparse.ArgumentParser()
ap.add_argument("--results", default=os.path.join(ROOT, "bench", "results"))
ap.add_argument("--data-root", default=ROOT)
a = ap.parse_args()
bench.TRACK = "cold"
bench.ROOT = a.data_root
bench.CONV = os.path.join(a.data_root, "bench", "converted")
out_dir = os.path.join(ROOT, "bench", "results", "p2-runs")
os.makedirs(out_dir, exist_ok=True)
for corpus, run in RUNS.items():
    d = os.path.join(a.results, run)
    fta = bench.load(d, "fta")
    with open(os.path.join(out_dir, f"full-{corpus}.tsv"), "w") as f:
        f.write(f"# {corpus}: all trees of {run}\n")
        f.write("id\tfamily\tsize_class\tbasic_events\tgates\tbaseline_status\tbaseline_ms\twhy\tpath\n")
        for i in json.load(open(os.path.join(d, "instances.json"))):
            r = fta.get(i["id"])
            ok = r is not None and r["returncode"] == 0 and not r["timeout"] and bench.parse_fta(r) is not None
            ms = bench.phases("fta", r, fta)["compute"] * 1e3 if ok else None
            be, gates = bench.instance_size(i)
            f.write(f"{i['id']}\t{i['family']}\t{size_class(be)}\t{be}\t{gates}\t{'ok' if ok else 'unsolved'}\t"
                    f"{'' if ms is None else round(ms, 2)}\tfull\t{i.get('xml') or i.get('dft')}\n")
    print(corpus, "written")
