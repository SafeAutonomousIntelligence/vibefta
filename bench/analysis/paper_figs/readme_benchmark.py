"""README figure: VibeFTA's compute time per fault tree against its number of basic events, all 1,458 trees
of the benchmark, by group (docs/img/benchmark.png); unsolved trees marked at the 60 s limit. No other tools."""
import numpy as np
import os
from common import R, load_run, plt, FIGS
run = load_run()
fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=160)
groups = [('original', 'original (1,122)', '#0072B2', 'o'), ('fresh', 'fresh (210)', '#E69F00', 's'),
          ('ccfx', 'CCF-expanded (126)', '#009E73', '^')]
for g, lab, col, mk in groups:
    T = [t for t in run.trees if run.set_of(t) == g and not (g == 'fresh' and t.startswith('ccfx-'))]
    if g == 'ccfx':
        T = [t for t in run.trees if run.set_of(t) == 'ccfx' or (run.set_of(t) == 'fresh' and t.startswith('ccfx-'))]
    s = [t for t in T if run.accepted('V', t)]; u = [t for t in T if not run.accepted('V', t)]
    ax.scatter([run.size[t] for t in s], [1e3 * run.time('V', t) for t in s], s=9, c=col, marker=mk, alpha=.6,
               lw=0, label='%s: %d solved' % (lab, len(s)))
    ax.scatter([run.size[t] for t in u], [9e4] * len(u), s=9, c=col, marker='x', alpha=.35, lw=.8)
ax.axhline(6e4, color='#888888', lw=.8, ls='--'); ax.text(1.6, 6.6e4, '60 s limit', fontsize=8, color='#666666')
ax.text(1.6, 1.25e5, 'not solved within 60 s and 6 GiB (x)', fontsize=8, color='#666666')
ax.set_xscale('log'); ax.set_yscale('log'); ax.set_ylim(0.03, 3e5); ax.set_xlim(1.5, 2e5)
for x in (300, 1000):
    ax.axvline(x, color='#cccccc', lw=.6)
ax.set_xlabel('basic events per fault tree'); ax.set_ylabel('VibeFTA compute time (ms)')
ax.set_title('VibeFTA 1.0 on the benchmark: 1,458 fault trees, 904 solved', fontsize=10, loc='left')
ax.legend(loc='upper left', bbox_to_anchor=(0, 0.93), fontsize=8, frameon=False, markerscale=1.6)
fig.tight_layout()
os.makedirs(FIGS, exist_ok=True)
fig.savefig(os.path.join(FIGS, 'benchmark.png')); print('wrote', os.path.join(FIGS, 'benchmark.png'))   # docs/img/benchmark.png
