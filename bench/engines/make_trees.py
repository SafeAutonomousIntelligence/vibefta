"""trees.tsv = the 44 headroom trees (bench/headroom/trees.txt) + 40 random others from
bench/results/final-cold/instances.json (random.Random(7)). Run from the main repo root:
    python3 <this dir>/make_trees.py <out trees.tsv>"""
import json
import random
import sys

hard = [l.rstrip("\n").split("\t") for l in open("bench/headroom/trees.txt") if l.strip()]
inst = json.load(open("bench/results/final-cold/instances.json"))
hard_ids = {t for t, _ in hard}
others = sorted((d["id"], d.get("dft") or d.get("xml") or d["xml_conv"]) for d in inst if d["id"] not in hard_ids)
pick = sorted(random.Random(7).sample(others, 40))
with open(sys.argv[1], "w") as f:
    for t, p in hard + pick:
        f.write(f"{t}\t{p}\n")
print(len(hard), len(pick))
