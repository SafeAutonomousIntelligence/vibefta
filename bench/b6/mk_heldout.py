#!/usr/bin/env python3
"""Phase B6 held-out timing sample: 200 of the 609 Wang trees of the order study's held-out module dataset
(bench/orderstudy-heldout/trees.tsv: all Wang trees outside wang200, the development sample and the Phase 2F
held-out sample), drawn with random.Random(20261120).sample from the list sorted by tree number, before any
timing run on them. Writes bench/samples/b6-wang-heldout.tsv (ab.py format; baseline_ms empty)."""
import os
import random

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, "bench/orderstudy-heldout/trees.tsv"))
        if l.strip() and not l.startswith("#")]
head, rows = rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]
rows.sort(key=lambda r: int(r["id"].split("/ft")[1]))
assert len(rows) == 609
pick = sorted(random.Random(20261120).sample(rows, 200), key=lambda r: int(r["id"].split("/ft")[1]))
out = os.path.join(ROOT, "bench/samples/b6-wang-heldout.tsv")
with open(out, "w") as f:
    f.write("# Phase B6 held-out timing sample: 200 of the 609 Wang trees of bench/orderstudy-heldout/trees.tsv, "
            "random.Random(20261120).sample; bench/b6/mk_heldout.py\n")
    f.write("\t".join(head) + "\n")
    for r in pick:
        f.write("\t".join(r[h] for h in head) + "\n")
print(len(pick), [r["id"] for r in pick[:5]])
