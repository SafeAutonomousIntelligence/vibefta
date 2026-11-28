import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, dom as D, orders as O, numpy as np

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk))
stats = collections.defaultdict(list)
for k, e in ev.items():
    m = R.Mod(recs[k])
    if m.n > 400:  # quadratic in Python; the largest modules are left out
        continue
    cand, best, xs = GD.summarize(e, m); bo = GD.best_order(cand, best)
    if cand['sloan'][0] < 1.1 * best:
        continue
    idom, depth, VR = D.dominators(m); cone = D.cones(m); args, par = O.graph(m)
    ords = {'good': bo, 'sloan': m.horders['sloan'], 'dfs': m.horders['dfs'], 'dfs-sf': m.horders['dfs-shared-first'],
            'topo': m.horders['topo'], 'fs': m.horders['force-span']}
    ranks = {h: {v: i for i, v in enumerate(o)} for h, o in ords.items()}
    for x in range(m.n):
        d = idom[x]
        if d == VR:
            continue
        blk = cone[d]
        if len(blk) < 3:
            continue
        sh = len(par[x]) > 1
        for h, rk in ranks.items():
            ps = sorted(rk[y] for y in blk)
            rel = ps.index(rk[x]) / (len(ps) - 1)
            stats[(h, sh)].append(rel)
            stats[(h, 'contig')].append((len(ps) - 1) / (ps[-1] - ps[0]))
for h in ['good', 'sloan', 'dfs', 'dfs-sf', 'topo', 'fs']:
    a = np.array(stats[(h, True)]); b = np.array(stats[(h, False)])
    print(f"{h:6s} shared: rel {a.mean():.3f} top10% {np.mean(a<=0.1):.2f} bot10% {np.mean(a>=0.9):.2f} | "
          f"private: rel {b.mean():.3f} top {np.mean(b<=0.1):.2f} bot {np.mean(b>=0.9):.2f} | "
          f"idom-block contiguity {np.mean(stats[(h,'contig')]):.3f}")
