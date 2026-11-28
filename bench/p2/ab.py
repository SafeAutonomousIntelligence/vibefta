#!/usr/bin/env python3
"""Phase 2 A/B runner (inside a container, /work = checkout): runs vibefta configurations on a sample shard.

usage: ab.py CONFIGS.json SAMPLE.tsv SHARD/NSHARDS TIMEOUT
CONFIGS.json: [{"name": ..., "bin": ..., "env": {...}, "args": [...]}, ...]. The configurations are run
interleaved, tree by tree (the first configuration rotates from tree to tree), so that drift of the
machine affects all of them alike. Output per configuration: bench/results/p2-runs/<name>.<shard>.jsonl,
one record per tree: id, ok, prob, ms (= timingMs.analysis, the compute time), t (all timingMs fields),
stats, error. Resumable (trees already recorded are skipped). Cold runs, probability task, --mission 1."""
import json
import os
import re
import subprocess
import sys
import time

cfg_path, sample, shard, timeout = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
configs = json.load(open(cfg_path))
k, nk = map(int, shard.split("/"))
rows = [l.rstrip("\n").split("\t") for l in open(sample) if l.strip() and not l.startswith("#")]
head, rows = rows[0], rows[1:]
rows = [dict(zip(head, r)) for r in rows]


def expected(r):
    return float(r["baseline_ms"]) if r.get("baseline_ms") else 60000.0


# balanced shards: longest expected first, each to the least loaded shard
load = [0.0] * nk
mine = []
for r in sorted(rows, key=lambda r: -expected(r)):
    j = load.index(min(load))
    load[j] += expected(r)
    if j == k:
        mine.append(r)


def run_one(cfg, r):
    cmd = [cfg["bin"], "analyze", "/work/" + r["path"], "--mission", "1"] + cfg.get("args", [])
    rec = {"id": r["id"]}
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, **cfg.get("env", {})))
        o = p.stdout
        rec["rc"] = p.returncode
        m = re.search(r'"probability": \{"value": ([\d.eE+-]+)', o)
        rec["prob"] = float(m.group(1)) if m else None
        tm = {}
        try:
            d = json.loads(o)
            tm = {x: v for x, v in d["timingMs"].items() if isinstance(v, (int, float))}
            rec["stats"] = d.get("stats")
            if "gates" in d:
                rec["gates"] = d["gates"]
        except Exception:
            pass
        rec["t"] = tm
        rec["ms"] = tm.get("analysis")
        rec["ok"] = rec["prob"] is not None and p.returncode == 0
        if not rec["ok"]:
            rec["err"] = (o[-400:] + p.stderr[-400:])
    except subprocess.TimeoutExpired:
        rec.update(ok=False, timeout=True, ms=None)
    rec["wall"] = time.time() - t0
    return rec


os.makedirs("bench/results/p2-runs", exist_ok=True)
files, done = [], []
for c in configs:
    path = f"bench/results/p2-runs/{c['name']}.{k}.jsonl"
    done.append({json.loads(l)["id"] for l in open(path) if l.strip()} if os.path.exists(path) else set())
    files.append(open(path, "a"))
for n, r in enumerate(mine):
    for j in range(len(configs)):
        c = (n + j) % len(configs)
        if r["id"] in done[c]:
            continue
        files[c].write(json.dumps(run_one(configs[c], r)) + "\n")
        files[c].flush()
