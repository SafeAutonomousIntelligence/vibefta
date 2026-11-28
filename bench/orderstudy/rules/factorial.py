#!/usr/bin/env python3
"""Fractional factorial over the switches with a main effect (research/order_ablation_criteria.md).

usage: factorial.py design FACTORS... > configs/factorial.txt     FACTORS: name=switch=value (sloan base), e.g.
                                                                     fit=fit=20 kofn=kofn=args
       factorial.py analyze FACTORS... > results/factorial.md
"""
import itertools
import sys

import numpy as np
import pandas as pd

GEN = {5: {"E": "ABCD"}, 6: {"E": "ABC", "F": "BCD"}, 7: {"E": "ABC", "F": "BCD", "G": "ACD"},
       8: {"E": "BCD", "F": "ACD", "G": "ABC", "H": "ABD"}}
L = "ABCDEFGH"


def design(k):
    base = min(k, 4)
    runs = []
    for bits in itertools.product([-1, 1], repeat=base):
        row = dict(zip(L[:base], bits))
        for f, g in GEN.get(k, {}).items():
            row[f] = int(np.prod([row[c] for c in g]))
        runs.append([row[L[i]] for i in range(k)])
    return np.array(runs)


def spec(factors, row):
    parts = ["sloan"]
    for (name, sw, val), lv in zip(factors, row):
        if lv > 0:
            parts.append(f"{sw}={val}")
    return ":".join(parts) if len(parts) > 1 else "sloan"


def parse(args):
    return [tuple(a.split("=", 2)) for a in args]


def aliases(k, X):
    """Two-factor interaction alias chains (columns that are identical up to sign)."""
    cols = {}
    for i, j in itertools.combinations(range(k), 2):
        key = tuple(X[:, i] * X[:, j])
        cols.setdefault(key, []).append(L[i] + L[j])
    mains = {tuple(X[:, i]): L[i] for i in range(k)}
    out = []
    for key, names in cols.items():
        neg = tuple(-np.array(key))
        extra = [mains[key]] if key in mains else []
        out.append(names + extra)
    return out


if __name__ == "__main__":
    mode, factors = sys.argv[1], parse(sys.argv[2:])
    k = len(factors)
    X = design(k)
    if mode == "design":
        for row in X:
            print(spec(factors, row))
        sys.exit()
    import analyze as an
    from analyze import NT, S, f, md
    cells = [spec(factors, row) for row in X]
    Y = np.log(np.column_stack([an.ensure(c).values for c in cells]))  # modules x runs
    Y0 = np.log(S["sloan"].values)
    W = an.BOOT.W
    den = an.BOOT.den
    print(f"## Fractional factorial: {k} factors, {len(cells)} runs, sloan base\n")
    print("Factors: " + ", ".join(f"{L[i]} = `{sw}={val}` ({name})" for i, (name, sw, val) in enumerate(factors)) + "\n")
    print("Two-factor alias chains: " + "; ".join(" = ".join(a) for a in aliases(k, X)) + "\n")

    def effect(contrast):
        """mean over NT of contrast-weighted log sizes, contrast = +-1 / (runs/2); with tree bootstrap CI."""
        v = Y[NT] @ contrast  # per module
        rep = (W @ v) / den
        lo, hi = np.percentile(rep, [2.5, 97.5])
        return float(v.mean()), float(lo), float(hi)

    rows = []
    for i in range(k):
        e = effect(X[:, i] / (len(cells) / 2))
        rows.append({"term": f"{L[i]} {factors[i][1]}={factors[i][2]}", "effect (×)": np.exp(e[0]),
                     "CI lo": np.exp(e[1]), "CI hi": np.exp(e[2])})
    for i, j in itertools.combinations(range(k), 2):
        e = effect(X[:, i] * X[:, j] / (len(cells) / 2) / 2)
        rows.append({"term": f"{L[i]}×{L[j]}", "effect (×)": np.exp(e[0]), "CI lo": np.exp(e[1]),
                     "CI hi": np.exp(e[2])})
    df = pd.DataFrame(rows)
    print("Effects on NT as multiplicative factors on the GM size (main: on vs off; interaction: half the difference "
          "of one factor's effect between the levels of the other); 95 % tree-bootstrap CI.\n")
    print(md(df, ["term", "effect (×)", "CI lo", "CI hi"]))
    rows = []
    for c in cells:
        t = an.test(c) if c != "sloan" else None
        s = an.summary(c)
        r = {"cell": c, "GM/BK NT": s["NT"], "GM/BK A": s["A"], "node-w.": s["node-w."]}
        if t:
            r.update({k2: t[k2] for k2 in ("eff NT", "lo", "hi", "p", "eff core", "eff wang200", "eff robotics",
                                            "eff small", "sum rule / sum ref", "crit1", "crit2", "crit3", "crit4")})
            r["vs F5 NT"] = an.test(c, "F5")["eff NT"]
        rows.append(r)
    cdf = pd.DataFrame(rows)
    cdf.to_csv("results/factorial_cells.tsv", sep="\t", index=False)
    print("\n### Cells\n")
    print(md(cdf, ["cell", "GM/BK A", "GM/BK NT", "eff NT", "lo", "hi", "eff core", "eff wang200", "eff robotics",
                   "eff small", "sum rule / sum ref", "vs F5 NT"],
             ["cell", "GM/BK A", "GM/BK NT", "vs sloan NT", "CI lo", "CI hi", "core", "wang200", "robotics", "n≤16",
              "Σ/Σsloan", "vs F5 NT"]))
