#!/usr/bin/env python3
"""Phase 2H: for every full-budget build in FTA_RACE_DEBUG output (bench/p2/dbg.sh files; binary with lookups in
the "full" lines): status, lookups of the build / lookups of the same order's race attempts on that module (the
reference of +cap<F>), nodes created, time. usage: fullratio.py FILE..."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "p2"))
from f_oracle import load  # noqa: E402

rows = []
for t in load(sys.argv[1:]):
    for key, mod in t["mods"].items():
        for i, f in enumerate(mod["full"]):
            if f.get("lookups") is None or f["ms"] is None:
                continue
            own = sum(a.get("lookups", 0) for a in mod["race"] if a["k"] == f["k"] and not a["ok"])
            first = mod["full"][0]["k"]
            own_first = sum(a.get("lookups", 0) for a in mod["race"] if a["k"] == first and not a["ok"])
            rows.append((t["tree"], key, i, f["status"], f["lookups"] / max(1, own_first), f["lookups"] / max(1, own),
                         f.get("created", 0) / 1e6, f["ms"] / 1000))
print("tree, att/module, build index (0 = chosen), status, lookups / chosen order's race lookups, "
      "lookups / own race lookups, created (M), s")
for r in sorted(rows, key=lambda r: (r[3], r[4])):
    print(f"{r[0][:34]:34s} a{r[1][0]}m{r[1][1]:<4d} {r[2]} {r[3]:4s} {r[4]:7.2f} {r[5]:7.2f} {r[6]:7.1f} {r[7]:7.1f}")
