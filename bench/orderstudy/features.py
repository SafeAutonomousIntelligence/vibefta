#!/usr/bin/env python3
"""Structural features of every distinct module (bench/orderstudy/README.md, section "Features").

usage: features.py [MODULES.txt.gz] [OUT.jsonl.gz]
   (default bench/orderstudy/results/modules.txt.gz -> bench/orderstudy/results/features.jsonl.gz)
One JSON line per module: {"key", "module": {feature: value}, "vars": {feature: [value per input]}}.
All features are linear (or near-linear) in the module size and use the graph only."""
import gzip
import json
import sys
from collections import Counter, defaultdict

ORDERS = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "topo"]


def read_modules(path):
    rec = None
    with gzip.open(path, "rt") as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == "key":
                rec = {"key": t[1], "gates": [], "outputs": [], "orders": {}}
            elif t[0] == "module":
                rec["n"] = int(t[4])
            elif t[0] == "inkind":
                rec["inkind"] = t[1:]
            elif t[0] == "horder":
                rec["orders"][t[1]] = [int(x) for x in t[2:]]
            elif t[0] == "gate":
                rec["gates"].append((t[1], int(t[2]), [int(x) for x in t[4:]]))
            elif t[0] == "output":
                rec["outputs"].append(int(t[1]))
            elif t[0] == "end":
                yield rec


def stats(xs, prefix):
    if not xs:
        return {f"{prefix}_mean": 0.0, f"{prefix}_max": 0}
    return {f"{prefix}_mean": round(sum(xs) / len(xs), 4), f"{prefix}_max": max(xs)}


def features(m):
    n, gates, outs = m["n"], m["gates"], m["outputs"]
    G = len(gates)
    N = n + G
    kinds = m.get("inkind", ["e"] * n)
    f = {"inputs": n, "events": sum(1 for k in kinds if k == "e"), "submodule_inputs": sum(1 for k in kinds if k != "e"),
         "gates": G, "outputs": len(outs)}
    f["submodule_share"] = round(f["submodule_inputs"] / n, 4) if n else 0.0
    ops = Counter(g[0] for g in gates)
    for op in ("and", "or", "atleast", "xor"):
        f[f"gates_{op}"] = ops.get(op, 0)
        f[f"share_{op}"] = round(ops.get(op, 0) / G, 4) if G else 0.0
    kn = [(g[1], len(g[2])) for g in gates if g[0] == "atleast"]
    f.update(stats([k for k, _ in kn], "atleast_k"))
    f.update(stats([a for _, a in kn], "atleast_n"))
    f["atleast_ratio_mean"] = round(sum(k / a for k, a in kn) / len(kn), 4) if kn else 0.0
    arity = [len(g[2]) for g in gates]
    f.update(stats(arity, "branching"))
    edges = sum(arity)
    f["edges"] = edges
    neg = sum(1 for g in gates for a in g[2] if a & 1) + sum(1 for o in outs if o & 1)
    f["negation_share"] = round(neg / max(1, edges + len(outs)), 4)
    # parents
    par = [[] for _ in range(N)]
    for gi, g in enumerate(gates):
        for a in g[2]:
            par[a >> 1].append(n + gi)
    pc_in = [len(par[i]) for i in range(n)]
    pc_gate = [len(par[n + gi]) for gi in range(G)]
    f["shared_input_share"] = round(sum(1 for c in pc_in if c > 1) / n, 4) if n else 0.0
    f["shared_gate_share"] = round(sum(1 for c in pc_gate if c > 1) / G, 4) if G else 0.0
    f.update(stats(pc_in, "input_parents"))
    # reconvergence: edges beyond a forest (each non-output node needs one edge), relative to all edges
    f["excess_edges"] = edges - (N - len(set(o >> 1 for o in outs)))
    f["reconvergence"] = round(f["excess_edges"] / edges, 4) if edges else 0.0
    # depth (longest path from an output), top-down (gates are children before parents)
    depth = [-1] * N
    for o in outs:
        depth[o >> 1] = max(depth[o >> 1], 0)
    for gi in range(G - 1, -1, -1):
        u = n + gi
        if depth[u] < 0:
            continue
        for a in gates[gi][2]:
            depth[a >> 1] = max(depth[a >> 1], depth[u] + 1)
    mindepth = [10**9] * N
    for o in outs:
        mindepth[o >> 1] = 0
    for gi in range(G - 1, -1, -1):
        u = n + gi
        for a in gates[gi][2]:
            mindepth[a >> 1] = min(mindepth[a >> 1], mindepth[u] + 1)
    din = [max(depth[i], 0) for i in range(n)]
    f.update(stats(din, "input_depth"))
    f["depth_max"] = max(depth) if N else 0
    width = Counter(max(d, 0) for d in depth)
    f["width_max"] = max(width.values()) if width else 0
    f["width_level_count"] = len(width)
    # cone (support) sizes and span of the dfs order
    pos = {x: r for r, x in enumerate(m["orders"].get("dfs", list(range(n))))}
    lo, hi = [0] * N, [0] * N
    supp = [0] * N  # support (inputs below) as a bit set
    for i in range(n):
        lo[i] = hi[i] = pos.get(i, i)
        supp[i] = 1 << i
    span = 0
    cone = []
    for gi, g in enumerate(gates):
        u = n + gi
        ch = [a >> 1 for a in g[2]]
        lo[u] = min(lo[c] for c in ch) if ch else 0
        hi[u] = max(hi[c] for c in ch) if ch else 0
        span += hi[u] - lo[u]
        s = 0
        for c in ch:
            s |= supp[c]
        supp[u] = s
        cone.append(bin(s).count("1"))
    f["dfs_span_total"] = span
    f["dfs_span_norm"] = round(span / (G * max(1, n - 1)), 4) if G else 0.0
    f.update(stats(cone, "cone_size"))
    # variable level
    ptype = [Counter(gates[p - n][0] for p in par[i]) for i in range(n)]
    sig = defaultdict(list)
    occ = defaultdict(list)  # input -> sorted (parent, polarity) occurrences: symmetric partner test
    for gi, g in enumerate(gates):
        for a in g[2]:
            if (a >> 1) < n:
                occ[a >> 1].append((gi, a & 1))
    for i in range(n):
        sig[tuple(sorted(occ[i]))].append(i)
    sym = [0] * n
    for grp in sig.values():
        for i in grp:
            sym[i] = len(grp) - 1
    f["sym_groups"] = sum(1 for grp in sig.values() if len(grp) > 1)
    f["sym_share"] = round(sum(1 for s in sym if s > 0) / n, 4) if n else 0.0
    v = {
        "kind": ["m" if k != "e" else "e" for k in kinds],
        "parents": pc_in,
        "depth_max": din,
        "depth_min": [mindepth[i] if mindepth[i] < 10**9 else 0 for i in range(n)],
        "parents_and": [ptype[i].get("and", 0) for i in range(n)],
        "parents_or": [ptype[i].get("or", 0) for i in range(n)],
        "parents_atleast": [ptype[i].get("atleast", 0) for i in range(n)],
        "parents_xor": [ptype[i].get("xor", 0) for i in range(n)],
        "negated_uses": [sum(1 for _, s in occ[i] if s) for i in range(n)],
        "parent_cone_min": [min((cone[p - n] for p in par[i]), default=0) for i in range(n)],
        "parent_arity_min": [min((len(gates[p - n][2]) for p in par[i]), default=0) for i in range(n)],
        "sym_partners": sym,
    }
    return f, v


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "bench/orderstudy/results/modules.txt.gz"
    dst = sys.argv[2] if len(sys.argv) > 2 else "bench/orderstudy/results/features.jsonl.gz"
    with gzip.open(dst, "wt") as out:
        for m in read_modules(src):
            f, v = features(m)
            out.write(json.dumps({"key": m["key"], "module": f, "vars": v}) + "\n")


if __name__ == "__main__":
    main()
