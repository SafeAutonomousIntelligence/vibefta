#!/usr/bin/env python3
"""Acceptance over the whole Holm family (main effects, factorial cells, conditional rules, portfolios).
usage: final.py > results/acceptance.md   (after analyze.py main, factorial.py analyze, conditional.py)"""
import itertools

import numpy as np
import pandas as pd

import analyze as an
from analyze import A, S, NT, f, md
from conditional import cond_mask
from lib import holm

POOL = ["sloan", "sloan:fit=50", "sloan:fit=50:w2=8", "sloan:fit=50:fstarts=base+4dfs", "force-span", "topo",
        "dfs:child=gatesm,shared"]


def cfgs(p):
    return [l.strip() for l in open(p) if l.strip() and not l.startswith("#")]


if __name__ == "__main__":
    family = []
    for c in cfgs("configs/main.txt") + cfgs("configs/factorial.txt") + cfgs("configs/factorial_x.txt"):
        if c != "sloan" and c not in family:
            family.append(c)
    # conditional rules that transferred (conditional.py)
    for name, c, r in [("if submodule_inputs > 0 then sloan:w1=1:w2=8 else sloan", ("submodule_inputs", 0, ">"),
                        "sloan:w1=1:w2=8"),
                       ("if sym_share <= 0.5 then sloan:fit=1 else sloan", ("sym_share", 0.5, "<="), "sloan:fit=1")]:
        S["cond:" + name] = np.where(cond_mask(c), S[r], S["sloan"])
        family.append("cond:" + name)
    ports = []
    for k in (2, 3):
        for sub in itertools.combinations(POOL, k):
            col = "min(" + "|".join(sub) + ")"
            ports.append(col)
            family.append(col)
    rows = []
    for c in family:
        t = an.test(c)
        s = an.summary(c)
        t["GM/BK A"], t["GM/BK NT"], t["node-w."] = s["A"], s["NT"], s["node-w."]
        t["builds"] = c.count("|") + 1 if c.startswith("min(") else 1
        if c.startswith("min("):
            g = an.test(c, "F5")
            t["vs F5 NT"], t["F5 lo"], t["F5 hi"], t["p F5"] = g["eff NT"], g["lo"], g["hi"], g["p"]
            t["F5 crit"] = g["crit1"] and g["crit2"] and g["crit3"] and g["crit4"]
            t["F5 sets"] = max(g["eff core"], g["eff wang200"], g["eff robotics"])
        else:
            t["vs F5 NT"] = an.test(c, "F5")["eff NT"]
        rows.append(t)
    df = pd.DataFrame(rows)
    # one Holm family over all tests against sloan and, for the portfolios, against F5
    pv = list(df["p"])
    pidx = df.index[df["builds"] > 1]
    pv += list(df.loc[pidx, "p F5"])
    adj = holm(pv)
    df["p Holm"] = adj[: len(df)]
    df["p Holm F5"] = np.nan
    df.loc[pidx, "p Holm F5"] = adj[len(df):]
    ok = df["crit1"] & (df["p Holm"] < 0.05) & df["crit2"] & df["crit3"] & df["crit4"]
    port = df["builds"] > 1
    okf5 = df["F5 crit"].fillna(False).astype(bool) & (df["p Holm F5"] < 0.05)
    df["accept"] = ok & (~port | okf5)
    df.to_csv("results/acceptance.tsv", sep="\t", index=False)
    print(f"## Acceptance over the whole Holm family (m = {len(pv)} tests: {len(df)} rules against sloan, "
          f"{len(pidx)} portfolios also against F5)\n")
    cols = ["rule", "builds", "GM/BK A", "GM/BK NT", "node-w.", "eff NT", "lo", "hi", "p Holm", "eff core",
            "eff wang200", "eff robotics", "eff small", "sum rule / sum ref", "vs F5 NT", "p Holm F5", "accept"]
    head = ["rule", "builds", "GM/BK A", "GM/BK NT", "node-w.", "vs sloan NT", "CI lo", "CI hi", "p Holm", "core",
            "wang200", "robotics", "n≤16 (opt)", "Σ/Σsloan", "vs F5 NT", "p Holm F5", "accept"]
    print("### Accepted\n")
    print(md(df[df["accept"]].sort_values("eff NT"), cols, head))
    print("\n### Not accepted, single-order rules that pass criterion 1 but fail another, or within 1 % of it\n")
    near = df[~df["accept"] & (df["builds"] == 1) & (df["eff NT"] < 1.0)].sort_values("eff NT")
    print(md(near, cols, head))
    print("\n### Portfolios (keep the smallest of k builds), all\n")
    print(md(df[port].sort_values("eff NT"), cols + ["F5 sets"], head + ["worst set vs F5"]))
