"""Simple ablation table : one part switched off or replaced per row; results = fault trees solved
(of all 1,458) and compute time relative to full VibeFTA per size class (basic events), as a plain factor
(geometric mean of the per-tree ratio on the trees both solve; for simplifications only trees where the part acts).
Run: python3 bench/analysis/paper_figs/ablation_simple.py
"""
import json
import numpy as np
import os
from common import A, R, load_run, INPUTS, OUT

run = load_run()
V = 'V'
ALL = run.trees
nV = len(run.solved_set(V, ALL))
rows = [('A-P9',), ('A-P6',), ('A-P7',), ('A-P8',), ('A-pre',)] + [(c,) for c in R.ORDERS] + [('S-topo',)]
out = {'V_solved': nV, 'rows': {}}
for (c,) in rows:
    if c in R.ABLATIONS:
        AJ = json.load(open(os.path.join(INPUTS, 'rerun-acts.json')))
        uni = set(AJ['universe']); Ac = set(AJ['acts'].get(c, [t for t in ALL if t in uni]))
        acts = [t for t in ALL if (t in uni and t in Ac) or
                (t not in uni and (c == 'A-pre' or A.acts_post(run.p, c, t)))]
    else:
        acts = list(ALL)
    sv = run.solved_set(V, acts); sc = run.solved_set(c, acts)
    lost, gained = len(sv - sc), len(sc - sv)
    d = {'acts': len(acts), 'lost': lost, 'gained': gained, 'solved': nV - lost + gained}
    for k, lab in enumerate(['lt300', '300_999', 'ge1000', 'all']):
        tr = [t for t in acts if k == 3 or R.size_bin(run.size[t]) == k]
        com = [t for t in tr if t in sv and t in sc and run.time(c, t) > 0 and run.time(V, t) > 0]
        if len(com) >= 3:
            r = np.exp(np.mean(np.log([run.time(c, t) / run.time(V, t) for t in com])))
            medc = float(np.median([run.time(c, t) for t in com])); medv = float(np.median([run.time(V, t) for t in com]))
            d[lab] = {'ratio': float(r), 'n': len(com), 'med_ms_off': medc, 'med_ms_V': medv}
    out['rows'][c] = d
    print('%-20s acts %4d lost %3d gained %2d solved %4d | ' % (c, len(acts), lost, gained, d['solved']) +
          '  '.join('%s %.2f (n=%d, %.2g vs %.2g ms)' % (k, d[k]['ratio'], d[k]['n'], d[k]['med_ms_off'], d[k]['med_ms_V'])
                    for k in ['lt300', '300_999', 'ge1000', 'all'] if k in d))
os.makedirs(OUT, exist_ok=True)
json.dump(out, open(os.path.join(OUT, 'ablation_simple.json'), 'w'), indent=1)
