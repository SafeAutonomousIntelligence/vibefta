#!/usr/bin/env python3
"""Generates the orders of a list of generator configurations for every module and builds them with ordereval
(inside a container, cwd = bench/orderstudy/rules). Resumable and incremental: a permutation is built once per
module (cache by hash), a (module, configuration) pair is generated once.

usage: run.py RECORDS CONFIGS SHARD/NSHARDS
  CONFIGS: text file, one generator spec per line (gen.py), or "ds:<name>" = the dataset's own order <name>.
Writes work/orders.<shard>.jsonl ({key, cfg, h}) and work/cache.<shard>.jsonl ({key, h, size|capped, peak}).
Caps as in the dataset: 4M nodes, 5 s per build (ordereval --cap 4000000 --time-cap 5)."""
import glob
import hashlib
import json
import os
import subprocess
import sys

from gen import Module, generate, read_records

CAP = ["--cap", "4000000", "--time-cap", "5"]
WORK = os.environ.get("WORK", "work")  # output folder (held-out run: work_heldout)


def phash(perm):
    return hashlib.sha1(" ".join(map(str, perm)).encode()).hexdigest()[:16]


def load(pattern, keyf):
    out = {}
    for p in glob.glob(pattern):
        for line in open(p):
            if line.strip():
                d = json.loads(line)
                out[keyf(d)] = d
    return out


def main():
    src, cfgfile, shard = sys.argv[1], sys.argv[2], sys.argv[3]
    k, nk = map(int, shard.split("/"))
    cfgs = [l.strip() for l in open(cfgfile) if l.strip() and not l.startswith("#")]
    recs = list(read_records(src))
    # deal by size rank so that every shard gets a similar mix
    sizes = []
    for r in recs:
        for line in r.splitlines():
            if line.startswith("module "):
                sizes.append(int(line.split()[4]))
                break
    idx = sorted(range(len(recs)), key=lambda i: (sizes[i], i))[k::nk]
    cache = load(WORK + "/cache.*.jsonl", lambda d: (d["key"], d["h"]))
    done = load(WORK + "/orders.*.jsonl", lambda d: (d["key"], d["cfg"]))
    fo = open(f"{WORK}/orders.{k}.jsonl", "a")
    fc = open(f"{WORK}/cache.{k}.jsonl", "a")
    for i in idx:
        rec = recs[i]
        todo = []
        m = None
        for c in cfgs:
            key = rec.split("\n", 1)[0].split()[1]
            if (key, c) in done:
                continue
            if m is None:
                m = Module(rec)
            perm = m.horder[c[3:]] if c.startswith("ds:") else generate(m, c)
            todo.append((c, perm, phash(perm)))
        if not todo:
            continue
        need = {}
        for c, perm, h in todo:
            if (m.key, h) not in cache and h not in need:
                need[h] = perm
        if need:
            body = [l for l in rec.splitlines() if not l.startswith(("horder", "portfolio"))]
            body = body[:-1] + [f"order {h} " + " ".join(map(str, p)) for h, p in need.items()] + ["end"]
            p = subprocess.run(["bin/ordereval"] + CAP, input="\n".join(body) + "\n", capture_output=True, text=True)
            res = json.loads(p.stdout.strip())["orders"]
            for h in need:
                r = res["order:" + h]
                d = {"key": m.key, "h": h, "peak": r.get("peak")}
                if "size" in r:
                    d["size"] = r["size"]
                else:
                    d["capped"] = r["capped"]
                cache[(m.key, h)] = d
                fc.write(json.dumps(d) + "\n")
            fc.flush()
        for c, perm, h in todo:
            fo.write(json.dumps({"key": m.key, "cfg": c, "h": h}) + "\n")
            done[(m.key, c)] = 1
        fo.flush()


if __name__ == "__main__":
    main()
