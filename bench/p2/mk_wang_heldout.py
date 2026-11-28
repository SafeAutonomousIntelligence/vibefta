#!/usr/bin/env python3
"""Phase 2F held-out sample: 200 Wang trees that are not in wang200 (bench/results/p2-runs/full-wang200.tsv) nor in
the development sample, drawn with random.Random(20261119) from the sorted list of the other converted trees
(ft<N>.xml in benchmarks/external/wang-fault-tree-statistic/converted/openpsa). Drawn before any run on them.
Writes bench/samples/phase2f-wang-heldout.tsv (ab.py format; baseline_ms empty)."""
import os
import random
import re

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
D = "benchmarks/external/wang-fault-tree-statistic/converted/openpsa"
MAIN = os.environ.get("MAIN", os.getcwd())
used = set()
for f in ("bench/results/p2-runs/full-wang200.tsv", "bench/samples/phase2-dev.tsv"):
    for line in open(os.path.join(ROOT, f)):
        m = re.match(r"wang/(ft\d+)\t", line)
        if m:
            used.add(m.group(1))
allt = sorted((f[:-4] for f in os.listdir(os.path.join(MAIN, D)) if re.fullmatch(r"ft\d+\.xml", f)),
              key=lambda s: int(s[2:]))
rest = [t for t in allt if t not in used]
pick = sorted(random.Random(20261119).sample(rest, 200), key=lambda s: int(s[2:]))
out = os.path.join(ROOT, "bench/samples/phase2f-wang-heldout.tsv")
with open(out, "w") as f:
    f.write(f"# Phase 2F held-out: 200 of the {len(rest)} Wang trees outside wang200 and the development sample "
            f"(of {len(allt)}), random.Random(20261119).sample; bench/p2/mk_wang_heldout.py\n")
    f.write("id\tfamily\tsize_class\tbasic_events\tgates\tbaseline_status\tbaseline_ms\twhy\tpath\n")
    for t in pick:
        f.write(f"wang/{t}\twang\t\t\t\t\t\theldout\t{D}/{t}.xml\n")
print(len(used), len(allt), len(rest), pick[:5])
