#!/usr/bin/env python3
"""Phase 2H: summary of FTA_RACE_DEBUG output (bench/p2/dbg.sh files): per module that reached a full-budget
build, the race rounds (order k: gates/sub at each budget, or ok), the full builds (status, nodes created, time)
and the tree's result. Flags the failure mode of Phase 2G ("FAILMODE"): the chosen order's full build exceeds
the full budget. usage: dbgsum.py FILE... [--brief]"""
import re
import sys

sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "p2"))
from f_oracle import load  # noqa: E402

brief = "--brief" in sys.argv
files = [a for a in sys.argv[1:] if a != "--brief"]
n_fail = 0
trees = load(files)
for t in trees:
    shown = False
    tree_fail = False
    for key, mod in t["mods"].items():
        if not mod["full"]:
            continue
        failed_first = mod["full"][0]["status"] != "ok"
        tree_fail |= failed_first
        if brief and not failed_first:
            continue
        if not shown:
            print(f"\n{t['tree']}   {t['result']}")
            shown = True
        print(f"  att{key[0]} m{key[1]} in{mod.get('in')} g{mod.get('g')}" + ("  FAILMODE" if failed_first else ""))
        rounds = {}
        for a in mod["race"]:
            rounds.setdefault(a["b"], []).append(a)
        for b, rs in sorted(rounds.items()):
            cells = []
            for a in rs:
                if a["ok"]:
                    cells.append(f"k{a['k']}:ok")
                else:
                    cells.append(f"k{a['k']}:{a['prog']}/{a.get('sub', 0)}")
            ms = sum(a["ms"] for a in rs)
            print(f"    {b >> 20 if b >= 1 << 20 else str(b >> 10) + 'K'}{'M' if b >= 1 << 20 else ''}: " + " ".join(cells)
                  + f"   ({ms / 1000:.1f} s)")
        for a in mod["full"]:
            print(f"    full k{a['k']} {a['status']} prog {a.get('prog')} created {a.get('created', 0) / 1e6:.1f}M "
                  f"circuit {a.get('circuit', 0) / 1e6:.2f}M {a['ms'] / 1000:.1f} s")
    n_fail += tree_fail
print(f"\n{len(trees)} trees, {n_fail} with a failing first full build (FAILMODE)")
