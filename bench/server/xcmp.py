#!/usr/bin/env python3
"""Cross-platform check: the same VibeFTA source (main) on the Mac (arm64) and on the server (x86-64).

usage: xcmp.py MAC.jsonl SERVER.jsonl SAMPLE.tsv
Per tree (records of bench/p2/ab.py): solved on both / only one / neither; for trees solved on both:
probability bit-identical (exact float equality of the printed value, which has 17 significant digits) and
the deterministic counters (the five of 2H plus every other integer field of `stats`). Prints every
difference with the tree's size (basic events, gates) and a summary line; exit 0 always (it is a report)."""
import json
import sys

KEY = ["bddNodesCreated", "raceNodesCreated", "cacheLookups", "bddPeakNodes", "circuitNodes"]


def load(p):
    return {r["id"]: r for r in map(json.loads, open(p)) if r}


mac, srv = load(sys.argv[1]), load(sys.argv[2])
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[3]) if l.strip() and not l.startswith("#")]
head = rows[0]
size = {r[0]: dict(zip(head, r)) for r in rows[1:]}


def why(r):
    if r is None:
        return "missing"
    if r.get("ok"):
        return "ok %.0f ms" % r["ms"]
    if r.get("timeout"):
        return "timeout"
    e = r.get("err") or ""
    for k, s in (("budget", "budget exceeded"), ("bad_alloc", "out of memory"), ("memory", "out of memory")):
        if k in e:
            return s
    return "failed rc=%s" % r.get("rc")


both = only_mac = only_srv = neither = 0
pdiff, cdiff, other = [], [], []
for i in sorted(set(mac) | set(srv)):
    a, b = mac.get(i), srv.get(i)
    oa, ob = bool(a and a.get("ok")), bool(b and b.get("ok"))
    s = size.get(i, {})
    tag = "%s (BE %s, gates %s)" % (i, s.get("basic_events", "?"), s.get("gates", "?"))
    if oa and ob:
        both += 1
        if a["prob"] != b["prob"]:
            pdiff.append("%s: prob mac %r server %r (rel %.2e)" % (tag, a["prob"], b["prob"],
                         abs(a["prob"] - b["prob"]) / max(abs(a["prob"]), 1e-300)))
        sa, sb = a.get("stats") or {}, b.get("stats") or {}
        d = [k for k in sorted(set(sa) | set(sb)) if isinstance(sa.get(k, sb.get(k)), int) and sa.get(k) != sb.get(k)]
        if d:
            cdiff.append("%s: %s" % (tag, ", ".join("%s %s -> %s" % (k, sa.get(k), sb.get(k)) for k in d)))
    elif oa or ob:
        if oa:
            only_mac += 1
        else:
            only_srv += 1
        other.append("%s: mac %s, server %s" % (tag, why(a), why(b)))
    else:
        neither += 1
print("trees %d: solved on both %d, only on the Mac %d, only on the server %d, on neither %d" %
      (len(set(mac) | set(srv)), both, only_mac, only_srv, neither))
print("probability differences (solved on both): %d" % len(pdiff))
for x in pdiff:
    print("  " + x)
print("counter differences (solved on both; %s and all other integer stats): %d" % (", ".join(KEY), len(cdiff)))
for x in cdiff:
    print("  " + x)
print("solved on one platform only: %d" % len(other))
for x in other:
    print("  " + x)
