"""Tree list of the BDD trace dataset (docs/BDD_TRACES.md):
    make_trees.py <repo root with benchmarks/> > bench/bddreplay/trees.tsv
1. the 84 trees of the BDD-engine comparison (bench/results/engines/trees.tsv);
2. a deterministic sample of larger trees from the Wang, OpenPRA and NCSU corpora of bench/bench.py
   (bench/results/final-{wang200,openpra,ncsu}/instances.json): per family the 3 largest Open-PSA
   files and the one at the 75th size percentile (ties by id).
"""
import json
import os
import sys

root = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
res = os.path.join(here, "..", "results")
seen = set()
for line in open(os.path.join(res, "engines", "trees.tsv")):
    tid, rel = line.rstrip("\n").split("\t")
    seen.add(rel)
    print("%s\t%s" % (tid, rel))
for d in ("final-wang200", "final-openpra", "final-ncsu"):
    fam = {}
    for x in json.load(open(os.path.join(res, d, "instances.json"))):
        fam.setdefault(x["family"], []).append((os.path.getsize(os.path.join(root, x["xml"])), x["id"], x["xml"]))
    for f in sorted(fam):
        v = sorted(fam[f])
        pick = v[-3:] + [v[(3 * len(v)) // 4]]
        for size, tid, rel in sorted(set(pick)):
            if rel not in seen:
                seen.add(rel)
                print("%s\t%s" % (tid, rel))
