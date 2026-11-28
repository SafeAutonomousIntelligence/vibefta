"""Which static signal predicts whether reversed sloan beats sloan?"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, numpy as np, pandas as pd
from scipy.stats import spearmanr

nk = GD.nt_keys(); recs = R.read_records(set(nk)); feats = GD.load_vars(set(nk))
a = GD.load_eval('prof'); b = GD.load_eval('r1')
rows = []
for k in nk:
    m = R.Mod(recs[k]); n = m.n
    s0 = a[k]['orders']['sloan']['size']; s1 = b[k]['orders']['order:rev-sloan'].get('size', 4e6)
    v = feats[k]['vars']
    sl = m.horders['sloan']
    pos = np.empty(n); pos[sl] = np.arange(n)
    dfs = np.empty(n); dfs[m.horders['dfs']] = np.arange(n)
    dmin = np.array(v['depth_min']); dmax = np.array(v['depth_max']); par = np.array(v['parents'])
    r = dict(key=k, n=n, set=nk[k]['set'], lr=np.log(s1 / s0))
    r['rho_dfs'] = spearmanr(pos, dfs)[0]
    r['rho_dmin'] = spearmanr(pos, dmin)[0] if np.ptp(dmin) else 0
    r['rho_dmax'] = spearmanr(pos, dmax)[0] if np.ptp(dmax) else 0
    r['rho_par'] = spearmanr(pos, par)[0] if np.ptp(par) else 0
    r['end_depth'] = dmin[sl[-1]] - dmin[sl[0]]
    r['half_depth'] = dmin[sl[n // 2:]].mean() - dmin[sl[:n // 2]].mean()
    r['half_par'] = par[sl[n // 2:]].mean() - par[sl[:n // 2]].mean()
    for h in GD.HEUR:
        hp = np.empty(n); hp[m.horders[h]] = np.arange(n)
        r['rho_' + h] = spearmanr(pos, hp)[0]
    rows.append(r)
d = pd.DataFrame(rows)
print('rev better (>1%):', np.mean(d.lr < -0.01), 'worse:', np.mean(d.lr > 0.01))
for c in [c for c in d.columns if c not in ('key', 'n', 'set', 'lr')]:
    # orientation rule: reverse when signal < 0 (for rho_*) / > 0 for depth diffs
    sig = d[c].values
    rev = sig < 0 if c.startswith('rho') else sig < 0
    gain = np.where(rev, d.lr, 0.0)
    gain2 = np.where(~rev, d.lr, 0.0)
    print(f"{c:22s} spearman with lr {spearmanr(sig, d.lr)[0]:+.3f} | reverse if <0: GM {np.exp(gain.mean()):.4f}"
          f"  reverse if >=0: GM {np.exp(gain2.mean()):.4f} | per set " +
          " ".join(f"{s[:4]} {np.exp(gain[d.set == s].mean()):.3f}/{np.exp(gain2[d.set == s].mean()):.3f}" for s in ['core', 'wang200', 'robotics']))
print('oracle orientation GM', np.exp(np.minimum(d.lr, 0).mean()), ' always reverse', np.exp(d.lr.mean()))
d.to_pickle(os.path.join(GD.DATA, 'orient.pkl'))
