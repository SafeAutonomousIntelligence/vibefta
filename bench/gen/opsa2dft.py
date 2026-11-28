#!/usr/bin/env python3
"""Open-PSA MEF XML -> static Galileo (.dft) for Storm-dft and Coyan (Python 3 stdlib only).

Only the subset with an exact Galileo equivalent is converted:
  gates      and, or, atleast (k/n), nested anonymous formulas of these (given generated names)
  events     basic events quantified by <float value=p> (-> prob=p) or
             <exponential><float value=l/><system-mission-time/></exponential> (-> lambda=l)
Refused, with the reason: NOT/XOR/NAND/NOR/IFF (Galileo has no negation), house events, parameters and
other expressions, CCF groups (their expansion would change the event set), undefined or unquantified
events, more than one top gate. The result is equivalent at any mission time for prob= events and for
lambda= events.

usage: python3 bench/gen/opsa2dft.py model.xml model.dft
"""
import sys
import xml.etree.ElementTree as ET


class Unsupported(Exception):
    pass


GATE_OPS = {"and", "or", "atleast"}
REFUSED_OPS = {"not", "xor", "nand", "nor", "iff", "imply", "cardinality", "null"}


def convert(src):
    root = ET.parse(src).getroot()
    gates, bes, anon = {}, {}, [0]

    def formula(el, name):
        """Return the list form [op, k, children] of a formula element; children are names."""
        tag = el.tag
        if tag in REFUSED_OPS:
            raise Unsupported(f"gate operator '{tag}' (gate {name})")
        if tag not in GATE_OPS:
            raise Unsupported(f"formula element '{tag}' (gate {name})")
        kids = []
        for c in el:
            if c.tag in ("gate", "basic-event", "event"):
                kids.append(c.get("name"))
            elif c.tag == "house-event":
                raise Unsupported("house events")
            else:
                anon[0] += 1
                sub = f"{name}__f{anon[0]}"
                gates[sub] = formula(c, sub)
                kids.append(sub)
        k = int(el.get("min")) if tag == "atleast" else None
        return [tag, k, kids]

    for el in root.iter():
        if el.tag == "define-gate":
            name = el.get("name")
            body = [c for c in el if c.tag not in ("label", "attributes")]
            if len(body) != 1:
                raise Unsupported(f"gate {name}: expected one formula")
            b = body[0]
            if b.tag in ("gate", "basic-event", "event"):  # pass-through gate
                gates[name] = ["or", None, [b.get("name")]]
            else:
                gates[name] = formula(b, name)
        elif el.tag == "define-basic-event":
            name = el.get("name")
            body = [c for c in el if c.tag not in ("label", "attributes")]
            if len(body) != 1:
                raise Unsupported(f"basic event {name}: no or several expressions")
            e = body[0]
            if e.tag == "float":
                bes[name] = f"prob={float(e.get('value'))!r}"
            elif e.tag == "exponential" and len(e) == 2 and e[0].tag == "float" and e[1].tag == "system-mission-time":
                bes[name] = f"lambda={float(e[0].get('value'))!r}"
            else:
                raise Unsupported(f"basic event {name}: expression '{e.tag}'")
        elif el.tag in ("define-house-event",):
            raise Unsupported("house events")
        elif el.tag in ("define-parameter",):
            raise Unsupported("parameters")
        elif el.tag in ("define-CCF-group",):
            raise Unsupported("CCF groups")
    used = {c for g in gates.values() for c in g[2]}
    for c in used:
        if c not in gates and c not in bes:
            raise Unsupported(f"undefined or unquantified event '{c}'")
    tops = [g for g in gates if g not in used]
    if len(tops) != 1:
        raise Unsupported(f"{len(tops)} top gates")
    lines = [f'toplevel "{tops[0]}";']
    for g, (op, k, kids) in gates.items():
        if op == "atleast":
            if k <= 1:
                op = "or"
            elif k >= len(kids):
                op = "and"
            else:
                op = f"{k}of{len(kids)}"
        lines.append(f'"{g}" {op} ' + " ".join(f'"{c}"' for c in kids) + ";")
    reached = set()
    stack = [tops[0]]
    while stack:
        n = stack.pop()
        if n in reached:
            continue
        reached.add(n)
        if n in gates:
            stack.extend(gates[n][2])
    for b, q in bes.items():
        if b in reached:  # Galileo tools reject unused events
            lines.append(f'"{b}" {q};')
    return "\n".join(lines) + "\n", tops[0]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    try:
        text, top = convert(sys.argv[1])
    except Unsupported as e:
        raise SystemExit(f"{sys.argv[1]}: not convertible to Galileo: {e}")
    with open(sys.argv[2], "w") as f:
        f.write(text)


if __name__ == "__main__":
    main()
