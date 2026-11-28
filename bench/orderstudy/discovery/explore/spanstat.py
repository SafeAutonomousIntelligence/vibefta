"""Locality of good orders: total cone span (open_sum), max open gates and contiguous gate cones, vs heuristics."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, metrics as M, numpy as np

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk))
agg = collections.defaultdict(list)
for k, e in ev.items():
    m = R.Mod(recs[k])
    if m.n > 200:
        continue
    cand, best, xs = GD.summarize(e, m)
    bo = GD.best_order(cand, best)
    ctx = M.MetricCtx(m)
    ords = dict(good=bo, **{h: m.horders[h] for h in GD.HEUR}, revsloan=m.horders['sloan'][::-1])
    base = ctx.metrics(bo)
    for h, o in ords.items():
        x = ctx.metrics(o)
        agg[h + ' open_sum/good'].append(x['open_sum'] / max(1, base['open_sum']))
        agg[h + ' open_max/good'].append(x['open_max'] / max(1, base['open_max']))
        # contiguous cones
        rank = {v: i for i, v in enumerate(o)}
        cont = 0
        for g in range(m.n, m.n + m.G):
            c = [i for i in range(m.n) if ctx.cone[g] >> i & 1]
            rs = [rank[i] for i in c]
            cont += (max(rs) - min(rs) == len(c) - 1)
        agg[h + ' contiguous cones share'].append(cont / m.G)
for kk in sorted(agg):
    a = np.array(agg[kk])
    print(f"{kk:42s} GM {np.exp(np.log(np.maximum(a, 1e-3)).mean()):.3f} mean {a.mean():.3f}")
