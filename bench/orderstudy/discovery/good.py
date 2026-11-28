"""Good orders of the development NT modules: best known order per module (exact for n <= 20 where finished,
otherwise the best of sifting to convergence from every heuristic order and two random starts), and the set of
near-optimal orders (within 1 % of best known) found by any of these runs."""
import csv
import glob
import gzip
import json
import os

import records as R

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
HEUR = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "topo"]


def nt_keys():
    return {r["key"]: r for r in csv.DictReader(open(os.path.join(DATA, "nt_keys.tsv")), delimiter="\t")}


def load_eval(prefix):
    ev = {}
    for p in sorted(glob.glob(os.path.join(DATA, prefix + ".[0-9]*.jsonl"))):
        for l in open(p):
            if l.strip():
                e = json.loads(l)
                ev[e["key"]] = e
    return ev


def summarize(e, m):
    """cand: label -> (size, perm or None) for every finished order of the module; best size; exact status."""
    cand = {}
    for lab, o in e["orders"].items():
        if "size" in o:
            cand[lab] = (o["size"], m.horders.get(lab))
    for lab, s in (e.get("sifts") or {}).items():
        cand["sift:" + lab] = (s["size"], s["order"])
    x = e.get("exact") or {}
    if x.get("status") in ("ok", "ok_lower_bound") and x.get("order"):
        cand["exact"] = (x["size"], x["order"])
    best = min(s for s, _ in cand.values())
    return cand, best, x.get("status")


def best_order(cand, best):
    """exact if available, else the best sift result, else a heuristic."""
    for pref in ("exact",):
        if pref in cand and cand[pref][0] == best:
            return cand[pref][1]
    sifts = sorted((s, lab) for lab, (s, p) in cand.items() if lab.startswith("sift:"))
    if sifts and sifts[0][0] == best:
        return cand[sifts[0][1]][1]
    for lab, (s, p) in cand.items():
        if s == best and p is not None:
            return p
    return None


def load_vars(keys):
    out = {}
    with gzip.open(os.path.join(DATA, "features.jsonl.gz"), "rt") as f:
        for l in f:
            d = json.loads(l)
            if d["key"] in keys:
                out[d["key"]] = d
    return out
