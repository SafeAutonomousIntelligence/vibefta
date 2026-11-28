#!/usr/bin/env python3
"""Phase 2H: compare two Open-PSA fault trees up to the order of gate arguments.

usage: canon.py A.xml B.xml
Prints the number of gates, whether every gate has the same connective, k and argument set, and
whether the basic-event probabilities are equal. Used to check that the generator reproduces the
published c1/c7 trees (the argument order inside a gate depends on Python's set iteration order)."""
import sys
import xml.etree.ElementTree as ET


def canon(path):
    root = ET.parse(path).getroot()
    gates = {}
    for g in root.iter("define-gate"):
        f = g[0]
        gates[g.get("name")] = (f.tag, f.get("min"), tuple(sorted((a.tag, a.get("name")) for a in f)))
    probs = {b.get("name"): b[0].get("value") for b in root.iter("define-basic-event")}
    return gates, probs


a, pa = canon(sys.argv[1])
b, pb = canon(sys.argv[2])
diff = sum(1 for k in set(a) | set(b) if a.get(k) != b.get(k))
print(f"gates {len(a)} / {len(b)}; gates differing {diff}; basic events {len(pa)} / {len(pb)}; "
      f"probabilities equal {pa == pb}")
