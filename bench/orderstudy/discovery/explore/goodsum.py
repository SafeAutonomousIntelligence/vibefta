import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import good as GD, records as R, numpy as np
import common as C

df = C.load_table()
nk = GD.nt_keys(); ev = GD.load_eval('nt_good'); recs = R.read_records(set(nk))
rows = []
st = collections.Counter()
for k, e in ev.items():
    m = R.Mod(recs[k]); cand, best, xs = GD.summarize(e, m)
    old = df.loc[k, 'best_known']
    st[xs] += 1
    sifts = {l: s for l, (s, p) in cand.items() if l.startswith('sift:')}
    bs = min(sifts.values()) if sifts else np.nan
    win = [l for l, s in sifts.items() if s == bs]
    rows.append((k, m.n, old, best, cand['sloan'][0], bs, xs, win, nk[k]['set']))
print(st)
r = np.array([(b / o) for k, n, o, b, s, bs, xs, w, ss in rows])
print('new best / old best known: GM', np.exp(np.log(r).mean()), 'improved >1%:', np.sum(r < 0.99), 'of', len(r))
s = np.array([(sl / b) for k, n, o, b, sl, bs, xs, w, ss in rows])
print('sloan / new best GM', np.exp(np.log(s).mean()))
for ss in ['core', 'wang200', 'robotics']:
    sel = [i for i, x in enumerate(rows) if x[8] == ss]
    print(ss, len(sel), 'sloan/best', np.exp(np.log(s[sel]).mean()), 'new/old', np.exp(np.log(r[sel]).mean()))
# exact for 17-20
ex = [(n, xs) for k, n, o, b, sl, bs, xs, w, ss in rows if 16 < n <= 20]
print('17-20:', collections.Counter(x for _, x in ex))
# which start wins sifting (n>20)
wc = collections.Counter()
for k, n, o, b, sl, bs, xs, w, ss in rows:
    if n > 20:
        for l in w:
            wc[l] += 1 / len(w)
print('sift start that wins (n>20):', sorted(wc.items(), key=lambda x: -x[1]))
# exact vs best sift on n<=20
gap = [bs / b for k, n, o, b, sl, bs, xs, w, ss in rows if xs in ('ok', 'ok_lower_bound')]
print('best sift / exact (n<=20):', np.exp(np.log(gap).mean()), 'sift optimal in', np.mean(np.array(gap) <= 1.0))
