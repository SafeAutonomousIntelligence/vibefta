"""DCSH-like choice (Lousberg et al. 2020): among Sloan orders and their reverses, pick the smallest WES(1)
(Siminiceanu & Ciardo weighted event span; events = gate cones)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, candidates as CA, numpy as np


def wes1(m, order, ctx_args):
    n = m.n
    lvl = [0] * n
    for i, x in enumerate(order):
        lvl[x] = n - i  # top variable has level n
    lo = lvl[:] + [0] * m.G
    hi = lvl[:] + [0] * m.G
    tot = 0.0
    for gi, a in enumerate(ctx_args):
        lo[n + gi] = min(lo[c] for c in a)
        hi[n + gi] = max(hi[c] for c in a)
        tot += (2 * hi[n + gi] / n) * ((hi[n + gi] - lo[n + gi] + 1) / n)
    return tot / max(1, m.G)


nk = GD.nt_keys(); recs = R.read_records(set(nk))
ev = {}
for p in ['prof', 'r1', 'r3']:
    for k, e in GD.load_eval(p).items():
        ev.setdefault(k, {}).update({l: o.get('size', 4e6) for l, o in e['orders'].items()})
res = {'2': [], '4': []}
per = {s: {'2': [], '4': []} for s in ['core', 'wang200', 'robotics']}
for k in nk:
    m = R.Mod(recs[k]); args, _ = O.graph(m)
    o = {'sloan': m.horders['sloan'], 'order:rev-sloan': CA.GENERATORS['rev-sloan'](m),
         'order:sloan-swap': CA.GENERATORS['sloan-swap'](m), 'order:rev-sloan-swap': CA.GENERATORS['rev-sloan-swap'](m)}
    w = {l: wes1(m, p, args) for l, p in o.items()}
    sl = ev[k]['sloan']
    for tag, labs in (('2', ['sloan', 'order:rev-sloan']), ('4', list(o))):
        pick = min(labs, key=lambda l: (w[l], labs.index(l)))
        v = np.log(ev[k][pick] / sl)
        res[tag].append(v); per[nk[k]['set']][tag].append(v)
for tag in res:
    print('WES1 choice among', tag, 'orders: GM vs sloan', round(np.exp(np.mean(res[tag])), 4),
          {s: round(np.exp(np.mean(per[s][tag])), 3) for s in per})
