#!/usr/bin/env python3
"""Final-run analysis of part (b), the ablation, by the rules fixed before the run.

Rules (research/final_run_plan.md sections 3(b), 4, 5; research/final_run_launch.md):
- configurations: V2 (reference) and one switch off at a time (bench/server/configs/final-b.json); each switch
  runs on the trees where it acts (bench/samples/final-b-acts.json, "acts"; A-race and A-pre: all trees), plus a
  verification sample of 30 trees where it does not act ("verify", repetition 1 only);
- solved = solved in at least 2 of 3 repetitions; time = median of the solved repetitions; compute time = record
  field compute_s (VibeFTA timingMs.analysis);
- outcome classes kept apart: solved / timeout / memory / node budget (VibeFTA's 50M-node budget, an error with
  reason "node budget", unsolved) / error;
- plan section 5: a tree-repetition (all configurations of that tree in that repetition) is discarded if a
  foreign process used > 20 % CPU during any of its records (load.tsv column 5 non-empty; 30-s samples; a record
  overlaps if it ran within +-30 s of the sample) or a record's wall time exceeds 60 s + 30 s;
- ratios: per-tree geometric mean with 95 % bootstrap CI (2,000 resamples, seed 1).
Choices made here (stated in the report):
- pairing: for a switch and a tree, only the repetitions in which both V2 and the switch-off configuration have an
  undisturbed record are used (configurations of a tree run back to back in one slot); the 2-of-3 rule is applied
  to these paired repetitions. A tree is 'pending' while the rule cannot decide it yet (missing or discarded
  repetitions); pending trees are counted, not used;
- probabilities: switch-off vs V2 must agree to a relative difference <= 1e-9 (the graph changes); on the
  verification trees bit for bit, with the whole counter object equal.

Usage: final_report_b.py <final-srv dir> <samples dir> <out dir> [--rep1]
  --rep1: interim version from repetition 1 only (solved = solved in repetition 1, time = its time);
          writes report_b_rep1.md / summary_b_rep1.json instead of report_b.md / summary_b.json.
"""
import csv, glob, json, math, os, sys, hashlib, collections as C
from datetime import datetime, timezone, timedelta
import numpy as np

argv = [a for a in sys.argv[1:] if not a.startswith('--')]
REP1 = '--rep1' in sys.argv[1:]
SRV, SAMPLES, OUT = argv[:3]
B = os.path.join(SRV, 'b')
os.makedirs(OUT, exist_ok=True)
LIMIT = 60.0
STALL = 30.0
PROB_TOL = 1e-9
SPLIT = 0.020  # s, V2's compute time
REF = 'V2'
CORP = ['core', 'openpra', 'ncsu', 'wang200', 'robotics']
CN = {'core': 'core', 'openpra': 'OpenPRA', 'ncsu': 'NCSU', 'wang200': 'Wang 200', 'robotics': 'robotics'}
WHAT = {'A-P9': 'P9 common-node decomposition off (`--disable P9`)',
        'A-P6': 'P6 new modules off (`--disable new-modules`)',
        'A-P7': 'P7 merge common arguments off (`--disable merge-common`)',
        'A-P8': 'P8 distributivity + absorption off (`--disable distributivity`)',
        'A-race': 'no heuristic race, one static order per module (`--var-order force`)',
        'A-pre': '2A preprocessing schedule off (`FTA_PREPROC=round1`)'}
# the switch's own counters (0 when it is off): left out of the "counters identical" checks, reported apart
OWN = {'A-P9': ('p9Rewrites', 'p9Work', 'p9Size'), 'A-P7': ('p7Merges',), 'A-P8': ('p8Rewrites',),
       'A-race': ('raceNodesCreated',)}
CLASSES = ['solved', 'timeout', 'memory', 'node budget', 'error']
SUFFIX = '_rep1' if REP1 else ''
REPS = [1] if REP1 else [1, 2, 3]
NEED = 1 if REP1 else 2           # solved repetitions needed
NFAIL = len(REPS) - NEED + 1      # unsolved repetitions that decide 'unsolved'

# ---------------------------------------------------------------- inputs
jobs = json.load(open(os.path.join(B, 'jobs.json')))
CFG = [c['name'] for c in jobs['configs']]
SW = [c for c in CFG if c != REF]
TREES = [t['id'] for t in jobs['trees']]
CORPUS = {t['id']: t['corpus'] for t in jobs['trees']}
size = {}
for f in glob.glob(os.path.join(SAMPLES, 'final-*.tsv')):
    rows = [l for l in open(f) if not l.startswith('#')]
    for r in csv.DictReader(rows, delimiter='\t'):
        size[r['id']] = (int(r['basic_events']), int(r['gates']))
assert len(TREES) == 1122 and all(t in size for t in TREES)
acts_file = os.path.join(SAMPLES, 'final-b-acts.json')
acts_sha = hashlib.sha256(open(acts_file, 'rb').read()).hexdigest()
acts = json.load(open(acts_file))
ACT = {c: (set(acts['acts'][c]) if c in acts['acts'] else set(TREES)) for c in SW}
VER = {c: sorted(acts['verify'].get(c, [])) for c in SW}

# expected jobs per configuration and repetition (from the job list)
expected = C.Counter()
for u in jobs['units']:
    for c in u['order']:
        expected[(c, u['rep'])] += 1

recs = {c: C.defaultdict(dict) for c in CFG}
for c in CFG:
    p = os.path.join(B, c + '.jsonl')
    if os.path.exists(p):
        for l in open(p):
            r = json.loads(l)
            recs[c][r['tree']][r['rep']] = r


def cls(r):
    if r['status'] == 'error' and str(r.get('reason') or '').startswith('node budget'):
        return 'node budget'
    return r['status']


# time zone of the load log = the server's local time, taken from the records' ISO start field
tzr = next(r for c in CFG for t in recs[c] for r in recs[c][t].values())
TZ = datetime.fromisoformat(tzr['start']).tzinfo


def foreign_windows():
    w = []
    for l in open(os.path.join(B, 'load.tsv')):
        f = l.rstrip('\n').split('\t')
        if len(f) >= 5 and f[4].strip():
            t = datetime.strptime(f[0], '%Y-%m-%d %H:%M:%S').replace(tzinfo=TZ).timestamp()
            w.append((t - 30, t + 30, f[0], f[4].strip()))
    return w


WIN = foreign_windows()
disturbed = {}  # (tree, rep) -> reasons
for c in CFG:
    for t, reps in recs[c].items():
        for rep, r in reps.items():
            for a, b, ts, who in WIN:
                if r['t_start'] < b and r['t_end'] > a:
                    disturbed.setdefault((t, rep), set()).add('foreign load %s (%s)' % (ts, who))
            if r['wall_s'] > LIMIT + STALL:
                disturbed.setdefault((t, rep), set()).add('stall: %s wall %.0f s' % (c, r['wall_s']))

# reruns of the discarded tree-repetitions (final-srv/rerun-b, same runner and settings), checked by the same rule
RR = os.path.join(os.path.dirname(B.rstrip('/')), 'rerun-b')
REPLACED = set()
if os.path.isdir(RR):
    rwin = []
    if os.path.exists(os.path.join(RR, 'load.tsv')):
        for l in open(os.path.join(RR, 'load.tsv')):
            f = l.rstrip('\n').split('\t')
            if len(f) >= 5 and f[4].strip():
                tt = datetime.strptime(f[0], '%Y-%m-%d %H:%M:%S').replace(tzinfo=TZ).timestamp()
                rwin.append((tt - 30, tt + 30))
    new = {c: {} for c in CFG}
    bad = set()
    for c in CFG:
        p = os.path.join(RR, c + '.jsonl')
        if not os.path.exists(p):
            continue
        for l in open(p):
            r = json.loads(l)
            key = (r['tree'], r['rep'])
            if key not in disturbed:
                continue
            if any(r['t_start'] < b and r['t_end'] > a for a, b in rwin) or r['wall_s'] > LIMIT + STALL:
                bad.add(key)
            new[c][key] = dict(r, rerun=True)
    for key in list(disturbed):
        t, rep = key
        have = [c for c in CFG if t in recs[c] and rep in recs[c][t]]
        if key not in bad and have and all(key in new[c] for c in have):
            for c in have:
                recs[c][t][rep] = new[c][key]
            REPLACED.add(key)
            del disturbed[key]


def decide(rs):
    """Outcome of one configuration on one tree from its (paired, undisturbed) records."""
    sol = [r for r in rs if r['status'] == 'solved']
    bad = [cls(r) for r in rs if r['status'] != 'solved']
    if len(sol) >= NEED:
        st = {k: float(np.median([r['stats'][k] for r in sol])) for k in ('bddPeakNodes', 'circuitNodes')}
        return {'status': 'solved', 'compute': float(np.median([r['compute_s'] for r in sol])),
                'prob': float(np.median([r['prob'] for r in sol])), 'nrep': len(rs), 'nsolved': len(sol), **st}
    if len(bad) >= NFAIL:
        cnt = C.Counter(bad)
        k = max(cnt, key=lambda k: (cnt[k], {'timeout': 4, 'memory': 3, 'node budget': 2, 'error': 1}.get(k, 0)))
        return {'status': k, 'nrep': len(rs), 'nsolved': len(sol)}
    return {'status': 'pending', 'nrep': len(rs), 'nsolved': len(sol)}


def paired(c, t, reps=REPS):
    """Repetitions in which V2 and c both have an undisturbed record of tree t."""
    return [r for r in reps if r in recs[c][t] and r in recs[REF][t] and (t, r) not in disturbed]


def gm_ci(ratios, B=2000):
    x = np.log(np.asarray(ratios, float))
    rng = np.random.default_rng(1)
    bs = x[rng.integers(0, len(x), (B, len(x)))].mean(axis=1)
    return math.exp(x.mean()), math.exp(np.percentile(bs, 2.5)), math.exp(np.percentile(bs, 97.5))


def ratio_of(pairs):
    pairs = [(a, b) for a, b in pairs if a > 0 and b > 0]
    if len(pairs) < 3:
        return None
    g, lo, hi = gm_ci([a / b for a, b in pairs])
    return [g, lo, hi, len(pairs)]


def fmt_ratio(r):
    if r is None:
        return '–'
    g, lo, hi, n = r
    return '%.2f [%.2f, %.2f] (%d)' % (g, lo, hi, n)


def md_table(head, rows):
    s = '| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head) + '\n'
    for r in rows:
        s += '| ' + ' | '.join(str(x) for x in r) + ' |\n'
    return s


def strip(st, c):
    return {k: v for k, v in (st or {}).items() if k not in OWN.get(c, ())}


def rel(p, q):
    return abs(p - q) / max(abs(q), 1e-300)


def names(ts, n=12):
    ts = sorted(ts)
    return ', '.join('`%s`' % t for t in ts[:n]) + (' … (%d more)' % (len(ts) - n) if len(ts) > n else '')


# ---------------------------------------------------------------- per switch
SUM = {'mode': 'interim, rep 1 only' if REP1 else 'rule: solved in >= 2 of 3 repetitions, median time',
       'reps_used': REPS, 'acts_sha256': acts_sha, 'switches': {}}
for c in SW:
    per = {}
    for t in sorted(ACT[c]):
        P_ = paired(c, t)
        v = decide([recs[REF][t][r] for r in P_])
        s = decide([recs[c][t][r] for r in P_])
        per[t] = {'reps': P_, 'V2': v, c: s}
    both = [t for t in per if per[t]['V2']['status'] == 'solved' and per[t][c]['status'] == 'solved']
    dec = [t for t in per if per[t]['V2']['status'] != 'pending' and per[t][c]['status'] != 'pending']
    lost = [t for t in dec if per[t]['V2']['status'] == 'solved' and per[t][c]['status'] != 'solved']
    gained = [t for t in dec if per[t]['V2']['status'] != 'solved' and per[t][c]['status'] == 'solved']
    pend = [t for t in per if t not in dec]

    def rr(ts):
        return ratio_of([(per[t][c]['compute'], per[t]['V2']['compute']) for t in ts])
    R = {'all': rr(both),
         'le20ms': rr([t for t in both if per[t]['V2']['compute'] <= SPLIT]),
         'gt20ms': rr([t for t in both if per[t]['V2']['compute'] > SPLIT]),
         'corpus': {k: rr([t for t in both if CORPUS[t] == k]) for k in CORP}}
    # paired per-repetition variant: per tree the median of switch/V2 over repetitions where both solved
    pp = []
    for t in both:
        x = [recs[c][t][r]['compute_s'] / recs[REF][t][r]['compute_s'] for r in per[t]['reps']
             if recs[c][t][r]['status'] == 'solved' and recs[REF][t][r]['status'] == 'solved'
             and recs[c][t][r]['compute_s'] > 0 and recs[REF][t][r]['compute_s'] > 0]
        if x:
            pp.append(float(np.median(x)))
    R['paired_per_rep'] = (list(gm_ci(pp)) + [len(pp)]) if len(pp) >= 3 else None
    # counters
    cnt = {}
    for k in ('bddPeakNodes', 'circuitNodes'):
        x = [per[t][c][k] / per[t]['V2'][k] for t in both if per[t]['V2'][k] > 0]
        cnt[k] = {'median_ratio': float(np.median(x)) if x else None, 'n': len(x),
                  'up': sum(1 for y in x if y > 1), 'same': sum(1 for y in x if y == 1), 'down': sum(1 for y in x if y < 1)}
    same_stats = [t for t in both if all(
        strip(recs[c][t][r]['stats'], c) == strip(recs[REF][t][r]['stats'], c) for r in per[t]['reps']
        if recs[c][t][r]['status'] == 'solved' and recs[REF][t][r]['status'] == 'solved')]
    # probabilities, per paired repetition where both solved
    pd, bitsame, badp = 0.0, 0, []
    for t in both:
        for r in per[t]['reps']:
            a, b = recs[c][t][r], recs[REF][t][r]
            if a['status'] == 'solved' and b['status'] == 'solved':
                d = rel(a['prob'], b['prob'])
                pd = max(pd, d)
                bitsame += a['prob'] == b['prob']
                if d > PROB_TOL:
                    badp.append((t, r, a['prob'], b['prob'], d))
    # verification trees (switch does not act): repetition 1, bit for bit
    ver = []
    for t in VER[c]:
        if 1 in recs[c][t] and 1 in recs[REF][t]:
            a, b = recs[c][t][1], recs[REF][t][1]
            diff = []
            if a['status'] != b['status'] or (a['status'] != 'solved' and cls(a) != cls(b)):
                diff.append('status %s vs %s' % (cls(a), cls(b)))
            if a['status'] == 'solved' and b['status'] == 'solved' and a['prob'] != b['prob']:
                diff.append('prob %.17g vs %.17g' % (a['prob'], b['prob']))
            sa, sb = a.get('stats') or {}, b.get('stats') or {}
            ks = sorted(k for k in set(sa) | set(sb) if sa.get(k) != sb.get(k))
            if [k for k in ks if k not in OWN.get(c, ())]:
                diff.append('counters ' + ', '.join('%s %s vs %s' % (k, sa.get(k), sb.get(k)) for k in ks))
            own = sorted(k for k in ks if k in OWN.get(c, ()))
            ver.append({'tree': t, 'disturbed': (t, 1) in disturbed, 'status': cls(b), 'diff': diff, 'own': own,
                        'ratio': (a['compute_s'], b['compute_s']) if a['status'] == b['status'] == 'solved' else None})
    ver_ok = [v for v in ver if not v['disturbed']]
    vr = ratio_of([v['ratio'] for v in ver_ok if v['ratio']])
    SUM['switches'][c] = {
        'what': WHAT.get(c, c), 'act_trees': len(ACT[c]), 'decided': len(dec), 'pending': len(pend),
        'V2_solved': sum(1 for t in dec if per[t]['V2']['status'] == 'solved'),
        'off_solved': sum(1 for t in dec if per[t][c]['status'] == 'solved'),
        'both_solved': len(both),
        'lost': {t: per[t][c]['status'] for t in sorted(lost)},
        'gained': {t: per[t]['V2']['status'] for t in sorted(gained)},
        'ratio': R, 'counters': cnt, 'counters_identical_trees': len(same_stats),
        'prob_max_rel_diff': pd, 'prob_bit_identical_pairs': bitsame,
        'prob_disagree': [list(x) for x in badp],
        'verify': {'trees': len(VER[c]), 'run': len(ver), 'disturbed': len(ver) - len(ver_ok),
                   'identical': sum(1 for v in ver_ok if not v['diff']),
                   'own_counters_differ': sorted({k for v in ver_ok for k in v['own']}),
                   'own_counters_differ_trees': sum(1 for v in ver_ok if v['own']),
                   'differ': {v['tree']: v['diff'] for v in ver_ok if v['diff']},
                   'statuses': dict(C.Counter(v['status'] for v in ver_ok)), 'ratio': vr},
        'per_tree': per}

# ---------------------------------------------------------------- report
rep = []
P = rep.append
P('# Final run: part (b), ablation%s\n' % (' — INTERIM, REP 1 ONLY' if REP1 else ''))
if REP1:
    P('**Interim, rep 1 only.** Solved = solved in repetition 1, time = its compute time. The final rule '
      '(2 of 3 repetitions, median) is applied by the same script without `--rep1` once part (b) is finished.\n')
P('Generated by `bench/server/final_report_b.py%s` from the records in `bench/results/final-srv/b`. Configurations: '
  'V2 (default p0, reference) and one switch off at a time; each switch on the trees where it acts '
  '(`bench/samples/final-b-acts.json`, SHA-256 %s…; A-race and A-pre on all trees). 60 s / 6 GB, 8 jobs on CPUs '
  '1–4 and 9–12. Compute time = `compute_s` (VibeFTA timingMs.analysis). Pairing: per tree only the repetitions in '
  'which V2 and the switch-off configuration both have an undisturbed record (they run back to back in one slot). '
  '%s Ratios switch-off / V2: geometric mean over the trees both solve, 95 %% bootstrap CI (2,000 resamples, seed '
  '1), number of trees in brackets; above 1 = slower without the switch. Classes <= 20 ms / > 20 ms by V2\'s '
  'time. Outcome classes: solved / timeout / memory / node budget (VibeFTA\'s 50M-node budget, unsolved) / error.\n' % (
      ' --rep1' if REP1 else '', acts_sha[:8],
      'Solved = solved in repetition 1.' if REP1 else
      'Solved = solved in at least 2 of 3 paired repetitions, time = median of the solved ones; a tree is pending '
      'while the rule cannot decide it yet (missing or discarded repetitions).'))

# progress
P('## Progress: records per configuration and repetition\n')
rows = []
for c in CFG:
    row = [c]
    for r in (1, 2, 3):
        n = sum(1 for t in recs[c] if r in recs[c][t])
        e = expected[(c, r)]
        row.append('%d / %d%s' % (n, e, ' (complete)' if n == e else ''))
    rows.append(row)
P(md_table(['configuration', 'rep 1 (incl. verification trees)', 'rep 2', 'rep 3'], rows))
ncomplete = {c: sum(1 for r in (1, 2, 3) if expected[(c, r)] and
                    sum(1 for t in recs[c] if r in recs[c][t]) == expected[(c, r)]) for c in CFG}
P('Complete repetitions: ' + ', '.join('%s %d' % (c, n) for c, n in ncomplete.items()) + '.\n')

# disturbed
P('## Disturbed tree-repetitions (plan section 5)\n')
P('Foreign-load samples in `load.tsv` (column 5 non-empty; server time %s): %s.\n' % (
    tzr['start'][-6:], ', '.join('%s %s' % (x[2], x[3]) for x in WIN) or 'none'))
dl = sorted(disturbed.items())
P('Tree-repetitions replaced by their rerun (`final-srv/rerun-b`, same runner and settings, checked by the same rule): %d.\n' % len(REPLACED))
P('Discarded tree-repetitions (all configurations of the tree in that repetition; still discarded): %d.\n' % len(dl))
for (t, r), why in dl:
    P('- `%s` rep %d: %s' % (t, r, '; '.join(sorted(why))))
P('')

# outcomes per configuration (own trees, own repetitions)
P('## Outcomes per configuration\n')
P('Each configuration on all trees it ran on in the repetitions used (acting trees; verification trees not '
  'included), undisturbed records, same rule.\n')
rows = []
for c in CFG:
    ts = sorted(ACT[c]) if c != REF else TREES
    cn = C.Counter(decide([recs[c][t][r] for r in REPS if r in recs[c][t] and (t, r) not in disturbed])['status']
                   for t in ts)
    rows.append([c, len(ts)] + [cn[k] for k in CLASSES] + [cn['pending']])
P(md_table(['configuration', 'trees'] + CLASSES + ['pending'], rows))

# summary
P('## Summary per switch (switch off vs V2, acting trees)\n')
rows = []
for c in SW:
    s = SUM['switches'][c]
    rows.append([c, s['act_trees'], s['decided'], s['V2_solved'], s['off_solved'], len(s['lost']), len(s['gained']),
                 fmt_ratio(s['ratio']['all']), fmt_ratio(s['ratio']['le20ms']), fmt_ratio(s['ratio']['gt20ms']),
                 '%.3g' % s['counters']['bddPeakNodes']['median_ratio'] if s['counters']['bddPeakNodes']['median_ratio'] else '–',
                 '%.3g' % s['counters']['circuitNodes']['median_ratio'] if s['counters']['circuitNodes']['median_ratio'] else '–',
                 '%.1e' % s['prob_max_rel_diff'] if s['both_solved'] else '–'])
P(md_table(['switch off', 'acting trees', 'decided', 'V2 solved', 'off solved', 'lost', 'gained',
            'compute ratio off/V2, all', '<= 20 ms', '> 20 ms', 'median peak-node ratio', 'median circuit-node ratio',
            'max rel. prob. diff.'], rows))
P('Decided = both outcomes decided (not pending). Lost = solved by V2, not by the switch-off configuration; '
  'gained = the reverse. Node ratios: median over the trees both solve of switch-off / V2 (BDD peak nodes, '
  'circuit nodes).\n')

P('Per tree set (compute ratio off / V2):\n')
rows = [[c] + [fmt_ratio(SUM['switches'][c]['ratio']['corpus'][k]) for k in CORP] for c in SW]
P(md_table(['switch off'] + [CN[k] for k in CORP], rows))

P('Noise control on the verification trees (switch does not act; repetition 1; identical results expected). '
  'Counters compared without the switch\'s own counters (%s), which are 0 when it is off.\n' % '; '.join(
      '%s: %s' % (c, ', '.join(OWN[c])) for c in SW if c in OWN))
rows = []
for c in SW:
    v = SUM['switches'][c]['verify']
    if not v['trees']:
        rows.append([c, '– (runs on all trees)', '', '', '', ''])
        continue
    rows.append([c, v['trees'], v['run'], v['disturbed'], '%d of %d' % (v['identical'], v['run'] - v['disturbed']),
                 fmt_ratio(v['ratio'])])
P(md_table(['switch off', 'sample', 'run (rep 1)', 'disturbed', 'identical (status, prob bit for bit, counters)',
            'compute ratio off/V2 (both solved)'], rows))

# details
for c in SW:
    s = SUM['switches'][c]
    P('## %s: %s\n' % (c, s['what']))
    P('- acting trees %d (decided %d, pending %d); V2 solves %d, %s solves %d, both %d.' % (
        s['act_trees'], s['decided'], s['pending'], s['V2_solved'], c, s['off_solved'], s['both_solved']))
    P('- lost (%d): %s' % (len(s['lost']), ', '.join('`%s` (%s)' % kv for kv in s['lost'].items()) or 'none'))
    P('- gained (%d): %s' % (len(s['gained']), ', '.join('`%s` (V2: %s)' % kv for kv in s['gained'].items()) or 'none'))
    P('- compute ratio off / V2: all %s; <= 20 ms %s; > 20 ms %s; paired per repetition (median of the per-repetition '
      'ratios) %s.' % (fmt_ratio(s['ratio']['all']), fmt_ratio(s['ratio']['le20ms']), fmt_ratio(s['ratio']['gt20ms']),
                       fmt_ratio(s['ratio']['paired_per_rep'])))
    for k, lab in (('bddPeakNodes', 'BDD peak nodes'), ('circuitNodes', 'circuit nodes')):
        x = s['counters'][k]
        if x['n']:
            P('- %s off / V2: median %.3g over %d trees (higher %d, equal %d, lower %d).' % (
                lab, x['median_ratio'], x['n'], x['up'], x['same'], x['down']))
    P('- trees both solve with all counters identical to V2 (switch changed nothing measurable; own counters %s left '
      'out): %d of %d.' % (', '.join(OWN.get(c, ())) or 'none',
        s['counters_identical_trees'], s['both_solved']))
    P('- probabilities: max relative difference %.2e over %d paired solved runs (%d bit-identical); above 1e-9: %s.' % (
        s['prob_max_rel_diff'], sum(1 for t in s['per_tree'] for r in s['per_tree'][t]['reps']
                                    if s['per_tree'][t]['V2']['status'] == 'solved' and s['per_tree'][t][c]['status'] == 'solved'
                                    and recs[c][t][r]['status'] == 'solved' and recs[REF][t][r]['status'] == 'solved'),
        s['prob_bit_identical_pairs'],
        ', '.join('`%s` rep %d: %.17g vs %.17g (%.1e)' % tuple(x) for x in s['prob_disagree']) or 'none'))
    v = s['verify']
    if v['trees']:
        P('- verification sample (%d trees, rep 1): run %d, disturbed %d, identical %d; V2 outcomes %s; compute ratio %s.' % (
            v['trees'], v['run'], v['disturbed'], v['identical'],
            ', '.join('%s %d' % kv for kv in sorted(v['statuses'].items())), fmt_ratio(v['ratio'])))
        if v['own_counters_differ']:
            P('  - own counters differ (expected: V2 runs the pass, it finds nothing to rewrite): %s on %d trees.' % (
                ', '.join(v['own_counters_differ']), v['own_counters_differ_trees']))
        for t, d in v['differ'].items():
            P('  - DIFFERS `%s`: %s' % (t, '; '.join(d)))
    P('')

# act-list check against V2's counters in this run
P('## Act-list check (V2 counters in part (b))\n')
P('Non-acting trees on which V2\'s records in part (b) show the counter > 0 (should be none: the lists come from '
  'V2\'s counters in the counter pass; deterministic counters give the same values):\n')
for c, k in (('A-P9', 'p9Rewrites'), ('A-P7', 'p7Merges'), ('A-P8', 'p8Rewrites')):
    if c not in SW:
        continue
    bad = sorted({t for t in TREES if t not in ACT[c] for r, x in recs[REF][t].items()
                  if (x.get('stats') or {}).get(k, 0) > 0})
    P('- %s (%s): %d%s' % (c, k, len(bad), (': ' + names(bad)) if bad else ''))
P('')

# within-configuration repeatability (needs >= 2 repetitions)
if not REP1:
    P('## Repeatability across repetitions\n')
    rows = []
    for c in CFG:
        nd, ns, tr = 0, 0, []
        for t, rr_ in recs[c].items():
            sol = [x for r, x in rr_.items() if x['status'] == 'solved' and (t, r) not in disturbed]
            if len(sol) >= 2:
                ns += 1
                if any(x['stats'] != sol[0]['stats'] or x['prob'] != sol[0]['prob'] for x in sol[1:]):
                    nd += 1
                    tr.append(t)
        rows.append([c, ns, nd, names(tr, 5) if tr else ''])
    P(md_table(['configuration', 'trees solved in >= 2 repetitions', 'counters or prob differ between repetitions',
                'trees'], rows))
    P('V2 repetition-to-repetition compute ratio (noise; trees solved in both, undisturbed):\n')
    for r in (2, 3):
        pr = [(recs[REF][t][r]['compute_s'], recs[REF][t][1]['compute_s']) for t in recs[REF]
              if 1 in recs[REF][t] and r in recs[REF][t] and (t, 1) not in disturbed and (t, r) not in disturbed
              and recs[REF][t][1]['status'] == recs[REF][t][r]['status'] == 'solved']
        P('- rep %d / rep 1: %s' % (r, fmt_ratio(ratio_of(pr))))
    P('')

open(os.path.join(OUT, 'report_b%s.md' % SUFFIX), 'w').write('\n'.join(rep) + '\n')
SUM['progress'] = {c: {str(r): [sum(1 for t in recs[c] if r in recs[c][t]), expected[(c, r)]] for r in (1, 2, 3)}
                   for c in CFG}
SUM['disturbed'] = {'%s|%d' % k: sorted(v) for k, v in disturbed.items()}
json.dump(SUM, open(os.path.join(OUT, 'summary_b%s.json' % SUFFIX), 'w'), indent=1)
print('wrote', os.path.join(OUT, 'report_b%s.md' % SUFFIX))
