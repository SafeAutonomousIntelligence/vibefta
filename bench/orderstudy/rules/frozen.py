#!/usr/bin/env python3
"""Tables of the frozen rules (research/order_ablation.md): GM ratio to best known by set and size class, node-weighted,
peaks. usage: frozen.py > results/frozen.md"""
import numpy as np
import pandas as pd

import analyze as an
from analyze import A, BK, NT, P, S, md
from lib import SETS, gm

FROZEN = [
    ("sloan (F0, reference)", "sloan"),
    ("F5 (reference: smallest of force-span, sloan, topo)", "F5"),
    ("K1 sloan + FORCE span refinement", "sloan:fit=50"),
    ("K2 K1 with Sloan weights W1 = 1, W2 = 8", "sloan:fit=50:w2=8"),
    ("K3 sub-module inputs → Sloan W2 = 8, else sloan", "cond:sub"),
    ("K4 smallest of K2, force-span, topo", "min(sloan:fit=50:w2=8|force-span|topo)"),
    ("K5 read-once → dfs, else K2 (cost rule)", "cond:ro"),
    ("virtual best of the ten dataset orders", "VB10"),
]
S["cond:sub"] = np.where((A["submodule_inputs"] > 0).values, S["sloan:w1=1:w2=8"], S["sloan"])
# read-once AND/OR module: no input or gate with more than one parent occurrence, no k-of-n or XOR gate
RO = (A["readonce"] & (A["shared_gate_share"] == 0) & (A["gates_atleast"] == 0) & (A["gates_xor"] == 0)).values
S["cond:ro"] = np.where(RO, S["dfs"], S["sloan:fit=50:w2=8"])
P["cond:ro"] = np.where(RO, P["dfs"], P["sloan:fit=50:w2=8"])
CLS = [(4, 16, "4–16 (opt)"), (17, 50, "17–50"), (51, 200, "51–200"), (201, 10**9, "> 200")]

if __name__ == "__main__":
    rows = []
    for name, c in FROZEN:
        s = an.ensure(c)
        r = s / BK
        d = {"rule": name, "A": gm(r), "NT": gm(r[NT])}
        for st in SETS:
            d[st + " NT"] = gm(r[NT & (A["set"] == st).values])
        for lo, hi, lab in CLS:
            msk = NT & (A["n"] >= lo).values & (A["n"] <= hi).values
            d[lab] = gm(r[msk])
        d["node-w."] = s.sum() / BK.sum()
        if c in P.columns:
            d["peak/sloan NT"] = float(np.exp(np.nanmean(np.log(P[c] / P["sloan"]).values[NT])))
            d["Σpeak/Σpeak sloan"] = float(np.nansum(P[c]) / np.nansum(P["sloan"]))
        rows.append(d)
    df = pd.DataFrame(rows)
    cols = ["rule", "A", "NT", "core NT", "wang200 NT", "robotics NT"] + [c[2] for c in CLS] + \
        ["node-w.", "peak/sloan NT", "Σpeak/Σpeak sloan"]
    print("GM size / best known (n ≤ 16: exact optimum); NT size classes; node-weighted = Σ size / Σ best known over A; "
          "peaks of single builds (portfolio peaks not defined).\n")
    print(md(df, cols))
    cnt = ["modules", len(A), int(NT.sum())] + [int((NT & (A["set"] == s).values).sum()) for s in SETS] + \
        [int((NT & (A["n"] >= lo).values & (A["n"] <= hi).values).sum()) for lo, hi, _ in CLS]
    t = an.test("cond:ro", "sloan:fit=50:w2=8")
    print(f"\nK5 against K2: NT {t['eff NT']:.4f}, A {t['eff A']:.4f}, Σ {t['sum rule / sum ref']:.4f}; "
          f"read-once AND/OR modules {RO.sum()}, dfs = n + 1 nodes on {(S['dfs'][RO] == A['n'][RO] + 1).sum()}")
    print("\nModules: " + ", ".join(f"{h} {v}" for h, v in zip(["A", "NT", "core", "wang200", "robotics"] +
                                                                  [c[2] for c in CLS], cnt[1:])))
