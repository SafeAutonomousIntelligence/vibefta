#!/usr/bin/env python3
"""Phase 2H held-out Wang sample: 200 of the 409 Wang trees of the order study's held-out module dataset
(bench/orderstudy-heldout/trees.tsv, 609 trees) that are not in Phase B6's held-out timing sample
(bench/samples/b6-wang-heldout.tsv, 200 trees). Drawn with random.Random(20261121).sample from the list sorted
by tree number, before any run on them. Writes bench/samples/h2-wang-heldout.tsv (ab.py format)."""
import os
import random

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def read(path):
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, path)) if l.strip() and not l.startswith("#")]
    return rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]


head, rows = read("bench/orderstudy-heldout/trees.tsv")
used = {r["id"] for r in read("bench/samples/b6-wang-heldout.tsv")[1]}
assert len(rows) == 609 and len(used) == 200
rows = [r for r in rows if r["id"] not in used]
rows.sort(key=lambda r: int(r["id"].split("/ft")[1]))
assert len(rows) == 409
pick = sorted(random.Random(20261121).sample(rows, 200), key=lambda r: int(r["id"].split("/ft")[1]))
out = os.path.join(ROOT, "bench/samples/h2-wang-heldout.tsv")
with open(out, "w") as f:
    f.write("# Phase 2H held-out timing sample: 200 of the 409 Wang trees of bench/orderstudy-heldout/trees.tsv outside "
            "bench/samples/b6-wang-heldout.tsv, random.Random(20261121).sample; bench/h2/mk_wang_heldout.py\n")
    f.write("\t".join(head) + "\n")
    for r in pick:
        f.write("\t".join(r[h] for h in head) + "\n")
print(len(pick), [r["id"] for r in pick[:5]])
