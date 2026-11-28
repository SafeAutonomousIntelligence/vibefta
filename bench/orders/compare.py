#!/usr/bin/env python3
"""Per-tree comparison of one configuration against `auto` (results/*.jsonl): the largest slow-downs
and speed-ups on the trees both solve. Usage: compare.py <config> [n]"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, os.environ.get("RESULTS", "results"))


def load(cfg):
    p = os.path.join(R, cfg.replace(":", "_").replace(",", "+") + ".jsonl")
    return {json.loads(l)["id"]: json.loads(l) for l in open(p) if l.strip()}


def ok(r):
    return r and r.get("status") == "ok" and r["wall"] <= 60


cfg, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8
A, B = load("auto"), load(cfg)
rows = sorted((B[i]["wall"] / A[i]["wall"], i, A[i]["wall"], B[i]["wall"]) for i in A if ok(A[i]) and ok(B.get(i)))
print(f"{cfg} vs auto on {len(rows)} common trees")
for r in rows[:n] + [None] + rows[-n:]:
    print("  ..." if r is None else f"  {r[1]:<40} auto {r[2]:8.3f}s  {r[3]:8.3f}s  ratio {r[0]:.3f}")
lost = [i for i in A if ok(A[i]) and not ok(B.get(i))]
won = [i for i in B if ok(B[i]) and not ok(A.get(i))]
print("solved only by auto:", lost, " only by", cfg + ":", won)
