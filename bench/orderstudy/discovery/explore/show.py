import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, numpy as np

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk))
lst = []
for k, e in ev.items():
    m = R.Mod(recs[k]); cand, best, xs = GD.summarize(e, m)
    if xs in ('ok',) and m.n >= int(sys.argv[1]) and m.n <= int(sys.argv[2]):
        lst.append((cand['sloan'][0] / best, k, m, cand, best))
lst.sort(key=lambda x: -x[0])
for ratio, k, m, cand, best in lst[:int(sys.argv[3])]:
    print('=' * 80)
    print(k, nk[k]['set'], 'n', m.n, 'G', m.G, 'opt', best, 'sloan', cand['sloan'][0],
          {h: cand[h][0] for h in GD.HEUR})
    args, par = O.graph(m)
    for gi, (op, kk, lits) in enumerate(m.gates):
        nm = lambda l: ('~' if l & 1 else '') + (f"x{l>>1}" if (l >> 1) < m.n else f"g{(l>>1)-m.n}")
        print(f"  g{gi} = {op}{'(' + str(kk) + ')' if op == 'atleast' else ''} " + " ".join(nm(l) for l in lits))
    print('  outputs', m.outputs, 'inkind', m.inkind)
    print('  parents', [len(par[i]) for i in range(m.n)])
    print('  exact :', cand['exact'][1])
    print('  sloan :', m.horders['sloan'])
    print('  topo  :', m.horders['topo'], cand['topo'][0])
    print('  dfs   :', m.horders['dfs'], cand['dfs'][0])
