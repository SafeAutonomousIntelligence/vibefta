"""Rank correlation of the best known order with consensus (mean position) of several heuristic orders."""
import sys, os, itertools
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, numpy as np, pandas as pd
from scipy.stats import spearmanr

df = pd.read_pickle(os.path.join(GD.DATA, 'vartable.pkl'))
df['pos_revsloan'] = 1 - df.pos_sloan
H = ['dfs', 'dfs-shared-first', 'force', 'dfs-heavy', 'dfs-light', 'dwa', 'force-span', 'sloan', 'revsloan', 'level', 'topo']
gs = list(df.groupby('key'))
def score(cols):
    r = []
    for k, g in gs:
        s = g[['pos_' + c for c in cols]].mean(1)
        r.append(spearmanr(g.pos_best, s)[0])
    return np.nanmean(r)
for h in H:
    print(h, round(score([h]), 3))
print('all10', round(score([h for h in H if h != 'revsloan']), 3))
res = []
for c in itertools.combinations(H, 2):
    res.append((score(list(c)), c))
for c in itertools.combinations(H, 3):
    res.append((score(list(c)), c))
res.sort(reverse=True)
for s, c in res[:12]:
    print(round(s, 3), c)
