#!/usr/bin/env python3
"""Cheap structural metrics computed from the module records (snapshot/modules.txt.gz), without building BDDs.

usage: order_metrics.py SNAPSHOT_DIR OUT.jsonl.gz

Per module:
  - extra module features (Bartlett 2004 inputs not in features.jsonl):
      gates_eventonly_share  gates whose arguments are all inputs (basic events or sub-module outputs)
      gates_gateonly_share   gates whose arguments are all gates
      top_op, top_arity      operator and arity of the (first) output gate
      rep_occ_share          share of input occurrences that belong to inputs with > 1 parent occurrence
  - per heuristic order (the 10 'horder' lines), metrics of the (order, module) pair:
      cone_span   sum over gates of (last - first position of the inputs below the gate)   (= force-span objective)
      cone_cut    maximum over positions of the number of gates whose input cone is cut there
      arg_span    sum over gates of (last - first position of the gate's direct input arguments)
      arg_cut     maximum cut of the direct-argument hyperedges
All linear in the module size per order.
"""
import gzip
import json
import sys


def records(path):
    cur = []
    with gzip.open(path, "rt") as f:
        for line in f:
            cur.append(line.rstrip("\n"))
            if line == "end\n":
                yield cur
                cur = []


def max_cut(intervals, n):
    if n < 2 or not intervals:
        return 0
    d = [0] * (n + 1)
    for lo, hi in intervals:
        if hi > lo:
            d[lo] += 1
            d[hi] -= 1
    best = cur = 0
    for x in d:
        cur += x
        if cur > best:
            best = cur
    return best


def analyse(rec):
    key = rec[0].split()[1]
    head = rec[1].split()
    n = int(head[head.index("inputs") + 1])
    orders, gates, outputs = {}, [], []
    for line in rec[2:]:
        t = line.split()
        if not t:
            continue
        if t[0] == "horder":
            orders[t[1]] = [int(x) for x in t[2:]]
        elif t[0] == "gate":
            op = t[1]
            m = int(t[3])
            lits = [int(x) for x in t[4:4 + m]]
            gates.append((op, int(t[2]), [l >> 1 for l in lits]))
        elif t[0] == "output":
            outputs.append(int(t[1]) >> 1)
    g = len(gates)
    ev_only = sum(1 for _, _, a in gates if all(r < n for r in a))
    gt_only = sum(1 for _, _, a in gates if all(r >= n for r in a))
    par = [0] * n
    for _, _, a in gates:
        for r in a:
            if r < n:
                par[r] += 1
    occ = sum(par)
    rep_occ = sum(p for p in par if p > 1)
    top = outputs[0] if outputs else None
    top_op, top_arity = "input", 0
    if top is not None and top >= n:
        top_op, _, a = gates[top - n][0], 0, gates[top - n][2]
        top_arity = len(a)
    out = {"key": key, "n": n, "gates": g,
           "gates_eventonly_share": ev_only / g if g else 0.0,
           "gates_gateonly_share": gt_only / g if g else 0.0,
           "top_op": top_op, "top_arity": top_arity,
           "rep_occ_share": rep_occ / occ if occ else 0.0,
           "metrics": {}}
    for name, order in orders.items():
        pos = [0] * n
        for i, v in enumerate(order):
            pos[v] = i
        lo = [0] * g
        hi = [0] * g
        cone_iv, arg_iv = [], []
        cone_span = arg_span = 0
        for j, (_, _, args) in enumerate(gates):
            l, h = n, -1
            al, ah = n, -1
            for r in args:
                if r < n:
                    p = pos[r]
                    if p < l:
                        l = p
                    if p > h:
                        h = p
                    if p < al:
                        al = p
                    if p > ah:
                        ah = p
                else:
                    c = r - n
                    if lo[c] < l:
                        l = lo[c]
                    if hi[c] > h:
                        h = hi[c]
            lo[j], hi[j] = l, h
            if h > l:
                cone_span += h - l
                cone_iv.append((l, h))
            if ah > al:
                arg_span += ah - al
                arg_iv.append((al, ah))
        out["metrics"][name] = {"cone_span": cone_span, "cone_cut": max_cut(cone_iv, n),
                                "arg_span": arg_span, "arg_cut": max_cut(arg_iv, n)}
    return out


def main():
    snap, dst = sys.argv[1], sys.argv[2]
    with gzip.open(dst, "wt") as fo:
        for rec in records(f"{snap}/modules.txt.gz"):
            fo.write(json.dumps(analyse(rec)) + "\n")


if __name__ == "__main__":
    main()
