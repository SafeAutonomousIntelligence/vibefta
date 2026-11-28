"""Within-module rank correlation between static metrics and the BDD size over all orders with known size
(10 heuristics, sifted orders, exact), and how often the min-metric order is within 1 % / 10 % of the best of them."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, metrics as M, numpy as np
from scipy.stats import spearmanr

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk))
rho = collections.defaultdict(list)
pick = collections.defaultdict(list)
pick_h = collections.defaultdict(list)
for k, e in ev.items():
    m = R.Mod(recs[k])
    if m.n > int(sys.argv[1]) if len(sys.argv) > 1 else False:
        continue
    cand, best, xs = GD.summarize(e, m)
    ctx = M.MetricCtx(m)
    labs = [l for l, (s, p) in cand.items() if p is not None]
    sizes = np.array([cand[l][0] for l in labs], float)
    mets = [ctx.metrics(cand[l][1]) for l in labs]
    hl = [i for i, l in enumerate(labs) if l in GD.HEUR]
    for name in mets[0]:
        x = np.array([d[name] for d in mets])
        if np.ptp(sizes) > 0 and np.ptp(x) > 0:
            rho[name].append(spearmanr(x, sizes)[0])
        j = int(np.argmin(x))
        pick[name].append(sizes[j] / sizes.min())
        jh = hl[int(np.argmin(x[hl]))]
        pick_h[name].append(sizes[jh] / best)
sl = [cand['sloan'][0] / best for k, e in ev.items() for cand, best, _ in [GD.summarize(e, R.Mod(recs[k]))]]
print('sloan / best GM', np.exp(np.mean(np.log(sl))))
for name in rho:
    a = np.array(pick[name]); h = np.array(pick_h[name])
    print(f"{name:10s} rho mean {np.mean(rho[name]):+.3f} | min-metric among all orders: GM {np.exp(np.log(a).mean()):.3f}"
          f" within1% {np.mean(a <= 1.01):.2f} | min-metric among 10 heuristics: GM/best {np.exp(np.log(h).mean()):.3f}")
