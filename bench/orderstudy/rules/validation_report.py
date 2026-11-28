#!/usr/bin/env python3
"""Generator and evaluator validation (prints markdown): (1) the dataset's orders rebuilt with this study's
ordereval give the dataset's sizes and peaks; (2) the generator reproduces the dataset's orders; where it does
not (global orders force, topo), the sizes of the generated orders against the dataset's."""
import glob
import json

import numpy as np

from lib import H10, gm, load_results, load_table
from validate import MATCH

A = load_table()
S, P, C = load_results()
S = S.reindex(A.index)
P = P.reindex(A.index)
print("## Evaluator check: dataset orders rebuilt (ordereval of c19edab, caps 4M nodes / 5 s)\n")
print("| order | modules | size equal | peak equal |")
print("|---|---|---|---|")
for h in H10:
    s = S["ds:" + h]
    ok = s.notna()
    print(f"| {h} | {ok.sum()} | {(s[ok] == A.loc[ok, 'size_' + h]).sum()} | "
          f"{(P.loc[ok, 'ds:' + h] == A.loc[ok, 'peak_' + h]).sum()} |")
eq = {}
for p in glob.glob("work/val.*.jsonl"):
    for line in open(p):
        d = json.loads(line)
        eq[d["key"]] = d["eq"]
print("\n## Generator check: identical permutation, and sizes where not identical\n")
print("| dataset order | generator switches | identical order | different order | of those equal size | "
      "GM size gen / dataset (A) | GM on NT |")
print("|---|---|---|---|---|---|---|")
for h, spec in MATCH.items():
    same = np.array([eq[k][h] for k in A.index])
    r = S[spec] / S["ds:" + h]
    print(f"| {h} | `{spec}` | {same.sum()} | {(~same).sum()} | {(r[~same] == 1).sum()} | {gm(r):.4f} | "
          f"{gm(r[A.NT]):.4f} |")
