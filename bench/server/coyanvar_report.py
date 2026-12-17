#!/usr/bin/env python3
"""Report of the Coyan-variant run (2026-12-14, server): Coyan default (GPMC), Coyan -n / --negate-or (GPMC) and
Coyan with SharpSAT-TD, in one work queue (bench/server/fq.py, configs bench/server/configs/coyanvar.json), on the
1288 trees Coyan can read in the rerun (core, wang200, ncsu, openpra, robotics, rerun-ccfx, rerun-fresh).

Rules = those of the paper's analysis (bench/analysis/rules.py), unchanged:
- solved = solved in >= 2 of 3 undisturbed repetitions (time = median of the solved ones; compute time = Coyan's
  own "duration": .dft reading + CNF encoding + model counting); a tree-repetition is discarded if any of its
  records overlaps a foreign-load sample of load.tsv (+-30 s) or a record's wall time exceeds 60 + 30 s;
- a returned value counts only if accepted: within 1e-4 (relative) of the reference value, or no reference.
  Reference = the paper's: a value on which >= 2 solver families other than Coyan agree, taken from the rerun
  records (bench/results/rerun-2026-12, its disturbance log and reruns), i.e. the same reference that gave
  Coyan 415 and Coyan (d4) 376 solved original trees.
Also printed: agreement with VibeFTA's value of the rerun (configuration V) on the same tree.

Usage (repository root; numpy needed):
  python3 bench/server/coyanvar_report.py [bench/results/coyanvar-srv/main] [--rerun bench/results/rerun-2026-12]
                                          [--interim] [--json OUT.json]
  --interim: decide trees with fewer than 3 repetitions on the records there are (partial data).
"""
import argparse
import collections as C
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'bench', 'analysis'))
import rules as R  # noqa: E402

CFGS = ['coyan', 'coyan-n', 'coyan-sstd']
LABEL = {'coyan': 'Coyan (GPMC, default)', 'coyan-n': 'Coyan -n (GPMC)', 'coyan-sstd': 'Coyan (SharpSAT-TD)'}
SETS = ['original', 'ccfx', 'fresh']


def rel(a, b):
    if a == b:
        return 0.0
    d = max(abs(a), abs(b))
    return abs(a - b) / d if d else 0.0


def ms(x):
    return '-' if x is None else ('%.1f ms' % (x * 1e3) if x < 1 else '%.2f s' % x)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir', nargs='?', default=os.path.join(ROOT, 'bench', 'results', 'coyanvar-srv', 'main'))
    ap.add_argument('--rerun', default=os.path.join(ROOT, 'bench', 'results', 'rerun-2026-12'))
    ap.add_argument('--interim', action='store_true')
    ap.add_argument('--json')
    a = ap.parse_args()

    # reference values: the paper's rerun, with its disturbance log and reruns (as bench/analysis/analyze.py)
    rp = R.Part(os.path.join(a.rerun, 'main'), os.path.join(a.rerun, 'disturbances.md'),
                os.path.join(a.rerun, 'rerun-main'))
    rr = R.Run(rp)
    old_coyan = {t: rr.outcome('coyan', t) for t in rr.trees if 'coyan' in rr.A}
    vval = {t: rr.A['V'][t]['prob'] for t in rr.trees if rr.A['V'][t].get('status') == 'solved'}

    p = R.Part(a.dir)
    cfgs = [c for c in CFGS if c in p.configs]
    trees = [t for t in p.trees if any(p.specs[t].get(c) for c in cfgs)]
    setof = {t: R.SET_OF_CORPUS[p.corpus[t]] for t in trees}
    print('# Coyan variants: %s' % a.dir)
    print('records %d of %d expected jobs; %d trees; duplicates %d' % (p.nrecords, p.nexpected, len(trees), p.dups))
    skipped = R.read_jsonl(os.path.join(a.dir, 'adaptive-skipped.jsonl'))
    print('adaptive-skipped jobs (failed in reps 1 and 2, rep 3 cannot change the outcome): %d' % len(skipped))
    print('discarded tree-repetitions (foreign load or stall): %d%s' % (
        len(p.disturbed), (' e.g. ' + '; '.join('%s rep %d: %s' % (k[0], k[1], sorted(v)[0][:70])
                                                for k, v in sorted(p.disturbed.items())[:3])) if p.disturbed else ''))
    inf = R.read_jsonl(os.path.join(a.dir, 'infra.jsonl'))
    print('infrastructure failures (infra.jsonl): %d' % len(inf))

    A, OUT = {}, {}
    for c in cfgs:
        A[c] = {}
        for t in trees:
            if not p.specs[t].get(c):
                A[c][t] = {'status': 'n/a'}
                continue
            nexp = len(p.expected.get((c, t), ()))
            d = R.decide(p.records(c, t), nexp, a.interim)
            if d['status'] == 'solved':
                ref = rr.reference(t, 'Coyan') if t in rr.A['V'] else None
                if ref is None:
                    d['outcome'] = 'solved'
                    d['adj'] = 'noref'
                else:
                    e = abs(d['prob'] - ref[0]) / abs(ref[0]) if ref[0] else (0.0 if d['prob'] == 0 else float('inf'))
                    d['ref'], d['rel_err'] = ref[0], e
                    d['adj'] = 'within' if e <= R.REL_TOL else ('underflow' if d['prob'] == 0 and ref[0] > 0 else 'disagree')
                    d['outcome'] = 'solved' if e <= R.REL_TOL else 'wrong'
            else:
                d['outcome'] = d['status']
            A[c][t] = d

    def solved(c, t):
        return A[c][t]['outcome'] == 'solved'

    # ---------------------------------------------------------------- outcomes
    print('\n## Outcomes (paper definition: solved = >= 2 of 3 repetitions and value accepted)\n')
    cls = ['solved', 'wrong', 'timeout', 'memory', 'error', 'pending', 'missing', 'n/a']
    print('| configuration | set | trees | ' + ' | '.join(cls) + ' |')
    print('|---|---|---|' + '---|' * len(cls))
    for c in cfgs:
        for s in SETS + ['all']:
            T = [t for t in trees if s == 'all' or setof[t] == s]
            cnt = C.Counter(A[c][t]['outcome'] for t in T)
            print('| %s | %s | %d | %s |' % (LABEL[c], s, len(T), ' | '.join(str(cnt[k]) for k in cls)))
            OUT.setdefault(c, {})[s] = dict(cnt)
    T = [t for t in trees if setof[t] == 'original']
    print('\nPaper (rerun, same rule): Coyan %d, Coyan (d4) %d solved original trees; this run\'s default Coyan: %d.' % (
        sum(1 for t in T if old_coyan.get(t) == 'solved'),
        sum(1 for t in T if rr.outcome('coyan-d4', t) == 'solved'),
        sum(1 for t in T if solved('coyan', t))))
    same = sum(1 for t in trees if (old_coyan.get(t) == 'solved') == solved('coyan', t))
    print('default Coyan, this run vs rerun: same solved/unsolved verdict on %d of %d trees; solved only now %d, only then %d'
          % (same, len(trees), sum(1 for t in trees if solved('coyan', t) and old_coyan.get(t) != 'solved'),
             sum(1 for t in trees if not solved('coyan', t) and old_coyan.get(t) == 'solved')))

    # ---------------------------------------------------------------- values
    print('\n## Values\n')
    print('| configuration | returned (>= 2 reps) | vs reference: within 1e-4 / disagree / underflow / no ref | '
          'vs VibeFTA: compared | > 1e-9 | > 1e-4 | max rel. diff | max rel. diff between repetitions |')
    print('|---|---|---|---|---|---|---|---|')
    worst = {}
    for c in cfgs:
        ret = [t for t in trees if A[c][t]['status'] == 'solved']
        adj = C.Counter(A[c][t].get('adj') for t in ret)
        cmp_ = [(rel(A[c][t]['prob'], vval[t]), t) for t in ret if t in vval]
        reps = []
        for t in ret:
            v = [r['prob'] for r in p.records(c, t).values() if r['status'] == 'solved']
            reps += [rel(x, y) for x in v for y in v]
        cmp_.sort(reverse=True)
        worst[c] = cmp_[:5]
        print('| %s | %d | %d / %d / %d / %d | %d | %d | %d | %.1e | %.1e |' % (
            LABEL[c], len(ret), adj['within'], adj['disagree'], adj['underflow'], adj['noref'], len(cmp_),
            sum(1 for d, _ in cmp_ if d > 1e-9), sum(1 for d, _ in cmp_ if d > 1e-4), cmp_[0][0] if cmp_ else 0,
            max(reps) if reps else 0))
        OUT[c]['values'] = {'returned': len(ret), 'adjudication': dict(adj), 'vs_V_compared': len(cmp_),
                            'vs_V_gt_1e-9': sum(1 for d, _ in cmp_ if d > 1e-9),
                            'vs_V_gt_1e-4': sum(1 for d, _ in cmp_ if d > 1e-4),
                            'vs_V_max_rel': cmp_[0][0] if cmp_ else None}
    for c in cfgs:
        bad = [(d, t) for d, t in worst[c] if d > 1e-9]
        if bad:
            print('\n%s, largest differences to VibeFTA:' % LABEL[c])
            for d, t in bad:
                print('  %-50s %.17g vs V %.17g (rel %.1e)%s' % (t, A[c][t]['prob'], vval[t], d,
                                                                 ' [not accepted: %s]' % A[c][t]['adj']
                                                                 if A[c][t]['outcome'] == 'wrong' else ''))

    # ---------------------------------------------------------------- times
    print('\n## Compute time (Coyan\'s own clock; median over trees)\n')
    both = [t for t in trees if all(solved(c, t) for c in cfgs)]
    print('| configuration | solved: median | solved by all %d configurations (%d trees): median | '
          'geometric mean of ratio to default |' % (len(cfgs), len(both)))
    print('|---|---|---|---|')
    for c in cfgs:
        own = [A[c][t]['compute'] for t in trees if solved(c, t)]
        pr = [A[c][t]['compute'] for t in both]
        gm = float(np.exp(np.mean([np.log(max(A[c][t]['compute'], 1e-6) / max(A['coyan'][t]['compute'], 1e-6))
                                   for t in both]))) if both else None
        print('| %s | %s | %s | %s |' % (LABEL[c], ms(float(np.median(own))) if own else '-',
                                         ms(float(np.median(pr))) if pr else '-', '%.2f' % gm if gm else '-'))
        OUT[c]['median_compute_s'] = float(np.median(own)) if own else None
        OUT[c]['median_compute_s_common'] = float(np.median(pr)) if pr else None

    # ---------------------------------------------------------------- gains and losses
    print('\n## Gains and losses against the default (same queue)\n')
    print('| configuration | set | solved, default not | default solved, this not | both | neither |')
    print('|---|---|---|---|---|---|')
    for c in cfgs[1:]:
        for s in SETS + ['all']:
            T = [t for t in trees if s == 'all' or setof[t] == s]
            g = [t for t in T if solved(c, t) and not solved('coyan', t)]
            l_ = [t for t in T if solved('coyan', t) and not solved(c, t)]
            print('| %s | %s | %d | %d | %d | %d |' % (LABEL[c], s, len(g), len(l_),
                                                       sum(1 for t in T if solved(c, t) and solved('coyan', t)),
                                                       sum(1 for t in T if not solved(c, t) and not solved('coyan', t))))
            OUT[c].setdefault('vs_default', {})[s] = {'gained': len(g), 'lost': len(l_)}
        lost = [t for t in trees if solved('coyan', t) and not solved(c, t)]
        why = C.Counter(A[c][t]['outcome'] for t in lost)
        print('  %s: trees lost by outcome: %s' % (LABEL[c], dict(why)))
    if 'coyan-n' in cfgs:  # -n acts only on trees whose top gate is an OR
        print('\nNote: -n changes the CNF only when the top gate (after Coyan\'s simplification) is an OR; elsewhere '
              'coyan-n runs the same computation as the default.')
    if a.json:
        json.dump(OUT, open(a.json, 'w'), indent=1)
        print('\nwrote %s' % a.json)


if __name__ == '__main__':
    main()
