"""Statistics of candidate orders against sloan, as fixed in research/order_discovery_criteria.md.

usage: evalcand.py PREFIX [PREFIX ...] [--pop nt|a|tsv:FILE] [--nt] [--holm K] [--only label,...]
Reads ordereval outputs data/<PREFIX>.<shard>.jsonl ('order:<label>' entries = candidates). Best known per module =
min over nt_good (heuristics, sifts, exact) and every order in the given outputs. A capped build = 4,000,000 nodes.
Prints one line per candidate (and per candidate pair with sloan, compared with F3)."""
import os
import sys

import numpy as np

import good as GD

CAP = 4_000_000
SETS = ["core", "wang200", "robotics"]
B = 10_000


def gm(x):
    x = np.asarray(x, float)
    return float(np.exp(np.log(x).mean()))


def boot(logr, groups, rng, B=B):
    """cluster bootstrap over groups: GM of exp(logr) per resample."""
    ug, inv = np.unique(groups, return_inverse=True)
    G = len(ug)
    s = np.bincount(inv, weights=logr, minlength=G)
    c = np.bincount(inv, minlength=G).astype(float)
    idx = rng.integers(0, G, size=(B, G))
    return np.exp(s[idx].sum(1) / c[idx].sum(1))


def load(prefixes, pop):
    meta = GD.nt_keys() if pop == "nt" else None
    if pop.startswith("tsv:"):  # held-out: a tsv with columns key, set, tree, n
        import csv
        meta = {r["key"]: r for r in csv.DictReader(open(pop[4:]), delimiter="\t")}
    elif meta is None:
        import common as C
        df = C.load_table()
        meta = {k: {"set": r["set"], "tree": r["tree"], "n": r["n"]} for k, r in df.iterrows()}
    good = GD.load_eval("nt_good")
    size = {}  # key -> label -> size
    for p in prefixes:
        for k, e in GD.load_eval(p).items():
            if "orders" not in e:
                continue
            d = size.setdefault(k, {})
            for lab, o in e["orders"].items():
                d[lab] = o.get("size", CAP)
    best = {}
    for k, d in size.items():
        b = min(d.values())
        if k in good:
            b = min(b, min(s for s, _ in GD.summarize(good[k], _Dummy())[0].values()))
        best[k] = b
    return meta, size, best


class _Dummy:
    horders = {}


def f3(d, span):
    """F3: smaller of sloan and the min-cone-span heuristic order (span from derived metrics)."""
    return min(d["sloan"], d[span]) if span else d["sloan"]


def main():
    args = sys.argv[1:]
    pop = "nt"
    holm = None
    only = None
    pref = []
    nt_only = False
    i = 0
    while i < len(args):
        if args[i] == "--nt":
            nt_only = True; i += 1
        elif args[i] == "--pop":
            pop = args[i + 1]; i += 2
        elif args[i] == "--holm":
            holm = int(args[i + 1]); i += 2
        elif args[i] == "--only":
            only = args[i + 1].split(","); i += 2
        else:
            pref.append(args[i]); i += 1
    meta, size, best = load(pref, pop)
    keys = [k for k in size if k in meta and "sloan" in size[k]]
    if nt_only:  # modules where the ten heuristic orders all finished and differ by more than 1 %
        keys = [k for k in keys if all(h in size[k] and size[k][h] < CAP for h in GD.HEUR)
                and max(size[k][h] for h in GD.HEUR) > 1.01 * min(size[k][h] for h in GD.HEUR)]
    # 'order:good' is the best known order itself (oracle reference), not a candidate
    labs = sorted({l for k in keys for l in size[k] if l.startswith("order:") and l != "order:good"})
    if only:
        labs = [l for l in labs if l[6:] in only]
    spanbest = minspan_order(keys)
    sets = np.array([meta[k]["set"] for k in keys])
    trees = np.array([meta[k]["tree"] for k in keys])
    ns = np.array([int(meta[k]["n"]) for k in keys])
    sl = np.array([size[k]["sloan"] for k in keys], float)
    bk = np.array([best[k] for k in keys], float)
    f3v = np.array([f3(size[k], spanbest.get(k)) for k in keys], float)
    rng = np.random.default_rng(20261119)
    print(f"population {pop}: {len(keys)} modules; sloan GM/best {gm(sl / bk):.4f}, node-w {sl.sum() / bk.sum():.3f};"
          f" F3 GM/best {gm(f3v / bk):.4f}")
    rows = []
    for lab in labs:
        c = np.array([size[k].get(lab, np.nan) for k in keys], float)
        ok = np.isfinite(c)
        if not ok.all():
            print(f"  {lab}: missing in {np.sum(~ok)} modules; skipped")
            continue
        r = np.log(c / sl)
        bs = boot(r, trees, rng)
        p = (1 + np.sum(bs >= 1)) / (B + 1)
        lo, hi = np.percentile(bs, [2.5, 97.5])
        per = {s: gm(np.exp(r[sets == s])) for s in SETS}
        small = ns <= 16
        pair = np.minimum(c, sl)
        rp = np.log(pair / f3v)
        bp = boot(rp, trees, rng)
        pp = (1 + np.sum(bp >= 1)) / (B + 1)
        perp = {s: gm(np.exp(rp[sets == s])) for s in SETS}
        rows.append(dict(lab=lab[6:], d=gm(np.exp(r)), lo=lo, hi=hi, p=p, per=per, gmbest=gm(c / bk),
                         small=gm(c[small] / bk[small]), smsl=gm(sl[small] / bk[small]),
                         nw=c.sum() / bk.sum(), nwsl=sl.sum() / bk.sum(), capped=int(np.sum(c >= CAP)),
                         dp=gm(np.exp(rp)), plo=np.percentile(bp, 2.5), phi=np.percentile(bp, 97.5), pp=pp,
                         perp=perp, nwp=pair.sum() / bk.sum(), nwf3=f3v.sum() / bk.sum()))
    K = holm or len(rows)
    for key in ("p", "pp"):
        order = sorted(range(len(rows)), key=lambda j: rows[j][key])
        run = 0.0
        for rank, j in enumerate(order):
            adj = min(1.0, rows[j][key] * (K - rank))
            run = max(run, adj)
            rows[j][key + "_holm"] = run
    for x in rows:
        acc = (x["d"] <= 0.99 and x["p_holm"] < 0.05 and all(v <= 1.005 for v in x["per"].values())
               and x["nw"] <= x["nwsl"])
        print(f"{x['lab']:24s} vs sloan {x['d']:.4f} [{x['lo']:.4f},{x['hi']:.4f}] pHolm {x['p_holm']:.4f} | "
              + " ".join(f"{s[:4]} {v:.3f}" for s, v in x["per"].items())
              + f" | /best {x['gmbest']:.3f} n<=16 {x['small']:.3f} (sloan {x['smsl']:.3f}) | node-w {x['nw']:.2f}"
              f" (sloan {x['nwsl']:.2f}) capped {x['capped']} | {'ACCEPT' if acc else 'reject'}")
        print(f"{'':24s} pair vs F3 {x['dp']:.4f} [{x['plo']:.4f},{x['phi']:.4f}] pHolm {x['pp_holm']:.4f} | "
              + " ".join(f"{s[:4]} {v:.3f}" for s, v in x["perp"].items())
              + f" | node-w {x['nwp']:.2f} (F3 {x['nwf3']:.2f})")


def minspan_order(keys):
    """per module: the heuristic order with the smallest total cone span (F3's second candidate), from the
    derived metrics of the order-study analysis."""
    import gzip, json
    out = {}
    p = os.path.join(GD.DATA, "derived.jsonl.gz")
    want = set(keys)
    with gzip.open(p, "rt") as f:
        for l in f:
            d = json.loads(l)
            if d["key"] in want:
                ms = {h: v["cone_span"] for h, v in d["metrics"].items()}
                # analyze.py _min_metric: smallest cone span, ties -> sloan, then the order of GD.HEUR
                out[d["key"]] = min(GD.HEUR, key=lambda h: (ms[h], 0 if h == "sloan" else 1 + GD.HEUR.index(h)))
    return out


if __name__ == "__main__":
    main()
