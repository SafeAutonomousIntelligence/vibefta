#!/usr/bin/env python3
"""Phase 2 development sample (bench/samples/phase2-dev.tsv): about 150 trees from the DEVELOPMENT
families only (core = the 308-tree set, Wang 200, robotics), stratified by family and size class.

Test families (NCSU, OpenPRA) are never sampled: they are used only for the final check.

Selection (deterministic, seed 1), from VibeFTA's outcomes in the first benchmark round
(bench/results/final-cold, final-wang200, final-robotics; snapshot fta-a5fb880225b7 / vibefta-9e8bfb480d4a):
  1. hard trees: solved with 1-60 s compute; up to 30, spread over families (round robin, slowest first)
  2. unsolved trees (node limit / timeout): 5, spread over families
  3. the rest: stratified random sample over (family, size class), at least 2 per stratum where possible,
     otherwise proportional to the square root of the stratum size.
usage: python3 bench/p2/mk_sample.py [--results DIR] [--n 150]
"""
import argparse
import collections
import json
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import bench  # noqa: E402

SIZE_CLASSES = [(0, 100, "0-100"), (101, 1000, "101-1k"), (1001, 10000, "1k-10k"), (10001, 10 ** 9, ">10k")]
DEV_RUNS = ["final-cold", "final-wang200", "final-robotics"]


def size_class(be):
    for lo, hi, name in SIZE_CLASSES:
        if be is not None and lo <= be <= hi:
            return name
    return "?"


def group(family):
    """Stratification family: core families as in the benchmark, robotics by class, Wang as one."""
    return family


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(ROOT, "bench", "results"))
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--hard", type=int, default=30)
    ap.add_argument("--unsolved", type=int, default=5)
    ap.add_argument("--out", default=os.path.join(ROOT, "bench", "samples", "phase2-dev.tsv"))
    ap.add_argument("--data-root", default=ROOT, help="checkout holding bench/converted (generated inputs)")
    a = ap.parse_args()
    bench.TRACK = "cold"
    bench.ROOT = a.data_root
    bench.CONV = os.path.join(a.data_root, "bench", "converted")
    rows = []
    for run in DEV_RUNS:
        d = os.path.join(a.results, run)
        inst = {i["id"]: i for i in json.load(open(os.path.join(d, "instances.json")))}
        fta = bench.load(d, "fta")
        for iid, i in inst.items():
            r = fta.get(iid)
            ok = r is not None and r["returncode"] == 0 and not r["timeout"] and bench.parse_fta(r) is not None
            ms = bench.phases("fta", r, fta)["compute"] * 1e3 if ok else None
            be, gates = bench.instance_size(i)
            rows.append({"id": iid, "family": i["family"], "path": i.get("xml") or i.get("dft"), "be": be, "gates": gates,
                         "size": size_class(be), "ms": ms, "status": "ok" if ok else ("timeout" if r and r["timeout"] else "unsolved")})
    rnd = random.Random(1)
    pick = {}

    def take(r, why):
        if r["id"] not in pick:
            pick[r["id"]] = dict(r, why=why)

    def round_robin(cands, k, why):
        by = collections.defaultdict(list)
        for r in cands:
            by[r["family"]].append(r)
        fams = sorted(by)
        while k > 0 and any(by.values()):
            for f in fams:
                if by[f] and k > 0:
                    take(by[f].pop(0), why)
                    k -= 1

    hard = sorted([r for r in rows if r["ms"] is not None and 1000 <= r["ms"] <= 60000], key=lambda r: -r["ms"])
    round_robin(hard, a.hard, "hard")
    uns = [r for r in rows if r["status"] != "ok"]
    rnd.shuffle(uns)
    round_robin(sorted(uns, key=lambda r: (r["be"] or 0)), a.unsolved, "unsolved")
    strata = collections.defaultdict(list)
    for r in rows:
        if r["status"] == "ok" and r["id"] not in pick:
            strata[(group(r["family"]), r["size"])].append(r)
    for k in strata:
        rnd.shuffle(strata[k])
    left = a.n - len(pick)
    # proportional to the square root of the stratum size: large families (random_scram, Wang) do not
    # crowd out the small ones
    total = sum(len(v) ** 0.5 for v in strata.values())
    quota = {k: min(len(v), max(min(2, len(v)), round(left * len(v) ** 0.5 / total))) for k, v in strata.items()}
    while sum(quota.values()) > left:  # trim the largest quotas first (never below 1)
        k = max(quota, key=lambda k: (quota[k], k))
        quota[k] -= 1
    for k in sorted(strata):
        for r in strata[k][:quota[k]]:
            take(r, "stratified")
    out = sorted(pick.values(), key=lambda r: (r["family"], r["be"] or 0, r["id"]))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        f.write("# Phase 2 development sample (bench/p2/mk_sample.py): development families only (core, Wang 200, robotics)\n")
        f.write("# baseline = VibeFTA outcome in the first benchmark round (compute ms; status ok / unsolved / timeout)\n")
        f.write("id\tfamily\tsize_class\tbasic_events\tgates\tbaseline_status\tbaseline_ms\twhy\tpath\n")
        for r in out:
            f.write(f"{r['id']}\t{r['family']}\t{r['size']}\t{r['be']}\t{r['gates']}\t{r['status']}\t"
                    f"{'' if r['ms'] is None else round(r['ms'], 2)}\t{r['why']}\t{r['path']}\n")
    c = collections.Counter((r["family"], r["size"]) for r in out)
    print(len(out), "trees;", collections.Counter(r["why"] for r in out))
    for k in sorted(c):
        print(" ", k, c[k])


if __name__ == "__main__":
    main()
