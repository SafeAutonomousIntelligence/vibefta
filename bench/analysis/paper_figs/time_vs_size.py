"""Figure time_vs_size and time_vs_size.csv: how compute time grows with tree size, all seven tools, original trees.

Bins of basic events, half a decade wide: < 30 (the < 10 bin holds only 6 trees and is merged), 30-100, 100-300,
300-1k, 1k-3k, 3k-10k, >= 10k. Top: per tool and bin, median compute time (ms) over the trees the tool solves in
the bin (per tree: median of the solved repetitions); drawn only where the tool solves >= 5 trees; 25th-75th
percentile band for VibeFTA and SCRAM. Bottom: share of the bin's trees the tool solves. XFTA readings of 0.00 s
(below its 10 ms clock step) are taken as 10 ms.
Run: python3 bench/analysis/paper_figs/time_vs_size.py
"""
import bisect
import csv
import os

import numpy as np
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D

from common import R, COL, MK, NAME, MAIN, INK, INK2, GRID, OUT, plt, load_run, check, save
import common  # noqa: E402
common.big()

EDGES = [0, 30, 100, 300, 1000, 3000, 10000, float('inf')]
LABELS = ['< 30', '30–100', '100–300', '300–1k', '1k–3k', '3k–10k', '≥ 10k']
MIN_N = 5
BAND = ('V', 'scram')


def main():
    run = load_run()
    T = run.trees_in('original')
    nb = len(LABELS)
    bins = [[t for t in T if bisect.bisect_right(EDGES, run.size[t]) - 1 == b] for b in range(nb)]
    rows = []
    for b in range(nb):
        for c in MAIN:
            x = np.array([run.time(c, t) for t in bins[b] if run.accepted(c, t)]) * 1e3
            if c == 'xfta':
                x = np.maximum(x, R.XFTA_RES * 1e3)
            q = np.percentile(x, [25, 50, 75]) if len(x) else [np.nan] * 3
            rows.append(dict(bin=LABELS[b], b=b, cfg=c, tool=NAME[c], trees=len(bins[b]), solved=len(x),
                             p25=q[0], median=q[1], p75=q[2]))
    ok = sum(len(x) for x in bins) == len(T) == 1122
    for c in MAIN:
        ok &= check('original %s solved' % c, sum(r['solved'] for r in rows if r['cfg'] == c),
                    'outcomes.original.%s.solved' % c)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'time_vs_size.csv')
    with open(p, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['basic_events', 'trees_in_bin', 'tool', 'solved', 'median_ms', 'p25_ms', 'p75_ms', 'plotted'])
        for r in rows:
            w.writerow([r['bin'], r['trees'], r['tool'], r['solved']] +
                       ['%.6g' % r[k] if r['solved'] else '' for k in ('median', 'p25', 'p75')] +
                       ['yes' if r['solved'] >= MIN_N else 'no'])
    print('wrote', p)
    for r in rows:
        print('%-8s %-10s %3d/%3d  median %9.4g  [%9.4g, %9.4g]' % (r['bin'], r['tool'], r['solved'], r['trees'],
                                                                   r['median'], r['p25'], r['p75']))
    print('counts match summary.json' if ok else 'MISMATCH')

    fig, (ax, bx) = plt.subplots(2, 1, figsize=(5.2, 5.5), sharex=True, gridspec_kw={'height_ratios': [2.1, 1]})
    fig.subplots_adjust(left=0.2, right=0.975, bottom=0.165, top=0.85, hspace=0.12)
    xs = np.arange(nb)
    off = {c: (i - 3) * 0.05 for i, c in enumerate(MAIN)}   # small horizontal offsets against overplotting
    for c in MAIN[::-1]:
        rc = [r for r in rows if r['cfg'] == c]
        sel = [r for r in rc if r['solved'] >= MIN_N]
        x = np.array([r['b'] for r in sel]) + off[c]
        if c in BAND:
            ax.fill_between(x, [r['p25'] for r in sel], [r['p75'] for r in sel], color=to_rgba(COL[c], 0.15), lw=0,
                            zorder=1)
        ax.plot(x, [r['median'] for r in sel], color=COL[c], lw=1.4, marker=MK[c], ms=5.5, mec='white', mew=0.5,
                zorder=4 if c == 'V' else 3)
        bx.plot(xs + off[c], [100 * r['solved'] / r['trees'] for r in rc], color=COL[c], lw=1.2, marker=MK[c],
                ms=4.5, mec='white', mew=0.4, zorder=4 if c == 'V' else 3)
    ax.set_yscale('log')
    ax.set_ylim(0.03, 3e4)
    ax.set_yticks([0.1, 1, 10, 100, 1e3, 1e4])
    ax.set_yticklabels(['0.1', '1', '10', '100', '1,000', '10,000'])
    ax.minorticks_off()
    ax.set_ylabel('median compute time\nper solved tree (ms)')
    ax.grid(True, lw=0.5, color=GRID)
    ax.set_axisbelow(True)
    for b in range(nb):
        ax.text(b, 1.02, '%d' % len(bins[b]), transform=ax.get_xaxis_transform(), ha='center', va='bottom',
                fontsize=9.5, color=INK2)
    ax.text(-0.75, 1.02, 'trees:', transform=ax.get_xaxis_transform(), ha='right', va='bottom', fontsize=9.5,
            color=INK2)
    bx.set_ylim(0, 105)
    bx.set_yticks([0, 50, 100])
    bx.set_ylabel('solved (%)')
    bx.grid(True, lw=0.5, color=GRID)
    bx.set_axisbelow(True)
    bx.set_xticks(xs)
    bx.set_xticklabels(LABELS)
    bx.set_xlim(-0.4, nb - 0.6)
    bx.set_xlabel('basic events per tree')
    h = [Line2D([], [], color=COL[c], lw=1.4, marker=MK[c], ms=5.5, mec='white', mew=0.5) for c in MAIN]
    fig.legend(h, [NAME[c] for c in MAIN], ncol=4, loc='upper center', bbox_to_anchor=(0.55, 1.0), frameon=False,
               fontsize=9.5, handlelength=1.6, columnspacing=0.9, handletextpad=0.4)
    fig.text(0.01, 0.005, 'Band: 25th–75th percentile (VibeFTA, SCRAM). Points need ≥ 5 solved trees.\n'
             'XFTA: clock in 10 ms steps; readings of 0 drawn at 10 ms.', fontsize=9, color=INK2, ha='left',
             va='bottom')
    save(fig, 'time_vs_size')


if __name__ == '__main__':
    main()
