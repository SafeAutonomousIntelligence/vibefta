#!/usr/bin/env python3
"""Variable-order study, results analysis on the development families (core, wang200, robotics).

usage:  bench/orderstudy-analysis/snapshot.sh          # copy the current dataset (read only)
        python3 bench/orderstudy-analysis/order_metrics.py bench/orderstudy-analysis/snapshot \
                bench/orderstudy-analysis/out/derived.jsonl.gz
        OMP_NUM_THREADS=2 python3 bench/orderstudy-analysis/analyze.py [--test]
Writes bench/orderstudy-analysis/results/tables.md (generated tables) and out/*.tsv.
--test additionally applies the rules fixed in RULES_FIXED (chosen on development data) to the test families
(ncsu, openpra) once, in a separate section. Nothing is fitted, selected or thresholded on test data.

Definitions
  A   = development modules with n >= 4 inputs and all 10 heuristic orders finished (no cap).
  NT  = the part of A where the 10 heuristics differ (max / min size > 1.01): the modules where the choice matters.
  ratio of an order = size / best known, best known = min(10 heuristics, sifting from the best one, exact optimum).
  Per-module view: geometric mean over modules. Node-weighted view: sum of sizes / sum of best-known sizes.
  Win share: a module's win is shared equally among all heuristics within 1 % of the best heuristic size.
  CV: (a) GroupKFold(5) by primary tree, (b) leave one development set out (core / wang200 / robotics).
"""
import itertools
import os
import sys
import warnings

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (ORDERS, PORTFOLIO, FEATURES, LOG_FEATURES, CLASSES, COARSE, OUT, HERE, TEST_SETS,  # noqa: E402
                    load_table, dev, test_only, gm, md_table, fmt)

warnings.filterwarnings("ignore")
RNG = np.random.RandomState(0)
H = len(ORDERS)
SHORT = {"dfs": "dfs", "dfs-shared-first": "dfs-sf", "force": "force", "dfs-heavy": "dfs-hv", "dfs-light": "dfs-lt",
         "dwa": "dwa", "force-span": "f-span", "sloan": "sloan", "level": "level", "topo": "topo"}
METRICS = ["cone_span", "cone_cut", "arg_span", "arg_cut"]
MIN_LEAF = 25
md = []


def out(*lines):
    md.extend(lines)


# ----------------------------------------------------------------------------------------------- data

def feature_matrix(d, feats):
    X = np.zeros((len(d), len(feats)))
    for j, f in enumerate(feats):
        v = d[f].astype(float).fillna(0.0).values if f in d.columns else np.zeros(len(d))
        X[:, j] = np.log10(1 + np.maximum(v, 0)) if f in LOG_FEATURES else v
    return X


def cost_matrix(d):
    S = d[[f"size_{h}" for h in ORDERS]].values.astype(float)
    return np.log(S / d["best_known"].values[:, None])


# ----------------------------------------------------------------------------------------------- selection helpers

def single_best(C, w=None):
    w = np.ones(len(C)) if w is None else w
    return int(np.argmin((C * w[:, None]).sum(0)))


def gm_of(costs):
    return float(np.exp(np.mean(costs))) if len(costs) else float("nan")


def folds(d, scheme):
    from sklearn.model_selection import GroupKFold
    idx = np.arange(len(d))
    if scheme == "tree":
        g = d["cv_group"].values
        for tr, va in GroupKFold(5).split(idx, groups=g):
            yield tr, va
    else:
        for s in ["core", "wang200", "robotics"]:
            m = (d["set"] == s).values
            if m.sum() and (~m).sum():
                yield idx[~m], idx[m]


def cv_eval(d, C, X, fit, scheme):
    """fit(Xtr, Ctr) -> predict(Xva) -> chosen heuristic index per row. Returns pooled per-row chosen cost and the
    cost of the single best chosen on the training folds."""
    chosen = np.full(len(d), np.nan)
    sb = np.full(len(d), np.nan)
    for tr, va in folds(d, scheme):
        pred = fit(X[tr], C[tr])
        ch = pred(X[va])
        chosen[va] = C[va, ch]
        sb[va] = C[va, single_best(C[tr])]
    return chosen, sb


# ----------------------------------------------------------------------------------------------- cost-sensitive tree

class CSTree:
    """Greedy cost-sensitive decision tree: every leaf picks the heuristic with the smallest total cost of its
    modules; splits on one feature threshold minimise the summed leaf costs (depth <= max_depth, leaves >= min_leaf)."""

    def __init__(self, max_depth=3, min_leaf=MIN_LEAF, nq=32, min_gain=0.0):
        self.max_depth, self.min_leaf, self.nq, self.min_gain = max_depth, min_leaf, nq, min_gain

    def fit(self, X, C):
        self.root = self._grow(X, C, np.arange(len(X)), 0)
        return self

    def _grow(self, X, C, idx, depth):
        tot = C[idx].sum(0)
        node = {"h": int(np.argmin(tot)), "cost": float(tot.min()), "n": len(idx)}
        if depth >= self.max_depth or len(idx) < 2 * self.min_leaf:
            return node
        best = None
        for j in range(X.shape[1]):
            x = X[idx, j]
            o = np.argsort(x, kind="stable")
            xs = x[o]
            cs = np.cumsum(C[idx][o], axis=0)
            qs = np.unique(np.quantile(xs, np.linspace(0, 1, self.nq + 1)[1:-1]))
            for t in qs:
                k = np.searchsorted(xs, t, side="right")
                if k < self.min_leaf or len(idx) - k < self.min_leaf:
                    continue
                c = cs[k - 1].min() + (tot - cs[k - 1]).min()
                if best is None or c < best[0]:
                    best = (c, j, t)
        if best is None or node["cost"] - best[0] <= self.min_gain:
            return node
        _, j, t = best
        node.update(f=j, t=float(t),
                    left=self._grow(X, C, idx[X[idx, j] <= t], depth + 1),
                    right=self._grow(X, C, idx[X[idx, j] > t], depth + 1))
        return node

    def predict(self, X):
        out = np.empty(len(X), dtype=int)
        for i, x in enumerate(X):
            nd = self.root
            while "f" in nd:
                nd = nd["left"] if x[nd["f"]] <= nd["t"] else nd["right"]
            out[i] = nd["h"]
        return out

    def rules(self, feats, nd=None, cond=()):
        nd = self.root if nd is None else nd
        if "f" not in nd:
            return [(cond, ORDERS[nd["h"]], nd["n"])]
        f = feats[nd["f"]]
        t = untransform(f, nd["t"])
        return (self.rules(feats, nd["left"], cond + (f"{f} <= {fmt(t)}",)) +
                self.rules(feats, nd["right"], cond + (f"{f} > {fmt(t)}",)))


def untransform(f, t):
    return 10 ** t - 1 if f in LOG_FEATURES else t


def tree_fit(depth):
    def fit(Xtr, Ctr):
        m = CSTree(max_depth=depth).fit(Xtr, Ctr)
        return m.predict
    return fit


def gbm_fit(Xtr, Ctr):
    from sklearn.ensemble import HistGradientBoostingRegressor
    ms = []
    for h in range(H):
        m = HistGradientBoostingRegressor(max_depth=3, max_iter=150, learning_rate=0.05, min_samples_leaf=20,
                                          random_state=0)
        m.fit(Xtr, Ctr[:, h])
        ms.append(m)
    return lambda Xva: np.argmin(np.column_stack([m.predict(Xva) for m in ms]), axis=1)


# ----------------------------------------------------------------------------------------------- feature redundancy

def reduce_features(d, feats, thr=0.9):
    """Average-linkage clustering on 1 - |Spearman rho|; clusters with |rho| >= thr are merged, the first feature of
    the FEATURES list in each cluster is kept."""
    from scipy.cluster.hierarchy import linkage, fcluster
    from scipy.spatial.distance import squareform
    X = feature_matrix(d, feats)
    keep = [j for j in range(len(feats)) if np.std(X[:, j]) > 0]
    feats = [feats[j] for j in keep]
    X = X[:, keep]
    rho = spearmanr(X).correlation
    rho = np.nan_to_num(rho)
    D = 1 - np.abs(rho)
    np.fill_diagonal(D, 0)
    Z = linkage(squareform(D, checks=False), "complete")
    lab = fcluster(Z, 1 - thr, criterion="distance")
    clusters = {}
    for f, l in zip(feats, lab):
        clusters.setdefault(l, []).append(f)
    reps = [c[0] for c in clusters.values()]
    merged = [c for c in clusters.values() if len(c) > 1]
    return [f for f in feats if f in reps], merged, feats


# ----------------------------------------------------------------------------------------------- sections

def section_dataset(df, D, A, NT):
    out("## 0. Data in this snapshot", "")
    snap_time = open(os.path.join(HERE, "snapshot", "SNAPSHOT_TIME")).read().strip()
    out(f"Snapshot taken {snap_time}. Distinct modules in the dataset: {len(df)} "
        f"(sets present: {', '.join(sorted(set(','.join(df['sets']).split(','))))}).", "")
    dd = dev(df)
    rows = []
    for s in ["core", "wang200", "robotics"]:
        x = dd[(dd["set"] == s) & (dd["n"] >= 4)]
        rows.append([s, len(x), int(x["evaluated"].sum()), int((~x["evaluated"]).sum()),
                     int(x[x["evaluated"]]["all10"].sum()), int(NT.index.isin(x.index).sum()),
                     int(x["opt"].notna().sum())])
    x = dd[dd["n"] >= 4]
    rows.append(["all dev", len(x), int(x["evaluated"].sum()), int((~x["evaluated"]).sum()), len(A), len(NT),
                 int(x["opt"].notna().sum())])
    out(md_table(["set (primary)", "modules n>=4", "evaluated", "not yet evaluated", "A: all 10 finished",
                  "NT: heuristics differ", "exact optimum"], rows), "")
    ne = dd[(dd["n"] >= 4) & ~dd["evaluated"]]
    out("Not yet evaluated, by size class: " +
        ", ".join(f"{c}: {v}" for c, v in ne["cls"].value_counts().sort_index().items()) + ".", "")
    rows = []
    for c in [c[2] for c in CLASSES]:
        a = A[A["cls"] == c]
        rows.append([c, len(dd[(dd["cls"] == c)]), len(a), int(NT["cls"].eq(c).sum()),
                     fmt(len(NT[NT["cls"] == c]) / max(len(a), 1))])
    out(md_table(["n class", "dev modules", "in A", "in NT", "NT share"], rows), "")
    iso = A["iso"].nunique()
    out(f"A has {len(A)} distinct modules in {iso} isomorphism classes; NT has {len(NT)} in {NT['iso'].nunique()}. "
        f"Primary trees in NT: {NT['tree'].nunique()}. Tree components (modules linked by shared trees) in NT: "
        f"{NT['tree_component'].nunique()}, the largest holds {NT['tree_component'].value_counts().iloc[0]} modules.", "")


def section_map(A, NT, Dall):
    out("## 1. Heuristic map", "")
    C = cost_matrix(A)
    S = A[[f"size_{h}" for h in ORDERS]].values
    P = A[[f"peak_{h}" for h in ORDERS]].values
    best = S.min(1)
    within = S <= best[:, None] * 1.01
    win = within / within.sum(1, keepdims=True)
    bk = A["best_known"].values
    rows = []
    for j, h in enumerate(ORDERS):
        r = np.exp(C[:, j])
        ntm = A.index.isin(NT.index)
        rows.append([h, fmt(gm(r)), fmt(gm(r[ntm])), fmt(np.quantile(r, .5)), fmt(np.quantile(r[ntm], .5)),
                     fmt(np.quantile(r[ntm], .9)), fmt(r.max()), fmt(win[:, j].sum()), fmt(win[ntm, j].sum()),
                     fmt(within[ntm, j].mean()), fmt(S[:, j].sum() / bk.sum()),
                     fmt(gm(P[:, j] / np.nanmin(P, 1))), int(Dall[f"capped_{h}"].sum())])
    out("### 1a. Every heuristic against the best known size (development, A; NT = modules where they differ)", "",
        md_table(["heuristic", "GM ratio A", "GM ratio NT", "median A", "median NT", "p90 NT", "max", "wins A",
                  "wins NT", "within 1 % NT", "node-weighted A", "GM peak / min peak", "capped (all dev)"], rows), "",
        f"Wins are shared among ties within 1 %; A = {len(A)} modules, NT = {len(NT)}. Node-weighted = sum of the "
        f"heuristic's sizes / sum of best-known sizes over A (total {bk.sum():.0f} best-known nodes). 'capped' counts "
        "development modules (n >= 4) where this order hit the 4M-node or 5-s cap (they are not in A).", "")
    sb = single_best(C)
    return sb


def choices(A, sb, metric_sel=True):
    """Per-row chosen sizes of several fixed choices."""
    S = A[[f"size_{h}" for h in ORDERS]].values
    ch = {f"single best ({ORDERS[sb]})": S[:, sb],
          "default race: best of dfs, dfs-sf, force": A["portfolio_best"].values,
          "default race: chosen order (VibeFTA)": A["race_size"].values,
          "virtual best of 10 heuristics": S.min(1),
          "best known (incl. sifting, exact)": A["best_known"].values}
    if metric_sel:
        for mt in METRICS:
            M = A[[f"{mt}_{h}" for h in ORDERS]].values.astype(float)
            # ties broken by the single-best order first, then list order
            pri = np.array([0 if j == sb else 1 + j for j in range(H)])
            key = M * 1000 + pri[None, :]
            ch[f"min {mt} among the 10 orders (no BDD built)"] = S[np.arange(len(A)), np.argmin(key, 1)]
            Mp = M[:, [ORDERS.index(h) for h in PORTFOLIO]]
            ch[f"min {mt} among the 3 race orders"] = S[np.arange(len(A)),
                                                       [ORDERS.index(PORTFOLIO[k]) for k in np.argmin(Mp, 1)]]
        M = A[[f"cone_span_{h}" for h in ORDERS]].values.astype(float)
        pri = np.array([0 if j == sb else 1 + j for j in range(H)])
        pick = np.argmin(M * 1000 + pri[None, :], 1)
        ch["best of sloan and the min-cone_span order (<= 2 builds)"] = np.minimum(S[:, sb], S[np.arange(len(A)), pick])
        sub = [ORDERS.index(h) for h in ["sloan", "force-span", "topo"]]
        k = np.argmin(M[:, sub] * 1000 + np.arange(3)[None, :], 1)
        ch["min cone_span among sloan, force-span, topo"] = S[np.arange(len(A)), np.array(sub)[k]]
    return ch


def section_choices(A, NT, sb):
    out("### 1b. Fixed choices, by size class (development A): geometric mean of size / best known", "")
    ch = choices(A, sb)
    bk = A["best_known"].values
    head = ["choice", "all A", "NT"] + [c[2] for c in COARSE] + ["node-weighted A", "iso-weighted A",
                                                                  "occurrence-weighted nodes A"]
    iso_w = 1.0 / A["iso"].map(A["iso"].value_counts()).values
    occ = A["occ"].values
    ntm = A.index.isin(NT.index)
    rows = []
    for name, v in ch.items():
        r = v / bk
        ok = np.isfinite(r)
        row = [name, fmt(gm(r)), fmt(gm(r[ntm]))]
        for c in COARSE:
            m = (A["coarse"] == c[2]).values
            row.append(fmt(gm(r[m])))
        row.append(fmt(np.nansum(v[ok]) / bk[ok].sum()))
        row.append(fmt(float(np.exp(np.sum(np.log(r[ok]) * iso_w[ok]) / iso_w[ok].sum()))))
        row.append(fmt(np.nansum(v[ok] * occ[ok]) / (bk[ok] * occ[ok]).sum()))
        rows.append(row)
    cnt = ["modules", len(A), int(ntm.sum())] + [int((A["coarse"] == c[2]).sum()) for c in COARSE] + ["", "", ""]
    rows.append(cnt)
    out(md_table(head, rows), "")
    out("'default race: chosen order' is the order VibeFTA's 3-order race actually kept for this module (first "
        "occurrence with a result): the first portfolio order whose build fits the 64K / 1M node budget (see 1h). "
        "'min <metric>' picks, without building any BDD, the order with the smallest cone span / maximum cone cut / "
        "direct-argument span / maximum argument cut (order_metrics.py); ties go to the single best order.", "")
    # optimum where known
    ex = A[A["opt"].notna()]
    if len(ex):
        rows = []
        che = choices(ex, sb)
        for name, v in che.items():
            r = v / ex["opt"].values
            nt = ~ex["opt_trivial"].values
            rows.append([name, fmt(gm(r)), fmt(gm(r[nt])), fmt(np.nanmax(r)), int(np.sum(r <= 1.0000001))])
        out(f"Against the exact optimum ({len(ex)} modules with n <= 16; {int((~ex['opt_trivial']).sum())} non-trivial, "
            "i.e. not settled by the lower bound n + 1):", "",
            md_table(["choice", "GM / optimum", "GM / optimum, non-trivial", "max", "= optimum"], rows), "")


def section_by_group(A, NT, col, title, min_n=10):
    C = cost_matrix(A)
    rows = []
    for g, x in A.groupby(col):
        if len(x) < min_n:
            continue
        m = A.index.isin(x.index)
        r = np.exp(C[m])
        ntm = x.index.isin(NT.index)
        vb = np.exp(C[m].min(1))
        best_h = ORDERS[int(np.argmin(C[m].sum(0)))]
        rows.append([g, len(x), int(ntm.sum())] + [fmt(gm(r[:, j])) for j in range(H)] +
                    [fmt(gm(vb)), SHORT[best_h]])
    out(f"### {title}", "", md_table([col, "A", "NT"] + [SHORT[h] for h in ORDERS] + ["virtual best", "best single"],
                                     rows), "")


def section_winshare(A, NT):
    S = NT[[f"size_{h}" for h in ORDERS]].values
    within = S <= S.min(1)[:, None] * 1.01
    win = within / within.sum(1, keepdims=True)
    rows = []
    for c in [c[2] for c in COARSE]:
        m = (NT["coarse"] == c).values
        if m.sum():
            rows.append([c, int(m.sum())] + [fmt(win[m, j].mean()) for j in range(H)])
    for s in ["core", "wang200", "robotics"]:
        m = (NT["set"] == s).values
        if m.sum():
            rows.append([s, int(m.sum())] + [fmt(win[m, j].mean()) for j in range(H)])
    out("### 1e. Win share among the NT modules (ties within 1 % shared), by size class and set", "",
        md_table(["group", "NT modules"] + [SHORT[h] for h in ORDERS], rows), "")


def section_subsets(A, NT, sb):
    C = cost_matrix(A)
    ntm = A.index.isin(NT.index)
    bk = A["best_known"].values
    S = A[[f"size_{h}" for h in ORDERS]].values
    out("### 1f. Best races of k orders (min over the k orders; the race builds all k)", "")
    rows = []
    for k in [1, 2, 3, 4, 5, 10]:
        res = []
        for sub in itertools.combinations(range(H), k):
            v = C[:, list(sub)].min(1)
            res.append((np.exp(v.mean()), sub))
        res.sort()
        for g, sub in res[:3 if k < 10 else 1]:
            v = S[:, list(sub)].min(1)
            rows.append([k, ", ".join(SHORT[ORDERS[j]] for j in sub), fmt(g), fmt(gm(np.exp(C[ntm][:, list(sub)].min(1)))),
                         fmt(v.sum() / bk.sum())])
    pf = [ORDERS.index(h) for h in PORTFOLIO]
    rows.append([3, "dfs, dfs-sf, force (VibeFTA default)", fmt(np.exp(C[:, pf].min(1).mean())),
                 fmt(gm(np.exp(C[ntm][:, pf].min(1)))), fmt(S[:, pf].min(1).sum() / bk.sum())])
    out(md_table(["k", "orders", "GM A", "GM NT", "node-weighted A"], rows), "")
    # stability across sets: best pair / triple per set
    rows = []
    for s in ["core", "wang200", "robotics"]:
        m = (A["set"] == s).values
        for k in [1, 2, 3]:
            best = min(itertools.combinations(range(H), k), key=lambda sub: C[m][:, list(sub)].min(1).mean())
            rows.append([s, k, ", ".join(SHORT[ORDERS[j]] for j in best), fmt(np.exp(C[m][:, list(best)].min(1).mean()))])
    out("Best k-order race chosen per set (stability check):", "", md_table(["set", "k", "orders", "GM"], rows), "")


def section_features(A, NT, D4):
    out("## 2. Features", "")
    rep = D4[D4["shared_input_share"] > 0]
    red, merged, used = reduce_features(rep, FEATURES)
    out("### 2a. Redundant features (|Spearman rho| >= 0.9, complete linkage)", "")
    out(f"Computed on the {len(rep)} development modules (n >= 4) with repeated inputs: on all modules the 79 % "
        "read-once modules (all sharing features 0) inflate the correlations. "
        f"{len(used)} features with variance, {len(red)} kept. Merged clusters (first = kept):", "")
    for c in merged:
        out(f"- {c[0]} <- {', '.join(c[1:])}")
    out("")
    # difficulty
    out("### 2b. Difficulty: log2(best known / (n + 1)), Spearman rho with each kept feature", "")
    Dd = D4[D4["best_known"].notna()]
    X = feature_matrix(Dd, red)
    y = Dd["blowup"].values
    big = (Dd["n"] > 20).values
    rp = (Dd["shared_input_share"] > 0).values
    rows = []
    for j, f in enumerate(red):
        r1 = spearmanr(X[:, j], y).correlation
        r2 = spearmanr(X[big, j], y[big]).correlation
        r3 = spearmanr(X[rp, j], y[rp]).correlation
        rows.append((abs(np.nan_to_num(r1)), [f, fmt(r1), fmt(r2), fmt(r3)]))
    rows.sort(key=lambda r: -r[0])
    out(md_table(["feature", "rho (n >= 4)", "rho (n > 20)", "rho (repeated inputs > 0)"], [r[1] for r in rows[:20]]),
        "", f"{len(Dd)} modules (n >= 4, best known available), {int(big.sum())} with n > 20, {int(rp.sum())} with "
        "repeated inputs. Top 20 by |rho| on all.", "")
    # shallow tree and GBM for difficulty
    from sklearn.tree import DecisionTreeRegressor, export_text
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.inspection import permutation_importance, partial_dependence
    t = DecisionTreeRegressor(max_depth=3, min_samples_leaf=MIN_LEAF, random_state=0).fit(X, y)
    names = [f + (" (log10 1+x)" if f in LOG_FEATURES else "") for f in red]
    out("Depth-3 regression tree for the difficulty (values = mean log2(best known / (n+1)) in the leaf):", "", "```",
        export_text(t, feature_names=names, decimals=3).rstrip(), "```", "")
    r2 = {}
    for scheme in ["tree", "set"]:
        pred_t = np.full(len(Dd), np.nan)
        pred_g = np.full(len(Dd), np.nan)
        for tr, va in folds(Dd, scheme):
            pred_t[va] = DecisionTreeRegressor(max_depth=3, min_samples_leaf=MIN_LEAF, random_state=0).fit(
                X[tr], y[tr]).predict(X[va])
            pred_g[va] = HistGradientBoostingRegressor(max_depth=3, max_iter=200, learning_rate=0.05,
                                                       min_samples_leaf=20, random_state=0).fit(X[tr], y[tr]).predict(X[va])
        ss = ((y - y.mean()) ** 2).sum()
        r2[scheme] = (1 - ((y - pred_t) ** 2).sum() / ss, 1 - ((y - pred_g) ** 2).sum() / ss,
                      spearmanr(pred_g, y).correlation)
    out("Cross-validated fit of the difficulty: " + "; ".join(
        f"{'by tree' if s == 'tree' else 'leave one set out'}: depth-3 tree R2 = {fmt(v[0])}, GBM R2 = {fmt(v[1])} "
        f"(rank rho {fmt(v[2])})" for s, v in r2.items()) + ".", "")
    g = HistGradientBoostingRegressor(max_depth=3, max_iter=200, learning_rate=0.05, min_samples_leaf=20,
                                      random_state=0).fit(X, y)
    # permutation importance on held-out folds (tree groups)
    imp = np.zeros(len(red))
    for tr, va in folds(Dd, "tree"):
        m = HistGradientBoostingRegressor(max_depth=3, max_iter=200, learning_rate=0.05, min_samples_leaf=20,
                                          random_state=0).fit(X[tr], y[tr])
        pi = permutation_importance(m, X[va], y[va], n_repeats=5, random_state=0, n_jobs=1)
        imp += pi.importances_mean / 5
    order = np.argsort(-imp)
    rows = []
    for j in order[:12]:
        pd_ = partial_dependence(g, X, [j], grid_resolution=5, percentiles=(0.05, 0.95))
        grid = pd_["grid_values"][0] if "grid_values" in pd_ else pd_["values"][0]
        avg = pd_["average"][0]
        rows.append([red[j], fmt(imp[j]), " / ".join(f"{fmt(untransform(red[j], a))}: {fmt(b)}" for a, b in zip(grid, avg))])
    out("GBM (depth 3, 200 trees) permutation importance on held-out tree folds (drop of R2) and partial dependence "
        "(feature value: predicted log2 blow-up, 5 points between the 5 % and 95 % quantiles):", "",
        md_table(["feature", "importance", "partial dependence"], rows), "")
    return red


def section_selection_features(A, NT, red):
    out("### 2c. Which features say how much each heuristic loses (NT modules, Spearman rho of feature with "
        "log(size / best known))", "")
    C = cost_matrix(NT)
    X = feature_matrix(NT, red)
    rho = np.zeros((len(red), H))
    for j in range(len(red)):
        for h in range(H):
            rho[j, h] = np.nan_to_num(spearmanr(X[:, j], C[:, h]).correlation)
    gap = np.log(np.exp(C[:, single_best(cost_matrix(A))]) / np.exp(C.min(1)))
    rg = np.array([np.nan_to_num(spearmanr(X[:, j], gap).correlation) for j in range(len(red))])
    order = np.argsort(-np.abs(rho).max(1))
    rows = [[red[j]] + [fmt(rho[j, h]) for h in range(H)] + [fmt(rg[j])] for j in order[:18]]
    out(md_table(["feature"] + [SHORT[h] for h in ORDERS] + ["gap single best / VB"], rows), "",
        f"{len(NT)} modules. Positive rho = the heuristic loses more as the feature grows. Last column: "
        "correlation with the loss of the single best order against the per-module best (where selection pays).", "")
    # relative: which heuristic is better than the single best as the feature grows: rho with C[:,h]-C[:,sb]
    sb = single_best(cost_matrix(A))
    rel = np.zeros((len(red), H))
    for j in range(len(red)):
        for h in range(H):
            if h != sb:
                rel[j, h] = np.nan_to_num(spearmanr(X[:, j], C[:, h] - C[:, sb]).correlation)
    order = np.argsort(-np.abs(rel).max(1))
    rows = [[red[j]] + [fmt(rel[j, h]) if h != sb else "ref" for h in range(H)] for j in order[:12]]
    out(f"Relative to the single best ({ORDERS[sb]}): Spearman rho of each feature with log(size_H / size_{ORDERS[sb]}) "
        "on NT. Negative = H gains on the single best as the feature grows.", "",
        md_table(["feature"] + [SHORT[h] for h in ORDERS], rows), "")
    return rho


def section_feature_map(A):
    out("### 2d. Map: best single order per cell (repetition x size; leaf modules vs modules with sub-module inputs)", "")
    C = cost_matrix(A)
    x = A.copy()
    x["rep"] = pd.cut(x["shared_input_share"], [-0.001, 0.0, 0.2, 1.0], labels=["read-once", "rep <= 20 %", "rep > 20 %"])
    x["leaf"] = np.where(x["submodule_inputs"] > 0, "has sub-module inputs", "leaf (events only)")
    rows = []
    for keys, g in x.groupby(["rep", "leaf", "coarse"]):
        if len(g) < 10:
            continue
        m = A.index.isin(g.index)
        tot = C[m].mean(0)
        h = int(np.argmin(tot))
        second = int(np.argsort(tot)[1])
        rows.append(list(keys) + [len(g), f"{ORDERS[h]} {fmt(np.exp(tot[h]))}", f"{ORDERS[second]} {fmt(np.exp(tot[second]))}",
                                  fmt(np.exp(tot[ORDERS.index('sloan')])), fmt(np.exp(C[m].min(1).mean()))])
    out(md_table(["repeated inputs", "inputs", "n class", "modules", "best order (GM)", "second (GM)", "sloan GM",
                  "virtual best GM"], rows), "", "Cells with >= 10 modules of A.", "")


def section_node_weight(A):
    out("### 1g. Where the node-weighted totals come from", "")
    S = A[[f"size_{h}" for h in ORDERS]]
    x = A.assign(best_h=S.min(1), excess=S.min(1) - A["best_known"])
    tot = x["excess"].sum()
    top = x.sort_values("excess", ascending=False).head(10)
    rows = [[k[:8], r["family"], int(r["n"]), int(r["best_known"]), int(r["best_h"]), int(r["size_sloan"]),
             int(r["size_dfs"]), fmt(r["excess"] / tot)] for k, r in top.iterrows()]
    out(f"Total excess of the per-module best heuristic over best known: {tot:.0f} nodes "
        f"(best-known total {A['best_known'].sum():.0f}). Ten modules with the largest excess:", "",
        md_table(["module", "family", "n", "best known", "best heuristic", "sloan", "dfs", "share of excess"], rows), "")


def simulate_race(A, portfolio, budgets=(1 << 16, 1 << 20)):
    """First-fit race as in race_orders(): the first order (portfolio order) whose build stays within the budget wins,
    budgets 64K then 1M; otherwise the order with the smallest peak (proxy for 'built the most gates'). The study's
    peak includes garbage up to the evaluator's GC threshold, so 'peak <= budget' is a sufficient fit condition."""
    P = A[[f"peak_{h}" for h in portfolio]].values
    S = A[[f"size_{h}" for h in portfolio]].values
    pick = np.full(len(A), -1)
    for b in budgets:
        fit = (P <= b) & (pick[:, None] < 0)
        first = np.where(fit.any(1), fit.argmax(1), -1)
        pick = np.where((pick < 0) & (first >= 0), first, pick)
    pick = np.where(pick < 0, np.nanargmin(np.nan_to_num(P, nan=np.inf), 1), pick)
    return S[np.arange(len(A)), pick], np.array(portfolio)[pick]


def section_race(A, NT):
    out("### 1h. First-fit race (VibeFTA's race_orders): simulated with the recorded peaks", "")
    bk = A["best_known"].values
    ntm = A.index.isin(NT.index)
    sz, ch = simulate_race(A, PORTFOLIO)
    rc = A["race_chosen"].values
    has = pd.notna(rc)
    agree = float(np.mean(ch[has] == rc[has]))
    agree_size = float(np.mean(sz[has] == A["race_size"].values[has]))
    out(f"VibeFTA's race is not 'smallest of three': the first portfolio order whose build fits in 64K live nodes wins, "
        f"then 1M. Simulation of the default portfolio with the recorded peaks agrees with the order VibeFTA chose in "
        f"{agree:.1%} of {int(has.sum())} modules (same size in {agree_size:.1%}).", "")
    rows = []
    cands = [PORTFOLIO, ["sloan", "force-span", "topo"], ["sloan", "topo", "force-span"], ["force-span", "sloan", "topo"],
             ["sloan", "dfs", "force"], ["sloan", "force-span"], ["sloan"], ["topo", "sloan", "force-span"]]
    for pf in cands:
        s, c = simulate_race(A, pf)
        r = s / bk
        best3 = A[[f"size_{h}" for h in pf]].min(1).values / bk
        rows.append([", ".join(pf), fmt(gm(r)), fmt(gm(r[ntm])), fmt(s.sum() / bk.sum()), fmt(gm(best3)),
                     fmt(float(np.mean(c == pf[0])))])
    out(md_table(["portfolio (race order)", "GM A", "GM NT", "node-weighted A", "GM if smallest of the k were kept",
                  "share decided by the first order"], rows), "",
        "The race time (builds of the losing orders up to the budget) is not modelled.", "")


def section_selectors(A, NT, red):
    out("## 3. Selection: one-feature rules, shallow trees, a compact model", "")
    C = cost_matrix(A)
    X = feature_matrix(A, red)
    sb = single_best(C)
    ntm = A.index.isin(NT.index)
    vb = C.min(1)
    res = {}
    out(f"Single best on A: {ORDERS[sb]}, GM {fmt(np.exp(C[:, sb].mean()))} (NT {fmt(np.exp(C[ntm, sb].mean()))}); "
        f"virtual best {fmt(np.exp(vb.mean()))} (NT {fmt(np.exp(vb[ntm].mean()))}). The selection ceiling is the gap "
        "between them.", "")
    # ---- one-feature rules: if f op t then H else single best
    out("### 3a. One-feature rules 'if feature op t then H, else the single best' (fitted on all A)", "")
    cand = []
    for j, f in enumerate(red):
        qs = np.unique(np.quantile(X[:, j], np.linspace(0.05, 0.95, 19)))
        for t in qs:
            for op in ("<=", ">"):
                m = X[:, j] <= t if op == "<=" else X[:, j] > t
                if m.sum() < MIN_LEAF:
                    continue
                d = (C[m] - C[m, sb][:, None]).sum(0)
                h = int(np.argmin(d))
                if h == sb or d[h] >= 0:
                    continue
                gain = -d[h] / len(A)
                cand.append((gain, j, op, t, h, int(m.sum()), int((m & ntm).sum())))
    cand.sort(key=lambda c: -c[0])
    seen, rows, top = set(), [], []
    for gain, j, op, t, h, cov, covnt in cand:
        if (j, h) in seen:
            continue
        seen.add((j, h))
        m = X[:, j] <= t if op == "<=" else X[:, j] > t
        ch = np.where(m, C[:, h], C[:, sb])
        # CV: refit threshold and direction for this (feature, heuristic) on training folds
        cvs = {}
        for scheme in ["tree", "set"]:
            v = np.full(len(A), np.nan)
            for tr, va in folds(A, scheme):
                best = (0, None)
                for t2 in np.unique(np.quantile(X[tr, j], np.linspace(0.05, 0.95, 19))):
                    for op2 in ("<=", ">"):
                        m2 = X[tr, j] <= t2 if op2 == "<=" else X[tr, j] > t2
                        if m2.sum() < MIN_LEAF:
                            continue
                        dd = (C[tr][m2, h] - C[tr][m2, sb]).sum()
                        if dd < best[0]:
                            best = (dd, (t2, op2))
                if best[1] is None:
                    v[va] = C[va, sb]
                else:
                    t2, op2 = best[1]
                    mv = X[va, j] <= t2 if op2 == "<=" else X[va, j] > t2
                    v[va] = np.where(mv, C[va, h], C[va, sb])
            cvs[scheme] = np.exp(v.mean())
        top.append((j, op, t, h))
        rows.append([f"{red[j]} {op} {fmt(untransform(red[j], t))}", ORDERS[h], cov, covnt,
                     fmt(np.exp(C[m, sb].mean())), fmt(np.exp(C[m, h].mean())), fmt(np.exp(ch.mean())),
                     fmt(cvs["tree"]), fmt(cvs["set"])])
        if len(rows) >= 15:
            break
    out(md_table(["condition", "then", "modules covered (A)", "covered NT", f"GM {ORDERS[sb]} on covered",
                  "GM H on covered", "GM all A with rule", "CV by tree", "CV leave set out"], rows), "",
        f"Reference: {ORDERS[sb]} alone = {fmt(np.exp(C[:, sb].mean()))} on all A; CV columns re-fit the threshold "
        "and direction on the training folds for the same (feature, heuristic) pair; the single best of each training "
        "fold is the else-branch (always the same order here unless stated).", "")
    res["one_feature"] = rows
    # ---- shallow cost-sensitive trees
    out("### 3b. Cost-sensitive decision trees (each leaf picks one order), depth 1-3, leaves >= 25 modules", "")
    rows = []
    trees = {}
    for depth in [1, 2, 3]:
        tm = CSTree(max_depth=depth).fit(X, C)
        trees[depth] = tm
        ch = C[np.arange(len(A)), tm.predict(X)]
        cv = {}
        for scheme in ["tree", "set"]:
            v, sbv = cv_eval(A, C, X, tree_fit(depth), scheme)
            cv[scheme] = (np.exp(v.mean()), np.exp(sbv.mean()), np.exp(v[ntm].mean()))
        rows.append([depth, len(tm.rules(red)), fmt(np.exp(ch.mean())), fmt(np.exp(ch[ntm].mean())),
                     fmt(cv["tree"][0]), fmt(cv["tree"][1]), fmt(cv["set"][0]), fmt(cv["set"][1]),
                     fmt(cv["set"][2])])
    # GBM selector
    cv = {}
    for scheme in ["tree", "set"]:
        v, sbv = cv_eval(A, C, X, gbm_fit, scheme)
        cv[scheme] = (np.exp(v.mean()), np.exp(sbv.mean()), np.exp(v[ntm].mean()))
    gsel = gbm_fit(X, C)(X)
    ch = C[np.arange(len(A)), gsel]
    rows.append(["GBM (10 regressors, depth 3, 150 trees)", "-", fmt(np.exp(ch.mean())), fmt(np.exp(ch[ntm].mean())),
                 fmt(cv["tree"][0]), fmt(cv["tree"][1]), fmt(cv["set"][0]), fmt(cv["set"][1]), fmt(cv["set"][2])])
    out(md_table(["depth", "leaves", "GM A (fit)", "GM NT (fit)", "CV by tree", "single best, CV by tree",
                  "CV leave set out", "single best, leave set out", "NT, leave set out"], rows), "",
        f"Virtual best = {fmt(np.exp(vb.mean()))}; single best on all A = {fmt(np.exp(C[:, sb].mean()))}.", "")
    for depth in [2, 3]:
        out(f"Depth-{depth} tree as rules (fitted on all A):", "")
        for cond, h, n in trees[depth].rules(red):
            out(f"- if {' and '.join(cond) if cond else 'always'}: **{h}** ({n} modules)")
        out("")
    # ---- permutation importance of the GBM selector (regret on held-out tree folds)
    out("### 3c. Which features the compact selector uses: permutation importance (held-out tree folds)", "")
    imp = np.zeros(len(red))
    base_tot = 0
    for tr, va in folds(A, "tree"):
        pred = gbm_fit(X[tr], C[tr])
        base = C[va, pred(X[va])].sum()
        base_tot += base
        for j in range(len(red)):
            acc = 0
            for rep in range(3):
                Xp = X[va].copy()
                Xp[:, j] = RNG.permutation(Xp[:, j])
                acc += C[va, pred(Xp)].sum() - base
            imp[j] += acc / 3
    imp /= len(A)
    order = np.argsort(-imp)
    rows = [[red[j], fmt(np.exp(imp[j]) - 1)] for j in order[:15]]
    out(md_table(["feature", "relative size increase when permuted (GM over A)"], rows), "")
    res["imp"] = {red[j]: imp[j] for j in range(len(red))}
    return res, trees


def section_rank_stability(A, NT):
    out("## 4. Small (exact optimum) vs large modules", "")
    C = cost_matrix(A)
    rows = []
    ranks = {}
    for c in [c[2] for c in COARSE]:
        m = (A["coarse"] == c).values
        g = np.exp(C[m].mean(0))
        ranks[c] = g
        rows.append([c, int(m.sum())] + [fmt(x) for x in g])
    out("GM size / best known per heuristic and size class (A):", "", md_table(["class", "modules"] +
                                                                              [SHORT[h] for h in ORDERS], rows), "")
    ntm = A.index.isin(NT.index)
    rows = []
    ranks = {}
    for c in [c[2] for c in COARSE]:
        m = (A["coarse"] == c).values & ntm
        if m.sum() < 5:
            continue
        g = np.exp(C[m].mean(0))
        ranks[c] = g
        rows.append([c, int(m.sum())] + [fmt(x) for x in g])
    ex = A[A["opt"].notna() & ntm]
    if len(ex):
        g = np.exp(np.log(ex[[f"size_{h}" for h in ORDERS]].values / ex["opt"].values[:, None]).mean(0))
        rows.append(["small, against the exact optimum", len(ex)] + [fmt(x) for x in g])
    out("Same on NT only (modules where the heuristics differ); last row: NT modules with n <= 16 against the exact "
        "optimum:", "", md_table(["class", "modules"] + [SHORT[h] for h in ORDERS], rows), "")
    ks = list(ranks)
    rows = []
    for a, b in itertools.combinations(ks, 2):
        rows.append([a, b, fmt(spearmanr(ranks[a], ranks[b]).correlation)])
    out("Rank agreement of the 10 heuristics between size classes (Spearman rho of their GM ratios on NT):", "",
        md_table(["class", "class", "rho"], rows), "")
    rows = []
    for c in [c[2] for c in COARSE]:
        x = A[A["coarse"] == c]
        imp = x["best_known"] < x["best_heur"] * 0.99
        rows.append([c, len(x), int(imp.sum()), fmt(gm(x["best_known"] / x["best_heur"])),
                     fmt(gm((x["best_known"] / x["best_heur"])[imp]) if imp.any() else float('nan'))])
    out("How loose the best heuristic is: modules where sifting or the exact search beat the best heuristic by > 1 %:", "",
        md_table(["class", "modules", "improved", "GM best known / best heuristic", "same, improved only"], rows), "")


def section_bartlett_mo(D4, A, imp_sel):
    out("## 5. Comparison with Bartlett 2004 and Mo et al. 2012", "")
    bart = [("gates_eventonly_share", "gates with only basic-event inputs (share)", 1),
            ("share_and", "fraction of AND gates", 2), ("depth_max", "number of levels", 3),
            ("width_max", "max gates per level (width; here nodes per level)", 4), ("top_arity", "top gate inputs", 5),
            ("top_is_and", "top gate type", 6), ("input_parents_max", "highest repetition of one event", 7),
            ("rep_occ_share", "share of event occurrences that are repeated", 8),
            ("shared_input_share", "share of distinct events repeated", 9), ("events", "number of basic events", 10),
            ("gates_gateonly_share", "gates with only gate inputs (share)", 11)]
    ranked = sorted(imp_sel.items(), key=lambda kv: -kv[1])
    rank = {f: i + 1 for i, (f, _) in enumerate(ranked)}
    rows = []
    for f, desc, r in bart:
        rows.append([desc, f, r, rank.get(f, "merged/constant"), fmt(np.exp(imp_sel[f]) - 1) if f in imp_sel else "–"])
    out("Bartlett 2004 Jacobian rank of the 11 inputs of his selector vs the permutation-importance rank in our GBM "
        f"selector (out of {len(imp_sel)} kept features; 'merged' = removed as redundant, see 2a):", "",
        md_table(["Bartlett input", "our feature", "Bartlett rank", "our rank", "our importance"], rows), "")
    # Mo et al.: repeated events
    x = D4[D4["best_known"].notna() & D4["size_dfs"].notna()].copy()
    bins = [-0.001, 0.0, 0.05, 0.2, 0.5, 1.0]
    labels = ["0 (read-once)", "(0, 5 %]", "(5, 20 %]", "(20, 50 %]", "> 50 %"]
    x["rep_bin"] = pd.cut(x["shared_input_share"], bins, labels=labels)
    rows = []
    for lab, g in x.groupby("rep_bin"):
        if not len(g):
            continue
        rows.append([lab, len(g), fmt(float(np.median(g["n"]))), fmt(gm(g["best_known"] / (g["n"] + 1))),
                     fmt(float(np.quantile(g["best_known"] / (g["n"] + 1), 0.9))), fmt(gm(g["size_dfs"] / g["best_known"])),
                     fmt(float((g["size_dfs"] <= 2 * g["n"]).mean()))])
    out("Mo et al. 2012: repeated events and difficulty (development, n >= 4). Repetition = shared_input_share (share "
        "of inputs with > 1 parent occurrence).", "",
        md_table(["repeated inputs", "modules", "median n", "GM best known / (n+1)", "p90 best known / (n+1)",
                  "GM dfs / best known", "dfs size <= 2n"], rows), "")


# Rules frozen on the development snapshot of 2026-11-19 10:30 (research/order_study_analysis.md, section 3).
# They are hard-coded (no refit) so that the test evaluation applies exactly what was chosen on development data.

def _pick(T, names):
    S = T[[f"size_{h}" for h in ORDERS]].values
    idx = np.array([ORDERS.index(h) for h in names])
    return S[np.arange(len(T)), idx]


def _min_metric(T, metric, cands, first="sloan"):
    M = T[[f"{metric}_{h}" for h in cands]].values.astype(float)
    pri = np.array([0 if h == first else 1 + j for j, h in enumerate(cands)])
    k = np.argmin(M * 1000 + pri[None, :], 1)
    return np.array(cands)[k]


RULES_FIXED = {
    "F0 sloan everywhere (single best)": lambda T: _pick(T, ["sloan"] * len(T)),
    "F1 leaf module (no sub-module inputs) -> topo, else sloan":
        lambda T: _pick(T, np.where(T["submodule_inputs"].fillna(0).values > 0, "sloan", "topo")),
    "F2 min cone span among the 10 orders (no BDD built)":
        lambda T: _pick(T, _min_metric(T, "cone_span", ORDERS)),
    "F3 best of sloan and the min-cone-span order (<= 2 builds)":
        lambda T: np.minimum(_pick(T, ["sloan"] * len(T)), _pick(T, _min_metric(T, "cone_span", ORDERS))),
    "F4 first-fit race sloan, force-span, topo": lambda T: simulate_race(T, ["sloan", "force-span", "topo"])[0],
    "F5 smallest of force-span, sloan, topo (3 builds)":
        lambda T: T[["size_force-span", "size_sloan", "size_topo"]].min(1).values,
    "F6 repeated inputs and n <= 16 -> topo; leaf -> topo; else sloan":
        lambda T: _pick(T, np.where(((T["shared_input_share"].fillna(0).values > 0) & (T["n"].values <= 16)) |
                                    (T["submodule_inputs"].fillna(0).values == 0), "topo", "sloan")),
    "ref: default first-fit race dfs, dfs-sf, force": lambda T: simulate_race(T, PORTFOLIO)[0],
    "ref: virtual best of 10": lambda T: T[[f"size_{h}" for h in ORDERS]].min(1).values,
}


def section_fixed(T, title):
    S = T[[f"size_{h}" for h in ORDERS]]
    ntm = ((S.max(1) / S.min(1)) > 1.01).values
    bk = T["best_known"].values
    rows = []
    for name, f in RULES_FIXED.items():
        v = f(T) / bk
        rows.append([name, fmt(gm(v)), fmt(gm(v[ntm])), fmt(np.nansum(f(T)) / bk.sum())])
    out(f"### {title}", "", md_table(["rule (frozen)", "GM all", "GM where heuristics differ", "node-weighted"], rows),
        "", f"{len(T)} modules, {int(ntm.sum())} where the heuristics differ.", "")


def section_test(df):
    out("## 7. Test families (frozen rules F0-F6, applied once)", "")
    base = df[(df["n"] >= 4) & df["all10"]]
    T = test_only(base)
    if not len(T):
        out("No evaluated test modules in this snapshot.", "")
        return
    out(f"Test-only modules (in ncsu / openpra and in no development set), n >= 4, all 10 orders finished: {len(T)}. "
        "Primary set = the test set with most occurrences.", "")
    for s in TEST_SETS:
        x = T[T["set"] == s]
        if len(x):
            section_fixed(x, f"7. {s} (test-only modules)")
    section_fixed(T, "7. all test-only modules")
    for c in COARSE:
        x = T[T["coarse"] == c[2]]
        if len(x):
            section_fixed(x, f"7. test-only modules, {c[2]}")
    allt = base[base["sets"].map(lambda s: any(x in TEST_SETS for x in s.split(",")))]
    section_fixed(allt, "7. all modules occurring in a test set (incl. those shared with development)")


def main():
    df = load_table()
    D = dev(df)
    D4 = D[(D["n"] >= 4) & D["evaluated"]]
    A = D4[D4["all10"]].copy()
    S = A[[f"size_{h}" for h in ORDERS]]
    NT = A[(S.max(1) / S.min(1)) > 1.01]
    os.makedirs(OUT, exist_ok=True)
    out("# Order study, development analysis: generated tables", "",
        "Generated by `bench/orderstudy-analysis/analyze.py`; findings and method in "
        "`research/order_study_analysis.md`. Development families only (core, wang200, robotics); modules counted "
        "once (distinct), n = module inputs. Ratios are size / best known unless stated.", "")
    section_dataset(df, D, A, NT)
    sb = section_map(A, NT, D[D["n"] >= 4])
    section_choices(A, NT, sb)
    section_by_group(A, NT, "family", "1c. By family (primary family; families with >= 10 modules in A)")
    section_by_group(A, NT, "cls", "1d. By size class n")
    section_winshare(A, NT)
    section_subsets(A, NT, sb)
    section_node_weight(A)
    section_race(A, NT)
    red = section_features(A, NT, D4)
    section_selection_features(A, NT, red)
    section_feature_map(A)
    res, trees = section_selectors(A, NT, red)
    section_rank_stability(A, NT)
    section_bartlett_mo(D4, A, res["imp"])
    out("## 6. Frozen candidate rules on development data", "")
    section_fixed(A, "6a. all development modules (A)")
    for s in ["core", "wang200", "robotics"]:
        section_fixed(A[A["set"] == s], f"6b. {s}")
    if "--test" in sys.argv:
        section_test(df)
    A.drop(columns=["trees"]).to_csv(os.path.join(OUT, "dev_A.tsv.gz"), sep="\t")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "tables.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
