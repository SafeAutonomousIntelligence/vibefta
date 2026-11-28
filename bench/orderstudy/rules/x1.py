#!/usr/bin/env python3
"""Combined rule X1 = Refine(D4) on development data (criteria addendum). usage: x1.py > results/x1.md"""
import numpy as np
import pandas as pd

import analyze as an
from analyze import A, BK, NT, P, S, md
from frozen import CLS
from lib import SETS, gm, holm

X1, D4, K2 = "b5b.rsloan-span6:fit=50", "b5b.rsloan-span6", "sloan:fit=50:w2=8"

if __name__ == "__main__":
    rows = []
    for name, c in [("sloan", "sloan"), ("D4 rsloan-span6", D4), ("K2", K2), ("X1 = Refine(D4)", X1)]:
        s = an.ensure(c)
        r = s / BK
        d = {"rule": name, "A": gm(r), "NT": gm(r[NT])}
        for st in SETS:
            d[st + " NT"] = gm(r[NT & (A["set"] == st).values])
        for lo, hi, lab in CLS:
            d[lab] = gm(r[NT & (A["n"] >= lo).values & (A["n"] <= hi).values])
        d["node-w."] = s.sum() / BK.sum()
        d["peak/sloan NT"] = float(np.exp(np.nanmean(np.log(P[c] / P["sloan"]).values[NT])))
        d["Σpeak/Σpeak sloan"] = float(np.nansum(P[c]) / np.nansum(P["sloan"]))
        rows.append(d)
    print("## X1 on development A / NT (GM size / best known; n ≤ 16 against the exact optimum)\n")
    print(md(pd.DataFrame(rows), ["rule", "A", "NT", "core NT", "wang200 NT", "robotics NT"] + [c[2] for c in CLS] +
             ["node-w.", "peak/sloan NT", "Σpeak/Σpeak sloan"]))
    acc = pd.read_csv("results/acceptance.tsv", sep="\t")
    tests = []
    for ref in ["sloan", D4, K2]:
        t = an.test(X1, ref)
        t["ref"] = {D4: "D4", K2: "K2"}.get(ref, ref)
        tests.append(t)
    pv = list(acc["p"]) + list(acc["p F5"].dropna()) + [tests[0]["p"]]
    ph = holm(pv)[-1]
    df = pd.DataFrame(tests)
    df["p Holm"] = [ph, np.nan, np.nan]
    print(f"\n## Tests (Holm family m = {len(pv)}; X1 against sloan gates, against D4 and K2 reported)\n")
    print(md(df, ["ref", "eff NT", "lo", "hi", "p", "p Holm", "eff A", "eff core", "eff wang200", "eff robotics",
                  "eff small", "sum rule / sum ref", "peak NT", "crit1", "crit2", "crit3", "crit4"],
             ["X1 against", "GM ratio NT", "CI lo", "CI hi", "p", "p Holm", "A", "core", "wang200", "robotics",
              "n≤16 (opt)", "Σ/Σref", "peak NT", "crit1", "crit2", "crit3", "crit4"]))
    t = tests[0]
    ok = t["crit1"] and ph < 0.05 and t["crit2"] and t["crit3"] and t["crit4"]
    print(f"\nX1 accepted against sloan: {'yes' if ok else 'no'}. Capped builds: X1 {int(an.C[X1].sum())}, "
          f"D4 {int(an.C[D4].sum())}.")
