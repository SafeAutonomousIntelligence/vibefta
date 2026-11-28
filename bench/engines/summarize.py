"""Tables for the BDD-engine comparison: python3 summarize.py <results.jsonl> <trees.tsv> [baseline=own]

Per engine and tree the time is the mean of the rounds that finished (a tree is solved when every
round finished with the reference probability). Ratios are engine/baseline on the trees both solved.
"""
import collections
import json
import math
import statistics
import sys

path, trees_path = sys.argv[1], sys.argv[2]
basename = sys.argv[3] if len(sys.argv) > 3 else "own"
trees = [l.split("\t")[0] for l in open(trees_path) if l.strip()]
hard = set(trees[:44])
runs = collections.defaultdict(list)  # (engine, tree) -> records
engines = []
for line in open(path):
    d = json.loads(line)
    runs[(d["engine"], d["tree"])].append(d)
    if d["engine"] not in engines:
        engines.append(d["engine"])


def reldiff(a, b):
    dp = abs(a["p"] - b["p"]) / max(abs(b["p"]), 1e-300)
    if b["p"] > 0.5 and a.get("q") is not None and b.get("q") is not None:
        return min(dp, abs(a["q"] - b["q"]) / max(abs(b["q"]), 1e-300))
    return dp


ref = {}  # tree -> a reference record (baseline, else any ok)
for t in trees:
    for e in [basename] + engines:
        ok = [r for r in runs.get((e, t), []) if r["status"] == "ok"]
        if ok:
            ref[t] = ok[0]
            break


def agg(e, t):
    """None if unsolved, else dict with mean times; 'wrong' if a probability differs."""
    rs = runs.get((e, t), [])
    if not rs or any(r["status"] != "ok" for r in rs):
        return None
    if t in ref and any(reldiff(r, ref[t]) > 1e-12 for r in rs):
        return "wrong"
    m = lambda k: statistics.mean(r[k] for r in rs if r.get(k) is not None) if any(r.get(k) is not None for r in rs) else float("nan")
    return {"analysis": m("analysis_ms"), "bdd": m("bdd_ms"), "wall": m("wall") * 1000, "rss": max(r.get("rss_mb") or 0 for r in rs),
            "peak": max(r.get("peak") or 0 for r in rs), "circuit": rs[0].get("circuit"), "orders": rs[0].get("orders"),
            "spread": (max(r["analysis_ms"] for r in rs) - min(r["analysis_ms"] for r in rs)) / max(statistics.mean(r["analysis_ms"] for r in rs), 1e-9) if len(rs) > 1 else 0.0}


def status(e, t):
    rs = runs.get((e, t), [])
    if not rs:
        return "-"
    a = agg(e, t)
    if a == "wrong":
        return "WRONG"
    if a:
        return "ok"
    st = collections.Counter(r["status"] for r in rs)
    return "/".join(sorted(st))


def table(subset, label):
    print(f"\n### {label} ({len(subset)} trees; time = mean of 2 rounds; ratio = engine/{basename} on commonly solved trees)\n")
    print("| engine | solved | wrong | unsolved (timeout / budget / killed / error) | analysis sum (ms) | analysis median (ms) | BDD build sum (ms) | BDD build median (ms) | geo-mean ratio analysis | faster / slower | geo-mean ratio BDD build | peak RSS max (MB) | peak RSS median (MB) | BDD peak nodes median | orders differ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for e in engines:
        A = {t: agg(e, t) for t in subset}
        B = {t: agg(basename, t) for t in subset}
        solved = [t for t in subset if isinstance(A[t], dict)]
        wrong = [t for t in subset if A[t] == "wrong"]
        unsolved = collections.Counter()
        for t in subset:
            if A[t] is None:
                rs = runs.get((e, t), [])
                s = "timeout" if any(r["status"] in ("timeout", "skipped-timeout") for r in rs) else \
                    "budget" if any(r["status"] == "budget" for r in rs) else \
                    "killed" if any(r["status"].startswith("killed") for r in rs) else "error"
                unsolved[s] += 1
        an = [A[t]["analysis"] for t in solved]
        bd = [A[t]["bdd"] for t in solved]
        common = [t for t in solved if isinstance(B[t], dict)]
        lr = [math.log(max(A[t]["analysis"], 0.01) / max(B[t]["analysis"], 0.01)) for t in common]
        lb = [math.log(max(A[t]["bdd"], 0.01) / max(B[t]["bdd"], 0.01)) for t in common]
        faster = sum(1 for x in lr if x < 0)
        slower = sum(1 for x in lr if x > 0)
        diff_orders = sum(1 for t in common if A[t]["orders"] != B[t]["orders"])
        gm = lambda v: "%.2f" % math.exp(sum(v) / len(v)) if v else "-"
        rss = [A[t]["rss"] for t in solved]
        pk = [A[t]["peak"] for t in solved]
        print(f"| {e} | {len(solved)} | {len(wrong)} | {sum(unsolved.values())} ({unsolved['timeout']} / {unsolved['budget']} / {unsolved['killed']} / {unsolved['error']}) "
              f"| {sum(an):.0f} | {statistics.median(an) if an else float('nan'):.1f} | {sum(bd):.0f} | {statistics.median(bd) if bd else float('nan'):.1f} "
              f"| {gm(lr)} ({len(common)}) | {faster} / {slower} | {gm(lb)} | {max(rss) if rss else 0:.0f} | {statistics.median(rss) if rss else 0:.0f} "
              f"| {statistics.median(pk) if pk else 0:.0f} | {diff_orders} |")


table(trees, "all")
table([t for t in trees if t in hard], "44 hard trees (bench/headroom)")
table([t for t in trees if t not in hard], "40 random trees (final-cold, seed 7)")

# common-solved-by-all comparison
allok = [t for t in trees if all(isinstance(agg(e, t), dict) for e in engines)]
print(f"\n### trees solved by every engine ({len(allok)}): analysis / BDD build sums (ms)\n")
print("| engine | analysis sum (ms) | BDD build sum (ms) | BDD share of analysis |")
print("|---|---|---|---|")
for e in engines:
    a = sum(agg(e, t)["analysis"] for t in allok)
    b = sum(agg(e, t)["bdd"] for t in allok)
    print(f"| {e} | {a:.0f} | {b:.0f} | {b / a if a else 0:.2f} |")

spreads = [agg(e, t)["spread"] for e in engines for t in trees if isinstance(agg(e, t), dict) and agg(e, t)["analysis"] > 100]
if spreads:
    print(f"\nround-to-round spread (|r1-r2|/mean, runs > 100 ms): median {statistics.median(spreads):.3f}, max {max(spreads):.3f}")

print("\n### per tree: analysis ms (BDD build ms) or status\n")
print("| tree | " + " | ".join(engines) + " |")
print("|---|" + "---|" * len(engines))
for t in trees:
    cells = []
    for e in engines:
        a = agg(e, t)
        cells.append("%.0f (%.0f)" % (a["analysis"], a["bdd"]) if isinstance(a, dict) else status(e, t))
    print(f"| {t}{' *' if t in hard else ''} | " + " | ".join(cells) + " |")
