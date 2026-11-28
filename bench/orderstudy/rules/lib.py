"""Shared loading and statistics for the ablation (bench/orderstudy/rules). Pre-registered definitions:
research/order_ablation_criteria.md."""
import glob
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
H10 = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "topo"]
SETS = ["core", "wang200", "robotics"]
CAP_SIZE = 4_000_000  # a capped build counts as 4M nodes


def load_table():
    """Module table A (2,316 development modules, all ten dataset orders finished), with features, NT flag."""
    A = pd.read_csv(os.path.join(HERE, "data/dev_A.tsv.gz"), sep="\t", index_col=0)
    S = A[["size_" + h for h in H10]]
    A["NT"] = S.max(axis=1) > S.min(axis=1) * 1.01
    A["small"] = A["n"] <= 16
    A["readonce"] = A["shared_input_share"] == 0
    return A


def load_results(work=os.path.join(HERE, "work")):
    """Returns size and peak tables: DataFrame index key, columns configurations (capped size = CAP_SIZE)."""
    cache = {}
    for p in glob.glob(os.path.join(work, "cache.*.jsonl")):
        for line in open(p):
            d = json.loads(line)
            cache[(d["key"], d["h"])] = d
    size, peak, capped = {}, {}, {}
    for p in glob.glob(os.path.join(work, "orders.*.jsonl")):
        for line in open(p):
            d = json.loads(line)
            c = cache.get((d["key"], d["h"]))
            if c is None:
                continue
            size.setdefault(d["cfg"], {})[d["key"]] = c.get("size", CAP_SIZE)
            peak.setdefault(d["cfg"], {})[d["key"]] = c.get("peak") or np.nan
            capped.setdefault(d["cfg"], {})[d["key"]] = "capped" in c
    return pd.DataFrame(size), pd.DataFrame(peak), pd.DataFrame(capped)


def best_known(A, S):
    """Best known size: dataset best known (10 heuristics, sifting, exact optimum for n <= 16) and every order
    built in this study."""
    bk = A["best_known"].copy()
    m = S.reindex(A.index).min(axis=1)
    return np.fmin(bk, m)


def gm(x):
    x = np.asarray(x, dtype=float)
    return float(np.exp(np.mean(np.log(x)))) if len(x) else float("nan")


class Boot:
    """Cluster bootstrap over primary trees of a module subset: replicate weights (B x modules) so that any
    paired log-ratio vector can be resampled the same way (common random numbers for every rule)."""

    def __init__(self, trees, B=20000, seed=20261119):
        rng = np.random.default_rng(seed)
        codes, uniq = pd.factorize(pd.Series(trees))
        T = len(uniq)
        W = np.zeros((B, T), dtype=np.int32)
        draws = rng.integers(0, T, size=(B, T))
        for b in range(B):
            W[b] = np.bincount(draws[b], minlength=T)
        self.W = W[:, codes].astype(np.float64)  # B x modules
        self.den = self.W.sum(axis=1)

    def stat(self, logr):
        """GM ratio point estimate, 95 % percentile CI, two-sided bootstrap p against no change."""
        logr = np.asarray(logr, dtype=float)
        rep = (self.W @ logr) / self.den
        est = float(np.exp(logr.mean()))
        lo, hi = np.exp(np.percentile(rep, [2.5, 97.5]))
        B = len(rep)
        p = 2 * min((np.sum(rep >= 0) + 1) / (B + 1), (np.sum(rep <= 0) + 1) / (B + 1))
        return est, float(lo), float(hi), min(1.0, float(p))


def holm(pvals, alpha=0.05):
    """Holm step-down: returns the adjusted p-values (same order)."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    o = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for i, k in enumerate(o):
        run = max(run, (m - i) * p[k])
        adj[k] = min(1.0, run)
    return adj
