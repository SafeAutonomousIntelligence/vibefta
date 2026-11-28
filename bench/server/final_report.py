#!/usr/bin/env python3
"""Final-run analysis of parts (a) and (c) by the rules fixed before the run.

Rules (research/final_run_plan.md, research/final_run_launch.md):
- solved = solved in at least 2 of 3 repetitions; time = median of the solved repetitions;
- compute time = the tool's own clocks (VibeFTA timingMs.analysis; XFTA build BDD + compute probability,
  10 ms resolution); wall time per process reported alongside;
- outcome classes kept apart: solved / timeout / memory / error (VibeFTA node budget = error) / n/a;
- plan section 5: a record is disturbed if a foreign process used > 20 % of a CPU during it (30-s load log) or its
  wall time exceeds the limit by > 30 s; then all configurations of that tree in that repetition are discarded
  (to be rerun). Until rerun, a tree-configuration with a discarded repetition uses the remaining ones:
  solved if >= 2 solved; if 1 of 2 solved it is 'pending' (counted as unsolved, listed).
- ratios: per-tree geometric mean with 95 % bootstrap CI (2,000 resamples, seed 1).
Choices made here (stated in the report): probabilities agree if the relative difference is <= 1e-4 (tools
print 6 significant digits); a win needs the fastest time to be more than 10 % below the next one, otherwise a
tie; XFTA times of 0.00 s mean < 10 ms: XFTA ratios use only trees where its clock shows >= 10 ms, and a win
against a tool under 10 ms is undetermined.

Usage: final_report.py <final-srv dir> <samples dir> <out dir>
"""
import csv, glob, json, math, os, sys, collections as C
from datetime import datetime
import numpy as np

SRV, SAMPLES, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
LIMIT = 60.0
REL_TOL = 1e-4
TIE = 0.10
XFTA_RES = 0.01

CORP = ['core', 'openpra', 'ncsu', 'wang200', 'robotics']
CN = {'core': 'core', 'openpra': 'OpenPRA', 'ncsu': 'NCSU', 'wang200': 'Wang 200', 'robotics': 'robotics'}
A_CF = ['V1', 'V2', 'V3-U']
C_CF = ['scram', 'scram-cpp', 'praxis', 'praxis-best', 'storm-t', 'coyan', 'coyan-d4', 'xfta']
NAME = {'V1': 'VibeFTA V1', 'V2': 'VibeFTA V2 (p0)', 'V3-U': 'VibeFTA U', 'scram': 'SCRAM', 'scram-cpp': 'SCRAM-CPP',
        'praxis': 'PRAXIS', 'praxis-best': 'PRAXIS best', 'storm-t': 'Storm-dft', 'coyan': 'Coyan+GPMC',
        'coyan-d4': 'Coyan+d4', 'xfta': 'XFTA'}
TOOL = {'scram': 'SCRAM', 'scram-cpp': 'SCRAM-CPP', 'praxis': 'PRAXIS', 'praxis-best': 'PRAXIS',
        'storm-t': 'Storm-dft', 'coyan': 'Coyan', 'coyan-d4': 'Coyan', 'xfta': 'XFTA'}
BE_EDGES = [0, 30, 100, 300, 1000, 3000, 1e9]
BE_LABS = ['< 30', '30–100', '100–300', '300–1k', '1k–3k', '> 3k']

# ---------------------------------------------------------------- inputs
size = {}
for f in glob.glob(os.path.join(SAMPLES, 'final-*.tsv')):
    rows = [l for l in open(f) if not l.startswith('#')]
    for r in csv.DictReader(rows, delimiter='\t'):
        size[r['id']] = (int(r['basic_events']), int(r['gates']))
jobs = json.load(open(os.path.join(SRV, 'c', 'jobs.json')))
TREES = [t['id'] for t in jobs['trees']]
CORPUS = {t['id']: t['corpus'] for t in jobs['trees']}
assert len(TREES) == 1122 and all(t in size for t in TREES)


def foreign_windows(part):
    w = []
    for l in open(os.path.join(SRV, part, 'load.tsv')):
        f = l.rstrip('\n').split('\t')
        if len(f) >= 5 and f[4].strip():
            t = datetime.strptime(f[0], '%Y-%m-%d %H:%M:%S').astimezone().timestamp()
            w.append((t - 30, t + 30, f[0], f[4].strip()))
    return w


def load_part(part, cfgs):
    recs = {c: C.defaultdict(dict) for c in cfgs}
    for c in cfgs:
        for l in open(os.path.join(SRV, part, c + '.jsonl')):
            r = json.loads(l)
            recs[c][r['tree']][r['rep']] = r
    win = foreign_windows(part)
    disturbed = {}  # (tree, rep) -> reason
    for c in cfgs:
        for t, reps in recs[c].items():
            for rep, r in reps.items():
                for a, b, ts, who in win:
                    if r['t_start'] < b and r['t_end'] > a:
                        disturbed[(t, rep)] = 'foreign load %s (%s)' % (ts, who)
                if r['wall_s'] > LIMIT + 30:
                    disturbed[(t, rep)] = 'stall: wall %.0f s' % r['wall_s']
    # reruns of the discarded tree-repetitions (final-srv/rerun-<part>), checked by the same rule
    rr = os.path.join(SRV, 'rerun-' + part)
    replaced = set()
    if os.path.isdir(rr):
        rwin = foreign_windows('rerun-' + part) if os.path.exists(os.path.join(rr, 'load.tsv')) else []
        new = {c: C.defaultdict(dict) for c in cfgs}
        bad = set()
        for c in cfgs:
            p = os.path.join(rr, c + '.jsonl')
            if not os.path.exists(p):
                continue
            for l in open(p):
                r = json.loads(l)
                key = (r['tree'], r['rep'])
                if key not in disturbed:
                    continue
                if any(r['t_start'] < b and r['t_end'] > a for a, b, _, _ in rwin) or r['wall_s'] > LIMIT + 30:
                    bad.add(key)
                new[c][r['tree']][r['rep']] = dict(r, rerun=True)
        for key in disturbed:
            if key in bad:
                continue
            t, rep = key
            have = [c for c in cfgs if t in recs[c] and rep in recs[c][t]]
            if have and all(rep in new[c].get(t, {}) for c in have):
                for c in have:
                    recs[c][t][rep] = new[c][t][rep]
                replaced.add(key)
        for key in replaced:
            disturbed.pop(key)
    return recs, disturbed, win, replaced


def summarise(recs, disturbed):
    S = {}
    for c, trees in recs.items():
        S[c] = {}
        for t in TREES:
            if t not in trees:
                S[c][t] = {'status': 'n/a'}
                continue
            reps = [r for rep, r in sorted(trees[t].items()) if (t, rep) not in disturbed]
            sol = [r for r in reps if r['status'] == 'solved']
            need = 2
            if len(sol) >= need:
                ct = float(np.median([r['compute_s'] for r in sol]))
                d = {'status': 'solved', 'compute': ct, 'wall': float(np.median([r['wall_s'] for r in sol])),
                     'prob': float(np.median([r['prob'] for r in sol])), 'nrep': len(reps),
                     'rss_mb': float(np.median([r['maxrss_kb'] for r in sol])) / 1024}
                if c == 'xfta':
                    d['xfta_zero'] = ct < XFTA_RES / 2
                S[c][t] = d
            else:
                bad = [r['status'] for r in reps if r['status'] != 'solved']
                if len(reps) < 3 and len(sol) == 1:
                    st = 'pending'
                elif bad:
                    cnt = C.Counter(bad)
                    st = max(cnt, key=lambda k: (cnt[k], {'timeout': 3, 'memory': 2, 'error': 1}.get(k, 0)))
                else:
                    st = 'pending'
                reasons = C.Counter(str(r.get('reason'))[:60] for r in reps if r['status'] == st)
                S[c][t] = {'status': st, 'reason': reasons.most_common(1)[0][0] if reasons else None,
                           'nrep': len(reps), 'nsolved': len(sol)}
    return S


def gm_ci(ratios, B=2000):
    x = np.log(np.asarray(ratios, float))
    rng = np.random.default_rng(1)
    bs = x[rng.integers(0, len(x), (B, len(x)))].mean(axis=1)
    return math.exp(x.mean()), math.exp(np.percentile(bs, 2.5)), math.exp(np.percentile(bs, 97.5))


def fmt_ratio(r):
    if r is None:
        return '–'
    g, lo, hi, n = r
    return '%.2f [%.2f, %.2f] (%d)' % (g, lo, hi, n)


def ratio(S, a, b, trees, key='compute'):
    """GM of time(a)/time(b) over trees both solve; XFTA only where its clock shows >= 10 ms."""
    com = [t for t in trees if S[a][t]['status'] == 'solved' and S[b][t]['status'] == 'solved']
    for c in (a, b):
        if c == 'xfta' and key == 'compute':
            com = [t for t in com if S[c][t][key] >= XFTA_RES]
    com = [t for t in com if S[a][t][key] > 0 and S[b][t][key] > 0]
    if len(com) < 3:
        return None
    g, lo, hi = gm_ci([S[a][t][key] / S[b][t][key] for t in com])
    return g, lo, hi, len(com)


def be_class(t):
    n = size[t][0]
    for i in range(len(BE_LABS)):
        if BE_EDGES[i] <= n < BE_EDGES[i + 1]:
            return i


def md_table(head, rows):
    s = '| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head) + '\n'
    for r in rows:
        s += '| ' + ' | '.join(str(x) for x in r) + ' |\n'
    return s


# ---------------------------------------------------------------- run
ra, da, wa, xa = load_part('a', A_CF)
rc, dc, wc, xc = load_part('c', C_CF)
SA = summarise(ra, da)
SC = summarise(rc, dc)
S = {**SA, **SC}
rep = []
P = rep.append

P('# Final run: parts (a) and (c)\n')
P('Generated by `bench/server/final_report.py` from the records in `bench/results/final-srv/{a,c}`. '
  '1,122 trees, 60 s / 6 GB, 8 jobs on CPUs 1–4 and 9–12, 3 repetitions; solved = 2 of 3, time = median of the '
  'solved repetitions; compute time = each tool\'s own clocks. Ratios: geometric mean over the trees both solve, '
  '95 % bootstrap CI, number of trees in brackets; a ratio above 1 means the first tool is slower.\n')

# disturbed
P('## Disturbed records (plan section 5)\n')
for part, d, w, x in (('a', da, wa, xa), ('c', dc, wc, xc)):
    P('- part (%s): %d foreign-load samples (%s); %d tree-repetitions replaced by their rerun '
      '(`final-srv/rerun-%s`, same runner and settings); %d still discarded.' % (
        part, len(w), ', '.join('%s %s' % (y[2], y[3]) for y in w) or 'none', len(x), part, len(d)))
pend = [(c, t) for c in S for t in TREES if S[c][t]['status'] == 'pending']
P('- tree-configurations undecided until the rerun (1 of 2 remaining repetitions solved): %d%s\n' % (
    len(pend), (': ' + ', '.join('%s %s' % (NAME[c], t) for c, t in pend)) if pend else ''))

# correctness
P('## Correctness\n')
ref = {}
for t in TREES:
    for c in ('V2', 'V3-U', 'V1'):
        if S[c][t]['status'] == 'solved':
            ref[t] = S[c][t]['prob']
            break
rows = []
bad_all = []
under_all = []
for c in A_CF + C_CF:
    n = 0
    bad = []
    under = []
    mx = 0.0
    for t in TREES:
        if S[c][t]['status'] == 'solved' and t in ref:
            n += 1
            d = abs(S[c][t]['prob'] - ref[t]) / max(abs(ref[t]), 1e-300)
            mx = max(mx, d) if d <= REL_TOL else mx
            if d > REL_TOL and S[c][t]['prob'] == 0 and ref[t] < 1e-30:
                under.append((t, ref[t]))
            elif d > REL_TOL:
                bad.append((t, S[c][t]['prob'], ref[t]))
    noref = sum(1 for t in TREES if S[c][t]['status'] == 'solved' and t not in ref)
    rows.append([NAME[c], n, '%.1e' % mx, len(bad), len(under), noref])
    bad_all += [(c,) + b for b in bad]
    under_all += [(c,) + u for u in under]
P('Reference = VibeFTA V2, else U, else V1 (validated against the oracle tests). Agreement: relative difference '
  '<= 1e-4.\n')
P(md_table(['configuration', 'solved with reference', 'max rel. diff. when agreeing', 'disagree', 'prints 0 (reference < 1e-30)', 'solved, no reference'], rows))
for c, t, q in under_all:
    P('- underflow in output: %s prints 0 on `%s` (reference %.3g)' % (NAME[c], t, q))
for c, t, p, q in bad_all:
    P('- disagreement: %s on `%s`: %.6g vs reference %.6g' % (NAME[c], t, p, q))
P('')

# ---- part (a)
P('## Part (a): VibeFTA versions\n')
rows = []
for c in A_CF:
    cnt = C.Counter(S[c][t]['status'] for t in TREES)
    per = [sum(1 for t in TREES if CORPUS[t] == k and S[c][t]['status'] == 'solved') for k in CORP]
    rows.append([NAME[c]] + per + [cnt['solved'], cnt['timeout'], cnt['memory'], cnt['error']])
P(md_table(['version'] + [CN[k] for k in CORP] + ['solved', 'timeout', 'memory', 'node budget / error'], rows))
for a, b in (('V2', 'V1'), ('V3-U', 'V2'), ('V3-U', 'V1')):
    gained = [t for t in TREES if S[a][t]['status'] == 'solved' and S[b][t]['status'] != 'solved']
    lost = [t for t in TREES if S[b][t]['status'] == 'solved' and S[a][t]['status'] != 'solved']
    P('- %s vs %s: gains %d trees, loses %d%s' % (NAME[a], NAME[b], len(gained), len(lost),
                                                  (' (' + ', '.join(lost[:8]) + ('…' if len(lost) > 8 else '') + ')') if lost else ''))
P('')
rows = []
for a, b in (('V2', 'V1'), ('V3-U', 'V2'), ('V3-U', 'V1')):
    row = ['%s / %s' % (NAME[a], NAME[b]), fmt_ratio(ratio(S, a, b, TREES))]
    for lo, hi in ((0, 0.02), (0.02, 1e9)):
        tr = [t for t in TREES if S[b][t]['status'] == 'solved' and lo <= S[b][t]['compute'] < hi]
        row.append(fmt_ratio(ratio(S, a, b, tr)))
    row += [fmt_ratio(ratio(S, a, b, [t for t in TREES if CORPUS[t] == k])) for k in CORP]
    rows.append(row)
P('Compute-time ratios (classes by the second version\'s time):\n')
P(md_table(['ratio', 'all', '<= 20 ms', '> 20 ms'] + [CN[k] for k in CORP], rows))

# ---- part (c)
P('## Part (c): outcomes per tool\n')
rows = []
for c in ['V2', 'V3-U'] + C_CF:
    cnt = C.Counter(S[c][t]['status'] for t in TREES)
    per = [sum(1 for t in TREES if CORPUS[t] == k and S[c][t]['status'] == 'solved') for k in CORP]
    rows.append([NAME[c]] + per + [cnt['solved'], cnt['timeout'], cnt['memory'], cnt['error'], cnt['n/a'], cnt['pending']])
P(md_table(['configuration'] + [CN[k] for k in CORP] + ['solved', 'timeout', 'memory', 'error', 'n/a', 'pending'], rows))
P('Trees per set: ' + ', '.join('%s %d' % (CN[k], sum(1 for t in TREES if CORPUS[t] == k)) for k in CORP) + '.\n')

solved_any = {t for t in TREES if any(S[c][t]['status'] == 'solved' for c in C_CF)}
for v in ('V2', 'V3-U'):
    F = {t for t in TREES if S[v][t]['status'] == 'solved'}
    P('- %s: solves %d trees no competitor solves; competitors solve %d trees %s does not (%s).' % (
        NAME[v], len(F - solved_any), len(solved_any - F), NAME[v], ', '.join(sorted(solved_any - F)[:10])))
P('- solved by no tool (incl. VibeFTA V1, V2, U): %d.\n' % sum(
    1 for t in TREES if not any(S[c][t]['status'] == 'solved' for c in S)))

# absolute times
P('## Part (c): compute time, absolute\n')
P('Quantiles over each configuration\'s own solved trees, and over the %s.\n' % 'trees every main tool solves')
main = ['V2', 'V3-U', 'scram', 'scram-cpp', 'praxis', 'storm-t', 'coyan', 'xfta']
common = [t for t in TREES if all(S[c][t]['status'] == 'solved' for c in main)]
rows = []
for c in ['V2', 'V3-U'] + C_CF:
    v = sorted(S[c][t]['compute'] for t in TREES if S[c][t]['status'] == 'solved')
    q = lambda p: v[int(p * (len(v) - 1))]
    cm = [S[c][t]['compute'] for t in common if S[c][t]['status'] == 'solved']
    full = len(cm) == len(common)
    rows.append([NAME[c], len(v), '%.2f ms' % (1e3 * q(.5)), '%.3f s' % q(.9), '%.1f s' % v[-1],
                 '%.1f s' % sum(v), ('%.2f ms' % (1e3 * np.median(cm))) if full else '– (%d of them)' % len(cm),
                 ('%.1f s' % sum(cm)) if full else '–'])
P(md_table(['configuration', 'solved', 'median', '90th pct', 'max', 'sum', 'median on common', 'sum on common'], rows))
P('Common trees (all of %s solve them): %d.\n' % (', '.join(NAME[c] for c in main), len(common)))

P('Trees solved within a compute-time limit:\n')
TH = [1e-3, 1e-2, 0.1, 1, 10, 60]
rows = []
for c in ['V2', 'V3-U'] + C_CF:
    v = [S[c][t]['compute'] for t in TREES if S[c][t]['status'] == 'solved']
    rows.append([NAME[c]] + [sum(x <= th for x in v) for th in TH])
P(md_table(['configuration', '1 ms', '10 ms', '0.1 s', '1 s', '10 s', '60 s'], rows))

# ratios vs VibeFTA
for v in ('V3-U', 'V2'):
    P('## Part (c): compute-time ratio tool / %s\n' % NAME[v])
    P('By basic-event class (input size, the same for every tool):\n')
    rows = []
    for c in C_CF:
        row = [NAME[c], fmt_ratio(ratio(S, c, v, TREES))]
        for i in range(len(BE_LABS)):
            row.append(fmt_ratio(ratio(S, c, v, [t for t in TREES if be_class(t) == i])))
        rows.append(row)
    P(md_table(['tool', 'all'] + BE_LABS, rows))
    P('By tree set:\n')
    rows = [[NAME[c]] + [fmt_ratio(ratio(S, c, v, [t for t in TREES if CORPUS[t] == k])) for k in CORP] for c in C_CF]
    P(md_table(['tool'] + [CN[k] for k in CORP], rows))
    P('Wall time (whole process), all trees: ' + '; '.join(
        '%s %s' % (NAME[c], fmt_ratio(ratio(S, c, v, TREES, 'wall'))) for c in C_CF) + '.\n')

# wins
P('## Part (c): fastest tool per tree\n')
P('Each tool counts with its better configuration per tree (PRAXIS: default or best; Coyan: GPMC or d4). '
  'A win needs the fastest time to be more than 10 % below the next one, otherwise the tree is a tie. XFTA\'s clock '
  'has 10 ms steps: where it shows 0.00 s, XFTA is left out of that tree\'s ranking; the row "XFTA possibly fastest" '
  'counts such trees where every other solver took more than 10 ms.\n')


def tool_time(t, tool, key):
    best = None
    for c in C_CF:
        if TOOL[c] == tool and S[c][t]['status'] == 'solved':
            x = S[c][t][key]
            if best is None or x < best[0]:
                best = (x, c)
    return best


def wins(v, key, trees):
    tools = [NAME[v]] + list(dict.fromkeys(TOOL[c] for c in C_CF))
    W = C.Counter()
    for t in trees:
        tt = []
        xz = False
        if S[v][t]['status'] == 'solved':
            tt.append((S[v][t][key], NAME[v], False))
        for tool in tools[1:]:
            b = tool_time(t, tool, key)
            if b:
                if b[1] == 'xfta' and key == 'compute' and S['xfta'][t].get('xfta_zero'):
                    xz = True
                    continue
                tt.append((b[0], tool, False))
        if xz and (not tt or min(tt)[0] > XFTA_RES):
            W['XFTA possibly fastest'] += 1
            continue
        if not tt:
            W['no tool'] += 1
            continue
        tt.sort()
        if len(tt) == 1:
            W[tt[0][1]] += 1
            W['only:' + tt[0][1]] += 1
            continue
        if tt[0][0] >= tt[1][0] * (1 - TIE):
            W['tie'] += 1
            continue
        W[tt[0][1]] += 1
        if tt[1][0] >= 2 * tt[0][0]:
            W['2x:' + tt[0][1]] += 1
    return tools, W


for v in ('V3-U', 'V2'):
    rows = []
    tools, Wc = wins(v, 'compute', TREES)
    _, Ww = wins(v, 'wall', TREES)
    per = {k: wins(v, 'compute', [t for t in TREES if CORPUS[t] == k])[1] for k in CORP}
    bec = [wins(v, 'compute', [t for t in TREES if be_class(t) == i])[1] for i in range(len(BE_LABS))]
    for tool in tools + ['tie', 'XFTA possibly fastest', 'no tool']:
        rows.append([tool, Wc[tool], Wc.get('2x:' + tool, '') if tool in tools else '', Wc.get('only:' + tool, '') if tool in tools else '',
                     Ww[tool]] + [per[k][tool] for k in CORP] + [b[tool] for b in bec])
    P('With %s:\n' % NAME[v])
    P(md_table(['', 'wins (compute)', 'by >= 2x', 'only solver', 'wins (wall)'] + [CN[k] for k in CORP] + ['BE ' + l for l in BE_LABS], rows))

# VibeFTA fixed cost
P('## VibeFTA time on small trees\n')
small = [t for t in TREES if size[t][0] < 100 and S['V2'][t]['status'] == 'solved']
P('Trees < 100 basic events: %d. Median compute: ' % len(small) + ', '.join(
    '%s %.3f ms' % (NAME[c], 1e3 * np.median([S[c][t]['compute'] for t in small if S[c][t]['status'] == 'solved']))
    for c in ['V2', 'V3-U', 'scram', 'scram-cpp', 'praxis']) + '.\n')

open(os.path.join(OUT, 'report.md'), 'w').write('\n'.join(rep) + '\n')
json.dump({c: S[c] for c in S}, open(os.path.join(OUT, 'summary.json'), 'w'))
json.dump({'size': size, 'corpus': CORPUS}, open(os.path.join(OUT, 'trees.json'), 'w'))
json.dump({'a': {'%s|%d' % k: v for k, v in da.items()}, 'c': {'%s|%d' % k: v for k, v in dc.items()}},
          open(os.path.join(OUT, 'disturbed.json'), 'w'), indent=1)
print('wrote', OUT)
