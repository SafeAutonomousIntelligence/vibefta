import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, orders as O, numpy as np

nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk)); r1 = GD.load_eval('r1')
lst = []
lo, hi, cnt = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
for k, e in ev.items():
    m = R.Mod(recs[k]); cand, best, xs = GD.summarize(e, m)
    if lo <= m.n <= hi and 'exact' in cand:
        rs = r1[k]['orders']['order:rev-sloan'].get('size', 4e6)
        lst.append((rs / cand['sloan'][0], k, m, cand, best, rs))
lst.sort(key=lambda x: x[0])
for ratio, k, m, cand, best, rs in lst[:cnt]:
    print('=' * 80)
    print(k, nk[k]['set'], 'n', m.n, 'opt', best, 'sloan', cand['sloan'][0], 'rev-sloan', rs, 'dfs', cand['dfs'][0])
    args, par = O.graph(m)
    nm = lambda l: ('~' if l & 1 else '') + (f"x{l>>1}" if (l >> 1) < m.n else f"g{(l>>1)-m.n}")
    for gi, (op, kk, lits) in enumerate(m.gates):
        print(f"  g{gi} = {op}{'(' + str(kk) + ')' if op == 'atleast' else ''} " + " ".join(nm(l) for l in lits))
    print('  parents', [len(par[i]) for i in range(m.n)])
    print('  exact :', cand['exact'][1])
    print('  sloan :', m.horders['sloan'])
