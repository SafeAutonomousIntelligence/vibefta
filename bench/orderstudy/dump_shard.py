#!/usr/bin/env python3
"""Module dump of one shard (inside a container, /work = checkout): runs VibeFTA with default settings and
FTA_DUMP_STUDY on every tree of the shard and writes dumps/<set>/<tree id with / -> __>.txt plus one status
record per tree to dumps/status.<set>.<shard>.jsonl. Resumable (trees with a status record are skipped).

usage: dump_shard.py SET SHARD/NSHARDS [TIMEOUT_S]"""
import json
import os
import subprocess
import sys
import time

name, shard = sys.argv[1], sys.argv[2]
timeout = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
k, nk = map(int, shard.split("/"))
rows = [l.rstrip("\n").split("\t") for l in open(f"bench/orderstudy/trees/full-{name}.tsv") if l.strip() and not l.startswith("#")]
head, rows = rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]


def expected(r):
    return float(r["baseline_ms"]) if r.get("baseline_ms") else 60000.0


load, mine = [0.0] * nk, []
for r in sorted(rows, key=lambda r: (-expected(r), r["id"])):
    j = load.index(min(load))
    load[j] += expected(r)
    if j == k:
        mine.append(r)
out_dir = f"bench/orderstudy/dumps/{name}"
os.makedirs(out_dir, exist_ok=True)
status_path = f"bench/orderstudy/dumps/status.{name}.{k}.jsonl"
done = {json.loads(l)["id"] for l in open(status_path) if l.strip()} if os.path.exists(status_path) else set()
with open(status_path, "a") as st:
    for r in mine:
        if r["id"] in done:
            continue
        dump = f"{out_dir}/{r['id'].replace('/', '__')}.txt"
        if os.path.exists(dump):
            os.remove(dump)
        rec = {"id": r["id"], "set": name, "family": r["family"], "path": r["path"]}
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
