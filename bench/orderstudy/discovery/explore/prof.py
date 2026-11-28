import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, dom as D, orders as O, numpy as np

nk = GD.nt_keys(); ev = GD.load_eval('prof'); recs = R.read_records(set(nk)); feats = GD.load_vars(set(nk))
agg = collections.defaultdict(list)
for k, e in ev.items():
    m = R.Mod(recs[k]); n = m.n
    o = e['orders']
    if 'prof' not in o['order:good'] or o['sloan']['size'] < 2 * o['order:good']['size'] or n < 20:
        continue
    args, par = O.graph(m)
    cone = D.cones(m)
    v = feats[k]['vars']
    for h, perm in [('sloan', m.horders['sloan']), ('good', None)]:
        if perm is None:
            # good order = the order with the label good in the input file
            import gzip
        pr = np.array(o['sloan' if h == 'sloan' else 'order:good']['prof'])
        agg[h + '_peakpos'].append(np.argmax(pr) / (n - 1))
        agg[h + '_peakshare'].append(pr.max() / pr.sum())
    pr = np.array(o['sloan']['prof'])
    l = int(np.argmax(pr))
    perm = m.horders['sloan']
    above = set(perm[:l])
    x = perm[l]
    # open gates at the cut above level l
    openg = [g for g in range(n, n + m.G) if (cone[g] & above) and not cone[g] <= above]
    agg['open_at_peak'].append(len(openg))
    agg['x_parents'].append(v['parents'][x]); agg['x_sub'].append(v['kind'][x] == 'm')
    agg['x_depth'].append(v['depth_min'][x])
    agg['mean_parents'].append(np.mean(v['parents']))
    # how many of the shared vars are above the peak
    sh = [i for i in range(n) if v['parents'][i] > 1]
    agg['shared_above_share_sloan'].append(np.mean([i in above for i in sh]) if sh else np.nan)
for kk, a in agg.items():
    a = np.array(a, float)
    print(f"{kk:28s} mean {np.nanmean(a):.3f} median {np.nanmedian(a):.3f}  ({len(a)})")
