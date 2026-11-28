"""ab_summary.py <ab_pipeline.py jsonl> <ref bin>: per binary, over the instances solved by all, sum and
median of the per-instance median timingMs.analysis; geo-mean ratio to ref (bootstrap CI); identical reports (digest) and orders."""
import collections, json, math, random, statistics, sys

recs = [json.loads(l) for l in open(sys.argv[1])]
ref = sys.argv[2]
t = collections.defaultdict(list); dig = collections.defaultdict(set); orders = collections.defaultdict(dict); st = collections.Counter()
bins = []
for r in recs:
    if r["bin"] not in bins: bins.append(r["bin"])
    st[(r["bin"], r["status"])] += 1
    if r["status"] == "ok" and r.get("analysis_ms") is not None:
        t[(r["id"], r["bin"])].append(r["analysis_ms"]); dig[(r["id"], r["bin"])].add(r["digest"])
        orders[(r["id"], r["bin"])].update(r.get("orders", {}))
ids = sorted({k[0] for k in t})
common = [i for i in ids if all((i, b) in t for b in bins)]
med = {k: statistics.median(v) for k, v in t.items()}
def gm(v): return math.exp(sum(map(math.log, v)) / len(v))
def ci(v):
    rnd = random.Random(1); bs = sorted(gm([rnd.choice(v) for _ in v]) for _ in range(2000)); return bs[50], bs[1949]
print("instances with results: %d, solved by all binaries: %d; status counts: %s" % (len(ids), len(common), dict(st)))
for b in bins:
    v = [med[(i, b)] for i in common]
    sub = [i for i in common if med[(i, ref)] >= 20 or med[(i, b)] >= 20]
    r = [med[(i, b)] / med[(i, ref)] for i in sub] if b != ref else [1.0]
    print("%s: sum %.2f s, median %.2f ms; ratio to %s on %d instances >= 20 ms: %.3f [%.3f, %.3f]" % (
        b, sum(v) / 1000, statistics.median(v), ref, len(sub), gm(r), *ci(r)))
for b in bins:
    if b == ref: continue
    same = sum(1 for i in common if dig[(i, b)] == dig[(i, ref)] and len(dig[(i, b)]) == 1)
    od = sum(1 for i in common if any(orders[(i, b)].get(m) != o for m, o in orders[(i, ref)].items() if m in orders[(i, b)]))
    print("%s vs %s: identical reports (without timing) on %d of %d; instances with a differing module order: %d" % (b, ref, same, len(common), od))
    for i in common:
        if dig[(i, b)] != dig[(i, ref)]:
            print("   report differs:", i)
