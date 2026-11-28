"""rev-sloan vs rev-sloan-swap: what distinguishes the better bottom end?"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, candidates as CA, numpy as np, pandas as pd
from scipy.stats import spearmanr

nk = GD.nt_keys(); recs = R.read_records(set(nk))
r1 = GD.load_eval('r1'); r3 = GD.load_eval('r3'); pr = GD.load_eval('prof')
rows = []
for k in nk:
    m = R.Mod(recs[k])
    a = r1[k]['orders']['order:rev-sloan'].get('size', 4e6)
    b = r3[k]['orders']['order:rev-sloan-swap'].get('size', 4e6)
    sl = pr[k]['orders']['sloan']['size']
    # recover s and e
    got = {}
    def st(m_, adj, s, e):
        got['s'], got['e'], got['adj'] = s, e, adj
        return s, e
    O.sloan(m, start=st)
    adj = got['adj']; root = CA._root(m, adj)
    dr = CA._bfs(adj, root)
    s, e = got['s'], got['e']
    rows.append(dict(key=k, set=nk[k]['set'], n=m.n, lr=np.log(b / a), l_rev=np.log(a / sl), l_sw=np.log(b / sl),
                     s_is_in=s < m.n, e_is_in=e < m.n, ds=dr[s], de=dr[e], degs=len(adj[s]), dege=len(adj[e]),
                     s_root=s == root))
d = pd.DataFrame(rows)
print('swap better', np.mean(d.lr < -0.01), 'worse', np.mean(d.lr > 0.01), 'oracle', np.exp(np.minimum(d.l_rev, d.l_sw).mean()))
print('s is root', d.s_root.mean(), ' s input', d.s_is_in.mean(), ' e input', d.e_is_in.mean())
for c in ['ds', 'de', 'degs', 'dege', 'n']:
    print(c, round(spearmanr(d[c], d.lr)[0], 3))
d['dd'] = d.ds - d.de
print(d.groupby(np.sign(d.dd)).agg(cnt=('lr', 'size'), lr=('lr', 'mean'), rev=('l_rev', 'mean'), sw=('l_sw', 'mean')))
# rule: put the end farther from the root at the bottom
pick = np.where(d.ds >= d.de, d.l_rev, d.l_sw)
pick2 = np.where(d.ds <= d.de, d.l_rev, d.l_sw)
print('farther-from-root end at bottom:', np.exp(pick.mean()), ' nearer at bottom:', np.exp(pick2.mean()))
for s in ['core', 'wang200', 'robotics']:
    q = d.set == s
    print(s, np.exp(pick[q].mean()), np.exp(pick2[q].mean()), np.exp(d.l_rev[q].mean()), np.exp(d.l_sw[q].mean()))
