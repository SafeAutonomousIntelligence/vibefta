#!/usr/bin/env python3
"""Figures for the final-run report (parts a and c) from final_report.py's summary.json / trees.json.
Usage: final_figs.py <report dir>"""
import json, math, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

D = sys.argv[1]
S = json.load(open(os.path.join(D, 'summary.json')))
T = json.load(open(os.path.join(D, 'trees.json')))
size, corp = T['size'], T['corpus']
TREES = sorted(size)
plt.rcParams.update({'font.size': 8, 'font.family': 'serif', 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.edgecolor': '#888', 'axes.linewidth': 0.6, 'grid.color': '#e4e4e4', 'grid.linewidth': 0.5})
NAME = {'V1': 'VibeFTA V1', 'V2': 'VibeFTA V2 (p0)', 'V3-U': 'VibeFTA U', 'scram': 'SCRAM', 'scram-cpp': 'SCRAM-CPP',
        'praxis': 'PRAXIS', 'praxis-best': 'PRAXIS best', 'storm-t': 'Storm-dft', 'coyan': 'Coyan+GPMC',
        'coyan-d4': 'Coyan+d4', 'xfta': 'XFTA'}
MAIN = ['V3-U', 'V2', 'scram', 'scram-cpp', 'praxis', 'storm-t', 'coyan', 'xfta']
COL = dict(zip(MAIN, ['#2a78d6', '#7fb0ea', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6']))
MK = dict(zip(MAIN, ['o', 'o', 's', '^', 'D', 'v', 'P', 'X']))
LS = {c: (':' if c == 'V2' else '-') for c in MAIN}


def sol(c, key='compute'):
    return {t: max(v[key], 5e-3 if (c == 'xfta' and key == 'compute') else 1e-7)
            for t, v in S[c].items() if v['status'] == 'solved'}


def save(fig, name):
    for ext in ('pdf', 'png'):
        fig.savefig(os.path.join(D, name + '.' + ext), dpi=200, bbox_inches='tight')
    plt.close(fig)


def labels_right(ax, items, x, gap):
    ys = []
    for n, txt in sorted(items):
        y = n if not ys or n - ys[-1] >= gap else ys[-1] + gap
        ys.append(y)
        ax.text(x, y, txt, fontsize=6.5, va='center', color='#333')


# F1 versions
fig, ax = plt.subplots(figsize=(3.4, 2.6))
vc = {'V1': '#b5b4ae', 'V2': '#eb6834', 'V3-U': '#2a78d6'}
it = []
for c in ['V1', 'V2', 'V3-U']:
    v = np.sort(list(sol(c).values()))
    ax.step(np.r_[v, 60], np.r_[np.arange(1, len(v) + 1), len(v)], where='post', color=vc[c], lw=1.5)
    it.append((len(v), '%s (%d)' % (NAME[c], len(v))))
labels_right(ax, it, 75, 22)
ax.set_xscale('log'); ax.set_xlim(1e-4, 60); ax.grid(True)
ax.set_xlabel('compute-time limit per tree (s)'); ax.set_ylabel('trees solved (of 1,122)')
save(fig, 'F1_versions')

# F2 solved vs time, compute and wall
fig, axs = plt.subplots(1, 2, figsize=(7, 3.0), sharey=True)
for j, (ax, key, ti) in enumerate(zip(axs, ['compute', 'wall'], ['compute time (tool clocks)', 'wall time (whole process)'])):
    it = []
    for c in MAIN:
        v = np.sort(list(sol(c, key).values()))
        ax.step(np.r_[v, 60], np.r_[np.arange(1, len(v) + 1), len(v)], where='post', color=COL[c], lw=1.4, ls=LS[c])
        it.append((len(v), NAME[c]))
    labels_right(ax, it, 75, 20)
    ax.set_xscale('log'); ax.set_xlim(1e-5 if key == 'compute' else 1e-3, 60); ax.grid(True)
    ax.set_xlabel('time limit per tree (s)'); ax.set_title(ti, fontsize=8, loc='left')
axs[0].set_ylabel('trees solved (of 1,122)')
axs[0].text(6e-3, 25, 'XFTA clock: 10 ms steps', fontsize=6, color='#777')
fig.subplots_adjust(wspace=0.5)
save(fig, 'F2_solved_vs_time')

# F3 pairwise vs U
others = ['V2', 'scram', 'scram-cpp', 'praxis', 'praxis-best', 'storm-t', 'coyan', 'coyan-d4', 'xfta']
fig, axs = plt.subplots(3, 3, figsize=(7, 6.6), sharex=True, sharey=True)
F = sol('V3-U')
NS = 150
for ax, c in zip(axs.flat, others):
    G = sol(c)
    xs, ys = [], []
    for t in TREES:
        if S[c][t]['status'] == 'n/a':
            continue
        x = F.get(t, NS); y = G.get(t, NS)
        if x == NS and y == NS:
            continue
        xs.append(x); ys.append(y)
    ax.scatter(xs, ys, s=5, color='#2a78d6', alpha=0.45, linewidths=0)
    ax.plot([1e-5, 60], [1e-5, 60], color='#555', lw=0.7)
    for f in (10, 0.1):
        ax.plot([1e-5, 60], [1e-5 * f, 60 * f], color='#aaa', lw=0.5, ls='--')
    ax.set_xscale('log'); ax.set_yscale('log'); ax.set_xlim(1e-5, 300); ax.set_ylim(1e-5, 300)
    ax.axhline(100, color='#ddd', lw=0.5); ax.axvline(100, color='#ddd', lw=0.5)
    up = sum(y > x for x, y in zip(xs, ys)); dn = sum(y < x for x, y in zip(xs, ys))
    ax.set_title(NAME[c], fontsize=7.5, loc='left')
    ax.text(1.5e-5, 20, 'above: %d\nbelow: %d' % (up, dn), fontsize=6, va='top', color='#444')
    tk = [1e-4, 1e-2, 1, NS]
    ax.set_xticks(tk); ax.set_xticklabels(['0.1ms', '10ms', '1s', 'n.s.'])
    ax.set_yticks(tk); ax.set_yticklabels(['0.1ms', '10ms', '1s', 'n.s.'])
    ax.tick_params(labelsize=6.5)
for ax in axs[-1]:
    ax.set_xlabel('VibeFTA U compute time')
for ax in axs[:, 0]:
    ax.set_ylabel('tool compute time')
fig.tight_layout()
save(fig, 'F3_pairwise_vs_U')

# F4 basic events vs time, 4 tools, not-solved band
fig, ax = plt.subplots(figsize=(7, 4.3))
rng = np.random.default_rng(2)
four = ['V3-U', 'scram', 'praxis', 'storm-t']
for c in reversed(four):
    G = sol(c)
    tr = [t for t in TREES if S[c][t]['status'] != 'n/a']
    x = np.array([size[t][0] for t in tr], float) * np.exp(rng.uniform(-.05, .05, len(tr)))
    y = np.array([G[t] if t in G else NS * math.exp(rng.uniform(-.25, .25)) for t in tr])
    ax.scatter(x, y, s=8, color=COL[c], marker=MK[c], alpha=0.5, linewidths=0,
               label='%s (%d solved)' % (NAME[c], len(G)))
ax.axhline(60, color='#888', lw=0.6, ls=':'); ax.axhline(95, color='#ccc', lw=0.5)
ax.set_xscale('log'); ax.set_yscale('log'); ax.set_ylim(2e-5, 320)
ax.set_yticks([1e-4, 1e-3, 1e-2, 1e-1, 1, 10, 60, NS])
ax.set_yticklabels(['0.1 ms', '1 ms', '10 ms', '0.1 s', '1 s', '10 s', '60 s', 'not solved'])
ax.set_xlabel('basic events'); ax.set_ylabel('compute time'); ax.grid(True)
h, l = ax.get_legend_handles_labels()
ax.legend(h[::-1], l[::-1], ncol=4, frameon=False, fontsize=7, loc='lower center', bbox_to_anchor=(0.5, 1.0), markerscale=1.6)
save(fig, 'F4_basic_events_vs_time')

# F5 ratio by basic-event class vs U
edges = [0, 30, 100, 300, 1000, 3000, 1e9]; labs = ['< 30', '30–100', '100–300', '300–1k', '1k–3k', '> 3k']
comp = ['scram', 'scram-cpp', 'praxis', 'storm-t', 'coyan', 'xfta']
fig, ax = plt.subplots(figsize=(7, 3.0))
w = 0.8 / len(comp)
for bi in range(len(labs)):
    for k, c in enumerate(comp):
        G = S[c]
        com = [t for t in TREES if edges[bi] <= size[t][0] < edges[bi + 1] and t in F and G[t]['status'] == 'solved'
               and (c != 'xfta' or G[t]['compute'] >= 0.01)]
        if len(com) < 5:
            continue
        r = np.log([G[t]['compute'] / F[t] for t in com])
        bs = np.random.default_rng(1).integers(0, len(r), (2000, len(r)))
        m = r[bs].mean(axis=1)
        g, lo, hi = math.exp(r.mean()), math.exp(np.percentile(m, 2.5)), math.exp(np.percentile(m, 97.5))
        x = bi - 0.4 + w * (k + 0.5)
        ax.plot([x, x], [lo, hi], color=COL[c], lw=1); ax.plot(x, g, MK[c], color=COL[c], ms=4)
ax.axhline(1, color='#333', lw=0.7); ax.set_yscale('log'); ax.grid(True, axis='y')
n_cls = [sum(1 for t in TREES if edges[i] <= size[t][0] < edges[i + 1]) for i in range(len(labs))]
ax.set_xticks(range(len(labs))); ax.set_xticklabels(['%s\n(%d trees)' % (l, n) for l, n in zip(labs, n_cls)])
ax.set_xlabel('basic events')
ax.set_ylabel('time ratio tool / VibeFTA U\n(geom. mean, 95 % CI)')
ax.text(-0.45, 1.25, 'tool slower', fontsize=6.5, color='#555'); ax.text(-0.45, 0.8, 'tool faster', fontsize=6.5, color='#555', va='top')
ax.legend(handles=[plt.Line2D([], [], marker=MK[c], color=COL[c], lw=1, ms=4) for c in comp],
          labels=[NAME[c] for c in comp], ncol=6, frameon=False, fontsize=6.5, loc='lower center', bbox_to_anchor=(0.5, 1.0))
save(fig, 'F5_ratio_by_size')

# F6 share solved per size class (of all trees; n/a counts as unsolved)
fig, ax = plt.subplots(figsize=(7, 2.8))
for c in MAIN:
    ys = [100 * sum(1 for t in TREES if edges[i] <= size[t][0] < edges[i + 1] and S[c][t]['status'] == 'solved') / n_cls[i]
          for i in range(len(labs))]
    ax.plot(range(len(labs)), ys, marker=MK[c], color=COL[c], lw=1.3, ms=4, ls=LS[c], label=NAME[c])
ax.set_xticks(range(len(labs))); ax.set_xticklabels(['%s\n(%d trees)' % (l, n) for l, n in zip(labs, n_cls)])
ax.set_xlabel('basic events'); ax.set_ylabel('trees solved (%)'); ax.set_ylim(0, 102); ax.grid(True, axis='y')
ax.legend(ncol=4, frameon=False, fontsize=6.5, loc='lower center', bbox_to_anchor=(0.5, 1.0))
save(fig, 'F6_solved_share_by_size')
print('figures written to', D)
