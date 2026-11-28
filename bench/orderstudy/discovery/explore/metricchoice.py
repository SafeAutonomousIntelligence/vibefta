"""Choose between rev-sloan and rev-sloan-swap (and sloan) by a static metric."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, metrics as M, candidates as CA, numpy as np

nk = GD.nt_keys(); recs = R.read_records(set(nk))
r1 = GD.load_eval('r1'); r3 = GD.load_eval('r3'); pr = GD.load_eval('prof')
L = {}
mets = {}
for k in nk:
    m = R.Mod(recs[k]); ctx = M.MetricCtx(m)
    sl = pr[k]['orders']['sloan']['size']
    o = {'sloan': (sl, m.horders['sloan']),
         'rev': (r1[k]['orders']['order:rev-sloan'].get('size', 4e6), CA.GENERATORS['rev-sloan'](m)),
         'revsw': (r3[k]['orders']['order:rev-sloan-swap'].get('size', 4e6), CA.GENERATORS['rev-sloan-swap'](m))}
    L[k] = {h: np.log(s / sl) for h, (s, p) in o.items()}
    mets[k] = {h: ctx.metrics(p) for h, (s, p) in o.items()}
names = list(next(iter(mets.values()))['sloan'])
for cands in (['rev', 'revsw'], ['sloan', 'rev', 'revsw']):
    print(cands, 'oracle', round(np.exp(np.mean([min(L[k][h] for h in cands) for k in nk])), 4))
    for nm in names:
        v = [L[k][min(cands, key=lambda h: (mets[k][h][nm], cands.index(h)))] for k in nk]
        print(f"   by {nm:10s} {np.exp(np.mean(v)):.4f}")
