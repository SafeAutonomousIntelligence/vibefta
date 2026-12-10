"""VibeFTA vs SCRAM per size class in ms: solved, both, medians on both, who is faster per tree."""
import numpy as np, collections
from common import R, load_run
run = load_run()
def stats(trees, lab):
    for k in range(3):
        T = [t for t in trees if R.size_bin(run.size[t]) == k]
        sv, ss = run.solved_set('V', T), run.solved_set('scram', T)
        both = sorted(sv & ss)
        tv = np.array([run.time('V', t) for t in both]) * 1e3; ts = np.array([run.time('scram', t) for t in both]) * 1e3
        fv = int((tv < ts).sum()); fs = int((ts < tv).sum())
        r = ts / tv
        print('%s %-8s trees %4d | V %4d S %4d | both %3d | median V %.3g ms S %.3g ms | V faster %d S faster %d | '
              'S>2xV %d V>2xS %d | mean V %.3g S %.3g ms' % (lab, ['<300', '300-999', '>=1000'][k], len(T), len(sv), len(ss), len(both),
              np.median(tv), np.median(ts), fv, fs, int((r > 2).sum()), int((r < .5).sum()), tv.mean(), ts.mean()))
        if k == 2:
            big = [t for t in both if run.size[t] >= 10000]
            print('   both >=10k:', len(big), 'S faster on', sum(run.time('scram', t) < run.time('V', t) for t in big))
            vonly = [t for t in sv - ss if run.size[t] >= 10000]
            print('   V-only >=10k', len(vonly), collections.Counter(run.outcome('scram', t) for t in vonly))
            vonly_all = sv - ss
            print('   V-only in class', len(vonly_all), collections.Counter(run.outcome('scram', t) for t in vonly_all))
        if k == 1:
            print('   V-only in class', collections.Counter(run.outcome('scram', t) for t in sv - ss))
orig = run.trees_in('original'); fresh = run.trees_in('fresh')
stats(orig, 'ORIG'); stats(fresh, 'FRESH')
