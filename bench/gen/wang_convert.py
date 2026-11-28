#!/usr/bin/env python3
"""Converts the Wang 2026 fault tree dataset (github.com/hugh788/Fault-Tree-Statistic, MIT) to
Open-PSA MEF XML (top gate first) and Galileo .dft.

Input lines: {id|op|prob|[children]}, op: '+' OR, '*' AND, integer k = k-of-N, '.' basic event.
Gate probabilities are dummies (1.0) and are dropped. The root is the gate that no other gate uses.
Open-PSA output is normalised without changing the logic, because the MEF has no 1-argument AND/OR and
no vote with k < 2 or k = N: a 1-input gate becomes a pass-through gate, k = 1 an OR, k = N an AND.

usage: wang_convert.py <data_ft dir> <out dir>      (writes <out>/openpsa/*.xml and <out>/galileo/*.dft)
"""
import os
import re
import sys

LINE = re.compile(r"^\{([^|]+)\|([^|]+)\|([^|]+)\|\[(.*)\]\}\s*$")


def parse(path):
    nodes = {}
    order = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("["):
                continue
            m = LINE.match(line)
            if not m:
                raise ValueError(f"{path}: bad line {line[:80]}")
            nid, op, prob, kids = m.groups()
            nodes[nid] = (op, float(prob), [k for k in kids.split(",") if k])
            order.append(nid)
    used = {k for op, _, kids in nodes.values() for k in kids}
    roots = [n for n in order if nodes[n][0] != "." and n not in used]
    if len(roots) != 1:
        raise ValueError(f"{path}: {len(roots)} roots")
    for n, (op, _, kids) in nodes.items():
        for k in kids:
            if k not in nodes:
                raise ValueError(f"{path}: undefined {k}")
    return nodes, order, roots[0]


def gates_top_down(nodes, root):
    """Gates in breadth-first order from the root (top gate first; Open-PSA allows any order)."""
    seen, out, queue = {root}, [], [root]
    while queue:
        n = queue.pop(0)
        out.append(n)
        for k in nodes[n][2]:
            if nodes[k][0] != "." and k not in seen:
                seen.add(k)
                queue.append(k)
    return out


def to_openpsa(name, nodes, root):
    g = gates_top_down(nodes, root)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<opsa-mef>", f'  <define-fault-tree name="{name}">']
    for n in g:
        op, _, kids = nodes[n]
        args = "".join(f'<{"gate" if nodes[k][0] != "." else "basic-event"} name="{k}"/>' for k in kids)
        k = len(kids) if op == "*" else 1 if op == "+" else int(op)  # inputs needed: AND = all, OR = 1
        if len(kids) == 1 and k == 1:
            f = args  # one input: a pass-through ("null") gate; Open-PSA has no 1-argument and/or
        elif k == 1:
            f = f"<or>{args}</or>"
        elif k == len(kids):
            f = f"<and>{args}</and>"
        elif 1 < k < len(kids):
            f = f'<atleast min="{k}">{args}</atleast>'
        else:
            raise ValueError(f"{name}: gate {n} needs {k} of {len(kids)} inputs")
        lines.append(f'    <define-gate name="{n}">{f}</define-gate>')
    lines.append("  </define-fault-tree>")
    lines.append("  <model-data>")
    for n in sorted((n for n in nodes if nodes[n][0] == "."), key=lambda s: int(re.sub(r"\D", "", s) or 0)):
        lines.append(f'    <define-basic-event name="{n}"><float value="{nodes[n][1]!r}"/></define-basic-event>')
    lines += ["  </model-data>", "</opsa-mef>", ""]
    return "\n".join(lines)


def to_galileo(nodes, root):
    g = gates_top_down(nodes, root)
    out = [f'toplevel "{root}";']
    for n in g:
        op, _, kids = nodes[n]
        kind = "or" if op == "+" else "and" if op == "*" else f"{int(op)}of{len(kids)}"
        out.append(f'"{n}" {kind} ' + " ".join(f'"{k}"' for k in kids) + ";")
    for n in nodes:
        if nodes[n][0] == ".":
            out.append(f'"{n}" prob={nodes[n][1]!r};')
    return "\n".join(out) + "\n"


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(os.path.join(dst, "openpsa"), exist_ok=True)
    os.makedirs(os.path.join(dst, "galileo"), exist_ok=True)
    n = 0
    for fn in sorted(os.listdir(src)):
        if not fn.endswith(".dat"):
            continue
        name = fn[:-4]
        nodes, _, root = parse(os.path.join(src, fn))
        with open(os.path.join(dst, "openpsa", name + ".xml"), "w") as f:
            f.write(to_openpsa(name, nodes, root))
        with open(os.path.join(dst, "galileo", name + ".dft"), "w") as f:
            f.write(to_galileo(nodes, root))
        n += 1
    print(f"converted {n} trees")


if __name__ == "__main__":
    main()
