#!/usr/bin/env python3
"""Tree list of the held-out module dataset: every Wang tree (ft<N>.xml in
benchmarks/external/wang-fault-tree-statistic/converted/openpsa of the main checkout) that is in none of
  - wang200 (bench/results/p2-runs/full-wang200.tsv = the trees of the development dataset's wang200 set,
    identical to bench/orderstudy/trees/full-wang200.tsv of the development dataset),
  - the Wang trees of the Phase 2 development sample (bench/samples/phase2-dev.tsv),
  - the Phase 2F held-out sample (bench/samples/phase2f-wang-heldout.tsv).
The first two are the exclusion of bench/p2/mk_wang_heldout.py; the third is its 200 drawn trees.
Writes bench/orderstudy-heldout/trees.tsv (orderstudy format, baseline_ms empty)."""
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
D = "benchmarks/external/wang-fault-tree-statistic/converted/openpsa"
MAIN = os.environ.get("MAIN", os.getcwd())


def ids(f):
    out = set()
    for line in open(os.path.join(ROOT, f)):
        m = re.match(r"wang/(ft\d+)\t", line)
        if m:
            out.add(m.group(1))
    return out


w200 = ids("bench/results/p2-runs/full-wang200.tsv")
dev = ids("bench/samples/phase2-dev.tsv")
f2 = ids("bench/samples/phase2f-wang-heldout.tsv")
allt = sorted((f[:-4] for f in os.listdir(os.path.join(MAIN, D)) if re.fullmatch(r"ft\d+\.xml", f)),
              key=lambda s: int(s[2:]))
rest = [t for t in allt if t not in w200 | dev | f2]
with open(os.path.join(ROOT, "bench/orderstudy-heldout/trees.tsv"), "w") as f:
    f.write(f"# held-out module dataset: the {len(rest)} of {len(allt)} Wang trees outside wang200 ({len(w200)}), the "
            f"development sample ({len(dev)} Wang, {len(dev - w200)} outside wang200) and the Phase 2F held-out sample "
            f"({len(f2)}); bench/orderstudy-heldout/mk_trees.py\n")
    f.write("id\tfamily\tsize_class\tbasic_events\tgates\tbaseline_status\tbaseline_ms\twhy\tpath\n")
    for t in rest:
        f.write(f"wang/{t}\twang\t\t\t\t\t\theldout\t{D}/{t}.xml\n")
print(f"all {len(allt)}, wang200 {len(w200)}, dev wang {len(dev)} (outside wang200 {len(dev - w200)}), "
      f"phase2f {len(f2)} (overlap with wang200/dev {len(f2 & (w200 | dev))}), listed {len(rest)}")
