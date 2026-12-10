"""Figure solved_vs_time: trees solved within a compute-time limit per tree, one line per tool.

Left: the 1,122 original trees with direct labels; right: CCF-expanded (94) and fresh (242) trees, small.
XFTA reports 10 ms clock steps; its readings of 0.00 s are drawn at 10 ms (as figs_rerun did).
Run: python3 bench/analysis/paper_figs/solved_vs_time.py
"""
import numpy as np

from common import regrouped, summary, R, COL, NAME, MAIN, INK, INK2, plt, load_run, check, save
import common  # noqa: E402
common.big()

XMIN, XMAX = 1e-5, 60.0


def times(run, c, T):
    return np.sort([max(run.time(c, t), R.XFTA_RES if c == 'xfta' else 0.0) for t in T if run.accepted(c, t)])


def curve(ax, v, c, lw):
    if c == 'xfta':   # below its 10 ms clock resolution XFTA gives no time: no curve left of 10 ms
        k = int((v <= R.XFTA_RES).sum())
        x = np.r_[R.XFTA_RES, v[k:], XMAX]
        y = np.r_[k, np.arange(k + 1, len(v) + 1), len(v)]
    else:
        x = np.r_[XMIN, v, XMAX]
        y = np.r_[0, np.arange(1, len(v) + 1), len(v)]
    ax.step(x, y, where='post', color=COL[c], lw=lw, solid_joinstyle='miter', zorder=3 if c == 'V' else 2)


def spread(ys, gap):
    """Label positions: sorted, at least gap apart, as close to the line ends as possible."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    pos = [ys[i] for i in order]
    for _ in range(200):
        moved = False
        for k in range(1, len(pos)):
            if pos[k] - pos[k - 1] < gap:
                mid = (pos[k] + pos[k - 1]) / 2
                pos[k - 1], pos[k] = mid - gap / 2, mid + gap / 2
                moved = True
        if not moved:
            break
    out = [0] * len(ys)
    for k, i in enumerate(order):
        out[i] = pos[k]
    return out


def main():
    run = load_run()
    ccf, native = regrouped(run)   # 126 CCF-expanded (94 original sets + 32 fresh), 210 native fresh
    sets = [('original', run.trees_in('original')), ('ccfx', ccf), ('fresh', native)]
    num = summary()
    both = {}   # the two insets together = the CCF-expanded and fresh sets of summary.json
    fig = plt.figure(figsize=(5.5, 3.5))
    ax = fig.add_axes([0.115, 0.135, 0.37, 0.845])
    small = [fig.add_axes([0.80, 0.615, 0.185, 0.27]), fig.add_axes([0.80, 0.135, 0.185, 0.27])]
    ok = True
    for (s, T), a in zip(sets, [ax] + small):
        n = {}
        for c in MAIN[::-1]:
            v = times(run, c, T)
            n[c] = len(v)
            curve(a, v, c, 1.6 if a is ax else 1.1)
            if s == 'original':
                ok &= check('%s %s solved' % (s, c), len(v), 'outcomes.%s.%s.solved' % (s, c))
                if c != 'xfta':
                    for th in (1e-3, 1e-2, 0.1, 1, 10):
                        ok &= check('%s %s <= %g s' % (s, c, th), int((v <= th).sum()),
                                    'curve.%s.%s.le_%gs' % (s, c, th))
            else:
                for th in (1e-3, 1e-2, 0.1, 1, 10, 60):
                    both[(c, th)] = both.get((c, th), 0) + int((v <= th).sum())
        a.set_xscale('log')
        a.set_xlim(XMIN, XMAX)
        a.grid(True, which='major', lw=0.5)
        a.set_axisbelow(True)
        if a is ax:
            a.set_xlim(1e-4, XMAX)
            a.set_xticks([1e-4, 1e-3, 1e-2, 0.1, 1, 10, 60])
            a.set_xticklabels(['0.1 ms', '', '10 ms', '', '1 s', '', '60 s'])
            a.minorticks_off()
            a.set_ylim(0, 800)
            a.set_ylabel('original fault trees solved (of 1,122)')
            a.set_xlabel('compute-time limit per tree')
            ys = [n[c] for c in MAIN]
            pos = spread(ys, 46)
            for c, y, p in zip(MAIN, ys, pos):
                a.annotate('%s %d' % (NAME[c], y), xy=(XMAX, y), xytext=(XMAX * 3, p), textcoords='data',
                           fontsize=10, color=INK, va='center', ha='left', annotation_clip=False,
                           arrowprops=dict(arrowstyle='-', color=COL[c], lw=1.0, shrinkA=0, shrinkB=1))
            a.annotate('XFTA: 10 ms\nclock steps; zeros\ndrawn at 10 ms',
                       xy=(R.XFTA_RES * 1.05, 268), xytext=(0.12, 235), fontsize=9.5, color=INK2, va='top', ha='left',
                       arrowprops=dict(arrowstyle='-', color='#aaaaaa', lw=0.6, shrinkA=1, shrinkB=1))
        else:
            a.set_xticks([1e-5, 1e-3, 1e-1, 10])
            a.set_xticklabels(['', '1 ms', '', '10 s'])
            a.tick_params(labelsize=9.5)
            a.text(-0.3, 1.04, ('CCF-expanded\nfault trees (of %d)' if s == 'ccfx' else 'fresh fault trees\n(of %d)')
                   % len(T), transform=a.transAxes, fontsize=9.5, color=INK, ha='left', va='bottom')
            a.set_ylim(0, 100 if s == 'ccfx' else 95)
            a.set_yticks([0, 50])
            a.tick_params(axis='y', pad=1)
    fig.text(0.985, 0.01, 'compute-time limit', fontsize=10, color=INK, ha='right', va='bottom')
    for (c, th), v in both.items():
        if c != 'xfta':
            ref = sum(num['curve.%s.%s.le_%gs' % (g, c, th)]['value'] for g in ('ccfx', 'fresh'))
            if v != ref:
                ok = False
                print('DIFF insets %s <= %g s: %d vs %d' % (c, th, v, ref))
    save(fig, 'solved_vs_time')
    print('all numbers match summary.json' if ok else 'MISMATCH, see DIFF lines')


if __name__ == '__main__':
    main()
