#!/usr/bin/env python3
"""Checks that gen.py's b5b.<generator> base gives B5b's own orders: compares with the 'order <label>' lines of a B5b
ordereval input file (e.g. its data/a1_in.txt.gz: D4 on all 2,316 development A modules).
usage: check_b5b.py B5B_INPUT.txt.gz LABEL [LABEL...]"""
import sys

from gen import Module, generate, read_records

src, labels = sys.argv[1], sys.argv[2:]
# the full records (with horder lines; D6 uses the dataset's sloan order) of this study
full = {Module(r).key: r for r in read_records("data/devA.txt.gz")}
same = {l: 0 for l in labels}
tot = {l: 0 for l in labels}
for rec in read_records(src):
    m = Module(full[Module(rec).key])
    theirs = {}
    for line in rec.splitlines():
        t = line.split()
        if t and t[0] == "order" and t[1] in labels:
            theirs[t[1]] = [int(x) for x in t[2:]]
    for l, o in theirs.items():
        tot[l] += 1
        same[l] += generate(m, "b5b." + l) == o
for l in labels:
    print(f"{l}: identical on {same[l]} of {tot[l]} modules")
