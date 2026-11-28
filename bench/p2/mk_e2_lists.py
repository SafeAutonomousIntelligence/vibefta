#!/usr/bin/env python3
"""Phase 2E test-family tree lists (bench/results/p2-runs/e2-{ncsu,openpra}-{solved,rest}.tsv).

usage: mk_e2_lists.py MAIN_RESULTS_DIR
solved = trees solved in the earlier full runs (NCSU: c2b-ncsu-solved.tsv, the 121 trees of Phase 2C;
OpenPRA: ok in full-openpra-final.jsonl), rest = the other trees of full-{ncsu,openpra}.tsv."""
import json
import os
import sys

M = sys.argv[1]
OUT = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")


def split(full, solved_ids, name):
    lines = open(os.path.join(M, full)).readlines()
    hdr = [l for l in lines if l.startswith("#") or l.startswith("id\t")]
    rows = [l for l in lines if l not in hdr]
    ok = [l for l in rows if l.split("\t")[0] in solved_ids]
    rest = [l for l in rows if l.split("\t")[0] not in solved_ids]
    open(os.path.join(OUT, f"e2-{name}-solved.tsv"), "w").writelines(hdr + ok)
    open(os.path.join(OUT, f"e2-{name}-rest.tsv"), "w").writelines(hdr + rest)
    print(name, len(ok), len(rest))


opr = {json.loads(l)["id"] for l in open(os.path.join(M, "full-openpra-final.jsonl")) if json.loads(l).get("ok")}
split("full-openpra.tsv", opr, "openpra")
ncsu = {l.split("\t")[0] for l in open(os.path.join(M, "c2b-ncsu-solved.tsv")) if not l.startswith("#")}
split("full-ncsu.tsv", ncsu, "ncsu")
