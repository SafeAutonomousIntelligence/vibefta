"""Figure timing_all_tools (box version) and timing_all_tools.csv: absolute compute time (ms) of all seven tools on the original
trees, per size class (basic events), over the trees each tool solves in the class.

Per tree: median of the solved repetitions (rules.decide), each tool's own clock. Per tool and class: min, 25th percentile, median,
75th percentile, mean (arithmetic, CSV only) and max across the trees it solves. XFTA's clock has 10 ms steps and reads 0.00 s below 10 ms;
those readings are taken as 10 ms (so its min is '< 10 ms' and its mean and median are upper bounds).
Run: python3 bench/analysis/paper_figs/timing_all_tools.py
"""
import csv
import os

import numpy as np
from matplotlib.colors import to_rgba

from common import R, COL, MK, NAME, MAIN, INK, INK2, GRID, OUT, plt, load_run, check, save
import common  # noqa: E402
common.big()

CLS = ['(i) Below 300', '(ii) 300–999', '(iii) 1,000 or more']


def stats(run):
    T = run.trees_in('original')
    out = []
    for k in range(3):
        TT = [t for t in T if R.size_bin(run.size[t]) == k]
        for c in MAIN:
            raw = np.array([run.time(c, t) for t in TT if run.accepted(c, t)]) * 1e3
            zeros = int((raw < R.XFTA_RES * 1e3 / 2).sum()) if c == 'xfta' else 0
            x = np.maximum(raw, R.XFTA_RES * 1e3) if c == 'xfta' else raw
            out.append(dict(size_class=CLS[k], tool=NAME[c], n=len(x), min_ms=float(x.min()),
                            q25_ms=float(np.percentile(x, 25)), median_ms=float(np.median(x)),
                            q75_ms=float(np.percentile(x, 75)), mean_ms=float(x.mean()), max_ms=float(x.max()),
                            xfta_zero_readings=zeros, cfg=c, k=k, trees=len(TT)))
    return out


def main():
    run = load_run()
    rows = stats(run)
    ok = True
    for c in MAIN:
        ok &= check('original %s solved' % c, sum(r['n'] for r in rows if r['cfg'] == c),
                    'outcomes.original.%s.solved' % c)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'timing_all_tools.csv')
    with open(p, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['size_class', 'trees_in_class', 'tool', 'n_solved', 'min_ms', 'q25_ms', 'median_ms', 'q75_ms', 'mean_ms', 'max_ms',
                    'xfta_zero_readings', 'note'])
        for r in rows:
            note = ('XFTA readings of 0.00 s (below its 10 ms clock step) taken as 10 ms: min is < 10 ms, '
                    'median and mean are upper bounds' if r['cfg'] == 'xfta' and r['xfta_zero_readings'] else '')
            w.writerow([r['size_class'], r['trees'], r['tool'], r['n'],
                        ('<10' if r['cfg'] == 'xfta' and r['xfta_zero_readings'] else '%.6g' % r['min_ms']),
                        '%.6g' % r['q25_ms'], '%.6g' % r['median_ms'], '%.6g' % r['q75_ms'], '%.6g' % r['mean_ms'], '%.6g' % r['max_ms'],
                        r['xfta_zero_readings'], note])
    print('wrote', p)
    for r in rows:
        print('%-8s %-10s n %3d  min %9.4g  median %9.4g  mean %9.4g  max %9.4g  xfta zeros %d' % (
            r['size_class'], r['tool'], r['n'], r['min_ms'], r['median_ms'], r['mean_ms'], r['max_ms'],
            r['xfta_zero_readings']))
    print('solved counts match summary.json' if ok else 'MISMATCH')

    fig, axs = plt.subplots(3, 1, figsize=(5.5, 5.3), sharex=True)
    fig.subplots_adjust(left=0.2, right=0.87, bottom=0.1, top=0.95, hspace=0.34)
    for k, ax in enumerate(axs):
        rk = [r for r in rows if r['k'] == k]
        for i, r in enumerate(rk):
            c, y = r['cfg'], i
            hb = 0.32
            for a, b in ((r['min_ms'], r['q25_ms']), (r['q75_ms'], r['max_ms'])):
                ax.plot([a, b], [y, y], color=COL[c], lw=0.9, zorder=2)
            for e in (r['min_ms'], r['max_ms']):
                ax.plot([e, e], [y - hb / 2, y + hb / 2], color=COL[c], lw=0.9, zorder=2)
            ax.add_patch(plt.Rectangle((r['q25_ms'], y - hb), r['q75_ms'] - r['q25_ms'], 2 * hb,
                                       fc=to_rgba(COL[c], 0.35), ec=COL[c], lw=0.9, zorder=3))
            ax.plot([r['median_ms']] * 2, [y - hb, y + hb], color=INK, lw=2.4, solid_capstyle='butt', zorder=4)
            ax.text(1.01, y, str(r['n']), transform=ax.get_yaxis_transform(), ha='left', va='center',
                    fontsize=9.5, color=INK2)
        ax.set_yticks(range(len(rk)))
        ax.set_yticklabels([r['tool'] for r in rk], fontsize=9.5)
        ax.set_ylim(len(rk) - 0.4, -0.6)
        ax.tick_params(axis='y', length=0)
        ax.spines['left'].set_visible(False)
        ax.set_xscale('log')
        ax.grid(True, axis='x', lw=0.5, color=GRID)
        ax.set_axisbelow(True)
        ax.set_title('%s basic events (%d trees)' % (CLS[k], rk[0]['trees']), loc='left', fontsize=10,
                     color=INK, pad=3)
        ax.text(1.01, -0.95, 'n', transform=ax.get_yaxis_transform(), ha='left', va='bottom', fontsize=9.5,
                color=INK2)
    ax = axs[-1]
    ax.set_xlim(0.02, 1e5)
    ticks = [0.1, 1, 10, 100, 1e3, 1e4]
    ax.set_xticks(ticks)
    ax.set_xticklabels(['0.1', '1', '10', '100', '1,000', '10,000'])
    ax.minorticks_off()
    ax.set_xlabel('compute time per fault tree (ms)')
    save(fig, 'timing_all_tools')


if __name__ == '__main__':
    main()
