"""Tables of the pipeline (level C) runs: own vs own-iface vs external engines vs cudd-direct, and
the split of the --bdd-engine time (docs/ENGINES.md).
    summarize_pipeline.py <pipeline.jsonl> <pipeline-timing.jsonl>
Times: median over rounds per tree, summed over the trees every engine of the table solved.
Split (timing build, clock around every BddEngine call):
  library  = engineCalls - raceCalls - retryCalls  (calls of the final builds, incl. manager resets)
  race     = discarded order-race attempts (wall, incl. their library calls)
  freeze   = conversion of the final BDDs into VibeFTA circuits
  adapter  = bdd - library - race - freeze          (build_module bookkeeping, adapter handle tables)
  retry    = failed preprocessing attempts (whole compile runs)
  other    = analysis - bdd - retry                 (instance, preprocessing, evaluation)
"""
import collections
import json
import math
import statistics
import sys


def load(path):
    by = collections.defaultdict(list)
    for l in open(path):
        d = json.loads(l)
        by[(d["engine"], d["tree"])].append(d)
    return by


def med(rs, key):
    return statistics.median(r["timing"].get(key) or 0.0 for r in rs)


def solved(by):
    ok = collections.defaultdict(dict)
    for (e, t), rs in by.items():
        good = [r for r in rs if r["status"] == "ok"]
        if good and all(r["status"] in ("ok", "skipped") for r in rs):
            ok[e][t] = good
    return ok


def fmt(ms):
    return "%.2f s" % (ms / 1000) if ms >= 1000 else "%.1f ms" % ms


def main():
    a = solved(load(sys.argv[1]))
    engines = [e for e in ["own", "own-iface", "cudd", "cudd-direct", "sylvan", "oxidd", "buddy"] if e in a]
    trees = sorted(set.intersection(*[set(a[e]) for e in engines]))
    print("### whole pipeline, %d trees solved by every engine (median of rounds, summed)\n" % len(trees))
    print("| engine | solved | analysis sum | BDD build sum (timingMs.bdd) | race | freeze | geo-mean analysis ratio to own | geo-mean BDD ratio to own |")
    print("|---|---|---|---|---|---|---|---|")
    for e in engines:
        an = sum(med(a[e][t], "analysis") for t in trees)
        bd = sum(med(a[e][t], "bdd") for t in trees)
        rc = sum(med(a[e][t], "race") for t in trees)
        fz = sum(med(a[e][t], "freeze") for t in trees)
        ra = [med(a[e][t], "analysis") / med(a["own"][t], "analysis") for t in trees]
        rb = [max(med(a[e][t], "bdd"), 1e-3) / max(med(a["own"][t], "bdd"), 1e-3) for t in trees]
        g = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))
        print("| %s | %d | %s | %s | %s | %s | %.2f | %.2f |" % (e, len(a[e]), fmt(an), fmt(bd),
              fmt(rc) if e != "own" else "–", fmt(fz), g(ra), g(rb)))
    if len(sys.argv) > 2:
        b = solved(load(sys.argv[2]))
        eng2 = [e for e in ["own-iface", "cudd", "sylvan", "oxidd", "buddy"] if e in b]
        trees2 = sorted(set.intersection(*[set(b[e]) for e in eng2]))
        print("\n### split of the --bdd-engine time (timing build), %d trees solved by every engine (sums)\n" % len(trees2))
        print("| engine | analysis | BDD build | library calls (final builds) | manager create/reset (all attempts, part of the calls) | race | freeze | adapter + build_module | preprocessing retries | other (preprocess, instance, evaluate) |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for e in eng2:
            s = collections.Counter()
            for t in trees2:
                rs = b[e][t]
                an, bd = med(rs, "analysis"), med(rs, "bdd")
                calls, rcalls, tcalls = med(rs, "engineCalls"), med(rs, "raceCalls"), med(rs, "retryCalls")
                lib = calls - rcalls - tcalls
                race, fz, retry = med(rs, "race"), med(rs, "freeze"), med(rs, "retry")
                s["an"] += an
                s["bd"] += bd
                s["lib"] += lib
                s["reset"] += med(rs, "engineReset")
                s["race"] += race
                s["fz"] += fz
                s["adapter"] += bd - lib - race - fz
                s["retry"] += retry
                s["other"] += an - bd - retry
            print("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (e, fmt(s["an"]), fmt(s["bd"]), fmt(s["lib"]),
                  fmt(s["reset"]), fmt(s["race"]), fmt(s["fz"]), fmt(s["adapter"]), fmt(s["retry"]), fmt(s["other"])))
        print("\n(manager create/reset is included in the library calls; the clock itself adds about two "
              "clock reads per call, which is counted in the library calls.)")


if __name__ == "__main__":
    main()
