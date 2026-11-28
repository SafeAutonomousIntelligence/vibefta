#!/usr/bin/env python3
"""Conditional effects by feature stratum, leave-one-set-out transfer of conditional rules, hypotheses H1, H8,
H11, H12 (research/order_ablation_criteria.md). usage: conditional.py > results/conditional.md"""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import analyze as an
from analyze import A, BK, NT, S, f, md
from lib import H10, SETS, Boot, gm

# fixed strata (criteria file)
STRATA = {
    "shared_input_share": ("repeated-input share", [0, 0.05, 0.2, 0.5]),
    "submodule_inputs": ("sub-module inputs", [0]),
    "gates_atleast": ("k-of-n gates", [0, 1, 5]),
    "n": ("n", [16, 50, 200]),
    "sym_share": ("symmetric share", [0, 0.25, 0.5, 0.75]),
}
# H12 only (added before the conditional analysis was run): thresholds for the max parent count of an input
EXTRA = {"input_parents_max": ("max parents of an input", [2, 3, 5, 10, 20])}


def bins(col, edges):
    x = A[col].values
    lab = np.full(len(x), "", dtype=object)
    lo = None
    for e in edges:
        m = (x <= e) if lo is None else ((x > lo) & (x <= e))
        lab[m] = (f"≤ {e}" if lo is None else f"({lo}, {e}]") if not (lo is None and e == 0) else "0"
        lo = e
    lab[x > lo] = f"> {lo}"
    return lab


def stratum_table(rules):
    lr = {r: np.log(an.ensure(r) / S["sloan"]).values for r in rules}
    out = []
    for col, (name, edges) in STRATA.items():
        lab = bins(col, edges)
        cats = list(dict.fromkeys(lab[np.argsort(A[col].values, kind="stable")]))
        head = ["rule"] + [f"{c} ({int((NT & (lab == c)).sum())})" for c in cats]
        rows = []
        for r in rules:
            rows.append([r] + [float(np.exp(lr[r][NT & (lab == c)].mean())) if (NT & (lab == c)).sum() else np.nan
                               for c in cats])
        out.append((name, head, rows, cats, lab))
    return out


def conditions(feats):
    """All one-feature threshold conditions (feature, edge, direction) on the fixed bin edges."""
    cs = []
    for col, (name, edges) in feats.items():
        for e in edges:
            cs.append((col, e, "<="))
            cs.append((col, e, ">"))
    return cs


def cond_mask(c, idx=None):
    col, e, d = c
    x = A[col].values
    return x <= e if d == "<=" else x > e


def cond_rule_lr(rule, c, base="sloan"):
    """log size ratio of 'if c then rule else base' against sloan."""
    m = cond_mask(c)
    lr_rule = np.log(an.ensure(rule) / S["sloan"]).values
    lr_base = np.log(an.ensure(base) / S["sloan"]).values
    return np.where(m, lr_rule, lr_base)


def loso(rule, feats):
    """Leave one set out: condition chosen on the NT modules of two sets, applied to the third."""
    cs = conditions(feats)
    res = []
    for held in SETS:
        tr = NT & (A["set"] != held).values
        te = NT & (A["set"] == held).values
        best = min(cs, key=lambda c: cond_rule_lr(rule, c)[tr].mean())
        res.append((held, best, float(np.exp(cond_rule_lr(rule, best)[te].mean())),
                    int((te & cond_mask(best)).sum())))
    ok = all(r[2] <= 1.0 for r in res) and sum(r[2] < 1.0 for r in res) >= 2
    full = min(cs, key=lambda c: cond_rule_lr(rule, c)[NT].mean())
    return res, ok, full


def cname(c):
    return f"{c[0]} {c[2]} {c[1]}"


if __name__ == "__main__":
    main = pd.read_csv("results/main_effects.tsv", sep="\t")
    rules = list(main["rule"])
    print("## Conditional effects: GM size / sloan on NT modules per stratum (module count in brackets)\n")
    tabs = stratum_table(rules)
    cands = set()
    for name, head, rows, cats, lab in tabs:
        print(f"### {name}\n")
        print("| " + " | ".join(head) + " |\n|" + "|".join("---" for _ in head) + "|")
        for r in rows:
            print("| " + " | ".join([r[0]] + [f(x) for x in r[1:]]) + " |")
            for c, x in zip(cats, r[1:]):
                if np.isfinite(x) and x <= 0.98 and (NT & (lab == c)).sum() >= 15:
                    cands.add(r[0])
        print()
    # candidates whose unconditional rule is not accepted
    acc = set(main.loc[main["accept"], "rule"])
    cands = sorted(c for c in cands if c not in acc)
    print("## Leave-one-set-out transfer of conditional rules 'if condition then rule else sloan'\n")
    print("Candidates: a stratum ≥ 2 % better than sloan with ≥ 15 NT modules, rule not accepted unconditionally.\n")
    print("| rule | held out: condition chosen on the other two → GM vs sloan on held-out NT (NT modules where the "
          "condition holds) | transfers | condition on all three sets |")
    print("|---|---|---|---|")
    transfer = []
    allfeats = dict(STRATA, **EXTRA)
    for r in cands + ["force-span", "level", "topo", "dfs:child=gatesm,shared"]:
        if r not in S.columns:
            continue
        res, ok, full = loso(r, STRATA if r not in ("force-span",) else allfeats)
        print(f"| {r} | " + "; ".join(f"{h}: {cname(c)} → {x:.3f} ({k})" for h, c, x, k in res) +
              f" | {f(ok)} | {cname(full)} |")
        if ok:
            transfer.append((r, full))
    # acceptance test of transferring conditional rules (Holm family continues in final.py)
    rows = []
    for r, c in transfer:
        name = f"if {cname(c)} then {r} else sloan"
        col = "cond:" + name
        S[col] = np.where(cond_mask(c), an.ensure(r), S["sloan"])
        t = an.test(col)
        rows.append(t)
    if rows:
        df = pd.DataFrame(rows)
        df.to_csv("results/conditional_rules.tsv", sep="\t", index=False)
        print("\n" + md(df, ["rule", "eff NT", "lo", "hi", "p", "eff core", "eff wang200", "eff robotics", "eff small",
                             "sum rule / sum ref", "crit1", "crit2", "crit3", "crit4"]))

    # ---------------- hypotheses ----------------
    print("\n## Hypotheses\n")
    ro = A["readonce"].values
    bro = Boot(A.loc[ro, "tree"].values, B=20000)
    lr = np.log(S["dfs"] / S["sloan"]).values
    est, lo, hi, p = bro.stat(lr[ro])
    within = (S["dfs"][ro] <= 1.01 * BK[ro]).mean()
    rd = np.log(np.where(ro, S["dfs"], S["sloan"]) / S["sloan"])
    print(f"**H1** read-once modules of A: {ro.sum()}; GM dfs / sloan = {est:.4f} (CI {lo:.4f}–{hi:.4f}); dfs within "
          f"1 % of best known on {100 * within:.2f} %; GM dfs / BK = {gm(S['dfs'][ro] / BK[ro]):.4f}, sloan / BK = "
          f"{gm(S['sloan'][ro] / BK[ro]):.4f}. Rule 'read-once → dfs else sloan' vs sloan: A {np.exp(rd.mean()):.4f}, "
          + ", ".join(f"{s} {np.exp(rd[(A['set'] == s).values].mean()):.4f}" for s in SETS) +
          f"; Σ size / Σ sloan {np.where(ro, S['dfs'], S['sloan']).sum() / S['sloan'].sum():.4f}. "
          f"Supported: {f(hi <= 1.005 and within >= 0.99)}.\n")
    # H8
    k = (A["gates_atleast"] > 0).values
    nt_tr = A.loc[NT, "tree"].values
    bnt = an.BOOT
    for h in ["dfs", "topo", "dfs-shared-first", "force-span", "force"]:
        l = np.log(S[h] / S["sloan"]).values[NT]
        kk = k[NT]
        W = bnt.W
        rep_k = (W[:, kk] @ l[kk]) / W[:, kk].sum(1)
        rep_n = (W[:, ~kk] @ l[~kk]) / W[:, ~kk].sum(1)
        d = rep_k - rep_n
        print(f"**H8** {h} / sloan on NT: with k-of-n gates ({kk.sum()}) {np.exp(l[kk].mean()):.3f}, without "
              f"({(~kk).sum()}) {np.exp(l[~kk].mean()):.3f}; ratio of the two {np.exp(l[kk].mean() - l[~kk].mean()):.3f} "
              f"(CI {np.exp(np.percentile(d, 2.5)):.3f}–{np.exp(np.percentile(d, 97.5)):.3f})  ")
    print()
    for r in ["sloan:kofn=args", "sloan:kofn=cone", "dfs:kofn=args"]:
        l = np.log(S[r] / S["sloan" if r.startswith("sloan") else "dfs"]).values
        m = NT & k
        print(f"**H8** {r} vs its base on NT with k-of-n gates ({m.sum()}): {np.exp(l[m].mean()):.3f}  ")
    print()
    # H11
    small = (A["n"] <= 200).values
    Sb = A[["size_" + h for h in H10]].values
    best = Sb.min(1)
    li = H10.index("level")
    others = np.delete(Sb, li, axis=1).min(1)
    uniq = (Sb[:, li] * 1.01 < others) & small
    vb_wo = gm(others[small] / BK[small])
    vb_w = gm(best[small] / BK[small])
    big = NT & (A["n"] > 200).values
    bb = Boot(A.loc[big, "tree"].values, B=20000)
    est, lo, hi, p = bb.stat(np.log(S["level"] / S["sloan"]).values[big])
    print(f"**H11** n ≤ 200 ({small.sum()} modules of A): level uniquely best by > 1 % on {uniq.sum()} "
          f"({100 * uniq.mean() / small.mean():.2f} %); virtual best of ten with level {vb_w:.4f}, without {vb_wo:.4f} "
          f"(ratio {vb_wo / vb_w:.4f}). n > 200, NT ({big.sum()}): level / sloan {est:.3f} (CI {lo:.3f}–{hi:.3f}).\n")
    # H12
    x = A["input_parents_max"].values[NT]
    for a, b in [("sloan", "force-span"), ("level", "topo"), ("sloan", "topo"), ("level", "force-span")]:
        y = np.log(S[a] / S[b]).values[NT]
        rho = spearmanr(x, y).correlation
        codes, uniqt = pd.factorize(pd.Series(nt_tr))
        rng = np.random.default_rng(7)
        reps = []
        for _ in range(2000):
            dr = rng.integers(0, len(uniqt), len(uniqt))
            cnt = np.bincount(dr, minlength=len(uniqt))[codes]
            idx = np.repeat(np.arange(len(x)), cnt)
            reps.append(spearmanr(x[idx], y[idx]).correlation)
        lo, hi = np.percentile(reps, [2.5, 97.5])
        print(f"**H12** ρ(input_parents_max, log {a}/{b}) on NT = {rho:.3f} (tree bootstrap CI {lo:.3f}–{hi:.3f}, "
              f"2,000 replicates)  ")
    res, ok, full = loso("force-span", {"input_parents_max": EXTRA["input_parents_max"]})
    print("\n**H12 rule** 'input_parents_max ≥ t → force-span else sloan', leave one set out: " +
          "; ".join(f"{h}: {cname(c)} → {x:.3f} ({k})" for h, c, x, k in res) + f"; transfers: {f(ok)}; "
          f"condition on all three: {cname(full)}.")
