#!/usr/bin/env python3
"""Phase 2F: summary of FTA_RACE_ORACLE output (bench/p2/dbg.sh files): per module with no order finished
at 1M, the 64K and 1M race attempts (run order, gates built, sub = arguments combined in the stopping gate,
cost = nodes created to the last completed gate, lookups) and every order's own build continued at 1M, 4M,
16M and the full budget (progress at each, outcome). f_oracle.py FILE..."""
import re
import sys

KV = re.compile(r"(prog|sub|peak|created|cost|lookups|circuit) (\d+)")


def parse(line):
    d = {k: int(v) for k, v in KV.findall(line)}
    m = re.search(r"([\d.]+) ms", line)
    d["ms"] = float(m.group(1)) if m else None
    m = re.search(r" k(\d+)", line)
    d["k"] = int(m.group(1)) if m else None
    m = re.search(r" b(\d+)", line)
    d["b"] = int(m.group(1)) if m else None
    d["ok"] = " ok" in line
    d["status"] = "ok" if d["ok"] else ("WORK" if "WORK" in line else ("same" if "same" in line else "FAIL"))
    return d


def load(files):
    trees = []
    cur = None
    for f in files:
        for line in open(f):
            line = line.rstrip("\n")
            if line.startswith("###"):
                cur = {"tree": line[4:].split("/")[-1], "mods": {}, "result": None, "att": 0}
                trees.append(cur)
                last_m = -1
                continue
            if line.startswith("RESULT"):
                cur["result"] = line
                continue
            m = re.match(r"(race|full|oracle) m(\d+)", line)
            if not m:
                continue
            kind, mi = m.group(1), int(m.group(2))
            if kind == "race" and mi < last_m:
                cur["att"] += 1  # second compile attempt (without P9)
            last_m = mi
            key = (cur["att"], mi)
            mod = cur["mods"].setdefault(key, {"race": [], "full": [], "oracle": []})
            m2 = re.search(r" in(\d+) g(\d+)", line)
            if m2:
                mod["in"], mod["g"] = int(m2.group(1)), int(m2.group(2))
            mod[kind].append(parse(line))
    return trees


if __name__ == "__main__":
    for t in load(sys.argv[1:]):
        for key, mod in t["mods"].items():
            if not mod["oracle"]:
                continue
            print(f"\n{t['tree']} att{key[0]} m{key[1]} in{mod.get('in')} g{mod.get('g')}   {t['result']}")
            r64 = [a for a in mod["race"] if a["b"] == 1 << 16]
            r1m = [a for a in mod["race"] if a["b"] == 1 << 20]
            print("  64K: " + "  ".join(f"k{a['k']}:{a['prog']}" + ("ok" if a["ok"] else "") for a in r64))
            print("  1M : " + "  ".join(f"k{a['k']}:{a['prog']}/{a.get('sub', 0)} c{a.get('cost', 0) // 1000}K L{a.get('lookups', 0) // 1000000}M" for a in r1m))
            for a in mod["full"]:
                print(f"  full k{a['k']} {a['status']} peak {a.get('peak', 0) / 1e6:.2f}M created {a.get('created', 0) / 1e6:.2f}M {a['ms']:.0f} ms")
            byk = {}
            for a in mod["oracle"]:
                byk.setdefault(a["k"], []).append(a)
            for k, rs in sorted(byk.items()):
                s = []
                for a in rs:
                    if a["status"] == "same":
                        s.append("same")
                    elif a["ok"]:
                        s.append(f"OK@{a['b'] >> 20}M peak {a['peak'] / 1e6:.2f}M cr {a['created'] / 1e6:.2f}M L {a['lookups'] / 1e6:.0f}M circ {a['circuit'] / 1e6:.2f}M {a['ms']:.0f}ms")
                    else:
                        s.append(f"{a['status']}@{a['b'] >> 20}M:{a['prog']}/{a['sub']}")
                print(f"  oracle k{k}: " + " | ".join(s))
