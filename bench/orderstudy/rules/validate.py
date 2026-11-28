#!/usr/bin/env python3
"""Generator validation: reproduce the dataset's ten orders (horder lines) with the matching switches.

usage: validate.py RECORDS SHARD/NSHARDS OUT.jsonl [LIMIT]
One line per module: key, n, per dataset order whether the generator gives the identical permutation; for a
mismatch also the generated permutation (it is then built by ordereval to compare the sizes)."""
import json
import sys

from gen import Module, generate, read_records

MATCH = {"dfs": "dfs", "dfs-shared-first": "dfs:child=shared", "force": "dfs:fit=20:fobj=last",
         "dfs-heavy": "dfs:child=heavy", "dfs-light": "dfs:child=light", "dwa": "dwa",
         "force-span": "dfs:fit=50:fobj=span:fstarts=4dfs", "sloan": "sloan", "level": "level",
         "topo": "dfs:child=gatesm,shared"}

if __name__ == "__main__":
    src, shard, outp = sys.argv[1], sys.argv[2], sys.argv[3]
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
    k, nk = map(int, shard.split("/"))
    with open(outp, "w") as fo:
        for i, rec in enumerate(read_records(src)):
            if i >= limit:
                break
            if i % nk != k:
                continue
            m = Module(rec)
            res, gen = {}, {}
            for h, spec in MATCH.items():
                o = generate(m, spec)
                res[h] = o == m.horder[h]
                if not res[h]:
                    gen[h] = o
            fo.write(json.dumps({"key": m.key, "n": m.n, "eq": res, "gen": gen}) + "\n")
            fo.flush()
