#!/usr/bin/env python3
"""Module dump of one shard (inside a container, /work = checkout); copy of bench/orderstudy/dump_shard.py
(c19edab) for this folder. Runs VibeFTA with default settings and FTA_DUMP_STUDY on every tree of the shard
(bench/orderstudy-heldout/trees.tsv) and writes dumps/<tree id with / -> __>.txt plus one status record per tree
to dumps/status.<shard>.jsonl. Resumable (trees with a status record are skipped).

usage: dump_shard.py SHARD/NSHARDS [TIMEOUT_S]"""
import glob
import json
import os
import subprocess
import sys
import time

ROOT = "bench/orderstudy-heldout"
shard = sys.argv[1]
timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
k, nk = map(int, shard.split("/"))
rows = [l.rstrip("\n").split("\t") for l in open(f"{ROOT}/trees.tsv") if l.strip() and not l.startswith("#")]
rows = [dict(zip(rows[0], r)) for r in rows[1:]]
out_dir = f"{ROOT}/dumps/wang"
os.makedirs(out_dir, exist_ok=True)
# Trees are dealt round robin in list order (no baseline times for these trees), independent of what is done,
# so concurrent shards never share a tree. Resumable with any shard count: trees with a status record in any
# status file are skipped.
done = set()
for p in glob.glob(f"{ROOT}/dumps/status.*.jsonl"):
    done |= {json.loads(l)["id"] for l in open(p) if l.strip()}
mine = [r for r in rows[k::nk] if r["id"] not in done]
status_path = f"{ROOT}/dumps/status.{k}.jsonl"
with open(status_path, "a") as st:
    for r in mine:
        if r["id"] in done:
            continue
        dump = f"{out_dir}/{r['id'].replace('/', '__')}.txt"
        try:  # (exists + remove can race with a stale bind-mount cache)
            os.remove(dump)
        except FileNotFoundError:
            pass
        rec = {"id": r["id"], "set": "wang-heldout", "family": r["family"], "path": r["path"]}
        t0 = time.time()
        try:
            p = subprocess.run(["./build/release/vibefta", "analyze", "/work/" + r["path"], "--mission", "1"],
                               capture_output=True, text=True, timeout=timeout,
                               env=dict(os.environ, FTA_DUMP_STUDY=dump))
            rec["status"] = "ok" if p.returncode == 0 and '"probability"' in p.stdout else "error"
            if rec["status"] != "ok":
                rec["err"] = (p.stdout[-300:] + p.stderr[-300:])
        except subprocess.TimeoutExpired:
            rec["status"] = "timeout"
        rec["wall_s"] = round(time.time() - t0, 3)
        rec["dumped"] = os.path.exists(dump)
        st.write(json.dumps(rec) + "\n")
        st.flush()
