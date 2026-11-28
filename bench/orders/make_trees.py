#!/usr/bin/env python3
"""Evaluation set of the variable-order study: the 44 hard/slow trees of bench/headroom/trees.txt
plus 40 further trees drawn (seed 20261106) from bench/results/checkpoint1b/instances.json.
Usage: make_trees.py <main repo root> > trees.txt   (columns: id, path relative to the main repo, set)
"""
import json
import random
import sys

root = sys.argv[1].rstrip("/")
hard = [l.rstrip("\n").split("\t") for l in open(f"{root}/bench/headroom/trees.txt") if l.strip()]
inst = json.load(open(f"{root}/bench/results/checkpoint1b/instances.json"))
taken = {h[0] for h in hard}
pool = sorted((i for i in inst if i["id"] not in taken), key=lambda i: i["id"])
extra = random.Random(20261106).sample(pool, 40)
for i, p in hard:
    print(f"{i}\t{p}\theadroom")
for i in sorted(extra, key=lambda i: i["id"]):
    print(f"{i['id']}\t{i.get('dft') or i.get('xml')}\trandom")
