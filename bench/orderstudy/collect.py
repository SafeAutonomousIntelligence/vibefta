#!/usr/bin/env python3
"""Collects the module dumps (dumps/<set>/*.txt, FTA_DUMP_STUDY format) into the deduplicated module dataset.

usage: collect.py SET [SET ...]      (run from the repository root; reads bench/orderstudy/dumps)
writes bench/orderstudy/results/
  modules.txt.gz       one record per distinct module: "key <key>" + the dump record (inkind with e/m only)
  modules.jsonl.gz     per distinct module: key, iso class, sizes, occurrences (set, family, tree, attempt,
                       module index, p9, VibeFTA's status / chosen order / circuit size / peak)
  trees.jsonl.gz       per tree: set, family, run status, wall time, modules dumped
Duplicates: two modules are identical when their records agree after dropping the tree-specific header and
sub-module indices (exact text: same graph, same input numbering, same orders, so every evaluation agrees).
The iso class groups modules that are isomorphic under input renaming as far as a Weisfeiler-Lehman
refinement of the module graph can tell (3 rounds; a hash, collisions are possible but unlikely)."""
import glob
import gzip
import hashlib
import json
import os
import sys

DEV = {"core", "wang200", "robotics"}
ROOT = "bench/orderstudy"


def H(*parts):
    return hashlib.blake2b(repr(parts).encode(), digest_size=8).hexdigest()


def parse_dump(path):
    """Yields (attempt, index, header dict, lines) per module and a dict of results."""
    mods, results, cur = [], {}, None
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("module "):
                t = line.split()
                cur = {"attempt": int(t[1]), "index": int(t[2]), "n": int(t[4]), "g": int(t[6]), "o": int(t[8]),
                       "p9": int(t[10]), "lines": []}
            elif line.startswith("result "):
                t = line.split()
                results[(int(t[1]), int(t[2]))] = {"status": t[4], "chosen": t[6], "circuit": int(t[8]), "peak": int(t[10])}
            elif cur is not None:
                if line == "end":
                    mods.append(cur)
                    cur = None
                elif line.startswith("inkind"):
                    toks = line.split()[1:]
                    cur["inkind"] = "".join("m" if x.startswith("m") else "e" for x in toks)
                    cur["lines"].append("inkind " + " ".join("m" if x.startswith("m") else "e" for x in toks))
                else:
                    cur["lines"].append(line)
    return mods, results


def iso_hash(n, inkind, gates, outputs):
    """Weisfeiler-Lehman style hash of the module graph, invariant under renaming of inputs and gates."""
    N = n + len(gates)
    lab = [inkind[i] for i in range(n)] + [None] * len(gates)
    parents = [[] for _ in range(N)]
    for gi, (op, k, lits) in enumerate(gates):
        for a in lits:
            parents[a >> 1].append((n + gi, a & 1))
    for _ in range(3):
        for gi, (op, k, lits) in enumerate(gates):  # bottom-up
            lab[n + gi] = H(op, k, sorted((lab[a >> 1], a & 1) for a in lits))
        top = list(lab)
        for gi in range(len(gates) - 1, -1, -1):  # top-down context
            u = n + gi
            top[u] = H(lab[u], sorted((top[p], s) for p, s in parents[u]))
        for i in range(n):
            lab[i] = H(inkind[i], sorted((top[p], s) for p, s in parents[i]))
    for gi, (op, k, lits) in enumerate(gates):
        lab[n + gi] = H(op, k, sorted((lab[a >> 1], a & 1) for a in lits))
    return H(n, len(gates), [(lab[o >> 1], o & 1) for o in outputs])


def main(sets):
    rows = {}
    for s in sets:
        for p in glob.glob(f"{ROOT}/trees/full-{s}.tsv"):
            lines = [l.rstrip("\n").split("\t") for l in open(p) if l.strip() and not l.startswith("#")]
            for r in lines[1:]:
                d = dict(zip(lines[0], r))
                rows[d["id"]] = d
    status = {}
    for s in sets:
        for p in glob.glob(f"{ROOT}/dumps/status.{s}.*.jsonl"):
            for l in open(p):
                if l.strip():
                    d = json.loads(l)
                    status[d["id"]] = d
    uniq = {}
    trees = []
    for tid in sorted(status):
        st = status[tid]
        dump = f"{ROOT}/dumps/{st['set']}/{tid.replace('/', '__')}.txt"
        mods, results = parse_dump(dump) if os.path.exists(dump) else ([], {})
        trees.append({"id": tid, "set": st["set"], "family": st["family"], "split": "dev" if st["set"] in DEV else "test",
                      "status": st["status"], "wall_s": st["wall_s"], "modules": len(mods),
                      "attempts": len({m["attempt"] for m in mods})})
        for m in mods:
            text = "\n".join(m["lines"])
            key = hashlib.blake2b(text.encode(), digest_size=10).hexdigest()
            res = results.get((m["attempt"], m["index"]), {"status": "no_result"})
            occ = {"set": st["set"], "family": st["family"], "tree": tid, "attempt": m["attempt"], "index": m["index"],
                   "p9": m["p9"], **res}
            if key not in uniq:
                gates, outputs = [], []
                for l in m["lines"]:
                    t = l.split()
                    if t[0] == "gate":
                        gates.append((t[1], int(t[2]), [int(x) for x in t[4:]]))
                    elif t[0] == "output":
                        outputs.append(int(t[1]))
                uniq[key] = {"key": key, "iso": iso_hash(m["n"], m["inkind"], gates, outputs), "n": m["n"],
                             "gates": m["g"], "outputs": m["o"], "text": text, "occ": []}
            uniq[key]["occ"].append(occ)
    os.makedirs(f"{ROOT}/results", exist_ok=True)
    order = sorted(uniq.values(), key=lambda u: (u["n"], u["gates"], u["key"]))
    # modules.txt.gz: all; modules_n1000.txt.gz: the same records with n <= 1000 (committed; the full file is
    # about 42 MB compressed, mostly the few modules with thousands of inputs)
    with gzip.open(f"{ROOT}/results/modules.txt.gz", "wt") as f, gzip.open(f"{ROOT}/results/modules_n1000.txt.gz", "wt") as g:
        for u in order:
            rec = f"key {u['key']}\nmodule 0 0 inputs {u['n']} gates {u['gates']} outputs {u['outputs']}\n{u['text']}\nend\n"
            f.write(rec)
            if u["n"] <= 1000:
                g.write(rec)
    with gzip.open(f"{ROOT}/results/modules.jsonl.gz", "wt") as f:
        for u in order:
            sp = sorted({"dev" if o["set"] in DEV else "test" for o in u["occ"]})
            f.write(json.dumps({"key": u["key"], "iso": u["iso"], "n": u["n"], "gates": u["gates"], "outputs": u["outputs"],
                                "split": "+".join(sp), "families": sorted({o["family"] for o in u["occ"]}),
                                "sets": sorted({o["set"] for o in u["occ"]}), "occ": u["occ"]}) + "\n")
    with gzip.open(f"{ROOT}/results/trees.jsonl.gz", "wt") as f:
        for t in trees:
            f.write(json.dumps(t) + "\n")
    nocc = sum(len(u["occ"]) for u in uniq.values())
    print(f"trees {len(trees)}, module occurrences {nocc}, distinct {len(uniq)}, iso classes {len({u['iso'] for u in uniq.values()})}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["core", "wang200", "robotics", "ncsu", "openpra"])
