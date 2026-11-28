"""Writes an ordereval input file: the records of the chosen modules with extra 'order <label> <perm>' lines.

usage: mkinput.py OUT.txt.gz POP [generator ...]
  POP = nt (development NT modules) or a (development modules with all ten orders finished) or
        file:<modules.txt.gz> (every record of that file, e.g. the held-out set)
  generator = name of a function in candidates.GENERATORS, or 'good' (best known order of nt_good runs)
The heuristic 'horder' lines are kept (so every run re-evaluates the ten orders too) unless --no-horders."""
import gzip
import os
import sys

import candidates as CA
import good as GD
import records as R

HERE = os.path.dirname(os.path.abspath(__file__))


def pop_keys(pop):
    if pop == "nt":
        return list(GD.nt_keys())
    if pop == "a":
        import common as C
        df = C.load_table()
        d = C.dev(df)
        d = d[(d.n >= 4) & d.all10]
        return list(d.index)
    if pop.startswith("file:"):  # every record of another module file (held-out evaluation)
        return list(R.read_records(None, pop[5:]))
    raise SystemExit("unknown population " + pop)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keep_h = "--no-horders" not in sys.argv
    out, pop, gens = args[0], args[1], args[2:]
    keys = pop_keys(pop)
    recs = R.read_records(set(keys), pop[5:]) if pop.startswith("file:") else R.read_records(set(keys))
    ev = GD.load_eval("nt_good") if "good" in gens else {}
    with gzip.open(out, "wt") as f:
        for k in keys:
            m = R.Mod(recs[k])
            o = {}
            for g in gens:
                if g == "good":
                    if k in ev:
                        cand, best, _ = GD.summarize(ev[k], m)
                        o["good"] = GD.best_order(cand, best)
                else:
                    o[g] = CA.GENERATORS[g](m)
                    assert sorted(o[g]) == list(range(m.n)), (g, k)
            f.write(R.with_orders(recs[k], o, keep_horders=keep_h))


if __name__ == "__main__":
    main()
