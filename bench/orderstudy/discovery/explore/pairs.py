"""Pairwise precedence of sibling inputs (same parent gate) in good orders vs heuristic orders, by relation.
Also a depth-2 decision tree on pair features predicting 'x above y' in the best known order (LOSO accuracy)."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, numpy as np, pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk)); feats = GD.load_vars(set(nk))
rows = []
for k, e in ev.items():
    m = R.Mod(recs[k]); n = m.n
    cand, best, xs = GD.summarize(e, m); bo = GD.best_order(cand, best)
    near = [p for l, (s, p) in cand.items() if p is not None and s <= 1.01 * best]
    args, par = O.graph(m)
    v = feats[k]['vars']
    rk = {'best': np.argsort(bo)}
    for h in ['sloan', 'dfs', 'force-span', 'topo', 'dfs-shared-first']:
        rk[h] = np.argsort(m.horders[h])
    nr = [np.argsort(p) for p in near]
    dmax = max(v['depth_max']) or 1
    seen = set()
    for gi, a in enumerate(args):
        ins = [c for c in a if c < n]
        op = m.gates[gi][0]
        for i in range(len(ins)):
            for j in range(i + 1, len(ins)):
                x, y = ins[i], ins[j]
                if (x, y) in seen:
                    continue
                seen.add((x, y))
                # orient pair: x = the one with more parents (ties: lower id)
                if (v['parents'][y], -y) > (v['parents'][x], -x):
                    x, y = y, x
                r = dict(key=k, set=nk[k]['set'], op=op, dpar=v['parents'][x] - v['parents'][y],
                         xsh=v['parents'][x] > 1, ysh=v['parents'][y] > 1,
                         ddep=(v['depth_max'][x] - v['depth_max'][y]) / dmax,
                         dsub=(v['kind'][x] == 'm') - (v['kind'][y] == 'm'),
                         dsym=v['sym_partners'][x] - v['sym_partners'][y],
                         dcone=v['parent_cone_min'][x] / n - v['parent_cone_min'][y] / n,
                         near_xfirst=np.mean([q[x] < q[y] for q in nr]))
                for h, q in rk.items():
                    r[h] = q[x] < q[y]
                rows.append(r)
d = pd.DataFrame(rows)
d['rel'] = np.select([d.xsh & d.ysh, d.xsh & ~d.ysh], ['both shared', 'shared vs private'], 'both private')
d['tie'] = d.dpar == 0
print(d.groupby(['rel', 'op'])[['best', 'near_xfirst', 'sloan', 'dfs', 'force-span', 'topo', 'dfs-shared-first']].mean().round(3))
print(d.groupby('rel').size())
# per-module adjacency: how often siblings are adjacent
X = d[['dpar', 'ddep', 'dsub', 'dsym', 'dcone']].values
y = d.best.values
for s in ['core', 'wang200', 'robotics']:
    tr = d.set != s
    t = DecisionTreeClassifier(max_depth=2, min_samples_leaf=200).fit(X[tr], y[tr])
    print(s, 'LOSO acc tree', round(t.score(X[~tr], y[~tr]), 3), 'base rate', round(max(y[~tr].mean(), 1 - y[~tr].mean()), 3),
          'sloan agrees', round((d.sloan[~tr] == d.best[~tr]).mean(), 3), 'dfs agrees', round((d.dfs[~tr] == d.best[~tr]).mean(), 3))
t = DecisionTreeClassifier(max_depth=2, min_samples_leaf=200).fit(X, y)
print(export_text(t, feature_names=['dpar', 'ddep', 'dsub', 'dsym', 'dcone']))
