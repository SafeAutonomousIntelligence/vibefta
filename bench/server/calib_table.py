#!/usr/bin/env python3
"""Table of a calibration run (bench/server/calib_all.sh output): per load level, warm runs (rep >= 2) and
cold runs (rep 1) separately.

usage: calib_table.py OUT [OUT ...]          (lines "<label> cpu <c> rep <r> ms <ms>")
Columns: level, containers, warm runs n, median (s), min-max (s), CV over all warm runs (%), largest
per-container CV (%), spread of the per-container medians (max/min), median ratio to the alone level n1,
cold median (s) and cold/warm ratio. CV = sample standard deviation / mean."""
import collections
import statistics as st
import sys

ORDER = ["seq", "n1", "smt2", "n4", "n8", "n12", "n16", "n1b"]
for path in sys.argv[1:]:
    d = collections.defaultdict(lambda: collections.defaultdict(dict))
    for line in open(path):
        f = line.split()
        if len(f) == 7 and f[1] == "cpu":
            d[f[0]][int(f[2])][int(f[4])] = float(f[6]) / 1000
    base = None
    print("\n%s\n" % path)
    print("| level | containers | warm runs | median (s) | min–max (s) | CV all (%) | max CV per container (%) "
          "| container medians max/min | median / alone | cold median (s) | cold / warm |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for lab in ORDER + sorted(set(d) - set(ORDER)):
        if lab not in d:
            continue
        cpus = d[lab]
        warm = [v for c in cpus.values() for r, v in c.items() if r >= 2]
        cold = [c[1] for c in cpus.values() if 1 in c]
        if len(warm) < 2:
            continue
        med = st.median(warm)
        if lab == "n1":
            base = med
        pc = [st.stdev([v for r, v in c.items() if r >= 2]) / st.mean([v for r, v in c.items() if r >= 2])
              for c in cpus.values() if sum(r >= 2 for r in c) >= 2]
        meds = [st.median([v for r, v in c.items() if r >= 2]) for c in cpus.values()]
        print("| %s | %d | %d | %.3f | %.3f–%.3f | %.1f | %.1f | %.3f | %s | %.3f | %.2f |" % (
            lab, len(cpus), len(warm), med, min(warm), max(warm), 100 * st.stdev(warm) / st.mean(warm),
            100 * max(pc), max(meds) / min(meds), "%.3f" % (med / base) if base else "–",
            st.median(cold), st.median(cold) / med))
    if "seq" in d:
        print("\nalone, per CPU (warm median s): " + ", ".join(
            "%d: %.3f" % (c, st.median([v for r, v in d["seq"][c].items() if r >= 2])) for c in sorted(d["seq"])))
