#!/usr/bin/env python3
"""Held-out check of the frozen rules, run once (research/order_heldout_criteria.md).
usage: heldout.py > results/heldout.md   (after heldout_prep.py and WORK=work_heldout run.sh configs/heldout.txt)"""
import numpy as np
import pandas as pd

import analyze as dev  # development tables (for the development column)
from lib import H10, Boot, gm, holm, load_results

RULES = [  # id, held-out/development column
    ("K1", "sloan:fit=50"), ("K2", "sloan:fit=50:w2=8"), ("K3", "K3"), ("K4", "K4"), ("K5", "K5"),
    ("X1", "b5b.rsloan-span6:fit=50"), ("D1", "b5b.rev-sloan"), ("D2", "b5b.rev-sloan-swap"),
    ("D3", "b5b.rsloan-span2"), ("D4", "b5b.rsloan-span6"), ("D5", "b5b.sloan-span6"), ("D6", "b5b.dcsh-wes4")]
CLS = [(4, 16, "4–16 (opt)"), (17, 50, "17–50"), (51, 200, "51–200"), (201, 10**9, "> 200")]


def add_derived(A, S, P, readonce):
    S["K3"] = np.where((A["submodule_inputs"] > 0).values, S["sloan:w2=8" if "sloan:w2=8" in S else "sloan:w1=1:w2=8"],
                       S["sloan"])
    S["K4"] = S[["sloan:fit=50:w2=8", "force-span", "topo"]].min(axis=1)
    # K5: the canonical depth-first order (generator `dfs`); on development it equals the dataset's dfs on every
    # module, on the held-out data (dumped with current main) the dataset's global dfs differs on 243 of 775
    S["K5"] = np.where(readonce, S["dfs_canon"], S["sloan:fit=50:w2=8"])
    P["K5"] = np.where(readonce, P["dfs_canon"], P["sloan:fit=50:w2=8"])
    S["F5"] = S[["force-span", "sloan", "topo"]].min(axis=1)


def readonce_of(A):
    return ((A["shared_input_share"] == 0) & (A["shared_gate_share"] == 0) & (A["gates_atleast"] == 0) &
            (A["gates_xor"] == 0)).values


def f3(x):
    return "–" if x is None or not np.isfinite(x) else f"{x:.3f}"


if __name__ == "__main__":
    # ---- development column ----
    Sd, Pd, Ad = dev.S, dev.P, dev.A
    Sd["sloan:w2=8"] = Sd["sloan:w1=1:w2=8"]
    Sd["dfs_canon"], Pd["dfs_canon"] = Sd["dfs"], Pd["dfs"]  # identical orders on development (validation)
    add_derived(Ad, Sd, Pd, readonce_of(Ad))
    devr = {rid: dev.test(col)["eff NT"] for rid, col in RULES}
    devr["K4 vs F5"] = dev.test("K4", "F5")["eff NT"]
    devA = {rid: float(np.exp(np.log(Sd[col] / Sd["sloan"]).mean())) for rid, col in RULES}

    # ---- held-out ----
    A = pd.read_csv("data/heldout/A.tsv.gz", sep="\t", index_col=0)
    S, P, C = load_results("work_heldout")
    S, P, C = S.reindex(A.index), P.reindex(A.index), C.reindex(A.index)
    S["dfs_canon"], P["dfs_canon"] = S["dfs"], P["dfs"]  # generator's canonical depth-first order
    print("## Evaluator check (orders of the held-out dataset rebuilt here)\n")
    for h in ["sloan", "force-span", "topo", "dfs"]:
        eq_s = (S["ds:" + h] == A["size_" + h]).sum()
        eq_p = (P["ds:" + h] == A["peak_" + h]).sum()
        print(f"- {h}: size equal on {eq_s} of {len(A)}, peak equal on {eq_p}")
        S[h] = A["size_" + h]
        P[h] = A["peak_" + h]
    ro = readonce_of(A)
    add_derived(A, S, P, ro)
    BK = np.fmin(A["best_known"], S.min(axis=1))
    NT = A["NT"].values
    boot = Boot(A.loc[NT, "tree"].values)
    rows, pv = [], []
    for rid, col in RULES + [("K4 vs F5", "K4")]:
        ref = "F5" if rid == "K4 vs F5" else "sloan"
        lr = np.log(S[col] / S[ref]).values
        est, lo, hi, p = boot.stat(lr[NT])
        r = {"rule": rid, "spec": col if rid != "K4 vs F5" else "K4 against F5", "dev NT": devr[rid],
             "held NT": est, "lo": lo, "hi": hi, "p": p, "held A": float(np.exp(lr.mean())),
             "dev A": devA.get(rid, np.nan)}
        r["bound"] = float(np.sqrt(r["dev NT"])) if r["dev NT"] < 1 else np.nan
        rows.append(r)
        pv.append(p)
    df = pd.DataFrame(rows)
    df["p Holm"] = holm(pv)

    def verdict(r):
        if r["held NT"] >= 1:
            return "failed"
        if r["hi"] < 1 and r["p Holm"] < 0.05 and np.isfinite(r["bound"]) and r["held NT"] <= r["bound"]:
            return "confirmed"
        return "weakened"
    df["verdict"] = df.apply(verdict, axis=1)
    df.to_csv("results/heldout.tsv", sep="\t", index=False)
    print(f"\n## Main table: GM size / sloan on NT (held-out NT_h = {int(NT.sum())} modules in "
          f"{len(set(A.loc[NT, 'tree']))} primary trees; development NT = 473), Holm over {len(pv)} tests\n")
    print("| rule | spec | dev NT | held-out NT (95 % CI) | bound (half the dev gain) | p Holm | verdict | dev A | held-out A |")
    print("|---|---|---|---|---|---|---|---|---|")
    for _, r in df.iterrows():
        print(f"| {r['rule']} | `{r['spec']}` | {f3(r['dev NT'])} | {f3(r['held NT'])} ({f3(r['lo'])}–{f3(r['hi'])}) | "
              f"{f3(r['bound'])} | {r['p Holm']:.4f} | **{r['verdict']}** | {f3(r['dev A'])} | {f3(r['held A'])} |")

    # ---- reported, no verdict ----
    rows = []
    for rid, col in [("sloan", "sloan"), ("F5", "F5")] + RULES:
        s = S[col]
        r = s / BK
        d = {"rule": rid, "A": gm(r), "NT": gm(r[NT])}
        for lo, hi, lab in CLS:
            msk = NT & (A["n"] >= lo).values & (A["n"] <= hi).values
            d[lab] = gm(r[msk]) if msk.sum() else np.nan
        d["node-w."] = s.sum() / BK.sum()
        if col in P.columns and rid not in ("K3", "K4", "F5"):
            d["peak NT"] = float(np.exp(np.nanmean(np.log(P[col] / P["sloan"]).values[NT])))
            d["Σpeak"] = float(np.nansum(P[col]) / np.nansum(P["sloan"]))
        else:
            d["peak NT"] = d["Σpeak"] = np.nan
        d["capped"] = int(C[col].sum()) if col in C.columns else 0
        rows.append(d)
    t = pd.DataFrame(rows)
    cnt = [int((NT & (A["n"] >= lo).values & (A["n"] <= hi).values).sum()) for lo, hi, _ in CLS]
    print("\n## GM size / best known on held-out (n ≤ 16: exact optimum), NT size classes "
          f"({', '.join(f'{c[2]}: {k}' for c, k in zip(CLS, cnt))} modules), node-weighted Σ size / Σ BK over A_h, "
          "peaks against sloan (NT GM, Σ over A_h; single builds)\n")
    cols = ["rule", "A", "NT"] + [c[2] for c in CLS] + ["node-w.", "peak NT", "Σpeak", "capped"]
    print("| " + " | ".join(cols) + " |\n|" + "|".join("---" for _ in cols) + "|")
    for _, r in t.iterrows():
        print("| " + " | ".join([r["rule"]] + [f3(r[c]) if c != "capped" else str(r[c]) for c in cols[1:]]) + " |")
    # K5 checks
    k5 = np.log(S["K5"] / S["sloan:fit=50:w2=8"]).values
    print(f"\nK5 against K2: A_h {np.exp(k5.mean()):.4f}, NT_h {np.exp(k5[NT].mean()):.4f}; read-once AND/OR modules "
          f"{ro.sum()} of {len(A)}, canonical dfs = n + 1 nodes on {(S['dfs_canon'][ro] == A['n'][ro] + 1).sum()} (the "
          f"dataset's global dfs on {(S['dfs'][ro] == A['n'][ro] + 1).sum()}); canonical dfs differs from the dataset's "
          f"dfs on {(S['dfs_canon'] != S['dfs']).sum()} modules in size.")
    print("\n## Descriptive pairwise comparisons (no verdict, not in the Holm family), GM on NT_h with 95 % CI; "
          "development NT in brackets\n")
    for a, b in [("X1", "D4"), ("X1", "K2"), ("X1", "F5"), ("D4", "F5"), ("X1", "K4"), ("K2", "K1")]:
        ca, cb = dict(RULES + [("F5", "F5")])[a], dict(RULES + [("F5", "F5")])[b]
        est, lo, hi, p = boot.stat(np.log(S[ca] / S[cb]).values[NT])
        dv = dev.test(ca, cb)["eff NT"]
        print(f"- {a} / {b}: {est:.3f} ({lo:.3f}–{hi:.3f}) [dev {dv:.3f}]")
    print(f"\nBest known improved by this run's orders on {(S.min(axis=1) < A['best_known']).sum()} of {len(A)} modules.")
