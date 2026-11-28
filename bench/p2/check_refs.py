#!/usr/bin/env python3
"""Correctness of the Phase 2 final runs: every probability of `final` against an independent reference
(bench/bench.py reference_values: GPMC/Storm logs, Aralia table, OpenPRA published values), else against the
answers of the other tools in the first benchmark round (each with its own tolerance, bench.py TOOLS).
usage: FTA_EXTERNAL=... check_refs.py --results MAIN/bench/results [corpus ...]"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import bench  # noqa: E402

RUNS = {"core": "final-cold", "wang200": "final-wang200", "robotics": "final-robotics", "ncsu": "final-ncsu",
        "openpra": "final-openpra"}
OTHERS = ["scram", "scram-cpp", "storm-t", "coyan", "coyan-ganak", "praxis-best", "xfta"]
ap = argparse.ArgumentParser()
ap.add_argument("--results", required=True)
ap.add_argument("--run", default="final")
ap.add_argument("corpora", nargs="*")
a = ap.parse_args()
bench.TRACK = "cold"
refs = bench.reference_values()
for c in a.corpora or list(RUNS):
    path = os.path.join(ROOT, "bench", "results", "p2-runs", f"full-{c}-{a.run}.jsonl")
    if not os.path.exists(path):
        continue
    mine = {r["id"]: r for r in (json.loads(l) for l in open(path)) if r.get("ok")}
    d = os.path.join(a.results, RUNS[c])
    inst = {i["id"]: i for i in json.load(open(os.path.join(d, "instances.json")))}
    other = {}
    for t in OTHERS:
        recs = bench.load(d, t)
        parse, tol = bench.TOOLS[t][1], bench.TOOLS[t][2]
        for k, r in recs.items():
            if k.startswith("__") or "#" in k or r["timeout"] or r["returncode"] != 0:
                continue
            try:
                v = parse(r, inst.get(k, {}).get("top")) if t.startswith("scram") else parse(r)
            except Exception:
                v = None
            if v is not None:
                other.setdefault(k, []).append((t, v, tol))
    n_ref = n_tool = bad = unchecked = same_prev = 0
    for k, r in mine.items():
        p = r["prob"]
        if k in refs:
            v, src, digits = refs[k]
            n_ref += 1
            if abs(p - v) > max(0.5 * 10 ** (-digits + 1) * abs(v), 1e-300) * 1.0001 and abs(p - v) > 1e-9 * abs(v):
                bad += 1
                print(f"  {c} {k}: {p!r} vs reference {v!r} ({src})")
        elif k in other:
            n_tool += 1
            ok = [abs(p - v) <= tol * max(abs(v), 1e-300) for t, v, tol in other[k]]
            if not any(ok):
                bad += 1
                print(f"  {c} {k}: {p!r} vs {other[k]}")
        else:
            unchecked += 1
            prev = [json.loads(l) for n in ("mainB", "snapshot")
                    for l in open(os.path.join(ROOT, "bench", "results", "p2-runs", f"full-{c}-{n}.jsonl"))]
            prev = [q["prob"] for q in prev if q["id"] == k and q.get("ok")]
            if prev:
                same_prev += 1
                if any(abs(p - q) > 1e-9 * abs(q) for q in prev):
                    print(f"  {c} {k}: {p!r} vs earlier VibeFTA {prev}")
    print(f"{c}: of the {unchecked} without reference, {same_prev} also solved by main/snapshot (agreeing to 1e-9 unless listed)")
    print(f"{c}: {len(mine)} solved by {a.run}; checked against an independent reference {n_ref}, against another tool "
          f"{n_tool}; disagreements {bad}; no reference and no other tool {unchecked}")
