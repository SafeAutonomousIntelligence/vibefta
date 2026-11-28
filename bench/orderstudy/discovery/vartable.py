"""Per-variable table of the NT modules: features of every input and its relative position (0 = top, 1 = bottom)
in the best known order, in every near-optimal order (mean), and in each heuristic order."""
import numpy as np
import pandas as pd

import good as GD
import records as R
import orders as O


def struct_features(m):
    """Extra per-variable structure features computed from the record."""
    n = m.n
    args, par = O.graph(m)
    N = n + m.G
    # cone (support) size of every gate
    cone = [None] * N
    for i in range(n):
        cone[i] = {i}
    for gi, a in enumerate(args):
        s = set()
        for c in a:
            s |= cone[c]
        cone[n + gi] = s
    root = m.outputs[0] >> 1
    # ancestors count of each input (number of gates whose cone contains it)
    anc = np.zeros(n)
    for g in range(n, N):
        for x in cone[g]:
            anc[x] += 1
    # parent gate ops
    ops = [g[0] for g in m.gates]
    # "private" input: single parent
    pc = np.array([len(par[i]) for i in range(n)], dtype=float)
    # number of distinct siblings (other inputs that share a parent gate)
    sib = np.zeros(n)
    sib_shared = np.zeros(n)
    for i in range(n):
        s = set()
        for p in par[i]:
            s |= {c for c in args[p - n] if c < n and c != i}
        sib[i] = len(s)
        sib_shared[i] = sum(1 for c in s if pc[c] > 1)
    # gate parents: number of gates among siblings
    gate_sib = np.zeros(n)
    for i in range(n):
        gate_sib[i] = sum(sum(1 for c in args[p - n] if c >= n) for p in par[i])
    # largest cone among parents
    pcone_max = np.array([max((len(cone[p]) for p in par[i]), default=0) for i in range(n)], dtype=float)
    # LCA-cone of a shared input: size of the smallest gate cone that contains all its parents
    # (approximate: the smallest cone among gates whose cone contains the input and reaches all its parents)
    return dict(pc=pc, anc=anc / max(1, m.G), sib=sib, sib_shared=sib_shared, gate_sib=gate_sib,
                pcone_max=pcone_max / n)


def build(ev, recs, feats):
    rows = []
    for k, e in ev.items():
        if "orders" not in e:
            continue
        m = R.Mod(recs[k])
        cand, best, xs = GD.summarize(e, m)
        bo = GD.best_order(cand, best)
        if bo is None:
            continue
        n = m.n
        v = feats[k]["vars"]
        sf = struct_features(m)
        near = [p for lab, (s, p) in cand.items() if p is not None and s <= 1.01 * best]
        pos_best = np.empty(n)
        pos_best[bo] = np.arange(n) / (n - 1)
        pos_near = np.zeros(n)
        for p in near:
            q = np.empty(n)
            q[p] = np.arange(n) / (n - 1)
            pos_near += q
        pos_near /= len(near)
        hpos = {}
        for h in GD.HEUR:
            q = np.empty(n)
            q[m.horders[h]] = np.arange(n) / (n - 1)
            hpos[h] = q
        for i in range(n):
            r = dict(key=k, n=n, var=i, best=best, ratio_sloan=cand["sloan"][0] / best, pos_best=pos_best[i],
                     pos_near=pos_near[i], n_near=len(near))
            for f in ("parents", "depth_max", "depth_min", "parents_and", "parents_or", "parents_atleast",
                      "parents_xor", "negated_uses", "parent_cone_min", "parent_arity_min", "sym_partners"):
                r[f] = v[f][i]
            r["is_sub"] = 1 if v["kind"][i] == "m" else 0
            r["parent_cone_min"] = r["parent_cone_min"] / n
            for f, a in sf.items():
                r[f] = a[i]
            for h in GD.HEUR:
                r["pos_" + h] = hpos[h][i]
            rows.append(r)
    return pd.DataFrame(rows)
