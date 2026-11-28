#!/usr/bin/env python3
"""Phase 2H: offline simulation of race rules on FTA_RACE_ORACLE data (bench/p2/f_oracle.py format; oracle run
with the race policy of U without escalation, so that the oracle covers every module that no order finished at
1M; last oracle stage = FTA_RACE_ORACLE_BUDGET, a stand-in for the full budget).

Per module: the cost (ms, from the oracle's single-order builds) of everything after the 1M round under a rule,
plus the 64K/1M race (equal for all rules, from the race lines). A rule (dict):
  esc     escalation rounds [(MB, n), ...] (U: [(4, 3), (16, 2)]); ranking by gates, then sub, then 1M run order
  fb      "none" | "last" (U: the other candidates of the last round, fresh) | "all" (+fba: every other order in
          the 1M ranking, fresh, each with WORK lookups)
  cap     None, or a work cap for the chosen order's full build and each fallback, as a factor of the module's
          race lookups (64K .. last escalation round); a capped build counts as failed; afterwards (if every
          build failed or was capped) the capped ones run again without a cap, in the same order
Output: per module the chosen order, ms, and whether it succeeded; totals. sim.py FILE... [--modules]"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "p2"))
from f_oracle import load  # noqa: E402

WORK = 400_000_000  # +w8 x 50M: work limit of a +fba fallback build


def stages(mod, k):
    """oracle stages of order k (cumulative): dicts with mb, status, prog, sub, created, lookups, ms."""
    out = []
    for a in mod["oracle"]:
        if a["k"] != k or a["status"] == "same" or a["ms"] is None or a["b"] is None:
            continue
        out.append(dict(mb=a["b"] >> 20, status=a["status"], prog=a.get("prog", 1 << 30), sub=a.get("sub", 0),
                        created=a.get("created", 0), lookups=a.get("lookups", 0), ms=a["ms"]))
    return out


def stage_at(st, mb):
    """state of the build continued to budget mb: its finish (if at or below mb), else the stage at mb."""
    for s in st:
        if s["status"] == "ok" and s["mb"] <= mb:
            return s
        if s["mb"] == mb:
            return s
    return st[-1]


def capped(st, start, cap):
    """continue a build from stage `start` (None = fresh) to the end with at most `cap` more lookups (None = no
    cap). Returns (ok, ms spent, capped?)."""
    fin = st[-1]
    l0, m0 = (start["lookups"], start["ms"]) if start else (0, 0.0)
    if fin["status"] == "WORK" and cap is None:
        return False, fin["ms"] - m0, False
    need = fin["lookups"] - l0
    if cap is None or need <= cap:
        return fin["status"] == "ok", fin["ms"] - m0, False
    # stopped at the cap: time interpolated linearly in lookups between the surrounding stages
    target = l0 + cap
    prev = (l0, m0)
    for s in st:
        if s["lookups"] <= l0:
            continue
        if s["lookups"] >= target:
            f = (target - prev[0]) / max(1, s["lookups"] - prev[0])
            return False, prev[1] + f * (s["ms"] - prev[1]) - m0, True
        prev = (s["lookups"], s["ms"])
    return False, fin["ms"] - m0, True


def simulate(mod, rule):
    r1m = [a for a in mod["race"] if a["b"] == 1 << 20]
    order = [a["k"] for a in r1m]
    st = {k: stages(mod, k) for k in order}
    order = [k for k in order if st[k]]
    if not order or any(st[k][-1]["status"] == "FAIL" and st[k][-1]["mb"] < 40 for k in order):
        return None  # incomplete oracle data (the run was stopped inside this module)
    pos = {k: i for i, k in enumerate(order)}
    race_ms = sum(a["ms"] for a in mod["race"] if a["b"] <= 1 << 20)
    race_lookups = sum(a.get("lookups", 0) for a in mod["race"] if a["b"] <= 1 << 20)
    cur = {k: st[k][0] for k in order}
    rank = lambda ks: sorted(ks, key=lambda k: (-cur[k]["prog"], -cur[k]["sub"], pos[k]))
    ranked1m = rank(order)
    cands = ranked1m
    ms = 0.0
    for mb, n in rule["esc"]:
        nxt = []
        for k in cands[:n]:
            s = stage_at(st[k], mb)
            lim = 8 * (mb << 20)  # +w8: work limit of a race round
            d = s["lookups"] - cur[k]["lookups"]
            if d > lim:  # stopped by the race's work limit: dropped (time pro rata)
                ms += lim / d * (s["ms"] - cur[k]["ms"])
                race_lookups += lim
                continue
            ms += s["ms"] - cur[k]["ms"]
            race_lookups += d
            cur[k] = s
            if s["status"] == "ok":
                return dict(k=k, ms=ms, race=race_ms, ok=True, builds=0)
            nxt.append(k)
        cands = rank(nxt)
    if rule["fb"] == "none":
        tries = cands[:1]
    elif rule["fb"] == "last":
        tries = cands
    else:
        tries = cands[:1] + [k for k in ranked1m if k != cands[0]]
    if rule.get("ratio") is not None and cands:
        k = cands[0]
        rule["ratio"].append((st[k][-1]["status"], (st[k][-1]["lookups"] - cur[k]["lookups"]) / max(1, race_lookups), (st[k][-1]["lookups"] - cur[k]["lookups"]) / max(1, cur[k]["lookups"]), (st[k][-1]["created"] - cur[k]["created"]) / 1e6,
                              st[k][-1]["ms"] - cur[k]["ms"]))
    cap = rule.get("cap")
    cap_l = cap * cur[cands[0]]["lookups"] if cap else None  # F x the chosen order's own race lookups
    deferred = []
    for i, k in enumerate(tries):
        start = cur[k] if i == 0 else None
        c = cap_l
        if i > 0 and rule["fb"] == "all":
            c = min(c, WORK) if c else WORK
        ok, t, was_capped = capped(st[k], start, c)
        ms += t
        if ok:
            return dict(k=k, ms=ms, race=race_ms, ok=True, builds=i)
        if was_capped and cap_l:
            deferred.append(k)
    for k in deferred:  # second pass without the cap (fresh builds)
        ok, t, _ = capped(st[k], None, WORK if rule["fb"] == "all" else None)
        ms += t
        if ok:
            return dict(k=k, ms=ms, race=race_ms, ok=True, builds=len(tries))
    return dict(k=cands[0], ms=ms, race=race_ms, ok=False, builds=len(tries))


U = dict(esc=[(4, 3), (16, 2)], fb="last")
RULES = {
    "U": U,
    "U+fba": dict(U, fb="all"),
    "U no esc": dict(esc=[], fb="last"),
    "U+fba cap1": dict(U, fb="all", cap=1),
    "U+fba cap2": dict(U, fb="all", cap=2),
    "U+fba cap4": dict(U, fb="all", cap=4),
    "U+fba cap1/2": dict(U, fb="all", cap=0.5),
}

if __name__ == "__main__":
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    show = "--modules" in sys.argv
    trees = load(files)
    mods = [(t["tree"], key, m) for t in trees for key, m in t["mods"].items() if m["oracle"]]
    tot = {r: [0.0, 0, 0] for r in RULES}
    if show:
        print("module".ljust(30) + "".join(r.rjust(16) for r in RULES))
    n = 0
    for name, key, m in mods:
        if simulate(m, U) is None:
            continue
        n += 1
        row = (name.replace(".xml", "")[:22] + f" a{key[0]}m{key[1]}").ljust(30)
        for r, rule in RULES.items():
            res = simulate(m, rule)
            tot[r][0] += res["ms"]
            tot[r][1] += res["ok"]
            tot[r][2] += res["ok"] and res["ms"] + res["race"] <= 50_000
            row += (f"k{res['k']} {res['ms'] / 1000:6.1f}s" + ("" if res["ok"] else "X")).rjust(16)
        if show:
            print(row)
    print(f"{n} modules")
    rr = dict(U, ratio=[])
    for name, key, m in mods:
        if simulate(m, U) is not None:
            simulate(m, rr)
    print("U's chosen order, full build after the race: status, lookups / race lookups, lookups / its own race "
          "lookups, nodes created (M), ms:")
    for st_, r, r2, c, t in sorted(rr["ratio"], key=lambda x: x[2]):
        print(f"  {st_:4s} {r:6.2f} {r2:6.2f} {c:6.1f} {t / 1000:6.1f} s")
    for r, v in tot.items():
        print(f"{r:14s} ms after 1M {v[0] / 1000:8.1f} s   built {v[1]:3d}   built within 50 s incl. race {v[2]:3d}")
