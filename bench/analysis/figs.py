"""Figures of the rerun analysis (called by analyze.py)."""
import math
import os

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

import rules as R  # noqa: E402
from rules import NAME, MAIN, ORDERS, SETS, SET_NAME, BINS, XFTA_RES, ratio, size_bin, group_of_tree  # noqa: E402

plt.rcParams.update({'font.size': 8, 'font.family': 'serif', 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.edgecolor': '#888', 'axes.linewidth': 0.6, 'grid.color': '#e4e4e4', 'grid.linewidth': 0.5,
                     'pdf.fonttype': 42})
COL = {'V': '#2a78d6', 'scram': '#eb6834', 'scram-cpp': '#1baf7a', 'praxis': '#eda100', 'storm-t': '#e87ba4',
       'coyan': '#008300', 'xfta': '#6250d6', 'S-topo': '#eb6834'}
MK = {'V': 'o', 'scram': 's', 'scram-cpp': '^', 'praxis': 'D', 'storm-t': 'v', 'coyan': 'P', 'xfta': 'X'}
ORD_COL = ['#7fb0ea', '#9aa0a6', '#c6a15b', '#5aa9a0', '#b07cc6', '#d08b6a']


def _save(fig, d, name, interim, written):
    if interim:
        fig.text(0.5, 0.5, 'INTERIM — partial records', fontsize=22, color='#d00', alpha=0.15, ha='center',
                 va='center', rotation=20, transform=fig.transFigure)
    fig.savefig(os.path.join(d, name + '.pdf'), bbox_inches='tight')
    fig.savefig(os.path.join(d, name + '.png'), dpi=160, bbox_inches='tight')
    plt.close(fig)
    written.append(name)


def _labels_right(ax, items, x, gap):
    ys = []
    for n, txt in sorted(items):
        y = n if not ys or n - ys[-1] >= gap else ys[-1] + gap
        ys.append(y)
        ax.text(x, y, txt, fontsize=6.5, va='center', color='#333')


def _times(run, c, T):
    return np.sort([max(run.time(c, t), XFTA_RES if run.p.tool[c] == 'xfta' else 1e-7)
                    for t in T if run.accepted(c, t)])


def solved_curves(run, d, interim, written):
    for s in SETS:
        T = run.trees_in(s)
        if not T:
            continue
        fig, ax = plt.subplots(figsize=(4.6, 3.3))
        it = []
        for c in MAIN:
            v = _times(run, c, T)
            if len(v):
                ax.step(np.r_[v, 60], np.r_[np.arange(1, len(v) + 1), len(v)], where='post', color=COL[c], lw=1.4)
            it.append((len(v), '%s (%d)' % (NAME[c], len(v))))
        _labels_right(ax, it, 75, max(4, len(T) / 45))
        ax.set_xscale('log'); ax.set_xlim(1e-5, 60); ax.grid(True)
        ax.set_xlabel('compute-time limit per tree (s)')
        ax.set_ylabel('trees solved (of %s)' % '{:,}'.format(len(T)))
        ax.set_title('%s trees' % SET_NAME[s], fontsize=8)
        ax.text(1.2e-2, len(T) * 0.03, 'XFTA: 10 ms clock steps;\nreadings of 0 drawn at 10 ms', fontsize=6, color='#777')
        _save(fig, d, 'solved_vs_time_%s' % s, interim, written)


def ratio_by_size(run, d, interim, written):
    comp = ['scram', 'scram-cpp', 'praxis', 'storm-t', 'coyan', 'xfta']
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.8), sharey=True)
    w = 0.8 / len(comp)
    for ax, s in zip(axs, SETS):
        T = run.trees_in(s)
        for bi in range(len(BINS)):
            TT = [t for t in T if size_bin(run.size[t]) == bi]
            for k, c in enumerate(comp):
                r = ratio(run, c, 'V', TT, min_n=5)
                if not r:
                    continue
                x = bi - 0.4 + w * (k + 0.5)
                ax.plot([x, x], [r['lo'], r['hi']], color=COL[c], lw=1)
                ax.plot(x, r['gm'], MK[c], color=COL[c], ms=3.5)
                ax.text(x, r['hi'] * 1.15, str(r['n']), fontsize=4.5, ha='center', va='bottom', color='#555', rotation=90)
        ax.axhline(1, color='#333', lw=0.7); ax.set_yscale('log'); ax.grid(True, axis='y')
        ax.set_xticks(range(len(BINS))); ax.set_xticklabels([b[2] for b in BINS])
        ax.set_xlabel('basic events'); ax.set_title(SET_NAME[s], fontsize=8)
    axs[0].set_ylabel('time ratio tool / VibeFTA\n(geom. mean, 95 % CI)')
    axs[0].text(-0.45, 0.85, 'VibeFTA slower', fontsize=6, color='#555', ha='left', va='top')
    axs[0].text(-0.45, 1.18, 'VibeFTA faster', fontsize=6, color='#555', ha='left', va='bottom')
    fig.legend(handles=[plt.Line2D([], [], marker=MK[c], color=COL[c], lw=1, ms=4) for c in comp],
               labels=[NAME[c] for c in comp], ncol=6, frameon=False, fontsize=6.5, loc='lower center',
               bbox_to_anchor=(0.5, 0.98), title='number above a point = trees both solve', title_fontsize=6.5)
    _save(fig, d, 'ratio_by_size', interim, written)


def fresh_vs_original(run, d, interim, written):
    groups = sorted({group_of_tree(t) for t in run.trees_in('fresh') if group_of_tree(t)}) + ['all']
    fig, ax = plt.subplots(figsize=(6.5, 2.6))
    xt = []
    for i, g in enumerate(groups):
        for j, (s, col) in enumerate((('original', '#9aa0a6'), ('fresh', '#2a78d6'))):
            sets = ('original', 'ccfx') if s == 'original' else ('fresh',)
            T = [t for t in run.trees if run.set_of(t) in sets and group_of_tree(t) and (g == 'all' or group_of_tree(t) == g)]
            r = ratio(run, 'scram', 'V', T)
            if not r:
                continue
            x = i + (j - 0.5) * 0.3
            ax.plot([x, x], [r['lo'], r['hi']], color=col, lw=1.2)
            ax.plot(x, r['gm'], 'o', color=col, ms=4)
            ax.text(x, r['hi'] * 1.12, str(r['n']), fontsize=5, ha='center', va='bottom', color='#555')
        xt.append(g)
    ax.axhline(1, color='#333', lw=0.7); ax.set_yscale('log'); ax.grid(True, axis='y')
    ax.set_xticks(range(len(xt))); ax.set_xticklabels(xt, rotation=30, ha='right', fontsize=6.5)
    ax.set_ylabel('time ratio SCRAM / VibeFTA\n(geom. mean, 95 % CI)')
    ax.legend(handles=[plt.Line2D([], [], marker='o', color=c, lw=1, ms=4) for c in ('#9aa0a6', '#2a78d6')],
              labels=['original trees', 'fresh (held-out) trees'], frameon=False, fontsize=6.5, ncol=2,
              loc='lower center', bbox_to_anchor=(0.5, 1.0))
    _save(fig, d, 'fresh_vs_original', interim, written)


def orders_curves(run, d, interim, written):
    T = run.trees
    fig, ax = plt.subplots(figsize=(4.6, 3.3))
    it = []
    cfgs = [c for c in ['V'] + ORDERS + ['S-topo', 'scram'] if c in run.cfgs]
    for k, c in enumerate(cfgs):
        v = _times(run, c, T)
        col = COL['V'] if c == 'V' else COL['scram'] if c == 'scram' else '#333' if c == 'S-topo' else ORD_COL[ORDERS.index(c)]
        ls = '--' if c == 'S-topo' else '-'
        if len(v):
            ax.step(np.r_[v, 60], np.r_[np.arange(1, len(v) + 1), len(v)], where='post', color=col, lw=1.2, ls=ls)
        it.append((len(v), '%s (%d)' % (NAME[c], len(v))))
    _labels_right(ax, it, 75, max(4, len(T) / 50))
    ax.set_xscale('log'); ax.set_xlim(1e-5, 60); ax.grid(True)
    ax.set_xlabel('compute-time limit per tree (s)'); ax.set_ylabel('trees solved (of %s)' % '{:,}'.format(len(T)))
    _save(fig, d, 'orders_solved_vs_time', interim, written)


def bdd_sizes(sz, d, interim, written):
    if not sz:
        return
    panels = [k for k in (('S-topo', 'bddNodesCreated', 'bdd_vertices_created'),
                          ('V', 'bddNodesCreated', 'bdd_vertices_created')) if k in sz]
    if not panels:
        return
    fig, axs = plt.subplots(1, len(panels), figsize=(3.3 * len(panels), 3.0), squeeze=False)
    for ax, k in zip(axs[0], panels):
        a, b = np.array(sz[k]).T
        ax.loglog(b, a, '.', ms=2.5, color=COL.get(k[0], '#2a78d6'), alpha=0.6)
        lo, hi = min(a.min(), b.min()), max(a.max(), b.max())
        ax.plot([lo, hi], [lo, hi], color='#333', lw=0.7)
        ax.set_xlabel('SCRAM: BDD vertices created')
        ax.set_ylabel('%s: BDD nodes created' % ('VibeFTA' if k[0] == 'V' else 'VibeFTA with SCRAM order'))
        ax.grid(True)
        ax.set_title('%s (%d trees)' % (NAME[k[0]], len(a)), fontsize=8)
    _save(fig, d, 'bdd_sizes', interim, written)


def breakdown(bd, d, interim, written):
    if not bd:
        return
    PH, res = bd
    COLS = ['#2a78d6', '#eda100', '#eb6834', '#1baf7a', '#b5b4ae']
    fig, ax = plt.subplots(figsize=(5, 2.8))
    for x, (lab, n, med, sh) in enumerate(res):
        b = 0
        for i, s in enumerate(sh):
            ax.bar(x, s, bottom=b, width=0.7, color=COLS[i], edgecolor='white', linewidth=1.0)
            if s >= 7:
                ax.text(x, b + s / 2, '%d' % round(s), ha='center', va='center', fontsize=6.5,
                        color='white' if i in (0, 2) else '#222')
            b += s
    ax.set_xticks(range(len(res))); ax.set_xticklabels(['%s\n%d trees' % (r[0], r[1]) for r in res], fontsize=6.5)
    ax.set_ylim(0, 100); ax.set_ylabel('share of summed compute time (%)')
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in COLS], labels=PH, ncol=3, frameon=False,
              fontsize=6.5, loc='lower center', bbox_to_anchor=(0.5, 1.02))
    _save(fig, d, 'time_breakdown', interim, written)


def make_all(run, d, interim, sz, bd):
    written = []
    solved_curves(run, d, interim, written)
    ratio_by_size(run, d, interim, written)
    fresh_vs_original(run, d, interim, written)
    orders_curves(run, d, interim, written)
    bdd_sizes(sz, d, interim, written)
    breakdown(bd, d, interim, written)
    return written
