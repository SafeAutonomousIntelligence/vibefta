"""Figure orders: what the heuristic race buys.

Rows: the six fixed orders (VibeFTA without the race), then, separated, VibeFTA with SCRAM's order (diagnostic)
and the hindsight best of six (best successful fixed order per tree, known only after running all six).
Left: accepted results of the 1,458 inputs, dashed line = race (904); lost / gained against the race.
Right: geometric mean of per-tree time ratio order / race on the trees both solve (repetitions paired), 95 %
tree-bootstrap CI, dashed line = 1. Numbers from analyze.sec_orders = summary.json = tables_rerun/orders.tex.
Run: python3 bench/analysis/paper_figs/orders.py
"""
import re

from common import A, R, COL, INK, INK2, GRID, plt, load_run, save, summary, TABLES
import common  # noqa: E402
common.big()

BLUE = COL['V']
ROWS = ['O-rsloan-span', 'O-sloan', 'O-force', 'O-force-span', 'O-dfs-shared-first', 'O-dfs', None, 'S-topo', None,
        'vbs']
LABEL = {'O-rsloan-span': 'H6 rsloan-span', 'O-sloan': 'H5 sloan', 'O-force': 'H3 force',
         'O-force-span': 'H4 force-span', 'O-dfs-shared-first': 'H2 dfs-shared-first', 'O-dfs': 'H1 dfs',
         'S-topo': "SCRAM's ordering rule", 'vbs': 'best heuristic per\ntree, in hindsight'}


def tex_numbers():
    out = {}
    for l in open(TABLES + '/orders.tex'):
        f = [x.strip() for x in l.replace(r'\\', '').split('&')]
        if len(f) == 8 and f[1].isdigit():
            m = re.match(r'([\d.]+)', f[6])
            out[f[0]] = tuple(int(x) if x else None for x in f[1:6]) + (float(m.group(1)) if m else None,)
    return out


def data(run):
    o = A.Out(False)
    A.sec_orders(o, run)
    num, ref, tex = o.nums, summary(), tex_numbers()
    ok = True
    for k, v in num.items():
        r = ref[k]['value']
        ok &= (v['value'] == r) if not isinstance(r, float) else abs(v['value'] - r) < 1e-12
    d = {}
    for c in R.ORDERS + ['S-topo']:
        r = num['orders.%s.ratio_over_V' % c]
        n = sum(num['orders.%s.solved.%s' % (c, s)]['value'] for s in R.SETS)
        d[c] = dict(solved=n, lost=num['orders.%s.lost' % c]['value'], gained=num['orders.%s.gained' % c]['value'],
                    gm=r['value'], ci=r['ci95'], n=r['n_trees'])
        row = tex[R.NAME[c]]
        ok &= sum(row[:3]) == n and row[3] == d[c]['lost'] and row[4] == d[c]['gained'] and \
            '%.2f' % r['value'] == '%.2f' % row[5]
    rv = num['orders.vbs.vbs_over_V']
    d['vbs'] = dict(solved=num['orders.vbs.solved']['value'], lost=num['orders.vbs.only_V']['value'],
                    gained=num['orders.vbs.only_vbs']['value'], gm=rv['value'], ci=rv['ci95'], n=rv['n_trees'])
    row = tex['best single order per tree']
    ok &= sum(row[:3]) == d['vbs']['solved'] and row[3] == d['vbs']['lost'] and row[4] == d['vbs']['gained']
    nV = sum(len(run.solved_set('V', run.trees_in(s))) for s in R.SETS)
    ok &= nV == sum(tex['VibeFTA (race)'][:3]) == 904
    for c, v in d.items():
        print('%-20s solved %4d  lost %3d gained %d  ratio %.3f [%.3f, %.3f] n %d' % (
            c, v['solved'], v['lost'], v['gained'], v['gm'], v['ci'][0], v['ci'][1], v['n']))
    print('sec_orders numbers = summary.json = orders.tex' if ok else 'MISMATCH')
    return d, nV


def main():
    run = load_run()
    d, nV = data(run)
    ys, y = {}, 0.0
    for c in ROWS:
        if c is None:
            y += 0.45
            continue
        ys[c] = y
        y += 1.0
    ymax = y - 1.0
    fig, axs = plt.subplots(1, 2, figsize=(5.5, 3.8), gridspec_kw={'width_ratios': [1.0, 1.0]})
    fig.subplots_adjust(left=0.3, right=0.99, bottom=0.165, top=0.9, wspace=0.12)
    for ax in axs:
        ax.set_ylim(ymax + 0.6, -0.6)
        for c in ('S-topo', 'vbs'):
            ax.axhline(ys[c] - 0.72, color=GRID, lw=0.8)
        ax.tick_params(axis='y', length=0)
        ax.spines['left'].set_visible(False)
        ax.grid(True, axis='x', lw=0.5)
        ax.set_axisbelow(True)
    axs[0].set_yticks([ys[c] for c in ys])
    axs[0].set_yticklabels([LABEL[c] for c in ys], fontsize=10)
    axs[1].set_yticks([])

    def look(c):
        if c == 'vbs':
            return dict(marker='D', ms=5.5, mfc='white', mec=BLUE, mew=1.2), BLUE
        if c == 'S-topo':
            return dict(marker='s', ms=5.5, mfc='white', mec=COL['scram'], mew=1.2), COL['scram']
        return dict(marker='o', ms=5.5, mfc=BLUE, mec='white', mew=0.5), BLUE

    # left: accepted results
    ax = axs[0]
    ax.axvline(nV, color='#555555', ls=(0, (4, 3)), lw=0.9, zorder=1)
    for c, yy in ys.items():
        st, col = look(c)
        v = d[c]
        ax.plot([v['solved']], [yy], ls='', zorder=3, **st)
        ax.annotate(str(v['solved']), (v['solved'], yy), xytext=(-6, 0), textcoords='offset points', ha='right',
                    va='center', fontsize=10, color=INK)
        ax.text(1.0, yy, ('−%d' % v['lost'] if v['lost'] else '0') + ' / +%d' % v['gained'], transform=ax.get_yaxis_transform(), ha='right',
                va='center', fontsize=9.5, color=INK2)
    ax.set_xlim(695, 1050)
    ax.set_xticks([750, 800, 850, 900])
    ax.set_xticklabels(['750', '', '850', ''])
    ax.set_xlabel('fault trees solved (of 1,458)')
    ax.annotate('race: %d' % nV, (nV, 3.0), xytext=(-3, 0), textcoords='offset points', rotation=90, ha='right',
                va='center', fontsize=9.5, color=INK2)
    ax.text(1.0, -0.95, 'lost / gained', transform=ax.get_yaxis_transform(), ha='right', va='bottom', fontsize=9.5,
            color=INK2)
    # right: time ratio
    ax = axs[1]
    ax.axvline(1.0, color='#555555', ls=(0, (4, 3)), lw=0.9, zorder=1)
    for c, yy in ys.items():
        st, col = look(c)
        v = d[c]
        ax.plot(v['ci'], [yy, yy], color=col, lw=1.8, solid_capstyle='butt', zorder=2)
        ax.plot([v['gm']], [yy], ls='', zorder=3, **st)
        ax.text(1.0, yy, '%.2f (%d)' % (v['gm'], v['n']), transform=ax.get_yaxis_transform(), ha='right',
                va='center', fontsize=9.5, color=INK2)
    ax.set_xscale('log')
    ax.set_xlim(0.62, 4.6)
    ticks = [0.7, 1.0, 1.4, 2.0]
    ax.set_xticks(ticks)
    ax.set_xticklabels(['%g' % t for t in ticks])
    ax.minorticks_off()
    ax.set_xlabel('time ratio to the race\n(95 % CI)')
    ax.annotate('race = 1', (1.0, 3.0), xytext=(-3, 0), textcoords='offset points', rotation=90, ha='right',
                va='center', fontsize=9.5, color=INK2)
    ax.text(1.0, -0.95, 'ratio (fault trees both solve)', transform=ax.get_yaxis_transform(), ha='right', va='bottom',
            fontsize=9.5, color=INK2)
    fig.text(0.01, 0.975, 'single order\n(no race)', fontsize=10, color=INK, ha='left', va='top')
    save(fig, 'orders')


if __name__ == '__main__':
    main()
