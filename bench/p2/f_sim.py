#!/usr/bin/env python3
"""Phase 2F: offline simulation of race choice rules on FTA_RACE_ORACLE data (bench/p2/f_oracle.py format).

For each module that no order finished at 1M: the cost (ms, from the oracle's single-order builds, and nodes
created) of the 1M choice plus escalation rounds and the full build under a rule. A rule: key = "gates" or
"sub" (gates, then arguments combined in the stopping gate); esc = [(budget MB, candidates), ...]; fb = fallback
to the next candidate when the full build fails. Race costs of the 64K/1M rounds are equal for all rules (same
portfolio) and left out. f_sim.py FILE..."""
import sys

from f_oracle import load

FULL = 47  # MB, the oracle's last stage (50M nodes)


def stages(mod, k):
    """oracle stages of order k: list of (budget MB, status, prog, sub, created, ms) (cumulative)."""
    out = []
    for a in mod["oracle"]:
        if a["k"] != k or a["status"] == "same":
            continue
        out.append((a["b"] >> 20, a["status"], a.get("prog", 0), a.get("sub", 0), a.get("created", 0), a["ms"]))
    return out


def at(st, mb):
    """stage with budget mb (the build's state when it stopped there, or its finish if earlier)."""
    for s in st:
        if s[0] >= mb or s[1] == "ok":
            return s if s[0] <= mb or s[1] != "ok" else s
    return st[-1]


def simulate(mod, key, esc, fb):
    r1m = [a for a in mod["race"] if a["b"] == 1 << 20]
    order = [a["k"] for a in r1m]  # 1M run order
    st = {k: stages(mod, k) for k in order}
    st = {k: v for k, v in st.items() if v}
    order = [k for k in order if k in st]
    prog = {k: (st[k][0][2], st[k][0][3] if key == "sub" else 0) for k in order}
    pos = {k: i for i, k in enumerate(order)}
    ms = cr = 0.0
    cur = {k: st[k][0] for k in order}  # current stage of each kept attempt (1M)
    cands = sorted(order, key=lambda k: (-prog[k][0], -prog[k][1], pos[k]))
    for mb, m in esc:
        cands = cands[:m]
        nxt = []
        for k in cands:
            s = next(x for x in st[k] if x[0] >= mb or x[1] == "ok") if any(x[0] >= mb or x[1] == "ok" for x in st[k]) else st[k][-1]
            # stage reached when continued to budget mb: the first stage with budget >= mb, or the finish
            s = None
            for x in st[k]:
                if x[1] == "ok" and x[0] <= mb:
                    s = x
                    break
                if x[0] == mb:
                    s = x
                    break
            if s is None:
                s = st[k][-1]
            ms += s[5] - cur[k][5]
            cr += s[4] - cur[k][4]
            cur[k] = s
            if s[1] == "ok":
                return k, ms, cr, True
            nxt.append(k)
        cands = sorted(nxt, key=lambda k: (-cur[k][2], -(cur[k][3] if key == "sub" else 0), pos[k]))
    for i, k in enumerate(cands):
        fin = st[k][-1]
        if i == 0:
            ms += fin[5] - cur[k][5]
            cr += fin[4] - cur[k][4]
        else:
            ms += fin[5]
            cr += fin[4]
        if fin[1] == "ok":
            return k, ms, cr, True
        if not fb:
            break
    return cands[0], ms, cr, False


RULES = {
    "pu": ("gates", [], False),
    "sub": ("sub", [], False),
    "e4x2": ("gates", [(4, 2)], False),
    "sub+e4x2": ("sub", [(4, 2)], False),
    "sub+e4x3": ("sub", [(4, 3)], False),
    "sub+e4x2+e16x1": ("sub", [(4, 2), (16, 1)], False),
    "sub+e4x3+e16x2": ("sub", [(4, 3), (16, 2)], False),
    "sub+e4x5": ("sub", [(4, 5)], False),
    "e4x5": ("gates", [(4, 5)], False),
    "sub+e4x2+fb": ("sub", [(4, 2)], True),
    "sub+e4x3+e16x2+fb": ("sub", [(4, 3), (16, 2)], True),
}

if __name__ == "__main__":
    trees = load(sys.argv[1:])
    mods = [(t["tree"], key, m) for t in trees for key, m in t["mods"].items() if m["oracle"]]
    tot = {r: [0, 0, 0] for r in RULES}
    print("module".ljust(28) + "".join(r[:16].rjust(17) for r in RULES))
    for name, key, m in mods:
        row = name[:20] + f" m{key[1]}"
        row = row.ljust(28)
        for r, (kk, esc, fb) in RULES.items():
            k, ms, cr, ok = simulate(m, kk, esc, fb)
            tot[r][0] += ms
            tot[r][1] += cr
            tot[r][2] += 0 if ok else 1
            row += f"k{k} {ms / 1000:5.1f}s{'' if ok else 'X'} {cr / 1e6:5.1f}M".rjust(17)
        print(row)
    print("TOTAL".ljust(28) + "".join(f"{v[0] / 1000:6.1f}s {v[1] / 1e6:5.0f}M f{v[2]}".rjust(17) for v in tot.values()))
