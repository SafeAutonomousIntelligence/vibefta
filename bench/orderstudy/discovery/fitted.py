"""Round 6 of B5b: a fitted per-variable priority score (leave one set out), used as the child order of a DFS.

score = ridge regression of the relative position of a variable in the best known order (0 top .. 1 bottom) on
standardised variable features, fitted on the NT modules of the two other development sets; order = DFS from the
outputs where the children of a gate are visited by increasing mean score over their cone."""
import gzip
import json
import os

import numpy as np

import good as GD
import orders as O
import records as R
import vartable as V

HERE = os.path.dirname(os.path.abspath(__file__))
SCORE_FEATS = ["parents", "depth_max_r", "depth_min_r", "and_share", "or_share", "atleast_share", "parent_cone_min",
               "parent_arity_min", "sym_r", "is_sub", "anc", "sib_r", "sib_shared_r", "gate_sib", "pcone_max"]


def var_features(m, v):
    sf = V.struct_features(m)
    n = m.n
    dmax = max(max(v["depth_max"]), 1)
    par = np.array(v["parents"], float)
    cols = {
        "parents": np.log2(par),
        "depth_max_r": np.array(v["depth_max"]) / dmax,
        "depth_min_r": np.array(v["depth_min"]) / dmax,
        "and_share": np.array(v["parents_and"]) / par,
        "or_share": np.array(v["parents_or"]) / par,
        "atleast_share": np.array(v["parents_atleast"]) / par,
        "parent_cone_min": np.array(v["parent_cone_min"]) / n,
        "parent_arity_min": np.log2(np.array(v["parent_arity_min"], float) + 1),
        "sym_r": np.array(v["sym_partners"]) / n,
        "is_sub": np.array([1.0 if x == "m" else 0.0 for x in v["kind"]]),
        "anc": sf["anc"], "sib_r": sf["sib"] / n, "sib_shared_r": sf["sib_shared"] / n,
        "gate_sib": np.log2(sf["gate_sib"] + 1), "pcone_max": sf["pcone_max"],
    }
    return np.column_stack([cols[c] for c in SCORE_FEATS])


def dfs_by_score(m, score):
    n = m.n
    args, _ = O.graph(m)
    tot = list(score) + [0.0] * m.G
    cnt = [1.0] * n + [0.0] * m.G
    for gi, a in enumerate(args):  # cone mean over the tree expansion (shared nodes counted per occurrence)
        tot[n + gi] = sum(tot[c] for c in a)
        cnt[n + gi] = sum(cnt[c] for c in a)
    mean = [t / c for t, c in zip(tot, cnt)]
    out, seen = [], [False] * (n + m.G)
    for o in m.outputs:
        stack = [o >> 1]
        while stack:
            x = stack.pop()
            if seen[x]:
                continue
            seen[x] = True
            if x < n:
                out.append(x)
                continue
            ch = sorted(args[x - n], key=lambda c: mean[c])  # stable: ties keep the canonical order
            stack.extend(reversed(ch))
    return out + [x for x in range(n) if not seen[x]]


_FEATS = None
_W = {}


def feats(key):
    global _FEATS
    if _FEATS is None:
        _FEATS = {}
        with gzip.open(os.path.join(HERE, "data", "features.jsonl.gz"), "rt") as f:
            for l in f:
                d = json.loads(l)
                _FEATS[d["key"]] = d["vars"]
    return _FEATS[key]


def fit(exclude_set, lam=1.0):
    nk = GD.nt_keys()
    ev = GD.load_eval("nt_good")
    keys = [k for k in nk if nk[k]["set"] != exclude_set]
    recs = R.read_records(set(keys))
    Xs, ys, ws = [], [], []
    for k in keys:
        m = R.Mod(recs[k])
        cand, best, _ = GD.summarize(ev[k], m)
        bo = GD.best_order(cand, best)
        pos = np.empty(m.n)
        pos[bo] = np.arange(m.n) / (m.n - 1)
        Xs.append(var_features(m, feats(k)))
        ys.append(pos)
        ws.append(np.full(m.n, 1.0 / m.n))
    X, y, w = np.vstack(Xs), np.concatenate(ys), np.concatenate(ws)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z1 = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    A = Z1.T @ (Z1 * w[:, None]) + lam * w.mean() * np.eye(Z1.shape[1])
    beta = np.linalg.solve(A, Z1.T @ (w * y))
    return mu, sd, beta


def dfs_score(m, set_of_module):
    if set_of_module not in _W:
        _W[set_of_module] = fit(set_of_module)
    mu, sd, beta = _W[set_of_module]
    Z = (var_features(m, feats(m.key)) - mu) / sd
    return dfs_by_score(m, beta[0] + Z @ beta[1:])


if __name__ == "__main__":
    for s in ["core", "wang200", "robotics"]:
        mu, sd, beta = fit(s)
        print("without", s, " ".join(f"{f}:{b:+.3f}" for f, b in zip(["icpt"] + SCORE_FEATS, beta)))
