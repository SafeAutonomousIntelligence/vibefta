#!/usr/bin/env python3
"""Per-tree compute time of VibeFTA vs another tool in a benchmark run of the first round (read only).

usage: vs_tool.py RUN_DIR [TOOL]   e.g. vs_tool.py /path/bench/results/final-robotics scram
Prints per tree: VibeFTA compute and phases (preprocess, compile), the tool's compute and phases, ratio."""
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import bench  # noqa: E402

run, tool = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "scram"
bench.TRACK = "cold"
F, T = bench.load(run, "fta"), bench.load(run, tool)
parse_t = bench.TOOLS[tool][1]
rows = []
for k, r in F.items():
    if k.startswith("__") or "#" in k:
        continue
    s = T.get(k)
    okf = r["returncode"] == 0 and not r["timeout"] and bench.parse_fta(r) is not None
    oks = bool(s) and s["returncode"] == 0 and not s["timeout"] and parse_t(s) is not None
    pf = bench.phases("fta", r, F) if okf else None
    ps = bench.phases(tool, s, T) if oks else None
    rows.append((k, pf, ps))
both = [(k, pf, ps) for k, pf, ps in rows if pf and ps and max(pf["compute"], ps["compute"]) > 0.02]
g = math.exp(sum(math.log(ps["compute"] / pf["compute"]) for _, pf, ps in both) / max(1, len(both)))
print(f"{len(rows)} trees; VibeFTA solved {sum(1 for r in rows if r[1])}, {tool} {sum(1 for r in rows if r[2])}; "
      f"geo ratio {tool}/VibeFTA over {len(both)} trees > 20 ms: {g:.3f}")
for k, pf, ps in sorted(rows, key=lambda r: (r[1] is None, -(r[1]["compute"] if r[1] else 0))):
    f = f"{pf['compute'] * 1e3:9.1f} (pre {pf['preprocessing'] * 1e3:7.1f})" if pf else "   unsolved" + " " * 14
    t = f"{ps['compute'] * 1e3:8.1f} (pre {(ps['preprocessing'] or 0) * 1e3:6.1f} comp {(ps['compilation'] or 0) * 1e3:7.1f})" if ps else "  unsolved"
    print(f"{k[-34:]:34s} VibeFTA {f}  {tool} {t}")
