#!/usr/bin/env python3
"""Phase B6 exactness check: VibeFTA's C++ orders sloan, rsloan (D1) and rsloan-span (D4) against the Python
reference of the order study (bench/orderstudy/rules/b5b = byte copies of B5b's orders.py / candidates.py /
records.py, commit c3d841b): sloan = orders.sloan, D1 = orders.sloan(reverse=True), D4 =
candidates.rsloan_span(m, 6). Also checks the recorded VibeFTA sloan horder (D1 is defined on it).

usage: ordercheck.py MODULES.txt.gz CPP_OUTPUT [SHARD/NSHARDS] > result.tsv
CPP_OUTPUT = output of bench/b6/ordercheck.cpp on the same records (gunzipped). Writes one TSV line per module:
key n g sloan_ok rsloan_ok rsloan_span_ok recorded_sloan_ok us_sloan us_rsloan us_rsloan_span."""
import gzip
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "orderstudy", "rules", "b5b"))
import candidates as C  # noqa: E402
import orders as O  # noqa: E402
import records as R  # noqa: E402

path, cpp = sys.argv[1], sys.argv[2]
k, nk = map(int, (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/"))

cres = {}
with open(cpp) as f:
    key = None
    for line in f:
        t = line.split()
        if t[0] == "key":
            key = t[1]
            cres[key] = {"n": int(t[3]), "g": int(t[5])}
        else:
            cres[key][t[1]] = (float(t[2]), [int(x) for x in t[3:]])

idx = 0
with gzip.open(path, "rt") as f:
    cur = []
    for line in f:
        if line.startswith("key "):
            cur = [line]
            continue
        cur.append(line)
        if line != "end\n":
            continue
        idx += 1
        if idx % nk != k:
            continue
        m = R.Mod("".join(cur))
        c = cres[m.key]
        py_sloan = O.sloan(m)
        ok_s = c["sloan"][1] == py_sloan
        ok_rec = "sloan" not in m.horders or m.horders["sloan"] == py_sloan or m.n <= 1
        ok_d1 = c["rsloan"][1] == O.sloan(m, reverse=True)
        ok_d4 = c["rsloan-span"][1] == C.rsloan_span(m, 6)
        print("\t".join(map(str, [m.key, m.n, m.G, int(ok_s), int(ok_d1), int(ok_d4), int(ok_rec),
                                  c["sloan"][0], c["rsloan"][0], c["rsloan-span"][0]])), flush=True)
