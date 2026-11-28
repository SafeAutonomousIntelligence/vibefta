#!/usr/bin/env python3
"""Phase B6, dfs diagnosis (inside a container, /work = checkout): on the given trees, run VibeFTA with
FTA_DUMP_STUDY under several settings and count the modules (first preprocessing attempt, n >= 4) whose `dfs`
order is not the module's canonical depth-first order (records number the inputs canonically, so the canonical
order is 0..n-1), in total and among read-once AND/OR modules (only and/or gates, no node with two parent
occurrences in the module).

usage: dfscause.py TREES.tsv MAX_TREES OUT.tsv  (settings fixed below; hook = ef575c5 = main 1d3f9e5 + FTA_DUMP_STUDY)"""
import collections
import os
import subprocess
import sys
import tempfile

SETTINGS = [
    ("hook", "/work/bench/p2/bin/hook", {}, []),
    ("hook-orders-after", "/work/bench/p2/bin/hook", {"FTA_REGROUP_ORDERS": "after"}, []),
    ("hook-noP7P8", "/work/bench/p2/bin/hook", {}, ["--disable", "P7,P8"]),
    ("hook-noP6", "/work/bench/p2/bin/hook", {}, ["--disable", "P6"]),
    ("hook-noP6P7P8", "/work/bench/p2/bin/hook", {}, ["--disable", "P6,P7,P8"]),
    ("b6", "/work/bench/p2/bin/b6", {}, []),
]

rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]
rows = [dict(zip(rows[0], r)) for r in rows[1:]][: int(sys.argv[2])]


def records(path):
    cur = []
    for line in open(path):
        if line.startswith("module "):
            cur = [line]
            continue
        cur.append(line)
        if line == "end\n":
            yield cur


out = open(sys.argv[3], "w")
out.write("setting\ttree\tmodules\tmismatch\treadonce\treadonce_mismatch\n")
for r in rows:
    for name, binp, env, args in SETTINGS:
        fd, dump = tempfile.mkstemp()
        os.close(fd)
        try:
            subprocess.run([binp, "analyze", "/work/" + r["path"], "--mission", "1"] + args, capture_output=True,
                           timeout=20, env=dict(os.environ, FTA_DUMP_STUDY=dump, **env))
        except subprocess.TimeoutExpired:
            pass
        c = collections.Counter()
        for rec in records(dump):
            h = rec[0].split()
            if h[1] != "0" or int(h[4]) < 4:
                continue
            n = int(h[4])
            d = [int(x) for x in next(l for l in rec if l.startswith("horder dfs ")).split()[2:]]
            gates = [l.split() for l in rec if l.startswith("gate ")]
            occ = collections.Counter(int(x) >> 1 for g in gates for x in g[4:])
            ro = all(g[1] in ("and", "or") for g in gates) and all(v <= 1 for v in occ.values())
            mis = d != list(range(n))
            c["modules"] += 1
            c["mismatch"] += mis
            c["readonce"] += ro
            c["readonce_mismatch"] += ro and mis
        os.remove(dump)
        out.write(f"{name}\t{r['id']}\t{c['modules']}\t{c['mismatch']}\t{c['readonce']}\t{c['readonce_mismatch']}\n")
        out.flush()
