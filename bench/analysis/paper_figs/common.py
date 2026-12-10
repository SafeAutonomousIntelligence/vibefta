"""Shared loading and style for the result figures and tables of the paper.

Loading, the disturbance rule with reruns, the 2-of-3 decision, the cross-check and the ratio statistics are
those of bench/analysis/{rules,analyze}.py, imported unchanged (same calls as analyze.main()).
Read-only on the records; writes figures to <out>/figs/<name>.{pdf,png} and tables to <out>/tables_rerun/<name>.tex,
<out> = $OUT or bench/analysis/out (run bench/analysis/analyze.py first: some scripts read its summary.json and
tables). Records: $RECORDS or bench/results/rerun-2026-12.
"""
import json
import os
import pickle
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))   # repository root
sys.path.insert(0, os.path.join(ROOT, 'bench', 'analysis'))
import rules as R  # noqa: E402
import analyze as A  # noqa: E402

SRV = os.environ.get('RECORDS', A.RECORDS)                       # records (analyze.py's default)
INPUTS = os.path.join(ROOT, 'bench', 'samples')                    # tree lists and act lists
DIST = os.path.join(SRV, 'disturbances.md')
OUT = os.environ.get('OUT', os.path.join(ROOT, 'bench', 'analysis', 'out'))
SUMMARY = os.path.join(OUT, 'summary.json')                         # written by analyze.py
FIGS = os.path.join(OUT, 'figs')
TABLES = os.path.join(OUT, 'tables_rerun')
CACHE = os.environ.get('RUN_CACHE')   # optional pickle of the Run, to save the ~10 s load while iterating

# Okabe-Ito tool colors, distinct markers
COL = {'V': '#0072B2', 'scram': '#D55E00', 'scram-cpp': '#E69F00', 'praxis': '#009E73', 'storm-t': '#CC79A7',
       'coyan': '#56B4E9', 'xfta': '#000000'}
MK = {'V': 'o', 'scram': 's', 'scram-cpp': '^', 'praxis': 'D', 'storm-t': 'v', 'coyan': 'P', 'xfta': 'X'}
NAME = {'V': 'VibeFTA', 'scram': 'SCRAM', 'scram-cpp': 'SCRAM-CPP', 'praxis': 'PRAXIS', 'storm-t': 'Storm-dft',
        'coyan': 'Coyan', 'xfta': 'XFTA'}
MAIN = R.MAIN   # V, scram, scram-cpp, praxis, storm-t, coyan, xfta
INK, INK2, GRID = '#222222', '#666666', '#e6e6e6'

plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 8, 'axes.labelsize': 9, 'xtick.labelsize': 8, 'ytick.labelsize': 8,
    'legend.fontsize': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#888888',
    'axes.linewidth': 0.6, 'xtick.color': '#444444', 'ytick.color': '#444444', 'axes.labelcolor': INK,
    'xtick.major.width': 0.6, 'ytick.major.width': 0.6, 'xtick.minor.width': 0.4, 'ytick.minor.width': 0.4,
    'grid.color': GRID, 'grid.linewidth': 0.5, 'pdf.fonttype': 42, 'ps.fonttype': 42, 'savefig.dpi': 200})


def load_run():
    """The decided and adjudicated main part, exactly as analyze.main() builds it."""
    if CACHE and os.path.exists(CACHE):
        return pickle.load(open(CACHE, 'rb'))
    size = A.load_sizes(INPUTS)
    part = R.Part(os.path.join(SRV, 'main'), DIST, os.path.join(SRV, 'rerun-main'))
    run = R.Run(part, size=size)
    if CACHE:
        pickle.dump(run, open(CACHE, 'wb'))
    return run


def summary():
    return json.load(open(SUMMARY))['numbers']


def check(label, mine, key, tol=1e-9):
    """Compare a value with summary.json; print and return False on a mismatch."""
    ref = summary()[key]['value']
    ok = (mine == ref) if isinstance(ref, int) else abs(mine - ref) <= tol * max(1.0, abs(ref))
    print('%-6s %-60s mine %-12s summary %-12s' % ('ok' if ok else 'DIFF', label, mine, ref))
    return ok


def save(fig, name):
    os.makedirs(FIGS, exist_ok=True)
    fig.savefig(os.path.join(FIGS, name + '.pdf'))
    fig.savefig(os.path.join(FIGS, name + '.png'), dpi=200)
    plt.close(fig)
    print('wrote', os.path.join(FIGS, name + '.{pdf,png}'))


def big():
    """Larger fonts for figures included at a text width of 5.2 in next to a 12-pt body (drawn at 5.5 in, so
    x 0.945 at print): labels and legends 11 pt (10.4 printed), ticks and annotations 10 pt (9.5 printed)."""
    plt.rcParams.update({'font.size': 10, 'axes.labelsize': 11, 'xtick.labelsize': 10, 'ytick.labelsize': 10,
                         'legend.fontsize': 10.5})


def regrouped(run):
    """Grouping of the paper: CCF-expanded fault trees = the 94 of the original sets + the 32 CCF-expanded versions of
    fresh trees (ids 'ccfx-fresh-...'), 126 in all; fresh = the 210 native fresh trees."""
    fresh = run.trees_in('fresh')
    ccf = run.trees_in('ccfx') + [t for t in fresh if t.startswith('ccfx-')]
    native = [t for t in fresh if not t.startswith('ccfx-')]
    assert len(ccf) == 126 and len(native) == 210
    return ccf, native
