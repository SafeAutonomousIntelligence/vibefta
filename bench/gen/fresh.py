#!/usr/bin/env python3
"""Fresh held-out trees of the rerun (research/rerun_plan.md, item 9): generated after VibeFTA was frozen (main
340697b), with new fixed seeds, by the generators of the original tree sets, with the parameters of the
published sets. Written once, committed (bench/gen/fresh/*.xml.gz + manifest.json with sha256) before any tool
runs on them. Python 3 stdlib only; the external generators are run from the main checkout's
benchmarks/external (data folder, see benchmarks/external/INDEX.md) with this Python (3.11.5 when made).

usage: python3 bench/gen/fresh.py [--out bench/gen/fresh]

Sets, generators and parameters (every tree has its own seed SEED0 + i; i = position in the list below):
- fresh-ncsu (60): NCSU synthetic trees (Zenodo 7706616). Generator: openpra-org/model-generator,
  "Generator test/fault_tree_generator.py" (commit 573e7b1). Check: with seed 123 and the parameters of the file
  headers it reproduces the published ft-openpsa-300-05 and ft-openpsa-1000-05 exactly (gates, arguments,
  probabilities; bench/h2/canon.py). Parameters as published: -b from {100..1000 step 100, 2000..10000 step 1000},
  common-b from {0.1..0.9}, -a 3, AND/OR weights 1 1 0 0 0, common-g 0.1, parents 2/2, probabilities
  [1e-6, 0.1], root root80000, no CCF. 60 of the 171 (size, common-b) cells, drawn without replacement.
- fresh-ncsu-ccf (30): the NCSU CCF trees (ccfK-ft-openpsa-N-05: K alpha-factor groups of 8 members, N in
  100..1000 step 100, common-b 0.5). Same generator with one difference: the published files have every group
  at exactly --ccf-size (8) members, the repository version draws the size from 2..ccf-size. With the size fixed
  at ccf-size (a one-line change applied to a temporary copy, see NCSU_CCF_PATCH) the generator reproduces the
  structure, the CCF group members and all basic-event probabilities of the published ccf3-ft-openpsa-300-05,
  ccf3-..-1000-05, ccf9-..-300-05 and ccf9-..-1000-05 exactly; the group probability and the alpha factors are
  drawn differently in the published variant (not reproduced; same model, other values). 30 of the 90 (K, N)
  cells.
- fresh-openpra-c1 / -c7 (30 + 30): OpenPRA c1-P_0.01-0.05 / c7-P_0.35-0.9. Generator: SCRAM's
  fault_tree_generator.py as vendored in openpra-org/synthetic-models (ba7875b), parameters of the models'
  README (as bench/h2/gen_trees.py): -a 3, weights 1 1 1 0 0, common-b 0.3, common-g 0.1, parents 2/2,
  probabilities [0.01, 0.05] (c1) or [0.35, 0.9] (c7). -b drawn from the published grid 100..5000 step 50
  (30 sizes per family, without replacement).
- fresh-openpra-2to100k (16): OpenPRA 2_to_100k. Same generator (check: reproduces ft-1000-05 and
  ft-1000-01-and exactly). 12 plain trees: -b in {100, 1000, 10000, 100000}, 3 common-b values per size drawn
  from {0.1..0.9}, weights 1 1 0 0 0, probabilities [1e-6, 0.1]; 4 AND-only / OR-only trees (one per size,
  AND and OR alternating), common-b 0.1, probabilities [0.01, 0.1]. Other parameters as the headers.
- fresh-openpra-voter (4): OpenPRA 100_to_100k_voter (check: reproduces ft-1000-01-KN and ft-1000-01-all
  exactly): K/N only (weights 0 0 1 0 0) and all types (1 1 1 1 1, with NOT and XOR), each at 2 sizes drawn
  from {100, 1000, 10000, 100000}; common-b 0.1, probabilities [0.01, 0.1]. Written in UTF-8 (the published
  files are UTF-16; bench/bench.py gives every tool a UTF-8 copy of those anyway).
- fresh-openpra-ccf (4): OpenPRA 500_to_750 (check: reproduces BE_550_1 including its two MGL CCF groups
  exactly): 4 of the 8 published parameter rows (size, common-b/common-g, CCF groups) drawn without replacement;
  -a 10, weights 1 1 1 0 0, parents 5/5, probabilities [0.01, 0.05].
- fresh-robotics-S/M/L/XL (36): bench/gen/robotics.py, the reference suite's parameter distribution
  (suite_specs) drawn with spec_seed 20261202 instead of 20261106, 3 models per class and sharing level.
Not generated (no generator, or the generator's parameters for the set are not published): Wang (the dataset
github.com/hugh788/Fault-Tree-Statistic ships data only), core: Aralia, FFORT, industry, railway, sprinkler
(real models), random_scram / scram_gen (SCRAM's generator, parameters and seeds not published; defaults do not
reproduce them), coyan_gen (Coyan 089c79b `rft`, parameters not published, not reproduced), OpenPRA 1_to_5k /
1_to_50k (deterministic chains of a generator not in the repositories).

Normalisation (as bench/h2/gen_trees.py): the generators take the argument order inside a gate from Python set
iteration (object ids), so the same seed gives other argument orders from run to run. The written file has the
arguments of every gate in a seeded random order (random.Random("<seed>-<gate>") over the list sorted by name,
basic events before gates) and the gate definitions in depth-first order from the root; everything else (CCF
groups, model data, the generator's parameter header) as generated. The structure and the values are the
generator's.
"""
import argparse
import gzip
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MAIN = os.environ.get("MAIN", os.getcwd())
EXT = os.path.join(MAIN, "benchmarks/external")
NCSU_GEN = os.path.join(EXT, "openpra-model-generator/Generator test")
SCRAM_GEN = os.path.join(EXT, "openpra-synthetic-models/generator/scripts")
NCSU_CCF_PATCH = ("            group_size = random.randint(2, max_args)\n", "            group_size = max_args\n")
SEED0 = 20261203        # per-tree seeds SEED0 + i
DRAW = 20261202         # draws of sizes / parameter cells
NCSU_SIZES = list(range(100, 1001, 100)) + list(range(2000, 10001, 1000))
CB = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def specs():
    r = random.Random(DRAW)
    out = []
    cells = [(n, cb) for n in NCSU_SIZES for cb in CB]
    for n, cb in sorted(r.sample(cells, 60)):
        out.append(("fresh-ncsu", "ft-%d-%02d" % (n, round(cb * 10)), "ncsu",
                    dict(b=n, a=3.0, w="1 1 0 0 0", cb=cb, cg=0.1, pb=2, pg=2, mx=0.1, mn=1e-6, ccf=0)))
    cells = [(k, n) for k in range(1, 10) for n in range(100, 1001, 100)]
    for k, n in sorted(r.sample(cells, 30)):
        out.append(("fresh-ncsu-ccf", "ccf%d-ft-%d-05" % (k, n), "ncsu-ccf",
                    dict(b=n, a=3.0, w="1 1 0 0 0", cb=0.5, cg=0.1, pb=2, pg=2, mx=0.1, mn=1e-6, ccf=k, ccf_size=8)))
    grid = list(range(100, 5001, 50))
    for fam, (mx, mn) in (("c1", (0.05, 0.01)), ("c7", (0.9, 0.35))):
        for n in sorted(r.sample(grid, 30)):
            out.append(("fresh-openpra-" + fam, "ft_%s_%d" % (fam, n), "scram",
                        dict(b=n, a=3.0, w="1 1 1 0 0", cb=0.3, cg=0.1, pb=2, pg=2, mx=mx, mn=mn, ccf=0,
                             ft_name="Autogenerated-BE-with-both-Low-and-High-Probability")))
    for n in (100, 1000, 10000, 100000):
        for cb in sorted(r.sample(CB, 3)):
            out.append(("fresh-openpra-2to100k", "ft-%d-%02d" % (n, round(cb * 10)), "scram",
                        dict(b=n, a=3.0, w="1 1 0 0 0", cb=cb, cg=0.1, pb=2, pg=2, mx=0.1, mn=1e-6, ccf=0)))
    for j, n in enumerate((100, 1000, 10000, 100000)):
        v = "and" if j % 2 == 0 else "or"
        out.append(("fresh-openpra-2to100k", "ft-%d-01-%s" % (n, v), "scram",
                    dict(b=n, a=3.0, w="1 0 0 0 0" if v == "and" else "0 1 0 0 0", cb=0.1, cg=0.1, pb=2, pg=2,
                         mx=0.1, mn=0.01, ccf=0)))
    for v, w in (("KN", "0 0 1 0 0"), ("all", "1 1 1 1 1")):
        for n in sorted(r.sample([100, 1000, 10000, 100000], 2)):
            out.append(("fresh-openpra-voter", "ft-%d-01-%s" % (n, v), "scram",
                        dict(b=n, a=3.0, w=w, cb=0.1, cg=0.1, pb=2, pg=2, mx=0.1, mn=0.01, ccf=0)))
    rows = [(500, 1, 0), (500, 1, 2), (500, 2, 0), (550, 1, 2), (600, 1, 2), (750, 1, 0), (750, 1, 2), (750, 2, 0)]
    for n, var, k in sorted(r.sample(rows, 4)):
        cb, cg = (0.5, 0.3) if var == 1 else (0.7, 0.5)
        out.append(("fresh-openpra-ccf", "BE_%d_%d%s" % (n, var, "_CCF" if k else ""), "scram",
                    dict(b=n, a=10.0, w="1 1 1 0 0", cb=cb, cg=cg, pb=5, pg=5, mx=0.05, mn=0.01, ccf=k)))
    return out


def run_gen(kind, seed, p, raw):
    tmp = tempfile.mkdtemp(prefix="fresh-")
    try:
        if kind == "scram":
            src = SCRAM_GEN
        else:
            src = NCSU_GEN
        for f in ("fault_tree_generator.py", "fault_tree.py"):
            shutil.copy(os.path.join(src, f), tmp)
        if kind == "ncsu-ccf":
            g = os.path.join(tmp, "fault_tree_generator.py")
            t = open(g).read()
            assert t.count(NCSU_CCF_PATCH[0]) == 1
            open(g, "w").write(t.replace(*NCSU_CCF_PATCH))
        cmd = [sys.executable, os.path.join(tmp, "fault_tree_generator.py"), "--ft-name", p.get("ft_name", "Autogenerated"),
               "--seed", str(seed), "-b", str(p["b"]), "-a", str(p["a"]), "--weights-g"] + p["w"].split() + [
            "--common-b", str(p["cb"]), "--common-g", str(p["cg"]), "--parents-b", str(p["pb"]),
            "--parents-g", str(p["pg"]), "--max-prob", str(p["mx"]), "--min-prob", str(p["mn"]), "-o", raw]
        if kind == "scram":
            cmd += ["--root", "root"]
            if p["ccf"]:
                cmd += ["--num-ccf", str(p["ccf"])]
        else:  # NCSU generator: default root root80000; --num-ccf defaults to 2 there
            cmd += ["--num-ccf", str(p["ccf"])]
            if p["ccf"]:
                cmd += ["--ccf-size", str(p["ccf_size"]), "--ccf-model", "alpha-factor"]
        subprocess.run(cmd, check=True, cwd=tmp, stdout=subprocess.DEVNULL)
        return cmd[2:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def normalise(raw, seed):
    text = open(raw).read()
    i = text.index("<opsa-mef>")
    head, body = text[:i], text[i:]
    root = ET.fromstring(body)
    ft = root.find("define-fault-tree")
    gates = {g.get("name"): g for g in ft.findall("define-gate")}
    for name, g in gates.items():
        f = g[0]
        args = list(f)
        key = lambda a: (a.tag != "basic-event", a.get("name") or "")  # noqa: E731
        bes = sorted((a for a in args if a.tag == "basic-event"), key=key)
        rest = sorted((a for a in args if a.tag != "basic-event"), key=key)
        rng = random.Random("%d-%s" % (seed, name))
        rng.shuffle(bes)
        rng.shuffle(rest)
        for a in args:
            f.remove(a)
        for a in bes + rest:
            f.append(a)
    used = {a.get("name") for g in gates.values() for a in g.iter() if a.tag == "gate"}
    top = [n for n in gates if n not in used]
    assert len(top) == 1, top
    order, seen = [], set()
    sys.setrecursionlimit(1000000)

    def visit(n):
        if n in seen:
            return
        seen.add(n)
        for a in gates[n].iter():
            if a.tag == "gate" and a.get("name") in gates:
                visit(a.get("name"))
        order.append(n)

    visit(top[0])
    assert len(order) == len(gates)
    others = [c for c in ft if c.tag != "define-gate"]
    for c in list(ft):
        ft.remove(c)
    for n in reversed(order):
        ft.append(gates[n])
    for c in others:  # CCF groups etc.
        ft.append(c)
    ET.indent(root, space="")
    xml = head + ET.tostring(root, encoding="unicode") + "\n"
    bes = {e.get("name") for e in root.iter() if e.tag == "basic-event"} - set(gates)
    return xml, top[0], len(bes), len(gates)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "bench/gen/fresh"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    trees = []
    sp = specs()
    for i, (fam, name, kind, p) in enumerate(sp):
        seed = SEED0 + i
        tid = "%s/%s-s%d" % (fam, name, seed)
        raw = os.path.join(tempfile.gettempdir(), "fresh-raw-%d.xml" % os.getpid())
        argv = run_gen(kind, seed, p, raw)
        xml, top, nb, ng = normalise(raw, seed)
        os.unlink(raw)
        data = xml.encode()
        fn = tid.replace("/", "__") + ".xml.gz"
        with open(os.path.join(a.out, fn), "wb") as f:
            with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as g:
                g.write(data)
        trees.append({"id": tid, "family": fam, "file": fn, "seed": seed, "generator": kind,
                      "generator_args": argv, "basic_events": nb, "gates": ng, "top": top,
                      "params_short": "seed %d %s" % (seed, " ".join("%s=%s" % kv for kv in sorted(p.items()))),
                      "xml_bytes": len(data), "xml_sha256": hashlib.sha256(data).hexdigest()})
        print("%-55s %7d BE %7d gates" % (tid, nb, ng), flush=True)
    # robotics: the reference suite's parameter distribution, another draw
    sys.path.insert(0, os.path.join(ROOT, "bench/gen"))
    import robotics
    for j, (name, cls, lvl, kw) in enumerate(robotics.suite_specs(per_cell=3, spec_seed=20261202)):
        tid = "fresh-robotics-%s/%s" % (cls, name)
        g, m = robotics.generate(**kw)
        st = robotics.stats(m)
        fn = tid.replace("/", "__") + ".xml.gz"
        tmpx = os.path.join(tempfile.gettempdir(), "fresh-robo-%d.xml.gz" % os.getpid())
        robotics.write_opsa(m, tmpx, name, 24.0, comment="generated by bench/gen/robotics.py %s" %
                            json.dumps(kw, sort_keys=True))
        data = gzip.open(tmpx).read()
        os.unlink(tmpx)
        with open(os.path.join(a.out, fn), "wb") as f:
            with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz:
                gz.write(data)
        trees.append({"id": tid, "family": "fresh-robotics-" + cls, "file": fn, "seed": kw["seed"],
                      "generator": "robotics", "generator_args": kw, "basic_events": st["basic_events"],
                      "gates": st["gates"], "top": "top", "params_short": "robotics %s" % json.dumps(kw, sort_keys=True),
                      "xml_bytes": len(data), "xml_sha256": hashlib.sha256(data).hexdigest()})
        print("%-55s %7d BE %7d gates" % (tid, st["basic_events"], st["gates"]), flush=True)
    man = {"made_by": "bench/gen/fresh.py", "python": sys.version.split()[0], "seed0": SEED0, "draw_seed": DRAW,
           "generators": {
               "ncsu": {"path": "benchmarks/external/openpra-model-generator/Generator test/fault_tree_generator.py",
                        "sha256": hashlib.sha256(open(os.path.join(NCSU_GEN, "fault_tree_generator.py"), "rb").read()).hexdigest()},
               "ncsu-ccf": {"same as ncsu, with": NCSU_CCF_PATCH},
               "scram": {"path": "benchmarks/external/openpra-synthetic-models/generator/scripts/fault_tree_generator.py",
                         "sha256": hashlib.sha256(open(os.path.join(SCRAM_GEN, "fault_tree_generator.py"), "rb").read()).hexdigest()},
               "robotics": {"path": "bench/gen/robotics.py", "suite_specs": "per_cell=3, spec_seed=20261202"}},
           "trees": trees}
    json.dump(man, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print("%d trees" % len(trees))


if __name__ == "__main__":
    main()
