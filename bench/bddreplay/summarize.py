"""Tables of the BDD trace replay benchmark (docs/BDD_TRACES.md).
    summarize.py <results.jsonl> [<results.jsonl> ...] [--png cactus.png] > tables.md
Per run (library:config): solved / wrong / timeout / memory / error; median over rounds per tree
of init, build and probability time; sums over the trees solved by every run of the comparison
group; per-tree ratio build(lib) / build(best of the group) with the geometric mean, a 95 %
bootstrap confidence interval (2000 resamples of the trees, seed 1) and the median; trees won
(fastest median build, ties within 1 % shared); peak RSS. Trees are split by the best median build
time of the group: small (< 10 ms) and substantial (>= 10 ms).
"""
import collections
import json
import math
import random
import statistics
import sys


def load(paths):
    recs = []
    for p in paths:
        for line in open(p):
            recs.append(json.loads(line))
    return recs


def group_key(run):
    lib, config = run.split(":")[:2]
    return config, lib


def per_tree(recs):
    """(run, tree) -> dict(status, build, init, prob, rss, rounds)"""
    by = collections.defaultdict(list)
    for r in recs:
        by[(r["run"], r["tree"])].append(r)
    out = {}
    for k, rs in by.items():
        sts = [r["status"] for r in rs if not r["status"].startswith("skipped")]
        if any(s == "wrong" for s in sts):
            st = "wrong"
        elif sts and all(s == "ok" for s in sts):
            st = "ok"
        else:
            st = next((s for s in sts if s != "ok"), "error")
        ok = [r for r in rs if r["status"] == "ok"]
        out[k] = {
            "status": st,
            "rounds": len(ok),
            "build": statistics.median(r["build_ms"] for r in ok) if ok else None,
            "init": statistics.median(r["init_ms"] for r in ok) if ok else None,
            "prob": statistics.median(r["prob_ms"] for r in ok) if ok else None,
            "rss": max((r.get("rss_mb", 0) for r in rs if "rss_mb" in r), default=None),
            "spread": (max(r["build_ms"] for r in ok) - min(r["build_ms"] for r in ok)) / statistics.median(
                r["build_ms"] for r in ok) if len(ok) > 1 and statistics.median(r["build_ms"] for r in ok) > 0 else 0.0,
        }
    return out


def geo(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


def boot_ci(xs, reps=2000, seed=1):
    if len(xs) < 2:
        return (float("nan"), float("nan"))
    rnd = random.Random(seed)
    logs = [math.log(x) for x in xs]
    n = len(logs)
    ms = sorted(math.exp(sum(rnd.choice(logs) for _ in range(n)) / n) for _ in range(reps))
    return ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]


def fmt_ms(v):
    if v is None:
        return "–"
    if v >= 1000:
        return "%.2f s" % (v / 1000)
    if v >= 10:
        return "%.0f ms" % v
    if v >= 1:
        return "%.2f ms" % v
    return "%.3f ms" % v


def tables(recs, title):
    pt = per_tree(recs)
    runs = sorted({r["run"] for r in recs}, key=lambda s: (group_key(s), s))
    trees = sorted({r["tree"] for r in recs})
    groups = collections.OrderedDict()
    for run in runs:
        groups.setdefault(group_key(run)[0], []).append(run)
    lines = ["## %s" % title, ""]
    for config, gruns in groups.items():
        common = [t for t in trees if all(pt.get((r, t), {}).get("status") == "ok" for r in gruns)]
        best = {t: min(pt[(r, t)]["build"] for r in gruns) for t in common}
        small = [t for t in common if best[t] < 10]
        big = [t for t in common if best[t] >= 10]
        lines += ["### config `%s` (%d trees; %d solved by every library: %d small < 10 ms, %d substantial)" % (
            config, len(trees), len(common), len(small), len(big)), ""]
        lines += ["| library | solved | wrong | timeout | memory | error | init median | build sum (common) | "
                  "build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | "
                  "geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |",
                  "|" + "---|" * 16]
        for r in gruns:
            st = collections.Counter(pt.get((r, t), {"status": "n/a"})["status"] for t in trees)
            ratios = [pt[(r, t)]["build"] / best[t] for t in common if best[t] > 0]
            ratios_big = [pt[(r, t)]["build"] / best[t] for t in big]
            won = sum(1 for t in common if pt[(r, t)]["build"] <= best[t] * 1.01)
            won_big = sum(1 for t in big if pt[(r, t)]["build"] <= best[t] * 1.01)
            lo, hi = boot_ci(ratios)
            lo2, hi2 = boot_ci(ratios_big)
            inits = [pt[(r, t)]["init"] for t in trees if pt.get((r, t), {}).get("init") is not None]
            rss = [pt[(r, t)]["rss"] for t in trees if pt.get((r, t), {}).get("rss") is not None]
            spreads = [pt[(r, t)]["spread"] for t in common]
            lines.append("| %s | %d | %d | %d | %d | %d | %s | %s | %s | %s | %.2f [%.2f, %.2f] | %.2f | %.2f [%.2f, %.2f] | %d (%d) | %s | %.3f |" % (
                r.split(":")[0] + (":" + r.split(":", 2)[2] if r.count(":") >= 2 else ""), st["ok"], st["wrong"],
                st["timeout"], st["memory"], st["error"],
                fmt_ms(statistics.median(inits)) if inits else "–",
                fmt_ms(sum(pt[(r, t)]["build"] for t in common)), fmt_ms(sum(pt[(r, t)]["build"] for t in small)),
                fmt_ms(sum(pt[(r, t)]["build"] for t in big)), geo(ratios), lo, hi,
                statistics.median(ratios) if ratios else float("nan"), geo(ratios_big), lo2, hi2, won, won_big,
                ("%.0f MB" % max(rss)) if rss else "–", statistics.median(spreads) if spreads else 0))
        lines.append("")
    return lines, pt, runs, trees


def cactus(pt, runs, trees, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5))
    for r in runs:
        ts = sorted(pt[(r, t)]["build"] for t in trees if pt.get((r, t), {}).get("status") == "ok")
        if not ts:
            continue
        cum = [max(x, 1e-3) for x in ts]
        libs = ["own", "cudd", "buddy", "sylvan", "oxidd", "adiar"]
        lib, config = r.split(":")[:2]
        color = "C%d" % libs.index(lib) if lib in libs else None
        style = {"defaults": "--", "equal": "-", "tuned": ":"}.get(config, "-.")
        ax.plot(range(1, len(cum) + 1), cum, label=r.split(":")[0] + ":" + config, color=color, linestyle=style)
    ax.set_yscale("log")
    ax.set_xlabel("trees solved")
    ax.set_ylabel("build time per tree (ms, median of rounds)")
    ax.set_title(title)
    ax.legend(fontsize=7, ncol=2)
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def per_tree_table(pt, runs, trees):
    lines = ["| tree | " + " | ".join(r.replace(":", " ") for r in runs) + " |", "|---|" + "---|" * len(runs)]
    for t in trees:
        cells = []
        for r in runs:
            d = pt.get((r, t))
            if not d:
                cells.append("–")
            elif d["status"] == "ok":
                cells.append(fmt_ms(d["build"]))
            else:
                cells.append(d["status"])
        lines.append("| %s | %s |" % (t, " | ".join(cells)))
    return lines


def main():
    args = sys.argv[1:]
    png = None
    if "--png" in args:
        i = args.index("--png")
        png = args[i + 1]
        del args[i:i + 2]
    exclude, trees_only = [], None
    if "--exclude" in args:  # e.g. --exclude adiar (libraries left out of the comparison group)
        i = args.index("--exclude")
        exclude = args[i + 1].split(",")
        del args[i:i + 2]
    if "--trees" in args:  # restrict to the trees listed in a file (first column)
        i = args.index("--trees")
        trees_only = {l.split("\t")[0].strip() for l in open(args[i + 1]) if l.strip()}
        del args[i:i + 2]
    recs = [r for r in load(args) if r["run"].split(":")[0] not in exclude
            and (trees_only is None or r["tree"] in trees_only)]
    out, pt, runs, trees = tables(recs, "results (%d records)" % len(recs))
    print("\n".join(out))
    if png:
        cactus(pt, runs, trees, png, "BDD trace replay: build time per tree")
    print("### per tree: build time (median of rounds) or status\n")
    print("\n".join(per_tree_table(pt, runs, trees)))


if __name__ == "__main__":
    main()
