import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, numpy as np
import evalcand as E

meta, size, best = E.load(['prof', 'r1', 'r3', 'r4', 'r5'], 'nt')
classes = [(4, 16), (17, 50), (51, 200), (201, 10**6)]
for lab in ['order:rev-sloan', 'order:rev-sloan-swap', 'order:rsloan-span2', 'order:rsloan-span6', 'order:sloan-span6', 'force-span', 'topo']:
    out = []
    for lo, hi in classes:
        ks = [k for k in size if lo <= int(meta[k]['n']) <= hi]
        r = [size[k][lab] / size[k]['sloan'] for k in ks]
        b = [size[k][lab] / best[k] for k in ks]
        out.append(f"n {lo}-{hi} ({len(ks)}): vs sloan {E.gm(r):.3f} /best {E.gm(b):.3f}")
    print(lab, ' | '.join(out))
ks = list(size)
print('sloan /best by class', [round(E.gm([size[k]['sloan'] / best[k] for k in ks if lo <= int(meta[k]['n']) <= hi]), 3) for lo, hi in classes])
# share of modules where candidate is worse than sloan by > 10 %
for lab in ['order:rev-sloan', 'order:rsloan-span6']:
    r = np.array([size[k][lab] / size[k]['sloan'] for k in ks])
    print(lab, 'better >1%', np.mean(r < 0.99).round(3), 'worse >1%', np.mean(r > 1.01).round(3), 'worse >2x', np.mean(r > 2).round(3), 'better <0.5x', np.mean(r < 0.5).round(3))
