#!/usr/bin/env python3
"""Phase 2 analysis of bench/p2/run.sh results.

  report.py bottlenecks RUN [--sample S]       time split per family group and size class (markdown)
  report.py compare A B [--sample S] [--list]   A/B: solved, sums, medians, per-tree ratio B/A (95 % CI),
                                                 result agreement (probability within 1e-9 relative)
Times are VibeFTA's own clocks (timingMs): analysis = compute (as in the benchmark).
"""
import argparse
import collections
import json
import math
import os
import random
import statistics

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNS = os.path.join(ROOT, "bench", "results", "p2-runs")


def load_run(name):
    return {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(RUNS, name + ".jsonl")) if l.strip())}


def load_sample(path):
    rows = [l.rstrip("\n").split("\t") for l in open(path) if l.strip() and not l.startswith("#")]
    return {r[0]: dict(zip(rows[0], r)) for r in rows[1:]}


def group(fam):
    if fam in ("random_scram", "random_scram_prob", "scram_gen", "coyan_gen"):
        return "core-generated"
    if fam.startswith("robotics") or fam.startswith("wang") or fam.startswith("ncsu") or fam.startswith("openpra"):
        return fam.split("-")[0] if fam.startswith("robotics") else fam
    return "core-industrial"


SIZES = ["0-100", "101-1k", "1k-10k", ">10k"]
COLS = [("read", "reading"), ("setup", "setup"), ("pre", "preprocessing"), ("ordc", "order computation"),
        ("race", "order race (discarded)"), ("build", "BDD construction"), ("retry", "failed preproc. attempts"),
        ("eval", "evaluation"), ("rest", "rest")]


def split(r):
    """Disjoint parts (ms) of one run: analysis = setup + pre + ordc + race + build + retry + eval + rest."""
    t = r.get("t") or {}
    d = {"read": t.get("load", 0.0)}
    if r.get("ok"):
        d["setup"] = t.get("instance", 0.0)
        d["pre"] = t.get("preprocess", 0.0) - t.get("orders", 0.0)
        d["ordc"] = t.get("orders", 0.0)
        d["race"] = t.get("race", 0.0)
        d["build"] = t.get("bddBuild", 0.0)
        d["retry"] = t.get("retry", 0.0)
        d["eval"] = t.get("evaluate", 0.0)
        d["rest"] = t.get("analysis", 0.0) - sum(d[k] for k in ("setup", "pre", "ordc", "race", "build", "retry", "eval"))
    return d


def fmt_s(ms):
    return f"{ms / 1e3:.3f}"


COL_DOC = """Columns are disjoint; apart from reading, their sum is the compute time (`timingMs.analysis`, as in the
benchmark). reading = file parsing (`load`, not part of compute); setup = model instance; preprocessing = PDAG
construction of the attempt that was used (normalisation, coalescing, Boolean optimization P9, modules) without
the static orders; order computation = the static variable orders; order race (discarded) = per-module BDD
builds of the order race abandoned at their node budget; BDD construction = the module builds whose result is
used (incl. freeze); failed preproc. attempts = whole preprocessing-portfolio attempts that hit their node
budget; evaluation = probabilities from the circuits; rest = compute minus all of these (BDD manager
allocation and release, assembling the result). Unsolved trees: compute until the failure, not split.
core-generated = random_scram, random_scram_prob, scram_gen, coyan_gen; core-industrial = aralia, aralia-nc,
ffort, railway, industry, sprinkler."""


def bottlenecks(a):
    run, sample = load_run(a.run), load_sample(a.sample)
    out = []
    p = out.append
    cells = collections.defaultdict(lambda: collections.defaultdict(float))
    count = collections.Counter()
    solved = collections.Counter()
    unsolved_ms = collections.defaultdict(float)
    for iid, s in sample.items():
        r = run.get(iid)
        if r is None:
            continue
        key = (group(s["family"]), s["size_class"])
        count[key] += 1
        if r.get("ok"):
            solved[key] += 1
            for k, v in split(r).items():
                cells[key][k] += v
            cells[key]["analysis"] += r["t"].get("analysis", 0.0)
        else:
            unsolved_ms[key] += (r.get("t") or {}).get("analysis", r.get("wall", 0) * 1e3)
    keys = sorted(count, key=lambda k: (k[0], SIZES.index(k[1]) if k[1] in SIZES else 9))
    tot = collections.defaultdict(float)
    p(f"# Phase 2: where VibeFTA's compute time goes (run `{a.run}`)")
    p("")
    if a.note:
        p(a.note)
        p("")
    p(f"Sample `{os.path.relpath(a.sample, ROOT)}` ({len(sample)} trees, development families only). Times are VibeFTA's own "
      "clocks (`timingMs`); sums in s, medians in ms.")
    p("")
    p(COL_DOC)
    p("")
    p("## Time split per family group and size class (basic events), sums in s")
    p("")
    p("| family group | size (BE) | trees | solved | " + " | ".join(c[1] for c in COLS) + " | compute (solved) | unsolved: compute until failure |")
    p("|---|---|---|---|" + "---|" * len(COLS) + "---|---|")
    for k in keys:
        c = cells[k]
        for x, v in c.items():
            tot[x] += v
        tot["n"] += count[k]
        tot["ok"] += solved[k]
        tot["uns"] += unsolved_ms[k]
        p(f"| {k[0]} | {k[1]} | {count[k]} | {solved[k]} | " + " | ".join(fmt_s(c[x]) for x, _ in COLS) +
          f" | {fmt_s(c['analysis'])} | {fmt_s(unsolved_ms[k]) if unsolved_ms[k] else '–'} |")
    p(f"| **all** | | {int(tot['n'])} | {int(tot['ok'])} | " + " | ".join(f"**{fmt_s(tot[x])}**" for x, _ in COLS) +
      f" | **{fmt_s(tot['analysis'])}** | {fmt_s(tot['uns'])} |")
    p("")
    p("Shares of the compute time of the solved trees: " + ", ".join(
        f"{n} {100 * tot[x] / tot['analysis']:.1f} %" for x, n in sorted(COLS, key=lambda c: -tot[c[0]]) if x != "read") + ".")
    parts = collections.defaultdict(list)
    ok = [run[i] for i in sample if i in run and run[i].get("ok")]
    for r in ok:
        for k, v in split(r).items():
            parts[k].append(v)
        parts["analysis"].append(r["t"].get("analysis", 0.0))
    p("")
    p("Median per solved tree (ms): " + ", ".join(f"{n} {statistics.median(parts[x]):.2f}" for x, n in COLS) +
      f"; compute {statistics.median(parts['analysis']):.2f}.")
    p("")
    p("## Main bottlenecks (ranked by total time; largest trees per item)")
    p("")
    ranked = sorted([c for c in COLS if c[0] != "read"], key=lambda c: -tot[c[0]])
    for x, name in ranked[:a.top]:
        top = sorted(ok, key=lambda r: -split(r)[x])[:6]
        items = ", ".join(f"{r['id']} {split(r)[x] / 1e3:.2f} s (of {r['t']['analysis'] / 1e3:.2f} s, peak "
                          f"{(r.get('stats') or {}).get('bddPeakNodes', 0) / 1e6:.1f}M nodes)" for r in top if split(r)[x] >= 1)
        p(f"- **{name}: {fmt_s(tot[x])} s ({100 * tot[x] / tot['analysis']:.1f} %).** Largest: {items}.")
        if x == "race":
            worse = [r for r in ok if r["t"].get("race", 0) > r["t"].get("bddBuild", 0) and r["t"].get("race", 0) >= 100]
            p(f"  On {len(worse)} trees the discarded race costs more than the build that is used "
              f"({sum(r['t']['race'] for r in worse) / 1e3:.2f} s): " +
              ", ".join(f"{r['id']} race {r['t']['race'] / 1e3:.2f} s vs build {r['t']['bddBuild'] / 1e3:.2f} s"
                        for r in sorted(worse, key=lambda r: -r['t']['race'])[:4]) + ".")
    uns = [i for i in sample if i in run and not run[i].get("ok")]
    if uns:
        p(f"- **Unsolved: {len(uns)} trees, {fmt_s(tot['uns'])} s until failure:** " +
          ", ".join(f"{i} ({'node budget' if 'budget exceeded' in (run[i].get('err') or '') else 'timeout' if run[i].get('timeout') else 'error'})" for i in uns) + ".")
    text = "\n".join(out) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        open(a.out, "w").write(text)
    print(text)


def geo_ci(rat, seed=1, n=2000):
    g = math.exp(sum(map(math.log, rat)) / len(rat))
    rnd = random.Random(seed)
    bs = sorted(math.exp(sum(math.log(rat[rnd.randrange(len(rat))]) for _ in rat) / len(rat)) for _ in range(n))
    return g, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def compare(a):
    A, B, sample = load_run(a.a), load_run(a.b), load_sample(a.sample)
    ids = [i for i in sample if i in A and i in B]
    if a.family:
        ids = [i for i in ids if group(sample[i]["family"]) in a.family.split(",") or sample[i]["family"] in a.family.split(",")]
    mism = []
    for i in ids:
        ra, rb = A[i], B[i]
        if ra.get("ok") and rb.get("ok") and abs(ra["prob"] - rb["prob"]) > 1e-9 * abs(ra["prob"]) + 1e-300:
            mism.append((i, ra["prob"], rb["prob"]))
    def summ(R):
        ok = [R[i] for i in ids if R[i].get("ok")]
        ms = [r["ms"] for r in ok]
        return f"solved {len(ok)}/{len(ids)}, compute sum {sum(ms) / 1e3:.3f} s, median {statistics.median(ms):.2f} ms" if ms else "none"
    print(f"A = {a.a}: {summ(A)}")
    print(f"B = {a.b}: {summ(B)}")
    both = [i for i in ids if A[i].get("ok") and B[i].get("ok")]
    print(f"both solved {len(both)}: sum A {sum(A[i]['ms'] for i in both) / 1e3:.3f} s, B {sum(B[i]['ms'] for i in both) / 1e3:.3f} s")
    rat = [B[i]["ms"] / A[i]["ms"] for i in both if max(A[i]["ms"], B[i]["ms"]) > a.min_ms]
    if rat:
        g, lo, hi = geo_ci(rat)
        print(f"per-tree ratio B/A (geo-mean, {len(rat)} trees > {a.min_ms:g} ms): {g:.3f} [{lo:.3f}, {hi:.3f}]; "
              f"B faster on {sum(x < 1 for x in rat)}, slower on {sum(x > 1 for x in rat)}")
    small = [i for i in both if max(A[i]["ms"], B[i]["ms"]) <= a.min_ms]
    if small:
        rs = [B[i]["ms"] / A[i]["ms"] for i in small if A[i]["ms"] > 0 and B[i]["ms"] > 0]
        g, lo, hi = geo_ci(rs)
        print(f"small trees (<= {a.min_ms:g} ms, {len(small)}): sum A {sum(A[i]['ms'] for i in small):.1f} ms, "
              f"B {sum(B[i]['ms'] for i in small):.1f} ms; median A {statistics.median(A[i]['ms'] for i in small):.2f} ms, "
              f"B {statistics.median(B[i]['ms'] for i in small):.2f} ms; geo-mean ratio {g:.3f} [{lo:.3f}, {hi:.3f}]")
    pre = lambda R, i: (R[i].get("t") or {}).get("preprocess", 0.0)
    print(f"preprocessing (incl. orders) sum over both solved: A {sum(pre(A, i) for i in both) / 1e3:.3f} s, "
          f"B {sum(pre(B, i) for i in both) / 1e3:.3f} s")
    # deterministic counters (both solved)
    st = lambda R, i, k: (R[i].get("stats") or {}).get(k, 0) or 0
    for k in ("bddPeakNodes", "modules", "pdagGates", "circuitNodes"):
        sa, sb = sum(st(A, i, k) for i in both), sum(st(B, i, k) for i in both)
        rk = [st(B, i, k) / st(A, i, k) for i in both if st(A, i, k) > 0 and st(B, i, k) > 0]
        g = math.exp(sum(map(math.log, rk)) / len(rk)) if rk else float("nan")
        print(f"  {k:13s} sum A {sa:>12,d}  B {sb:>12,d}  geo-mean ratio {g:.4f}; B lower on "
              f"{sum(st(B, i, k) < st(A, i, k) for i in both)}, higher on {sum(st(B, i, k) > st(A, i, k) for i in both)}")
    for k in ("p7Merges", "p8Rewrites"):
        if any(st(B, i, k) for i in both):
            print(f"  {k}: {sum(st(B, i, k) for i in both)} on {sum(st(B, i, k) > 0 for i in both)} trees")
    rel = [abs(A[i]["prob"] - B[i]["prob"]) / abs(A[i]["prob"]) for i in both if A[i]["prob"]]
    if rel:
        print(f"max. relative probability difference: {max(rel):.2e}")
    only_a = [i for i in ids if A[i].get("ok") and not B[i].get("ok")]
    only_b = [i for i in ids if B[i].get("ok") and not A[i].get("ok")]
    print(f"solved only by A: {only_a}\nsolved only by B: {only_b}")
    print(f"probability mismatches (> 1e-9 rel.): {len(mism)} {mism[:5]}")
    if a.list:
        for i in sorted(ids, key=lambda i: -(B[i].get('ms') or 1e9)):
            f = lambda r: f"{r['ms']:10.1f}" if r.get("ok") else ("   TIMEOUT" if r.get("timeout") else "      FAIL")
            sb = (B[i].get("stats") or {})
            print(f"{i[-38:]:38s} {f(A[i])} {f(B[i])}  peak {sb.get('bddPeakNodes', '-')} "
                  + " ".join(f"{k} {v:.1f}" for k, v in split(B[i]).items() if k != "read" and v >= 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["bottlenecks", "compare"])
    ap.add_argument("run")
    ap.add_argument("run_b", nargs="?")
    ap.add_argument("--sample", default=os.path.join(ROOT, "bench", "samples", "phase2-dev.tsv"))
    ap.add_argument("--family", default="")
    ap.add_argument("--min-ms", type=float, default=20)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", default="", help="bottlenecks: write the markdown report here")
    ap.add_argument("--note", default="", help="bottlenecks: paragraph about the run (binary, cores, date)")
    ap.add_argument("--top", type=int, default=4, help="bottlenecks: number of ranked items")
    a = ap.parse_args()
    if a.cmd == "bottlenecks":
        bottlenecks(a)
    else:
        a.a, a.b = a.run, a.run_b
        compare(a)


if __name__ == "__main__":
    main()
