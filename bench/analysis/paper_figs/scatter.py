"""Figure scatter: per original tree that both VibeFTA and SCRAM solve, compute time of VibeFTA (x) against
SCRAM (y), log-log, equal axes, size classes by color and marker. Trees that only one tool or neither solves
are counted in a text box, not drawn (no time is invented for a timeout, memory exhaustion or error).
Review2: 13-statistics.md A50-A51, 16-figures.md section 1.
Run: python3 bench/analysis/paper_figs/scatter.py
"""
import collections as Cn

import numpy as np
from matplotlib.lines import Line2D

from common import R, INK, INK2, plt, load_run, check, save

LO, HI = 5e-5, 60.0
CLS_COL = ['#A68ADB', '#6D49BC', '#2E1268']   # one hue, light -> dark: < 300, 300-999, >= 1000 basic events
CLS_MK = ['o', 's', '^']
CLS_LAB = ['< 300', '300–999', '≥ 1000']


def main():
    run = load_run()
    T = run.trees_in('original')
    cnt = Cn.Counter()
    pts = {k: [] for k in range(3)}
    for t in T:
        a, b = run.accepted('V', t), run.accepted('scram', t)
        cnt[(a, b)] += 1
        if a and b:
            pts[R.size_bin(run.size[t])].append((run.time('V', t), run.time('scram', t)))
    both, onlyV, onlyS, neither = cnt[(True, True)], cnt[(True, False)], cnt[(False, True)], cnt[(False, False)]
    allp = [p for k in pts for p in pts[k]]
    q = np.array([s / v for v, s in allp])
    st = {'V faster': int((q > 1).sum()), 'SCRAM faster': int((q < 1).sum()), 'V >=10x': int((q >= 10).sum()),
          'SCRAM >=10x': int((q <= 0.1).sum()), 'min': min(min(p) for p in allp), 'max': max(max(p) for p in allp)}
    for k in range(3):
        qk = np.array([s / v for v, s in pts[k]])
        st['class %d' % k] = (len(qk), int((qk > 1).sum()))
    print('both %d, only VibeFTA %d, only SCRAM %d, neither %d' % (both, onlyV, onlyS, neither), st)
    ok = check('original V solved', both + onlyV, 'outcomes.original.V.solved')
    ok &= check('original scram solved', both + onlyS, 'outcomes.original.scram.solved')
    ok &= both + onlyV + onlyS + neither == len(T) == 1122
    r = R.ratio(run, 'scram', 'V', T)
    ok &= check('ratio scram/V original', r['gm'], 'ratio.original.scram_over_V.all')
    print('all numbers match summary.json' if ok else 'MISMATCH')

    fig = plt.figure(figsize=(5.5, 3.0))
    ax = fig.add_axes([0.115, 0.145, 0.475, 0.475 * 5.5 / 3.0 * 0.95])
    for k in range(3):
        x, y = np.array(pts[k]).T
        ax.scatter(x, y, s=10, marker=CLS_MK[k], c=CLS_COL[k], edgecolors='white', linewidths=0.25, zorder=3)
    g = np.array([LO, HI])
    ax.plot(g, g, color='#333333', lw=0.8, zorder=2)
    for f in (10, 0.1):
        ax.plot(g, g * f, color='#999999', lw=0.6, ls=(0, (4, 3)), zorder=2)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xlim(LO, HI)
    ax.set_ylim(LO, HI)
    ax.set_aspect('equal')
    ticks = [1e-4, 1e-3, 1e-2, 0.1, 1, 10]
    lab = ['0.1 ms', '1 ms', '10 ms', '0.1 s', '1 s', '10 s']
    ax.set_xticks(ticks)
    ax.set_xticklabels(lab)
    ax.set_yticks(ticks)
    ax.set_yticklabels(lab)
    ax.minorticks_off()
    ax.grid(True, lw=0.4, color='#ececec')
    ax.set_axisbelow(True)
    ax.set_xlabel('VibeFTA compute time')
    ax.set_ylabel('SCRAM compute time')
    box = dict(boxstyle='square,pad=0.15', fc='white', ec='none', alpha=0.85)
    ax.text(7.0, 7.0 / 1.5, 'equal time', rotation=45, fontsize=7, color=INK, ha='left', va='top',
            rotation_mode='anchor')
    ax.text(7e-5, 7e-4 * 1.5, '10×', rotation=45, fontsize=7, color=INK2, ha='left', va='bottom',
            rotation_mode='anchor')
    ax.text(12.0, 1.2 / 1.4, '10×', rotation=45, fontsize=7, color=INK2, ha='left', va='top', rotation_mode='anchor')
    ax.text(7e-5, 40, 'above the line:\nVibeFTA faster', fontsize=7.5, color=INK, ha='left', va='top', bbox=box,
            zorder=4)
    ax.text(45, 7e-5, 'below:\nSCRAM faster', fontsize=7.5, color=INK, ha='right', va='bottom', bbox=box, zorder=4)
    # right side: size classes and the outcome counts
    h = [Line2D([], [], ls='', marker=CLS_MK[k], color=CLS_COL[k], markeredgecolor='white', markeredgewidth=0.3,
                ms=6) for k in range(3)]
    fig.legend(h, ['%s  (%d trees)' % (CLS_LAB[k], len(pts[k])) for k in range(3)], title='basic events per tree',
               loc='upper left', bbox_to_anchor=(0.635, 0.965), frameon=False, fontsize=8, title_fontsize=8,
               handletextpad=0.4, alignment='left')
    rows = [('Original trees', '{:,}'.format(len(T))), ('both solve (drawn)', str(both)),
            ('only VibeFTA solves', str(onlyV)), ('only SCRAM solves', str(onlyS)), ('neither solves', str(neither))]
    y0 = 0.50
    fig.patches.append(plt.Rectangle((0.635, y0 - 0.345), 0.35, 0.375, transform=fig.transFigure, fc='#f6f6f6',
                                     ec='#cccccc', lw=0.6, zorder=0))
    for i, (a, b) in enumerate(rows):
        yy = y0 - 0.07 * i
        w = 'bold' if i == 0 else 'normal'
        fig.text(0.65, yy, a, fontsize=8, color=INK, ha='left', va='top', weight=w)
        fig.text(0.97, yy, b, fontsize=8, color=INK, ha='right', va='top', weight=w)
    save(fig, 'scatter')
    return st


if __name__ == '__main__':
    main()
