import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, vartable as V, numpy as np, pandas as pd
from scipy.stats import spearmanr

p = os.path.join(GD.DATA, 'vartable.pkl')
if not os.path.exists(p):
    nk = GD.nt_keys(); ev = GD.load_eval('nt_good')
    recs = R.read_records(set(nk)); feats = GD.load_vars(set(nk))
    V.build(ev, recs, feats).to_pickle(p)
df = pd.read_pickle(p)
res = []
for k, g in df.groupby('key'):
    r = {h: spearmanr(g.pos_best, g['pos_' + h])[0] for h in GD.HEUR}
    r['key'] = k; r['n'] = g.n.iloc[0]; r['ratio'] = g.ratio_sloan.iloc[0]
    res.append(r)
r = pd.DataFrame(res)
for h in GD.HEUR:
    x = r[h].dropna()
    print(f"{h:18s} rho(best, h): mean {x.mean():+.3f}  share>0.5 {np.mean(x > 0.5):.2f}  share<-0.5 {np.mean(x < -0.5):.2f}  |rho| mean {x.abs().mean():.3f}")
