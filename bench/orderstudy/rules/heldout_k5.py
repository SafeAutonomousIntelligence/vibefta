#!/usr/bin/env python3
"""Descriptive look (after the held-out run) at the read-once AND/OR held-out modules where dfs is not n + 1 nodes."""
import gzip
import json

import pandas as pd

from heldout import readonce_of
from lib import load_results

A = pd.read_csv("data/heldout/A.tsv.gz", sep="\t", index_col=0)
S, P, C = load_results("work_heldout")
S = S.reindex(A.index)
ro = readonce_of(A)
bad = A.index[ro & (A["size_dfs"].values != A["n"].values + 1)]
F = {json.loads(l)["key"]: json.loads(l)["module"] for l in gzip.open("data/heldout/features.jsonl.gz", "rt")}
print("key n dfs K2 best_known negation_share outputs excess_edges input_parents_max NT")
for k in bad:
    f = F[k]
    print(k, A.n[k], A.size_dfs[k], S.loc[k, "sloan:fit=50:w2=8"], A.best_known[k], f["negation_share"], f["outputs"],
          f["excess_edges"], f["input_parents_max"], A.NT[k])
