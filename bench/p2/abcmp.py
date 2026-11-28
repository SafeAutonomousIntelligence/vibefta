#!/usr/bin/env python3
"""Compare interleaved A/B runs (bench/p2/ab.py results): abcmp.py BASE OTHER [OTHER ...]

For each OTHER against BASE, over the trees both solved: compute-time sum (s), median (ms), per-tree
geometric-mean ratio OTHER/BASE with a 95 % bootstrap CI over trees with BASE > 20 ms, the same for
small trees (BASE <= 20 ms), solved counts, whether probabilities are bit-identical and final BDD sizes
(circuitNodes) equal, and the deterministic work counters (bddNodesCreated, raceNodesCreated,
cacheLookups) summed over the common trees."""
import json
import math
import os
import random
import statistics
import sys

R = os.path.join(os.path.dirname(__file__), "..", "results", "p2-runs")


def load(n):
    p = os.path.join(R, n + ".jsonl")
    return {r["id"]: r for r in (json.loads(l) for l in open(p) if l.strip())}


def geo_ci(rat, n=2000):
    if not rat:
        return float("nan"), float("nan"), float("nan")
    g = math.exp(sum(map(math.log, rat)) / len(rat))
    rnd = random.Random(1)
    bs = sorted(math.exp(sum(math.log(rat[rnd.randrange(len(rat))]) for _ in rat) / len(rat)) for _ in range(n))
    return g, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def counters(rs, key):
    return sum((r.get("stats") or {}).get(key, 0) for r in rs)


A = load(sys.argv[1])
print(f"base {sys.argv[1]}: {sum(1 for r in A.values() if r.get('ok'))}/{len(A)} solved")
for name in sys.argv[2:]:
    B = load(name)
    common = [k for k in A if k in B and A[k].get("ok") and B[k].get("ok")]
    sa = sum(A[k]["ms"] for k in common) / 1000
    sb = sum(B[k]["ms"] for k in common) / 1000
    big = [B[k]["ms"] / A[k]["ms"] for k in common if A[k]["ms"] > 20]
    small = [B[k]["ms"] / A[k]["ms"] for k in common if A[k]["ms"] <= 20 and A[k]["ms"] > 0 and B[k]["ms"] > 0]
    g, lo, hi = geo_ci(big)
    gs, los, his = geo_ci(small)
    pdiff = [k for k in common if A[k].get("prob") != B[k].get("prob")]
    cdiff = [k for k in common if (A[k].get("stats") or {}).get("circuitNodes") != (B[k].get("stats") or {}).get("circuitNodes")]
    only_a = [k for k in A if A[k].get("ok") and not (B.get(k) or {}).get("ok")]
    only_b = [k for k in B if B[k].get("ok") and not (A.get(k) or {}).get("ok")]
    ca = [A[k] for k in common]
    cb = [B[k] for k in common]
    print(f"\n{name}: solved {sum(1 for r in B.values() if r.get('ok'))}/{len(B)}, common {len(common)}"
          f" (only base: {only_a}, only this: {only_b})")
    print(f"  sum {sa:.3f} s -> {sb:.3f} s ({(sb / sa - 1) * 100:+.1f} %); median "
          f"{statistics.median(A[k]['ms'] for k in common):.2f} -> {statistics.median(B[k]['ms'] for k in common):.2f} ms")
    print(f"  geo-mean ratio (> 20 ms, n={len(big)}): {g:.3f} [{lo:.3f}, {hi:.3f}];"
          f" small (<= 20 ms, n={len(small)}): {gs:.3f} [{los:.3f}, {his:.3f}]")
    for key in ("bddNodesCreated", "raceNodesCreated", "cacheLookups", "bddPeakNodes"):
        x, y = counters(ca, key), counters(cb, key)
        if x or y:
            print(f"  {key}: {x:,} -> {y:,}" + (f" ({(y / x - 1) * 100:+.1f} %)" if x else ""))
    print(f"  probabilities differ: {len(pdiff)} {pdiff[:6]}; circuitNodes differ: {len(cdiff)} {cdiff[:6]}")
    rel = [(abs(B[k]["prob"] - A[k]["prob"]) / abs(A[k]["prob"]), k) for k in common if A[k].get("prob")]
    if rel:
        print(f"  max relative probability difference: {max(rel)[0]:.2e} ({max(rel)[1]})")
    cs = [((A[k].get("stats") or {}).get("circuitNodes") or 0, (B[k].get("stats") or {}).get("circuitNodes") or 0) for k in common]
    smaller = sum(1 for a, b in cs if b < a)
    larger = sum(1 for a, b in cs if b > a)
    gm = math.exp(sum(math.log(b / a) for a, b in cs if a and b) / max(1, sum(1 for a, b in cs if a and b)))
    print(f"  circuitNodes sum {sum(a for a, _ in cs):,} -> {sum(b for _, b in cs):,}; smaller on {smaller}, larger on"
          f" {larger} trees; per-tree geo-mean ratio {gm:.3f}")
