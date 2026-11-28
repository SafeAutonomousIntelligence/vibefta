#!/usr/bin/env python3
"""Ablation statistics (research/order_ablation_criteria.md). Imported by the step scripts; also prints the
main-effects table: python3 analyze.py main > results/main.md"""
import sys

import numpy as np
import pandas as pd

from lib import H10, SETS, Boot, best_known, gm, holm, load_results, load_table

A = load_table()
S, P, C = load_results()
S = S.reindex(A.index)
P = P.reindex(A.index)
C = C.reindex(A.index)
for h in H10:  # dataset orders under their own names
    S[h] = A["size_" + h]
    P[h] = A["peak_" + h]
# baselines F3 (smaller of sloan and the min-cone-span order of the ten) and F5 (smallest of force-span, sloan, topo)
span = A[["cone_span_" + h for h in H10]].values
argmin = span.argmin(axis=1)  # ties: first in H10 order, as VibeFTA's min-span
S["F2:minspan"] = [A["size_" + H10[j]].iloc[i] for i, j in enumerate(argmin)]
S["F3"] = np.minimum(S["sloan"], S["F2:minspan"])
S["F5"] = S[["force-span", "sloan", "topo"]].min(axis=1)
S["VB10"] = S[H10].sum(axis=1) * 0 + A[["size_" + h for h in H10]].min(axis=1)
BK = best_known(A, S)
NT = A["NT"].values
BOOT = Boot(A.loc[NT, "tree"].values)


def ensure(col):
    """A portfolio column 'min(a|b|c)' computed on demand."""
    if col not in S.columns and col.startswith("min(") and col.endswith(")"):
        parts = col[4:-1].split("|")
        S[col] = S[parts].min(axis=1)
    return S[col]


def summary(col):
    """GM ratio to BK on A, NT, per set (NT), small NT; node-weighted; capped builds."""
    s = ensure(col)
    r = s / BK
    out = {"A": gm(r), "NT": gm(r[NT])}
    for st in SETS:
        m = NT & (A["set"] == st).values
        out[st] = gm(r[m])
    m = NT & A["small"].values
    out["small NT (opt)"] = gm(r[m])
    out["node-w."] = s.sum() / BK.sum()
    out["capped"] = int(C[col].sum()) if col in C.columns else 0
    return out


def test(col, ref="sloan", boot=None):
    """Paired test of `col` against `ref` (criteria 1-4)."""
    s, rf = ensure(col), ensure(ref)
    lr = np.log(s / rf).values
    est, lo, hi, p = (boot or BOOT).stat(lr[NT])
    out = {"rule": col, "ref": ref, "eff NT": est, "lo": lo, "hi": hi, "p": p, "eff A": float(np.exp(lr.mean()))}
    for st in SETS:
        m = NT & (A["set"] == st).values
        out["eff " + st] = float(np.exp(lr[m].mean()))
    m = NT & A["small"].values
    out["eff small"] = float(np.exp(lr[m].mean()))
    out["sum rule / sum ref"] = s.sum() / rf.sum()
    if col in P.columns and ref in P.columns:
        pk = np.log(P[col] / P[ref]).values
        out["peak NT"] = float(np.exp(np.nanmean(pk[NT])))
    out["crit1"] = est <= 0.99 and hi < 1.0
    out["crit2"] = all(out["eff " + st] <= 1.005 for st in SETS)
    out["crit3"] = out["eff small"] <= 1.005
    out["crit4"] = out["sum rule / sum ref"] <= 1.0
    return out


def finish(rows):
    """Adds Holm-adjusted p and the acceptance verdict."""
    df = pd.DataFrame(rows)
    df["p Holm"] = holm(df["p"].values)
    df["accept"] = df["crit1"] & (df["p Holm"] < 0.05) & df["crit2"] & df["crit3"] & df["crit4"]
    return df


def f(x, d=3):
    if isinstance(x, (bool, np.bool_)):
        return "yes" if x else "no"
    if isinstance(x, (float, np.floating)):
        if not np.isfinite(x):
            return "–"
        if abs(x) >= 1000:
            return f"{x:.0f}"
        return f"{x:.{d}f}"
    return str(x)


def md(df, cols, head=None):
    head = head or cols
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(f(r[c]) for c in cols) + " |")
    return "\n".join(out)


def configs(path):
    return [l.strip() for l in open(path) if l.strip() and not l.startswith("#")]


def main_table(cfgs):
    rows = []
    for c in cfgs:
        if c == "sloan":
            continue
        t = test(c)
        t.update({k: v for k, v in summary(c).items() if k in ("A", "NT", "node-w.", "capped", "small NT (opt)")})
        if c.startswith("dfs") or c.startswith("bfs"):
            t["vs dfs NT"] = test(c, "dfs")["eff NT"]
        else:
            t["vs dfs NT"] = np.nan
        rows.append(t)
    return finish(rows)


if __name__ == "__main__":
    if sys.argv[1] == "main":
        cfgs = configs("configs/main.txt")
        print("## Baselines (GM ratio to best known; NT per set; node-weighted = sum size / sum BK over A)\n")
        rows = []
        for c in ["sloan", "dfs", "force-span", "topo", "level", "F3", "F5", "VB10"]:
            d = summary(c)
            d["rule"] = c
            rows.append(d)
        b = pd.DataFrame(rows)
        print(md(b, ["rule", "A", "NT", "core", "wang200", "robotics", "small NT (opt)", "node-w.", "capped"]))
        df = main_table(cfgs)
        df.to_csv("results/main_effects.tsv", sep="\t", index=False)
        print(f"\n## Main effects against sloan (Holm family so far m = {len(df)})\n")
        print(md(df, ["rule", "A", "NT", "eff NT", "lo", "hi", "p Holm", "eff core", "eff wang200", "eff robotics",
                      "eff small", "sum rule / sum ref", "peak NT", "capped", "vs dfs NT", "accept"],
                 ["rule", "GM/BK A", "GM/BK NT", "vs sloan NT", "CI lo", "CI hi", "p Holm", "core", "wang200",
                  "robotics", "n≤16 (opt)", "Σ/Σsloan", "peak vs sloan", "capped", "vs dfs NT", "accept"]))
