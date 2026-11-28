#!/usr/bin/env python3
"""Summary of the variable-order study (results/*.jsonl, see run.py).

Per configuration: solved (<= TIMEOUT s), PAR-2, geometric-mean wall-time ratio vs `auto` on the
trees both solve, median BDD peak ratio vs `dfs` on the trees both solve; per-set breakdown; and
a cross-check that every solved probability agrees (P and Q, 1e-12 relative) across configurations.
Writes results/per_tree.tsv (wall time per tree and configuration).
"""
import glob
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = 60.0
RESULTS = os.path.join(HERE, os.environ.get("RESULTS", "results"))
trees = [l.rstrip("\n").split("\t") for l in open(os.path.join(HERE, "trees.txt")) if l.strip()]
tset = {t[0]: t[2] for t in trees}
res = {}
for f in sorted(glob.glob(os.path.join(RESULTS, "*.jsonl"))):
    recs = [json.loads(l) for l in open(f) if l.strip()]
    if recs:
        res[recs[0]["cfg"]] = {r["id"]: r for r in recs}


def ok(r):
    return r is not None and r.get("status") == "ok" and r["wall"] <= TIMEOUT


def geo(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


order = ["auto", "dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level"]
cfgs = [c for c in order if c in res] + sorted(c for c in res if c not in order)
only = sys.argv[1] if len(sys.argv) > 1 else None  # restrict to a set: headroom | random
ids = [t[0] for t in trees if only is None or t[2] == only]

print(f"trees: {len(ids)}" + (f" (set {only})" if only else ""))
print(f"{'config':<34} {'done':>4} {'solved':>6} {'PAR-2':>7} {'geo t/auto':>10} {'n':>3} {'faster':>6} "
      f"{'med peak/dfs':>12} {'n':>3} {'only-solved':>11}")
for c in cfgs:
    R = res[c]
    done = [i for i in ids if i in R]
    solved = [i for i in done if ok(R[i])]
    par2 = sum(R[i]["wall"] if ok(R[i]) else 2 * TIMEOUT for i in done) / max(1, len(done))
    A = res.get("auto", {})
    common = [i for i in solved if ok(A.get(i))]
    ratios = [max(R[i]["wall"], 1e-3) / max(A[i]["wall"], 1e-3) for i in common]
    faster = sum(1 for x in ratios if x < 0.95)
    D = res.get("dfs", {})
    cp = [i for i in solved if ok(D.get(i))]
    pr = [R[i]["stats"]["bddPeakNodes"] / max(1, D[i]["stats"]["bddPeakNodes"]) for i in cp]
    others = [i for i in solved if not ok(A.get(i))]
    print(f"{c:<34} {len(done):>4} {len(solved):>6} {par2:>7.2f} {geo(ratios):>10.3f} {len(common):>3} {faster:>6} "
          f"{(statistics.median(pr) if pr else float('nan')):>12.3f} {len(cp):>3} {','.join(o.split('/')[-1] for o in others):>11}")

# probability agreement
bad = 0
for i in ids:
    vals = [(c, res[c][i]) for c in cfgs if ok(res[c].get(i))]
    if len(vals) < 2:
        continue
    c0, r0 = vals[0]
    for c, r in vals[1:]:
        for k in ("P", "Q"):
            a, b = r0[k], r[k]
            if abs(a - b) > 1e-12 * max(abs(a), abs(b), 1e-300):
                bad += 1
                print(f"DISAGREE {i} {k}: {c0} {a!r} vs {c} {b!r}")
print(f"probability cross-check: {bad} disagreements")

with open(os.path.join(RESULTS, "per_tree.tsv"), "w") as f:
    f.write("tree\tset\t" + "\t".join(cfgs) + "\n")
    for t in trees:
        row = []
        for c in cfgs:
            r = res[c].get(t[0])
            row.append("" if r is None else (f"{r['wall']:.3f}" if ok(r) else r.get("status", "?")))
        f.write(f"{t[0]}\t{t[2]}\t" + "\t".join(row) + "\n")
