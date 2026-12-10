"""BDD packages in ms per size class Replay: build_ms (operations alone); pipeline: whole VibeFTA
compute time with each package inside. Median over rounds per tree, then median over the trees of a class
that every listed package solves. Sources: bench/results/bdd-replay/{auto,pipeline}.jsonl and
bench/results/bdd-phase2/replay-{dev,test}.jsonl (VibeFTA's optimized package and CUDD, second session)."""
import json, collections, numpy as np, os
from common import R, load_run, ROOT
B = os.path.join(ROOT, 'bench', 'results') + '/'
size = load_run().size
def per_tree(files, key, val, keep):
    d = collections.defaultdict(list)
    for f in files:
        for l in open(B + f):
            r = json.loads(l)
            k = key(r)
            if k is None or not keep(r): continue
            d[k].append(r)
    out = collections.defaultdict(dict)
    for (lib, t), rs in d.items():
        ok = [val(r) for r in rs if r.get('status') == 'ok' and r.get('rc', 0) == 0]
        if len(ok) * 2 > len(rs):  # solved in most rounds
            out[lib][t] = float(np.median(ok))
    return out
rep = per_tree(['bdd-replay/auto.jsonl'], lambda r: (r.get('lib'), r['tree']) if r.get('lib') else None,
               lambda r: r['build_ms'], lambda r: r.get('config') == 'defaults')
ph2 = per_tree(['bdd-phase2/replay-dev.jsonl', 'bdd-phase2/replay-test.jsonl'],
               lambda r: (r['run'].split(':')[0], r['tree']), lambda r: r['build_ms'], lambda r: r['run'].endswith(':defaults'))
pipe = per_tree(['bdd-replay/pipeline.jsonl'], lambda r: (r['engine'], r['tree']), lambda r: r['timing']['analysis'], lambda r: True)
trees = sorted(set(rep['cudd']) | set(rep['oxidd']))
print('replay trees', len(trees), 'sizes known', sum(t in size for t in trees))
def cls(t): return R.size_bin(size[t])
def table(name, D, libs):
    print('\n==', name)
    common = [t for t in trees if all(t in D[l] for l in libs)]
    for l in libs + [x for x in D if x not in libs]:
        row = [l, 'solved %d' % sum(t in D[l] for t in trees)]
        for k in range(3):
            T = [t for t in common if cls(t) == k]
            row.append('%s: %.3g ms (n=%d)' % (['<300', '300-999', '>=1000'][k], np.median([D[l][t] for t in T]) if T and all(t in D[l] for t in T) else float('nan'), len(T)))
        print('  '.join(row))
table('replay session 1', rep, ['cudd', 'oxidd', 'sylvan', 'buddy', 'own'])
table('replay session 2 (phase 2)', ph2, ['cudd', 'new', 'base'])
table('pipeline', pipe, ['own', 'cudd', 'oxidd', 'sylvan', 'buddy', 'own-iface', 'cudd-direct'])
print('\nclass counts of the 80 trees:', collections.Counter(cls(t) for t in trees))

print('\n#### geometric means (ms) over trees solved by all but Adiar, per class')
def gm(x): return float(np.exp(np.mean(np.log(x))))
for name, D, libs in [('replay1', rep, ['cudd', 'oxidd', 'sylvan', 'buddy', 'own']), ('replay2', ph2, ['cudd', 'new']),
                      ('pipeline', pipe, ['own', 'cudd', 'oxidd', 'sylvan', 'buddy', 'own-iface', 'cudd-direct'])]:
    common = [t for t in trees if all(t in D[l] for l in libs) and all(D[l][t] > 0 for l in libs)]
    print(name, 'common', len(common))
    for l in libs:
        print('  %-12s' % l + '  '.join('%.3g' % gm([D[l][t] for t in common if cls(t) == k]) + ' (n=%d)' % sum(cls(t) == k for t in common) for k in range(3)))
    if name == 'replay1':
        T = [t for t in trees if t in D['adiar']]
        print('  adiar solves', len(T), ' '.join('%.3g' % gm([D['adiar'][t] for t in T if cls(t) == k]) if any(cls(t)==k for t in T) else 'nan' for k in range(3)),
              'cudd same trees', ' '.join('%.3g' % gm([D['cudd'][t] for t in T if cls(t) == k]) if any(cls(t)==k for t in T) else 'nan' for k in range(3)))
