#!/usr/bin/env python3
"""Summary of bench/b6/ordercheck.py output: match counts and the cost of the orders (µs per module, median and
mean by input-count class). usage: checksum.py RESULT.tsv [RESULT.tsv ...] (one label per file: its basename)"""
import os
import statistics
import sys

CLASSES = [(1, 3), (4, 16), (17, 50), (51, 200), (201, 1000), (1001, 10 ** 9)]
for path in sys.argv[1:]:
    rows = [l.rstrip("\n").split("\t") for l in open(path) if l.strip()]
    rows = [(r[0], int(r[1]), int(r[2]), *map(int, r[3:7]), *map(float, r[7:10])) for r in rows]
    print(f"## {os.path.basename(path)}: {len(rows)} modules (records, with repeats of the same key)")
    keys = {}
    for r in rows:
        keys[r[0]] = r
    for label, i in (("sloan = Python sloan", 3), ("rsloan = D1", 4), ("rsloan-span = D4", 5),
                     ("recorded sloan = Python sloan", 6)):
        print(f"- {label}: {sum(r[i] for r in rows)} / {len(rows)} records; distinct keys {sum(r[i] for r in keys.values())}"
              f" / {len(keys)}")
    print("| n | modules | sloan µs (median / mean) | rsloan-span µs (median / mean) | ratio of means |")
    print("|---|---|---|---|---|")
    for lo, hi in CLASSES:
        sel = [r for r in keys.values() if lo <= r[1] <= hi]
        if not sel:
            continue
        s = [r[7] for r in sel]
        d = [r[9] for r in sel]
        print(f"| {lo}–{hi if hi < 10 ** 9 else ''} | {len(sel)} | {statistics.median(s):.1f} / {statistics.mean(s):.1f} | "
              f"{statistics.median(d):.1f} / {statistics.mean(d):.1f} | {statistics.mean(d) / statistics.mean(s):.1f} |")
    print()
