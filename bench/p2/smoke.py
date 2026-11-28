#!/usr/bin/env python3
"""Quick check of preprocessing variants on a few sample trees (inside the container, /work = checkout).

usage: smoke.py BIN SAMPLE.tsv N [--disable ...]...   (variants separated by ';' in VARIANTS env, e.g.
       VARIANTS="none;P7,P8,P10;P8,P10;P7,P10;P7,P8"; each is the --disable list, "none" = all on)
Prints per tree and variant: probability, compute ms, PDAG gates, modules, BDD peak nodes, pass counters.
The trees are the first N of the sample sorted by expected time (fast first) unless IDS is set."""
import json
import os
import subprocess
import sys

bin_, sample, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
rows = [l.rstrip("\n").split("\t") for l in open(sample) if l.strip() and not l.startswith("#")]
head, rows = rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]
ids = os.environ.get("IDS", "").split(",") if os.environ.get("IDS") else None
if ids:
    rows = [r for r in rows if r["id"] in ids]
else:
    rows = sorted(rows, key=lambda r: float(r["baseline_ms"] or 6e4))[:n]
variants = os.environ.get("VARIANTS", "none").split(";")
for r in rows:
    out = []
    for v in variants:
        cmd = [bin_, "analyze", "/work/" + r["path"], "--mission", "1"] + ([] if v == "none" else ["--disable", v])
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=float(os.environ.get("TO", 60)))
            d = json.loads(p.stdout)
            s = d["stats"]
            P = d["results"][0]["probability"]["value"] if "results" in d else None
            out.append((v, d, s))
        except Exception as e:  # noqa
            out.append((v, None, str(e)[:80]))
    base = None
    for v, d, s in out:
        if d is None:
            print(f"{r['id'][-30:]:30s} {v:12s} FAIL {s}")
            continue
        m = d.get("timingMs", {}).get("analysis")
        prob = json.dumps(d)  # find the probability
        import re
        mm = re.search(r'"probability": \{"value": ([\d.eE+-]+)', prob)
        P = float(mm.group(1)) if mm else None
        if base is None:
            base = P
        rel = abs(P - base) / abs(base) if (P is not None and base) else 0
        print(f"{r['id'][-30:]:30s} {v:12s} P {P!r:24s} rel {rel:.1e} ms {m:9.1f} gates {s['pdagGates']:6d} "
              f"mod {s['modules']:5d} peak {s['bddPeakNodes']:9d} p7 {s.get('p7Merges')} p8 {s.get('p8Rewrites')} "
              f"p10 {s.get('p10Rewrites')} p9 {s.get('p9Rewrites')}")
