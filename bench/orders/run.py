#!/usr/bin/env python3
"""Variable-order study driver. Runs inside the fta-dev image, ONE fta process at a time:

  docker run --rm --cpuset-cpus 8 --memory 7g -v <main repo>:/data:ro -v <worktree>:/work -w /work \
      fta-dev python3 bench/orders/run.py <config name> [<config name> ...]

Configurations: an order name (fta --var-order <name>), "auto" (current default portfolio) or
"pf:<o1>,<o2>,..." (fta --portfolio <list>). For every tree of trees.txt one line is appended to
results/<config>.jsonl (already present trees are skipped, so a run can be resumed): status, wall
time (process wall clock incl. reading the model), stats (bddPeakNodes, circuitNodes) and P, Q.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FTA = os.environ.get("FTA", "/work/build/release/vibefta")
DATA = os.environ.get("DATA", "/data")
TIMEOUT = float(os.environ.get("TIMEOUT", "60"))
RESULTS = os.path.join(HERE, os.environ.get("RESULTS", "results"))
# SKIP=<file>: tree ids (one per line) recorded as "timeout" without running them (trees that every
# configuration of an earlier round left unsolved).
SKIP = {l.strip() for l in open(os.environ["SKIP"]) if l.strip()} if os.environ.get("SKIP") else set()


def args_for(cfg):
    if cfg == "auto":
        return []
    if cfg.startswith("pf:"):
        return ["--portfolio", cfg[3:]]
    return ["--var-order", cfg]


def main():
    trees = [l.rstrip("\n").split("\t") for l in open(os.path.join(HERE, "trees.txt")) if l.strip()]
    os.makedirs(RESULTS, exist_ok=True)
    cfgs = sys.argv[1:]
    # INTERLEAVE=1: tree-major (every configuration on a tree before the next tree), so slow drifts
    # of the machine load affect all configurations alike.
    if os.environ.get("INTERLEAVE") == "1":
        jobs = [(c, t) for t in trees for c in cfgs]
    else:
        jobs = [(c, t) for c in cfgs for t in trees]
    done = {}
    for cfg, (tid, path, _set) in jobs:
        out = os.path.join(RESULTS, cfg.replace(":", "_").replace(",", "+") + ".jsonl")
        if out not in done:
            done[out] = {json.loads(l)["id"] for l in open(out) if l.strip()} if os.path.exists(out) else set()
        if tid in done[out]:
            continue
        if tid in SKIP:
            with open(out, "a") as f:
                f.write(json.dumps({"id": tid, "cfg": cfg, "wall": TIMEOUT, "status": "timeout", "skipped": True}) + "\n")
            continue
        cmd = [FTA, "analyze", f"{DATA}/{path}", "--mission", "1", *args_for(cfg)]
        t0 = time.perf_counter()
        rec = {"id": tid, "cfg": cfg}
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
            rec["wall"] = time.perf_counter() - t0
            rec["rc"] = r.returncode
            try:
                d = json.loads(r.stdout)
                res = d["results"][0]
                rec["stats"] = d.get("stats", {})
                rec["timing"] = d.get("timingMs", {})
                if "probability" in res:
                    rec["P"] = res["probability"]["value"]
                    rec["Q"] = res["probability"]["complement"]
                    rec["status"] = "ok"
                else:
                    rec["status"] = "error"
                    rec["error"] = res.get("error", "")[:200]
            except (ValueError, KeyError, IndexError):
                rec["status"] = "error" if r.returncode != -9 else "killed"
                rec["error"] = (r.stderr or r.stdout)[-300:]
        except subprocess.TimeoutExpired:
            rec["wall"] = time.perf_counter() - t0
            rec["status"] = "timeout"
        with open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{cfg:>18} {tid:<45} {rec['status']:>8} {rec['wall']:8.3f}s "
              f"{rec.get('stats', {}).get('bddPeakNodes', '')}", flush=True)


if __name__ == "__main__":
    main()
