"""compare.py <measure.py jsonl> [ref-run]: per run (median over rounds per tree) the build sums, the
geo-mean ratio to the fastest run per tree (95 % bootstrap CI), trees won (within 1 %), split into
small (best < 10 ms) and substantial trees; trees solved by every run only. With ref-run: geo-mean
ratio of every run to it on the substantial trees."""
import collections, json, math, random, statistics, sys
recs = [json.loads(l) for l in open(sys.argv[1])]
t = collections.defaultdict(list)
runs = []
for r in recs:
    if r["run"] not in runs:
        runs.append(r["run"])
    if r["status"] == "ok":
        t[(r["tree"], r["run"])].append(r["build_ms"])
trees = sorted({k[0] for k in t})
trees = [x for x in trees if all((x, r) in t for r in runs)]
med = {k: statistics.median(v) for k, v in t.items()}
best = {x: min(med[(x, r)] for r in runs) for x in trees}
big = [x for x in trees if best[x] >= 10]
def gm(v): return math.exp(sum(map(math.log, v)) / len(v))
def ci(v):
    rnd = random.Random(1); bs = sorted(gm([rnd.choice(v) for _ in v]) for _ in range(2000))
    return bs[50], bs[1949]
print("trees=%d substantial=%d rounds(max)=%d" % (len(trees), len(big), max(len(v) for v in t.values())))
print("| run | sum s | small s | substantial s | ratio geo-mean [95% CI] | substantial ratio [CI] | won (subst.) |")
print("|---|---|---|---|---|---|---|")
for r in runs:
    ra = [med[(x, r)] / best[x] for x in trees]
    rb = [med[(x, r)] / best[x] for x in big]
    won = sum(1 for x in trees if med[(x, r)] <= best[x] * 1.01)
    wonb = sum(1 for x in big if med[(x, r)] <= best[x] * 1.01)
    print("| %s | %.2f | %.3f | %.2f | %.2f [%.2f, %.2f] | %.2f [%.2f, %.2f] | %d (%d) |" % (
        r, sum(med[(x, r)] for x in trees) / 1000, sum(med[(x, r)] for x in trees if x not in big) / 1000,
        sum(med[(x, r)] for x in big) / 1000, gm(ra), *ci(ra), gm(rb), *ci(rb), won, wonb))
if len(sys.argv) > 2:
    ref = sys.argv[2]
    for r in runs:
        if r == ref: continue
        v = [med[(x, r)] / med[(x, ref)] for x in big]
        print("%s / %s on substantial trees: geo-mean %.3f [%.3f, %.3f]" % (r, ref, gm(v), *ci(v)))
