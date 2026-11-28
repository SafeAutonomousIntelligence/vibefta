"""Mean relative position (0 top, 1 bottom) of variable classes in good orders and heuristic orders."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, numpy as np, pandas as pd

df = pd.read_pickle(os.path.join(GD.DATA, 'vartable.pkl'))
df['pos_revsloan'] = 1 - df.pos_sloan
df['cls'] = np.select([df.parents >= 3, df.parents == 2, df.is_sub == 1], ['shared3+', 'shared2', 'sub-private'], 'event-private')
cols = ['pos_best', 'pos_near', 'pos_sloan', 'pos_revsloan', 'pos_dfs', 'pos_force-span', 'pos_topo']
# per module mean per class, then average over modules (each module weight 1)
g = df.groupby(['key', 'cls'])[cols].mean().groupby('cls').mean()
print(g.round(3))
# deep vs shallow (depth_min relative to module max)
df['dq'] = df.groupby('key').depth_min.transform(lambda s: (s - s.min()) / max(1, s.max() - s.min()))
df['dcls'] = pd.cut(df.dq, [-0.01, 0.33, 0.66, 1.0], labels=['shallow', 'mid', 'deep'])
print(df.groupby(['key', 'dcls'], observed=True)[cols].mean().groupby('dcls', observed=True).mean().round(3))
# AND-parent vs OR-parent private vars
df['pcls'] = np.select([df.parents_and > 0, df.parents_or > 0, df.parents_atleast > 0], ['under AND', 'under OR', 'under k/n'], 'other')
print(df[df.parents == 1].groupby(['key', 'pcls'])[cols].mean().groupby('pcls').mean().round(3))
