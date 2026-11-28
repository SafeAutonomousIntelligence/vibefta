#!/usr/bin/env python3
"""Machine-time estimate for the final run (research/final_run_plan.md), from the Phase 1 per-tree times
(bench/results/final-*/status.json: tool -> tree -> [status, seconds, value]; Mac, 60 s, 6 GB, wall per process).

usage: estimate.py --factor F [--limit 60] [--reps 3] [--jobs 8]
Per tool and corpus: solved trees cost F x their Phase 1 time (F = server/Mac time ratio measured on the server
at the planned parallelism); runs that failed early (out of memory, node budget, error) cost F x their time, capped
at the limit; timeouts cost the full limit. With a limit above 60 s the trees unsolved in Phase 1 are charged the
full new limit (upper bound: nothing is known about them beyond 60 s). Not applicable (n/a, skipped) = 0.
Output: hours per corpus and tool for one repetition, and the total per part = sum x reps / jobs (wall hours)."""
import argparse
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CORPORA = ["final-cold", "final-wang200", "final-ncsu", "final-openpra", "final-robotics"]
ap = argparse.ArgumentParser()
ap.add_argument("--factor", type=float, required=True)
ap.add_argument("--limit", type=float, default=60)
ap.add_argument("--reps", type=int, default=3)
ap.add_argument("--jobs", type=int, default=8)
ap.add_argument("--tools", default="fta,fta-p2,scram,scram-cpp,praxis,praxis-best,storm-t,coyan,coyan-d4,xfta")
a = ap.parse_args()
# Where Phase 1 has no times for a tool on a corpus, another tool's times stand in (marked in the plan):
# PRAXIS default and Coyan+d4 ran on the core set only; XFTA was never timed (SCRAM's times as a stand-in).
PROXY = {"praxis": "praxis-best", "coyan-d4": "coyan", "xfta": "scram"}
tools = a.tools.split(",")


def cost(st, sec):
    if st in ("n/a", "skipped"):
        return 0.0
    if st == "ok":
        return a.factor * sec
    if st == "timeout":
        return a.limit
    # killed (memory), nodelimit, error: their own time; above 60 s limit treat as unknown -> full limit
    return a.limit if a.limit > 60 else min(a.factor * (sec or 60), a.limit)


def p2_full(corpus):
    """VibeFTA of the Phase 2 full run (bench/results/p2-runs/full-<corpus>-final.jsonl, ab.py records), as a
    stand-in for the final p0 / option U: status/seconds in the same form as status.json."""
    p = os.path.join(ROOT, "bench", "results", "p2-runs", "full-%s-final.jsonl" % corpus)
    out = {}
    for r in map(json.loads, open(p)):
        st = "ok" if r.get("ok") else ("timeout" if r.get("timeout") else "killed")
        out[r["id"]] = [st, (r.get("wall") or 60.0)]
    return out


tot = {t: 0.0 for t in tools}
print("| corpus | trees | " + " | ".join(tools) + " |")
print("|---|---|" + "---|" * len(tools))
for c in CORPORA:
    s = json.load(open(os.path.join(ROOT, "bench", "results", c, "status.json")))
    n = max(len(d) for d in s.values())
    row = []
    for t in tools:
        src = p2_full(c.replace("final-", "").replace("cold", "core")) if t == "fta-p2" else \
            s.get(t) or s.get(PROXY.get(t, ""))
        if src is None:
            row.append("–")
            continue
        h = sum(cost(v[0], v[1]) for v in src.values()) / 3600
        tot[t] += h
        row.append("%.2f" % h)
    print("| %s | %d | %s |" % (c.replace("final-", ""), n, " | ".join(row)))
print("| sum (h, 1 rep) | | " + " | ".join("%.2f" % tot[t] for t in tools) + " |")
allh = sum(tot.values())
print("\nlimit %g s, factor %.2f: one repetition of all listed tools %.1f h of CPU; x %d reps / %d jobs = %.1f h wall"
      % (a.limit, a.factor, allh, a.reps, a.jobs, allh * a.reps / a.jobs))
