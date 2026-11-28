#!/usr/bin/env python3
"""Held-out population (research/order_heldout_criteria.md): A_h = modules with dev = false, n >= 4, all ten dataset
orders finished; NT_h = ten sizes differ by > 1 %. Writes data/heldout/A.tsv.gz (table) and data/heldout/A.txt.gz
(records). Prints counts only."""
import gzip
import json
from collections import Counter

import pandas as pd

from gen import read_records
from lib import H10

D = "data/heldout/"
mods = {json.loads(l)["key"]: json.loads(l) for l in gzip.open(D + "modules.jsonl.gz", "rt")}
sizes = {}
for l in gzip.open(D + "sizes.jsonl.gz", "rt"):
    e = json.loads(l)
    sizes[e["key"]] = e
feats = {json.loads(l)["key"]: json.loads(l)["module"] for l in gzip.open(D + "features.jsonl.gz", "rt")}
rows = []
for k, m in mods.items():
    if m.get("dev") or m["n"] < 4:
        continue
    e = sizes.get(k, {})
    o = e.get("orders", {})
    if not all("size" in o.get(h, {}) for h in H10):
        continue
    r = {"key": k, "n": m["n"]}
    tc = Counter(oc["tree"] for oc in m["occ"])
    r["tree"] = sorted(tc.items(), key=lambda x: (-x[1], x[0]))[0][0]
    for h in H10:
        r["size_" + h] = o[h]["size"]
        r["peak_" + h] = o[h]["peak"]
    s = e.get("sift") or {}
    x = e.get("exact") or {}
    r["sift"] = s.get("size", float("nan")) if not s.get("capped") or "size" in s else float("nan")
    r["opt"] = x["size"] if x.get("status") in ("ok", "ok_lower_bound") else float("nan")
    f = feats[k]
    for c in ("shared_input_share", "shared_gate_share", "gates_atleast", "gates_xor", "submodule_inputs"):
        r[c] = f[c]
    rows.append(r)
A = pd.DataFrame(rows).set_index("key")
S = A[["size_" + h for h in H10]]
A["NT"] = S.max(axis=1) > S.min(axis=1) * 1.01
A["best_known"] = pd.concat([S.min(axis=1), A["sift"], A["opt"]], axis=1).min(axis=1)
A.to_csv(D + "A.tsv.gz", sep="\t")
keys = set(A.index)
with gzip.open(D + "A.txt.gz", "wt") as f:
    for rec in read_records(D + "modules.txt.gz"):
        if rec.split("\n", 1)[0].split()[1] in keys:
            f.write(rec)
print(f"A_h {len(A)}, NT_h {int(A['NT'].sum())}, primary trees in NT_h {A.loc[A['NT'], 'tree'].nunique()}, "
      f"n <= 16 with exact optimum {int(A['opt'].notna().sum())} of {int((A['n'] <= 16).sum())}")
