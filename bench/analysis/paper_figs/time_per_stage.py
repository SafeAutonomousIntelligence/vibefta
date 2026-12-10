"""Figure time_per_stage: VibeFTA's compute time split by step, per size class (basic events, as the timing
figure), mean of the per-tree shares; earlier version by class of compute time: time_per_stage_by_time_old.py; all 904 trees VibeFTA solves (original, CCF-expanded, fresh), as analyze.sec_breakdown.

Clocks (record field t = timingMs of the solved repetition with the median compute time):
  Read (set-up)              = instance
  Simplify, modules, orders  = preprocess + retry            (analyze: 'preprocessing')
  Build: unused race attempts = race                         (analyze: 'heuristic race')
  Build: kept attempt        = bddBuild - freeze             (analyze 'BDD build' = bddBuild, incl. freeze)
  Evaluate                   = freeze + evaluate
  not attributed             = analysis - all of the above   (analyze: 'not attributed', identical)
Shares = summed stage time / summed compute time over the trees of the class (as analyze.sec_breakdown).
Run: python3 bench/analysis/paper_figs/time_per_stage.py
"""
import numpy as np

from common import A, R, INK, plt, load_run, check, save, summary
import common  # noqa: E402
common.big()

STAGES = ['Step 1 Read', 'Steps 2–4 Simplify, Find modules, Order',
          'Step 5 Build: race attempts that lost', 'Step 5 Build: winning attempt', 'Step 6 Evaluate',
          'Other (between steps)']
COLS = ['#9E9E9E', '#56B4E9', '#E69F00', '#0072B2', '#009E73', '#E3E3E3']
TXT = ['#111111', '#111111', '#111111', '#FFFFFF', '#FFFFFF', '#111111']
CLS = [(0, 2, '< 2 ms'), (2, 20, '2–20 ms'), (20, 1000, '20 ms–1 s'), (1000, 1e12, '> 1 s')]   # keys of summary.json
SHOW = {'< 2 ms': 'under 2 ms', '> 1 s': 'over 1 s'}   # as sec_breakdown


def parts(t):
    fr = t.get('freeze', 0)
    return [t.get('instance', 0), t.get('preprocess', 0) + t.get('retry', 0), t.get('race', 0),
            t.get('bddBuild', 0) - fr, fr + t.get('evaluate', 0)]


def main():
    run = load_run()
    pairs = [(t, run.A['V'][t]['t']) for t in run.trees if run.accepted('V', t) and run.A['V'][t].get('t')]
    print('trees VibeFTA solves:', len(pairs))
    res = []
    for k, lab in enumerate(['below 300', '300–999', '1,000 or more']):
        sel = [x for t, x in pairs if R.size_bin(run.size[t]) == k]
        # mean over the trees of each tree's own shares (every tree counts equally)
        per = [list(100 * np.array(parts(x)) / x['analysis']) + [100 * (1 - sum(parts(x)) / x['analysis'])]
               for x in sel if x['analysis'] > 0]
        sh = list(np.mean(per, axis=0))
        med = float(np.median([x['analysis'] for x in sel]))
        res.append((lab, len(sel), med, sh))
        print('%-14s n=%d median %.3g ms  ' % (lab, len(sel), med) + '  '.join('%s %.1f' % (s_.split(chr(10))[0], v) for s_, v in zip(STAGES, sh)))
    print('sum of classes:', sum(r[1] for r in res))

    fig, ax = plt.subplots(figsize=(5.5, 3.0))
    fig.subplots_adjust(left=0.21, right=0.985, bottom=0.30, top=0.99)
    y = np.arange(len(res))[::-1]
    for yi, (lab, n, med, sh) in zip(y, res):
        left = 0
        for i, s in enumerate(sh):
            ax.barh(yi, s, left=left, height=0.66, color=COLS[i], edgecolor='white', linewidth=0.8)
            if s >= 5:
                ax.text(left + s / 2, yi, '%d%%' % round(s), ha='center', va='center', fontsize=9.5, color=TXT[i])
            left += s
    ax.set_yticks(y)
    ax.set_yticklabels(['%d trees\n%s\nbasic events' % (n, lab) for lab, n, _, _ in res], fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_xticks([])
    ax.tick_params(axis='y', length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    h = [plt.Rectangle((0, 0), 1, 1, fc=c, ec='#BBBBBB' if c == '#E3E3E3' else c, lw=0.5) for c in COLS]
    fig.legend(h, STAGES, ncol=2, loc='lower center', bbox_to_anchor=(0.5, 0.0), frameon=False, fontsize=9.5,
               handlelength=1.0, handleheight=0.9, columnspacing=0.9, handletextpad=0.4)
    save(fig, 'time_per_stage')
    return res


if __name__ == '__main__':
    main()
