#!/usr/bin/env python3
"""Benchmark harness (host side): corpora, tool adapters, execution in Docker, correctness checks.

Each tool runs in its own container, started once per batch; bench/runner.py inside the container
times every instance (wall, CPU, peak RSS). All tools are pinned to the same single CPU core
(--cpuset-cpus) for the 1-thread headline track.

usage:
  python3 bench/bench.py run   --name first --timeout 60 [--tools fta,scram,storm,coyan] [--families ...]
                               [--corpus core|openpra|robotics|all]
  python3 bench/bench.py report --name first
  python3 bench/bench.py validate --corpus openpra --name v1   (vibefta validate on every input, list failures)

Corpora (--corpus, default core = the 308 instances of the original campaign, unchanged):
  core      Coyan SFT set (144), BDDs-Strike-Back random_scram / random_scram_prob (161), 3 non-coherent Aralia
  openpra   OpenPRA synthetic models (benchmarks/external/openpra-synthetic-models, MIT): families
            openpra-1to5k, -1to50k (only the sizes not already in 1to5k), -2to100k, -voter (UTF-16 files;
            all tools get a UTF-8 copy), -ccf (500_to_750, 4 of 8 with MGL CCF groups), -c1, -c7
  robotics  generated robot / fleet fault trees (bench/gen/robotics_suite, 60 models, gzipped XML)
  all       everything
Which tool can run what: fta, SCRAM and SCRAM-CPP read Open-PSA XML (CCF via --ccf); PRAXIS reads XML but not
CCF groups; Storm and Coyan need Galileo, made by bench/gen/opsa2dft.py only where the conversion is exact
(no NOT/XOR/house events/parameters/CCF): see bench/gen/README.md.
Set FTA_EXTERNAL to use benchmarks/external from another checkout (it is mounted read-only into the containers).
"""
import argparse
import collections
import glob
import json
import time
import math
import os
import re
import statistics
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXT = os.path.abspath(os.environ.get("FTA_EXTERNAL") or os.path.join(ROOT, "benchmarks", "external"))
COYAN = os.path.join(EXT, "coyan-artifact", "extracted")
BDDSB = os.path.join(EXT, "bdds-strike-back", "extracted", "artifact", "sft-benchmarks")
CONV = os.path.join(ROOT, "bench", "converted")
RESULTS = os.path.join(ROOT, "bench", "results")
OPRA = os.path.join(EXT, "openpra-synthetic-models", "models")
ROBO = os.path.join(ROOT, "bench", "gen", "robotics_suite")
REFS = os.path.join(ROOT, "bench", "refs")
EXT_REL = "benchmarks/external"


def rel(p):
    """Path as seen from /work in the containers (external data may live in another checkout)."""
    p = os.path.abspath(p)
    if p.startswith(EXT + os.sep) and not p.startswith(ROOT + os.sep):
        return EXT_REL + "/" + os.path.relpath(p, EXT)
    return os.path.relpath(p, ROOT)


def host(r):
    """Inverse of rel(): host path of a /work-relative path."""
    if r.startswith(EXT_REL + "/"):
        return os.path.join(EXT, r[len(EXT_REL) + 1:])
    return os.path.join(ROOT, r)


def mounts():
    m = ["-v", f"{ROOT}:/work"]
    if os.path.realpath(EXT) != os.path.realpath(os.path.join(ROOT, EXT_REL)):
        m += ["-v", f"{EXT}:/work/{EXT_REL}:ro"]
    return m


# ------------------------------------------------------------------ corpus
WANG = os.path.join(ROOT, "benchmarks", "external", "wang-fault-tree-statistic", "converted")


def wang_corpus(n=200, seed=1):
    """Fixed random sample of the Wang 2026 dataset (MIT; bench/gen/wang_convert.py), Open-PSA + Galileo."""
    import random
    names = sorted(f[:-4] for f in os.listdir(os.path.join(WANG, "openpsa")) if f.endswith(".xml"))
    pick = sorted(random.Random(seed).sample(names, n), key=lambda s: int(s[2:]))
    return [{"id": f"wang/{x}", "family": "wang", "xml": rel(os.path.join(WANG, "openpsa", x + ".xml")),
             "dft": rel(os.path.join(WANG, "galileo", x + ".dft"))} for x in pick]


CORPORA = ("core", "openpra", "robotics", "all", "wang200", "ncsu")
# family, folder in openpra-synthetic-models/models, file pattern
OPENPRA_FAMILIES = [
    ("openpra-1to5k", "1_to_5k", "ft-openpsa-*.xml"),
    ("openpra-1to50k", "1_to_50k", "ft-openpsa-*.xml"),     # only sizes not in 1_to_5k (same files)
    ("openpra-2to100k", "2_to_100k", "ft-*.xml"),
    ("openpra-voter", "100_to_100k_voter", "ft-*.xml"),     # UTF-16; *-all variants have NOT/XOR
    ("openpra-ccf", "500_to_750", "BE_*.xml"),              # 4 files with MGL CCF groups
    ("openpra-c1", "c1-P_0.01-0.05", "ft_*.xml"),
    ("openpra-c7", "c7-P_0.35-0.9", "ft_*.xml"),
]


def corpus(kind="core"):
    if kind == "wang200":  # separate sample, not part of "all"
        return wang_corpus()
    if kind == "ncsu":  # NCSU synthetic FTs with/without CCF (Zenodo 7706616), Open-PSA only
        files = sorted(glob.glob(os.path.join(EXT, "ncsu-ccf-synthetic", "*.xml")),
                       key=lambda f: (os.path.basename(f).startswith("ccf"), len(f), f))
        return [{"id": f"ncsu/{os.path.basename(f)[:-4]}", "family": "ncsu-ccf" if os.path.basename(f).startswith("ccf")
                 else "ncsu", "src": rel(f), "prep": "openpra"} for f in files]
    inst = []
    if kind in ("core", "all"):
        inst += corpus_core()
    if kind in ("openpra", "all"):
        inst += corpus_openpra()
    if kind in ("robotics", "all"):
        inst += corpus_robotics()
    return inst


def corpus_openpra():
    inst, seen = [], set()
    for fam, folder, pattern in OPENPRA_FAMILIES:
        files = sorted(glob.glob(os.path.join(OPRA, folder, "openpsa", pattern)),
                       key=lambda f: (len(os.path.basename(f)), os.path.basename(f)))
        for f in files:
            base = os.path.basename(f)
            if fam == "openpra-1to50k" and base in seen:
                continue
            if fam == "openpra-1to5k":
                seen.add(base)
            inst.append({"id": f"{fam}/{base[:-4]}", "family": fam, "src": rel(f), "prep": "openpra"})
    return inst


def corpus_robotics():
    if not os.path.exists(os.path.join(ROBO, "manifest.json")):
        return []
    man = json.load(open(os.path.join(ROBO, "manifest.json")))
    return [{"id": f"robotics-{m['class']}/{m['name']}", "family": f"robotics-{m['class']}",
             "src": rel(os.path.join(ROBO, m["file"])), "sha256": m["xml_sha256"], "top": m["top"],
             "prep": "robotics"} for m in man["models"]]


def prepare(instances):
    """Materialise the inputs of the openpra / robotics families in bench/converted (generated, not in git):
    UTF-8 copies of UTF-16 files (every tool reads the same bytes), gunzipped robotics XML, CCF flag, and
    Galileo versions for Storm/Coyan where bench/gen/opsa2dft.py can convert exactly."""
    import gzip
    import hashlib
    sys.path.insert(0, os.path.join(ROOT, "bench", "gen"))
    import opsa2dft
    os.makedirs(os.path.join(CONV, "dft"), exist_ok=True)
    unsup_path = os.path.join(CONV, "dft", "_unsupported.json")
    unsup = json.load(open(unsup_path)) if os.path.exists(unsup_path) else {}
    for i in instances:
        kind = i.pop("prep", None)
        if kind is None:
            continue
        src = host(i["src"])
        flat = i["id"].replace("/", "__")
        if kind == "robotics":
            out = os.path.join(CONV, "robotics", flat + ".xml")
            if not os.path.exists(out) or hashlib.sha256(open(out, "rb").read()).hexdigest() != i["sha256"]:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                data = gzip.open(src).read()
                if hashlib.sha256(data).hexdigest() != i["sha256"]:
                    raise SystemExit(f"{src}: checksum differs from manifest.json")
                open(out, "wb").write(data)
            i["xml"] = rel(out)
        else:
            head = open(src, "rb").read(2)
            if head in (b"\xff\xfe", b"\xfe\xff"):
                out = os.path.join(CONV, "utf8", flat + ".xml")
                if not os.path.exists(out):
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    text = open(src, "rb").read().decode("utf-16")
                    text = re.sub(r'^(<\?xml[^>]*?)\s+encoding=["\'][^"\']*["\']', r"\1", text)
                    open(out, "w", encoding="utf-8").write(text)
                i["xml"] = rel(out)
                i["utf16"] = True
            else:
                i["xml"] = i["src"]
        xml = host(i["xml"])
        with open(xml, "rb") as f:
            if b"define-CCF-group" in f.read():
                i["ccf"] = True
        dft = os.path.join(CONV, "dft", flat + ".dft")
        if os.path.exists(dft):
            i["dft"] = rel(dft)
        elif i["id"] in unsup:
            i["no_dft"] = unsup[i["id"]]
        else:
            try:
                text, _ = opsa2dft.convert(xml)
                open(dft, "w").write(text)
                i["dft"] = rel(dft)
            except opsa2dft.Unsupported as e:
                i["no_dft"] = unsup[i["id"]] = str(e)
            except Exception as e:  # malformed file: recorded; the XML tools report their own error
                i["no_dft"] = unsup[i["id"]] = f"{type(e).__name__}: {e}"
    json.dump(unsup, open(unsup_path, "w"), indent=1, sort_keys=True)


def corpus_core():
    inst = []
    for f in sorted(glob.glob(os.path.join(COYAN, "benchmarks", "dfts", "*", "*.dft"))):
        fam = os.path.basename(os.path.dirname(f))
        name = os.path.basename(f)[:-4]
        inst.append({"id": f"{fam}/{name}", "family": fam, "dft": rel(f)})
    for fam in ("random_scram", "random_scram_prob"):
        for f in sorted(glob.glob(os.path.join(BDDSB, fam, "**", "*.dft"), recursive=True)):
            name = os.path.relpath(f, os.path.join(BDDSB, fam))[:-4].replace("/", "_")
            inst.append({"id": f"{fam}/{name}", "family": fam, "dft": rel(f)})
    for name in ("cea9601", "das9601", "das9701"):  # non-coherent Aralia trees: Open-PSA only
        inst.append({"id": f"aralia-nc/{name}", "family": "aralia-nc", "xml": f"tests/models/aralia/{name}.xml"})
    return inst


def reference_values():
    """Independent reference probabilities with provenance (never fta's own values)."""
    refs = {}
    for tool, digits in (("STORM", 10), ("GPMC", 15)):  # GPMC last: preferred
        path = os.path.join(COYAN, "results", f"{tool}_RESULTS.log")
        if not os.path.exists(path):
            continue
        for blk in open(path).read().split("Model: ")[1:]:
            name = blk.split("\n")[0].strip()
            m = re.search(r"Probability of failure: ([\d.eE+-]+)", blk)
            if not m or " - " not in name:
                continue
            fam, file = name.split(" - ", 1)
            v = float(m.group(1))
            if v == 1.5:  # sentinel for "no result"
                continue
            refs[f"{fam}/{file.rsplit('.', 1)[0]}"] = (v, f"{tool.lower()}-log", digits)
    # Aralia table (6 digits) for the non-coherent trees
    for line in open(os.path.join(ROOT, "tests", "models", "aralia", "SOURCE_README.md")):
        m = re.match(r"\|\s*\d+\s*\|\s*(\w+)\s*\|.*\|\s*([\d.E+-]+)\s*\|\s*$", line)
        if m and m.group(1) in ("cea9601", "das9601", "das9701"):
            refs[f"aralia-nc/{m.group(1)}"] = (float(m.group(2)), "aralia-table", 6)
    # OpenPRA synthetic models: exact BDD values published by the OpenPRA authors (bench/refs, with provenance)
    path = os.path.join(REFS, "openpra_reference.json")
    if os.path.exists(path):
        for r in json.load(open(path))["references"]:
            refs[r["id"]] = (r["value"], r["source"], r["digits"])
    return refs


def ensure_converted(instances):
    """Open-PSA versions of Galileo models for SCRAM (written by vibefta convert, verified by fta)."""
    os.makedirs(CONV, exist_ok=True)
    jobs = []
    for i in instances:
        if "xml" in i or "dft" not in i:
            continue
        out = os.path.join(CONV, i["id"].replace("/", "__") + ".xml")
        i["xml_conv"] = rel(out)
        if not os.path.exists(out):
            jobs.append((i["dft"], rel(out)))
    if jobs:
        script = "\n".join(f"/work/build/release/vibefta convert /work/{a} /work/{b} >/dev/null" for a, b in jobs)
        subprocess.run(["docker", "run", "--rm", *mounts(), "-w", "/work", "fta-dev", "bash", "-c", script],
                       check=True)


# ------------------------------------------------------------------ tools
TRACK = "cold"  # cold | curve | importance
CORPUS = "core"  # core (308 trees) | wang200


def tool_fta(i, timeout):
    path = i.get("xml") or i.get("dft")  # the Open-PSA file when there is one (core: only Galileo)
    cmd = [f"/work/{FTA_SNAPSHOT}", "analyze", f"/work/{path}", "--mission", "1"]
    if TRACK == "curve":
        cmd += ["--task", "curve", "--curve", "0.001:1:1000"]
    elif TRACK == "importance":
        cmd += ["--task", "importance"]
    return {"image": "fta-dev", "cmd": cmd}


def parse_fta(rec):
    try:
        d = json.loads(rec["stdout"])
        r = d["results"][0]
        if TRACK == "curve":
            return r["curve"]["unavailability"][-1]
        if TRACK == "importance":
            return float(len(r["importance"])) if r.get("importance") else None
        return r["probability"]["value"] if "probability" in r else None
    except Exception:
        # the runner keeps the last 400 KB of stdout; a long importance table is cut at the front, so
        # count its complete entries instead (the report ends with the closing brace when fta finished)
        out = rec["stdout"]
        if TRACK == "importance" and rec["returncode"] == 0 and out.rstrip().endswith("}"):
            n = out.count('"birnbaum"')
            return float(n) if n else None
        return None


def tool_scram(i, timeout):
    xml = i.get("xml") or i.get("xml_conv")
    out = f"/tmp/scram_{abs(hash(i['id']))}.xml"
    cmd = ["scram", "-l", "0", "--probability", "1", "--mission-time", "1", "--bdd", f"/work/{xml}", "-o", out]
    if i.get("ccf"):  # SCRAM ignores CCF groups unless asked (cold track only)
        cmd[1:1] = ["--ccf", "1"]
        return {"image": "fta-bench-scram", "out_file": out, "cmd": cmd} if TRACK == "cold" else None
    if TRACK == "curve":
        cmd = ["scram", "-l", "0", "--probability", "1", "--mission-time", "1", "--time-step", "0.001", "--bdd",
               f"/work/{xml}", "-o", out]
    elif TRACK == "importance":  # SCRAM computes importance from its cut sets (default order limit)
        cmd = ["scram", "--probability", "1", "--importance", "1", "--mission-time", "1", "--bdd", f"/work/{xml}", "-o", out]
    return {"image": "fta-bench-scram", "out_file": out, "cmd": cmd}


def tool_scram_cpp(i, timeout):
    """OpenPRA SCRAM fork (SCRAM-CPP, docker/scram-cpp.Dockerfile). Flags take no values; BDD is the default
    algorithm and --bdd alone computes the exact probability. Single-threaded at the pinned commit (no
    OpenMP code in the public sources). Output: Open-PSA report XML like SCRAM 0.16.2 (6 digits)."""
    xml = i.get("xml") or i.get("xml_conv")
    out = f"/tmp/scramcpp_{abs(hash(i['id']))}.xml"
    cmd = ["scram-cli", "-l", "0", "--bdd", "--mission-time", "1", f"/work/{xml}", "-o", out]
    if i.get("ccf"):
        cmd[1:1] = ["--ccf"]
        return {"image": "fta-bench-scram-cpp", "out_file": out, "cmd": cmd} if TRACK == "cold" else None
    if TRACK == "curve":
        cmd = ["scram-cli", "-l", "0", "--bdd", "--mission-time", "1", "--time-step", "0.001", f"/work/{xml}", "-o", out]
    elif TRACK == "importance":  # like SCRAM: importance from its cut sets (default order limit)
        cmd = ["scram-cli", "--bdd", "--importance", "--mission-time", "1", f"/work/{xml}", "-o", out]
    return {"image": "fta-bench-scram-cpp", "out_file": out, "cmd": cmd}


def tool_praxis(i, timeout):
    """PRAXIS (OpenPRA, Rust; docker/praxis.Dockerfile). Default algorithm is Monte Carlo, so --algorithm bdd
    is always given; default variable order (dfs). Probabilities over time only via the SIL analysis (one
    BDD per time point, text table, 7 digits); importance as a text table (4 digits)."""
    if i.get("ccf"):  # PRAXIS: "Element not found" for CCF members; --analysis ccf prints no probability
        return None
    xml = i.get("xml") or i.get("xml_conv")
    cmd = ["praxis-cli", "--algorithm", "bdd", "--mission-time", "1", f"/work/{xml}"]
    if TRACK == "curve":
        cmd = ["praxis-cli", "--algorithm", "bdd", "--analysis", "sil", "--mission-time", "1", "--time-step", "0.001",
               "--print", f"/work/{xml}"]
    elif TRACK == "importance":
        cmd = ["praxis-cli", "--algorithm", "bdd", "--analysis", "importance", "--print", f"/work/{xml}"]
    return {"image": "fta-bench-praxis", "cmd": cmd}


def tool_praxis_best(i, timeout):
    """PRAXIS with its best variable order from our option probe (bench/probe: 9 orders on 19 hard trees,
    `dfs-scram` had the best PAR-2 and solved 13/19 vs 11/19 for the default `dfs`)."""
    spec = tool_praxis(i, timeout)
    if spec is None:  # not applicable (CCF), same as the default variant
        return None
    spec["cmd"] = spec["cmd"][:-1] + ["--variable-order", "dfs-scram", spec["cmd"][-1]]
    return spec


def parse_praxis(rec):
    out = rec["stdout"]
    if TRACK == "curve":
        pts = re.findall(r"^\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s*$", out, re.M)
        return float(pts[-1][1]) if len(pts) >= 1000 and abs(float(pts[-1][0]) - 1) < 1e-9 else None
    if TRACK == "importance":
        m = re.search(r"Basic events ranked by Birnbaum importance: (\d+)", out)
        if m and int(m.group(1)) > 0:
            return float(m.group(1))
        # stdout tail only (runner keeps 400 KB): count table rows "<event> <5 numbers>"
        rows = re.findall(r"^\S+(?:\s+(?:[\d.]+e[+-]?\d+|inf|NaN|[\d.]+)){5}\s*$", out, re.M)
        return float(len(rows)) if rec["returncode"] == 0 and rows else None
    m = re.search(r"<top-event-probability>([^<]+)</top-event-probability>", out)
    return float(m.group(1)) if m else None


def parse_scram(rec, top=None):
    """SCRAM reports every top event of the model (gates not used as inputs); pick the real top."""
    text = rec.get("out_file_text", "")
    if TRACK == "curve":
        for name, body in re.findall(r'<curve name="([^"]+)"[^>]*>(.*?)</curve>', text, re.S):
            if top is None or name == top:
                pts = re.findall(r'<point X="[^"]+" Y="([^"]+)"/>', body)
                return float(pts[-1]) if pts else None
        return None
    if TRACK == "importance":
        m = re.search(r'<importance name="[^"]*" basic-events="(\d+)"', text)
        return float(m.group(1)) if m and int(m.group(1)) > 0 else None
    found = re.findall(r'<sum-of-products name="([^"]+)"[^>]*probability="([^"]+)"', rec.get("out_file_text", ""))
    if not found:
        return None
    for name, v in found:
        if top is not None and name == top:
            return float(v)
    return float(found[0][1]) if top is None or len(found) == 1 else None


def storm_known_failures():
    """Trees on which Storm gives no answer in the Coyan authors' published run (Storm 1.8.1, 16 threads,
    300 s, 32 GB; probability "1.5" marks a failure in their log). Our cold run (Storm 2.0.0, 1 thread, 60 s)
    times out on exactly the same 58 trees. The warm tracks skip them and count them as timeouts."""
    path = os.path.join(ROOT, "benchmarks/external/coyan-artifact/extracted/results/STORM_RESULTS.log")
    text = open(path).read()
    return {f"{fam}/{m[:-4]}" for fam, m, p in
            re.findall(r"Model: (\S+) - (\S+)\nProbability of failure: (\S+)", text) if p == "1.5"}


STORM_SKIP = None


def storm_skipped(iid):
    global STORM_SKIP
    if TRACK == "cold":
        return False
    if STORM_SKIP is None:
        STORM_SKIP = storm_known_failures()
    return iid in STORM_SKIP


def tool_storm(i, timeout, chunksize="0"):
    if "dft" not in i or storm_skipped(i["id"]):
        return None
    cmd = ["storm-dft", "-dft", f"/work/{i['dft']}", "--timebound", "1", "--bdd", "--sylvan:threads", "1"]
    if TRACK == "curve":
        # 0.001 .. 1.000 (the end is above 1 so that rounding in Storm's grid still includes t = 1).
        # chunksize 0 = all time points vectorised at once (fastest, memory-hungry); "storm1" runs
        # Storm's default chunk size 1 as a second configuration.
        cmd = ["storm-dft", "-dft", f"/work/{i['dft']}", "--timepoints", "0.001", "1.0005", "0.001",
               "--chunksize", chunksize, "--bdd", "--sylvan:threads", "1"]
    elif TRACK == "importance":
        cmd = ["storm-dft", "-dft", f"/work/{i['dft']}", "--timebound", "1", "--importance", "MIF", "--bdd",
               "--sylvan:threads", "1"]
    return {"image": "fta-bench-coyan", "cmd": cmd}


def tool_storm_timed(i, timeout, chunksize="0"):
    """Storm-dft through bench/storm_timed (same code path as storm-dft --bdd, phase clocks; GPL driver kept separate)."""
    spec = tool_storm(i, timeout, chunksize)
    if spec is None:
        return None
    spec["cmd"] = ["storm-timed"] + spec["cmd"][1:]
    spec["image"] = "fta-bench-storm-timed"
    return spec


def parse_storm(rec):
    if TRACK == "curve":
        pts = re.findall(r"System failure probability at timebound [\d.eE+-]+ is ([\d.eE+-]+)", rec["stdout"])
        return float(pts[-1]) if len(pts) >= 900 else None
    if TRACK == "importance":
        n = len(re.findall(r"MIF for the basic event", rec["stdout"]))
        return float(n) if n else None
    m = re.search(r"System failure probability at timebound 1 is ([\d.eE+-]+)", rec["stdout"])
    return float(m.group(1)) if m else None


def tool_coyan(i, timeout, solver="/opt/gpmc/bin/gpmc", image="fta-bench-coyan"):
    if "dft" not in i or TRACK == "curve":  # Coyan has no multi-time-point mode
        return None
    if TRACK == "importance":
        return {"image": image,
                "cmd": ["/opt/coyan/target/release/coyan-cli", "importance", "--input", f"/work/{i['dft']}",
                        "--solver-path", solver, "--timepoint", "1", "--num-threads", "1",
                        "--timeout-s", str(int(timeout) + 5)]}
    return {"image": image,
            "cmd": ["/opt/coyan/target/release/coyan-cli", "solve", "--input", f"/work/{i['dft']}",
                    "--solver-path", solver, "--timepoint", "1", "--timeout-s", str(int(timeout) + 5)]}


def tool_coyan_d4(i, timeout):
    """Coyan with the d4v2 model counter (docker/coyan-d4.Dockerfile). Coyan has no d4 driver: a small wrapper
    (docker/coyan-d4/d4-gpmc-iface) speaks GPMC's output protocol, so Coyan's GPMC code path is used unchanged.
    d4 counts with 50-digit GMP floats, single-threaded."""
    return tool_coyan(i, timeout, solver="/opt/d4/d4-gpmc-iface", image="fta-bench-coyan-d4")


def tool_coyan_ganak(i, timeout):
    """Coyan with Ganak (2024/2025 Model Counting Competition winner; docker/coyan-ganak.Dockerfile): wrapper speaks
    GPMC's protocol; exact rational counting (--mode 1 --prob 0), 1 thread, Ganak defaults otherwise."""
    return tool_coyan(i, timeout, solver="/opt/ganak/ganak-gpmc-iface", image="fta-bench-coyan-ganak")


def tool_coyan_n(i, timeout):
    """Coyan + GPMC as tool_coyan, with Coyan's option -n / --negate-or: if the top gate is an OR, Coyan counts the
    models of its negation (unit propagation on the negated top) and returns 1 - count."""
    spec = tool_coyan(i, timeout)
    if spec is not None:
        spec["cmd"] = spec["cmd"] + ["--negate-or"]
    return spec


def tool_coyan_sstd(i, timeout):
    """Coyan with SharpSAT-TD (docker/coyan-sstd.Dockerfile) through Coyan's own SharpSAT-TD driver (chosen by
    "sharpsat" in --solver-path; its fixed flags -WE -decot 2 -decow 1 -prec 20 -cs 3500). The launcher
    coyan-sstd-run only creates ./.tmp and ./flow_cutter_pace17 in the working directory, then runs coyan-cli."""
    spec = tool_coyan(i, timeout, solver="/opt/sharpsat-td/sharpSAT", image="fta-bench-coyan-sstd")
    if spec is not None:
        spec["cmd"] = ["/opt/sharpsat-td/coyan-sstd-run"] + spec["cmd"][1:]
    return spec


DFTCALC_MAX_BE = 70  # DFTCalc solved no tree above 51 basic events in the cold run (58 timeouts from 32 BE up)


def out_of_memory(rec):
    """A run that failed because it could not get memory (6 GB limit): bad_alloc, Rust allocation failure."""
    tail = (rec.get("stderr") or "")[-2000:] + (rec.get("stdout") or "")[-2000:]
    return any(m in tail for m in ("std::bad_alloc", "memory allocation of", "out of memory", "Out of memory"))


def node_limit(rec):
    """VibeFTA stopped at its own BDD node budget (reported in its JSON output)."""
    return "budget exceeded: BDD node budget" in (rec.get("stdout") or "")[-4000:]


def dftcalc_skipped(i):
    """DFTCalc is not run on trees with more than DFTCALC_MAX_BE basic events; they count as not solved (S)."""
    be = instance_size(i)[0]
    return be is not None and be > DFTCALC_MAX_BE


def tool_dftcalc(i, timeout):
    """DFTCalc 1.4.1 (Twente; I/O-IMC → JANI via DFTRES → Storm), docker/dftcalc.Dockerfile, through the helper
    dftcalc-run (exact mode, precision 1e-12; prob=p basic events rewritten to lambda=-ln(1-p), exact at t = 1;
    Storm shim sums parallel rate edges — without it Storm 2.0.0 returns wrong values). No importance measures;
    many time points = one Storm run per point."""
    if "dft" not in i or TRACK == "importance" or dftcalc_skipped(i):
        return None
    ts = "1" if TRACK != "curve" else " ".join(f"{k / 1000:g}" for k in range(1, 1001))
    return {"image": "fta-bench-dftcalc", "cmd": ["dftcalc-run", "-t", ts, f"/work/{i['dft']}"]}


def parse_dftcalc(rec):
    try:
        d = json.loads(rec["stdout"][rec["stdout"].index("{"):])
    except Exception:
        return None
    if TRACK == "curve":
        res = d.get("storm_results") or []
        return float(res[-1]["value"]) if len(res) >= 1000 else None
    v = d.get("value")
    return float(v) if v is not None else None


def tool_xfta(i, timeout, version="2.0.2"):
    """XFTA (Rauzy; freeware, black box; cite: A. Rauzy, Probabilistic Safety Analysis with XFTA, 2020). Linux x86-64
    only: on arm64 it runs emulated → correctness only, NOT timed (timing on the x86 machine). The model is translated
    to Rauzy's Open-PSA dialect plus an .xfta script beforehand (bench/xfta/make_script.py; not timed); the timed
    process is `xftar run.xfta` (exact BDD, default DFLM order, no cut-off)."""
    xml = i.get("xml") or i.get("xml_conv")
    if not xml or TRACK == "curve" and False:
        return None
    task = {"cold": "prob", "curve": "curve", "importance": "importance"}[TRACK]
    out = os.path.join(CONV, "xfta", task, i["id"].replace("/", "__"))
    if not os.path.exists(os.path.join(out, "run.xfta")):
        mission = "range(0.001,1.0005,0.001)" if task == "curve" else "1"
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bench", "xfta", "make_script.py"), "gen", host(xml), out,
                            "--task", task, "--mission", mission], capture_output=True, text=True)
        if r.returncode != 0:
            return None
    return {"image": "fta-bench-xfta", "out_file": f"/work/{rel(os.path.join(out, 'result.tsv'))}",
            "cmd": ["sh", "-c", f"cd /work/{rel(out)} && /opt/xfta/{version}/xftar run.xfta"]}


def parse_xfta(rec):
    text = rec.get("out_file_text", "")
    if TRACK == "importance":
        n = len(re.findall(r"^\S+\t[\d.eE+-]+\t[\d.eE+-]+", text, re.M))
        return float(n) if n else None
    vals = re.findall(r"^\s*[\d.eE+-]+\t([\d.eE+-]+)\s*$", text, re.M)
    return float(vals[-1]) if vals else None


def parse_coyan(rec):
    if TRACK == "importance":
        m = re.search(r'"measures":\{(.*)\}', rec["stdout"])
        n = len(re.findall(r'"[^"]+":\[', m.group(1))) if m else 0
        return float(n) if n else None
    m = re.search(r'"TEP":\s*([\d.eE+-]+)', rec["stdout"])
    return float(m.group(1)) if m else None


# ------------------------------------------------------------------ timing (what the time consists of)
# Every tool prints its own phase timers; the harness records them and the wall time of the process.
# Phases: startup (empty run of the tool, calibrated per run), parse (reading the model), compute (the
# analysis itself: preprocessing, BDD/CNF, probability, importance, curves), output (report writing),
# other = wall - (startup + parse + compute + output). The comparison of tools uses compute.
TIMING_FLAGS = {
    "scram": ["--verbosity", "4"],
    "scram-cpp": ["-V", "4"],
    "praxis": ["--verbosity", "1"],
    "praxis-best": ["--verbosity", "1"],
    "storm": ["-tm"],
    "storm1": ["-tm"],
    "storm-t": ["-tm"],
    "coyan": ["--verb"],
    "coyan-d4": ["--verb"],
    "coyan-ganak": ["--verb"],
    "coyan-n": ["--verb"],
    "coyan-sstd": ["--verb"],
}
STARTUP_CMD = {  # an empty invocation in the same image: process start, dynamic loading, runtime init
    "fta": lambda: [f"/work/{FTA_SNAPSHOT}", "--version"],
    "scram": lambda: ["scram", "--version"],
    "scram-cpp": lambda: ["scram-cli", "--version"],
    "praxis": lambda: ["praxis-cli", "--help"],
    "praxis-best": lambda: ["praxis-cli", "--help"],
    "storm": lambda: ["storm-dft", "--version"],
    "storm1": lambda: ["storm-dft", "--version"],
    "storm-t": lambda: ["storm-timed", "--version"],
    "coyan": lambda: ["/opt/coyan/target/release/coyan-cli", "--help"],
    "coyan-d4": lambda: ["/opt/coyan/target/release/coyan-cli", "--help"],
    "coyan-ganak": lambda: ["/opt/coyan/target/release/coyan-cli", "--help"],
    "coyan-n": lambda: ["/opt/coyan/target/release/coyan-cli", "--help"],
    "coyan-sstd": lambda: ["/opt/sharpsat-td/coyan-sstd-run", "--help"],
    "dftcalc": lambda: ["dftcalc", "--help"],
    "xfta": lambda: ["sh", "-c", "echo | /opt/xfta/2.0.2/xftar"],
}
STARTUP_REPS = 5


def instrument(tool, spec, i):
    """Adds the tool's own timing output to a job; the input file stays the last argument where it was."""
    flags = TIMING_FLAGS.get(tool, [])
    if flags:
        spec["cmd"] = spec["cmd"][:1] + ([spec["cmd"][1]] if tool.startswith("coyan") else []) + flags + \
            spec["cmd"][(2 if tool.startswith("coyan") else 1):]
    return spec


def extra_jobs(tool, instances, timeout, image):
    """Calibration jobs: STARTUP_REPS empty runs; for Storm (no internal phase timers) a parse-only run per
    instance (the model is read and checked, no property): its wall time = startup + parse."""
    jobs = [{"id": f"__startup__#{k}", "cmd": STARTUP_CMD[tool](), "cwd": "/tmp", "timeout": 30, "mem_mb": 2000}
            for k in range(STARTUP_REPS)] if tool in STARTUP_CMD else []
    if tool.startswith("storm") and tool != "storm-t":
        jobs += [{"id": f"{i['id']}#parse", "cmd": ["storm-dft", "-dft", f"/work/{i['dft']}"], "cwd": "/tmp",
                  "timeout": timeout, "mem_mb": 6000} for i in instances if "dft" in i]
    return jobs


def _num(pattern, text, default=None, cast=float):
    m = re.search(pattern, text or "")
    return cast(m.group(1)) if m else default


def phases(tool, rec, data_tool):
    """Seconds per phase for one solved run (median over repetitions); None for unreported phases."""
    if "reps" in rec:
        per = [phases_one(tool, dict(r, id=rec["id"]), data_tool) for r in rec["reps"]
               if not r["timeout"] and r["returncode"] == 0]
        if not per:
            return phases_one(tool, rec, data_tool)
        keys = {k for p in per for k in p}
        med = {}
        for k in keys:
            v = [p[k] for p in per if isinstance(p.get(k), (int, float))]
            med[k] = statistics.median(v) if v else None
        med["n_reps"] = len(per)
        cv = [p["compute"] for p in per if p.get("compute")]
        med["compute_cv"] = (statistics.pstdev(cv) / statistics.mean(cv)) if len(cv) > 1 else None
        return med
    return phases_one(tool, rec, data_tool)


PHASES = ("startup", "input", "setup", "preprocessing", "compilation", "evaluation", "output", "teardown")
PHASE_DOC = {
    "startup": "process start, library loading, runtime initialisation",
    "input": "reading, parsing and validating the model file",
    "setup": "building the internal model (parameters, CCF expansion, checks, transformations)",
    "preprocessing": "building and simplifying the logic graph (PDAG)",
    "compilation": "variable ordering and decision-diagram construction (Coyan: CNF encoding + model counting)",
    "evaluation": "probability / curve / importance from the compiled form",
    "output": "writing results",
    "teardown": "freeing memory, shutting down libraries",
}


def _sum(pattern, text):
    v = [float(x) for x in re.findall(pattern, text or "")]
    return sum(v) if v else None


def phases_one(tool, rec, data_tool):
    """Seconds per phase (PHASES) for one run, from the tool's own timers; None = not reported.
    analysis = setup + preprocessing + compilation + evaluation (what the tool comparison uses);
    unattributed = wall - all reported phases."""
    wall = rec["wall_s"]
    st = sorted(r["wall_s"] for k, r in data_tool.items() if k.startswith("__startup__#") and r["wall_s"])
    out = {k: None for k in PHASES}
    out["wall"] = wall
    out["startup"] = st[len(st) // 2] if st else None
    err = rec.get("stderr", "")
    txt = rec.get("out_file_head", "") + rec.get("out_file_text", "")
    analysis = None
    if tool == "fta":
        o = rec.get("stdout_head", "") + rec["stdout"]
        g = lambda k: (_num(r'"%s": ([\d.eE+-]+)' % k, o))
        if g("analysis") is not None:
            ms = lambda k: (g(k) or 0) / 1e3
            out["input"] = ms("load")
            out["setup"] = ms("instance")
            out["preprocessing"] = ms("preprocess")  # PDAG of the attempt that was used
            out["compilation"] = max(0.0, ms("compile") - ms("preprocess"))  # incl. earlier attempts, order race
            analysis = ms("analysis")
            out["evaluation"] = max(0.0, analysis - ms("instance") - ms("compile"))
    elif tool == "scram":
        out["input"] = (_num(r"Input files are processed in ([\d.eE+-]+)", err) or 0) + \
            (_num(r"Validation is finished in ([\d.eE+-]+)", err) or 0)
        out["setup"] = _num(r"Setup time ([\d.eE+-]+)", err)
        pre = (_sum(r"Finished PDAG Construction in ([\d.eE+-]+)", err) or 0) + \
            (_sum(r"Finished Preprocessing in ([\d.eE+-]+)", err) or 0)
        out["preprocessing"] = pre if pre else None
        comp = (_sum(r"The algorithm finished in ([\d.eE+-]+)", err) or 0) + \
            (_sum(r"Created ZBDD from BDD in ([\d.eE+-]+)", err) or 0)
        out["compilation"] = comp if comp else None
        block = re.search(r"<calculation-time[^>]*>(.*?)</calculation-time>", txt, re.S)
        if block:
            parts = {k: float(v) for k, v in re.findall(r"<([a-z-]+)>([\d.eE+-]+)</", block.group(1))}
            out["evaluation"] = sum(v for k, v in parts.items() if k not in ("products", "report-generation"))
            if out["compilation"] is None:  # older log level: products = preprocessing + compilation
                out["compilation"] = parts.get("products")
        out["output"] = _num(r"Finished Reporting analysis results in ([\d.eE+-]+)", err)
    elif tool == "scram-cpp":
        out["input"] = (_num(r"Input files are processed in ([\d.eE+-]+)", err) or 0) + \
            (_num(r"Validation is finished in ([\d.eE+-]+)", err) or 0)
        out["setup"] = _num(r"Setup time ([\d.eE+-]+)", err)
        pre = (_sum(r"Finished PDAG Construction in ([\d.eE+-]+)", err) or 0) + \
            (_sum(r"Finished Preprocessing in ([\d.eE+-]+)", err) or 0)
        out["preprocessing"] = pre if pre else None
        out["compilation"] = _sum(r"BDD is created in ([\d.eE+-]+)", err)
        analysis_in = _num(r"<analysis-seconds>([\d.eE+-]+)<", txt)
        if analysis_in is not None:
            known = (out["preprocessing"] or 0) + (out["compilation"] or 0)
            out["evaluation"] = max(0.0, analysis_in - known)  # rest of the analysis (probability, importance)
            analysis = analysis_in + (out["setup"] or 0)
        out["output"] = _num(r"Finished Reporting analysis results in ([\d.eE+-]+)", err)
        total_in = _num(r"<total-seconds>([\d.eE+-]+)<", txt)
        if total_in is not None and analysis_in is not None:
            # in-process time outside the analysis (reading, schema validation, model setup) belongs to input
            out["input"] = max(out["input"] or 0.0, total_in - analysis_in - (out["output"] or 0) - (out["setup"] or 0))
    elif tool.startswith("praxis"):
        clean = re.sub(r"\x1b\[[0-9;]*m", "", err)
        builds = [float(x) for x in re.findall(r"BDD constructed .*?total_s=([\d.eE+-]+)", clean)]
        if builds:
            out["compilation"] = sum(builds)  # PDAG, order and BDD construction (all builds of the run)
            analysis = out["compilation"]
        out["praxis:bdd_builds"] = len(builds)
    elif tool == "storm-t":
        m = re.search(r'"phases_s":\s*\{([^}]*)\}', rec["stdout"])
        tot = _num(r'"total_s":\s*([\d.eE+-]+)', rec["stdout"])
        if m:
            ph = {k: float(v) for k, v in re.findall(r'"([a-z_]+)":\s*([\d.eE+-]+)', m.group(1))}
            pre_main = max(0.0, wall - tot) if tot is not None else 0.0
            out["startup"] = pre_main + ph.get("init", 0) + ph.get("sylvan_init", 0)
            out["input"] = ph.get("parse")
            out["setup"] = sum(ph.get(k, 0) for k in ("checks", "transform", "bounds", "bdd_vars"))
            out["compilation"] = ph.get("bdd_build")
            out["evaluation"] = ph.get("eval", 0) + ph.get("importance", 0)
            out["output"] = ph.get("output")
            out["teardown"] = sum(ph.get(k, 0) for k in ("bdd_free", "sylvan_quit", "cleanup"))
            analysis = out["setup"] + (out["compilation"] or 0) + out["evaluation"]
    elif tool.startswith("storm"):
        p = data_tool.get(rec["id"] + "#parse")
        if p and not p["timeout"] and p["returncode"] == 0:
            out["input"] = max(0.0, p["wall_s"] - (out["startup"] or 0))
            analysis = max(0.0, wall - p["wall_s"])
    elif tool == "dftcalc":
        try:
            d = json.loads(rec["stdout"][rec["stdout"].index("{"):])
        except Exception:
            d = {}
        ph, st = d.get("phases_s") or {}, d.get("storm_s") or {}
        if ph:
            out["input"] = ph.get("canonicalise")
            out["setup"] = ph.get("translate")
            # JANI composition (DFTRES) + Storm state-space construction = compilation; transient analysis = evaluation
            out["compilation"] = (ph.get("jani") or 0) + (st.get("parse") or 0) + (st.get("construct") or 0)
            out["evaluation"] = st.get("check")
            analysis = (out["setup"] or 0) + out["compilation"] + (out["evaluation"] or 0)
    elif tool.startswith("coyan"):
        d = re.search(r'"duration":"([\d.]+)(ms|s|µs|us|ns)"', rec["stdout"])
        if d:
            f = {"ms": 1e-3, "s": 1.0, "µs": 1e-6, "us": 1e-6, "ns": 1e-9}[d.group(2)]
            out["compilation"] = float(d.group(1)) * f  # .dft reading + CNF encoding + model counting
            analysis = out["compilation"]
    if analysis is None:
        parts = [out[k] for k in ("setup", "preprocessing", "compilation", "evaluation") if out[k] is not None]
        analysis = sum(parts) if parts else None
    out["compute"] = analysis
    known = sum(out[k] for k in PHASES if out[k]) if tool != "storm" else \
        (out["startup"] or 0) + (out["input"] or 0) + (analysis or 0)
    out["unattributed"] = max(0.0, wall - known)
    return out


LABEL = {"fta": "VibeFTA"}  # display names in reports (tool keys and commands unchanged)


ENGINE = {  # decision-diagram engine / method each tool is built on (shown in the reports)
    "fta": "own BDD/ZBDD (16-byte nodes, complement edges)",
    "scram": "own BDD/ZBDD (Rakhimov)", "scram-cpp": "own BDD/ZBDD (inherited from SCRAM)",
    "praxis": "own BDD/ZBDD (Rust)", "praxis-best": "own BDD/ZBDD (Rust)",
    "storm": "Sylvan BDD", "storm1": "Sylvan BDD", "storm-t": "Sylvan BDD",
    "xfta": "own BDD/ZBDD (Rauzy)",
    "coyan": "no BDD: weighted model counting (GPMC)", "coyan-d4": "no BDD: knowledge compilation / WMC (d4)",
    "coyan-ganak": "no BDD: exact weighted model counting (Ganak)",
    "coyan-n": "no BDD: weighted model counting (GPMC), negated OR top",
    "coyan-sstd": "no BDD: weighted model counting (SharpSAT-TD)",
    "dftcalc": "no BDD: I/O-IMC → JANI (DFTRES) → CTMC, Storm",
}


def label(t):
    return LABEL.get(t, t)


TOOLS = {
    "fta": (tool_fta, parse_fta, 1e-9),
    "scram": (tool_scram, parse_scram, 5e-6),   # SCRAM prints 6 significant digits
    "scram-cpp": (tool_scram_cpp, parse_scram, 5e-6),
    "praxis": (tool_praxis, parse_praxis, 1e-9),
    "praxis-best": (tool_praxis_best, parse_praxis, 1e-9),
    "storm": (tool_storm, parse_storm, 1e-9),
    "storm1": (lambda i, timeout: tool_storm(i, timeout, "1") if TRACK == "curve" else None, parse_storm, 1e-9),
    "storm-t": (tool_storm_timed, parse_storm, 1e-9),
    "coyan": (tool_coyan, parse_coyan, 1e-9),
    "coyan-d4": (tool_coyan_d4, parse_coyan, 1e-9),
    "coyan-ganak": (tool_coyan_ganak, parse_coyan, 1e-9),
    "coyan-n": (tool_coyan_n, parse_coyan, 1e-9),
    "coyan-sstd": (tool_coyan_sstd, parse_coyan, 1e-9),
    "dftcalc": (tool_dftcalc, parse_dftcalc, 1e-9),
    "xfta": (tool_xfta, parse_xfta, 5e-6),   # XFTA prints 6 significant digits
}


# ------------------------------------------------------------------ run
FTA_SNAPSHOT = "bench/bin/fta"


def snapshot_fta(outdir):
    """Freeze the vibefta binary for the whole run (never time a binary that is being rebuilt)."""
    import hashlib
    import shutil
    os.makedirs(os.path.join(ROOT, "bench", "bin"), exist_ok=True)
    src = os.path.join(ROOT, "build", "release", "vibefta")
    data = open(src, "rb").read()
    h = hashlib.sha256(data).hexdigest()[:12]
    global FTA_SNAPSHOT
    FTA_SNAPSHOT = f"bench/bin/vibefta-{h}"
    dst = os.path.join(ROOT, FTA_SNAPSHOT)
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
    return h


def run(args):
    global TRACK, CORPUS
    TRACK = args.track
    CORPUS = args.corpus
    instances = corpus(args.corpus)
    if args.families:
        fams = set(args.families.split(","))
        instances = [i for i in instances if i["family"] in fams]
    if args.limit:
        instances = instances[: args.limit]
    prepare(instances)
    ensure_converted(instances)
    outdir = os.path.join(RESULTS, args.name)
    os.makedirs(os.path.join(outdir, "raw"), exist_ok=True)
    json.dump(instances, open(os.path.join(outdir, "instances.json"), "w"), indent=1)
    meta = {"timeout": args.timeout, "cpuset": args.cpuset, "memory": args.memory, "tools": args.tools,
            "track": args.track}
    old_path = os.path.join(outdir, "meta.json")
    if os.path.exists(old_path):  # rerun of some tools into an existing run: keep the others
        old = json.load(open(old_path))
        if (old.get("track", "cold"), old["timeout"]) != (args.track, args.timeout):
            raise SystemExit(f"{args.name} exists with other settings; use another --name")
        rerun = [t for t in args.tools.split(",")]
        tools = old["tools"].split(",") + [t for t in rerun if t not in old["tools"].split(",")]
        meta = dict(old, tools=",".join(tools))
        meta.setdefault("reruns", []).append({"tools": args.tools, "date": time.strftime("%Y-%m-%d %H:%M"),
                                              "cpuset": args.cpuset, "note": args.note})
    # one job per pinned core; tools may run on different cores in parallel (recorded per tool)
    meta.setdefault("cpuset_by_tool", {}).update({t: args.cpuset for t in args.tools.split(",")})
    if "fta" in args.tools.split(","):
        meta["fta_binary_sha256"] = snapshot_fta(outdir)
    json.dump(meta, open(os.path.join(outdir, "meta.json"), "w"), indent=1)
    for tool in args.tools.split(","):
        make, _, _ = TOOLS[tool]
        by_image = {}
        for i in instances:
            spec = make(i, args.timeout)
            if spec is None:
                continue
            spec = instrument(tool, spec, i)
            job = {"id": i["id"], "cmd": spec["cmd"], "cwd": "/tmp", "timeout": args.timeout, "mem_mb": args.mem_mb}
            if "out_file" in spec:
                job["out_file"] = spec["out_file"]
            by_image.setdefault(spec["image"], []).append(job)
        results = os.path.join(outdir, "raw", tool + ".jsonl")
        if args.rerun_killed and os.path.exists(results):
            # drop records of processes killed by the system (SIGKILL without our timeout, e.g. VM memory
            # pressure from parallel containers) so --resume runs exactly those jobs again
            keep = [l for l in open(results) if not (json.loads(l)["returncode"] == -9 and not json.loads(l)["timeout"])]
            print(f"== {tool}: rerunning {sum(1 for _ in open(results)) - len(keep)} killed jobs", flush=True)
            open(results, "w").writelines(keep)
            args.resume = True
        if not args.resume:  # a deliberate (re)run starts from scratch; --resume continues it
            for f in (results, results + ".running"):
                if os.path.exists(f):
                    os.remove(f)
        for image, jobs in by_image.items():
            # calibration first (startup runs; Storm parse-only runs), then the measured jobs
            # repetitions in rounds (all trees once, then all again, ...), so drift affects every tree alike
            jobs = jobs + [dict(j, id=f"{j['id']}@{r}") for r in range(1, args.reps) for j in jobs]
            jobs = extra_jobs(tool, [i for i in instances if any(j["id"] == i["id"] for j in jobs)],
                              args.timeout, image) + jobs
            jobfile = os.path.join(outdir, "raw", f"{tool}.jobs.json")
            json.dump(jobs, open(jobfile, "w"))
            print(f"== {tool}: {len(jobs)} instances in {image}", flush=True)
            subprocess.run(["docker", "run", "--rm", f"--cpuset-cpus={args.cpuset}", f"--memory={args.memory}",
                            *mounts(), image, "python3", "/work/bench/runner.py",
                            f"/work/{rel(jobfile)}", f"/work/{rel(os.path.join(outdir, 'raw', tool + '.jsonl'))}"],
                           check=True)
    report(args)


# ------------------------------------------------------------------ report
def load(outdir, tool):
    path = os.path.join(outdir, "raw", f"{tool}.jsonl")
    if not os.path.exists(path):
        return {}
    recs = [json.loads(l) for l in open(path) if l.strip()]
    out = {}
    for r in recs:  # repetitions are stored as "<id>@<rep>" (rep >= 1); rep 0 keeps the plain id
        base = r["id"].split("@")[0]
        out.setdefault(base, []).append(r)
    merged = {}
    for base, rs in out.items():
        rs.sort(key=lambda r: int(r["id"].split("@")[1]) if "@" in r["id"] else 0)
        m = dict(rs[0])
        m["id"] = base
        if len(rs) > 1:
            m["reps"] = rs
            ok = [r["wall_s"] for r in rs if r["wall_s"] is not None and not r["timeout"] and r["returncode"] == 0]
            if ok:
                m["wall_s"] = statistics.median(ok)
            # a repetition that failed differently from the first is a reproducibility problem: keep the worst
            if any(r["timeout"] for r in rs):
                m["timeout"] = True
            if any(r["returncode"] != 0 and not r["timeout"] for r in rs):
                m["returncode"] = next(r["returncode"] for r in rs if r["returncode"] != 0 and not r["timeout"])
        merged[base] = m
    return merged


def top_of(i):
    """Top event name of an instance (independent of any tool's output)."""
    if "top" in i:
        return i["top"]
    if "dft" in i:
        with open(os.path.join(ROOT, i["dft"])) as f:
            m = re.search(r'toplevel\s+"?([^";\s]+)"?', f.read())
        return m.group(1) if m else None
    return None


def instance_size(i, cache={}):
    """(basic events, gates) of an instance, counted from its model file; cached in bench/converted/sizes.json."""
    path = os.path.join(CONV, "sizes.json")
    if not cache:
        cache.update(json.load(open(path)) if os.path.exists(path) else {})
        cache["_dirty"] = False
    if i["id"] in cache:
        return tuple(cache[i["id"]])
    f = i.get("xml") or i.get("dft")
    try:
        text = open(host(f), errors="replace").read()
    except Exception:
        return (None, None)
    if f.endswith(".dft"):
        be = len(re.findall(r'^\s*"?[^"\s;]+"?\s+(?:lambda|prob|phase)=', text, re.M))
        gates = len(re.findall(r'^\s*"?[^"\s;]+"?\s+(?:and|or|\d+of\d+|vot\d+|pand|por|spare|wsp|csp|hsp|fdep|seq|mutex|inhibit)\b',
                               text, re.M | re.I))
    else:
        be = text.count("<define-basic-event")
        gates = text.count("<define-gate")
    cache[i["id"]] = (be, gates)
    cache["_dirty"] = True
    return be, gates


SIZE_BINS = [(0, 100), (101, 1000), (1001, 10000), (10001, 100000), (100001, 10 ** 9)]


def report(args):
    outdir = os.path.join(RESULTS, args.name)
    instances = json.load(open(os.path.join(outdir, "instances.json")))
    meta = json.load(open(os.path.join(outdir, "meta.json")))
    global TRACK
    TRACK = meta.get("track", "cold")
    T = meta["timeout"]
    refs = reference_values()
    tools = [t for t in meta["tools"].split(",")]
    data = {t: load(outdir, t) for t in tools}
    rows = []
    status = {t: {} for t in tools}  # id -> ("ok"|"wrong"|"timeout"|"error"|"n/a", time, value)
    for i in instances:
        iid = i["id"]
        values = {}
        for t in tools:
            rec = data[t].get(iid)
            if rec is None and t.startswith("storm") and storm_skipped(iid) and "dft" in i:
                status[t][iid] = ("skipped", None, None)  # known Storm failure: counted as a timeout
                continue
            if t == "dftcalc" and TRACK != "importance" and "dft" in i and dftcalc_skipped(i) and \
                    (rec is None or rec["timeout"] or rec["returncode"] == -9):
                status[t][iid] = ("skipped", None, None)  # size limit; runs made before the limit all timed out
                continue
            if rec is None:
                status[t][iid] = ("n/a", None, None)
                continue
            ok_run = not rec["timeout"] and rec["returncode"] == 0
            v = (TOOLS[t][1](rec, top_of(i)) if t.startswith("scram") else TOOLS[t][1](rec)) if ok_run else None
            if rec["timeout"]:
                status[t][iid] = ("timeout", None, None)
            elif rec["returncode"] == -9 or (v is None and out_of_memory(rec)):
                status[t][iid] = ("killed", None, None)  # memory limit (6 GB per process): SIGKILL or failed allocation
            elif v is None and node_limit(rec):
                status[t][iid] = ("nodelimit", None, None)  # VibeFTA's own BDD node budget (--node-budget)
            elif v is None:
                status[t][iid] = ("error", None, None)
            else:
                status[t][iid] = ("ok?", rec["wall_s"], v)
                values[t] = v
        ref = refs.get(iid)
        # consensus when no independent reference: values of >= 2 non-fta tools that agree
        for t in tools:
            st, w, v = status[t][iid]
            if st != "ok?":
                continue
            tol = max(TOOLS[t][2], 0.5 * 10 ** (1 - ref[2]) if ref else 0)
            if TRACK == "curve":
                tol = max(tol, 1e-6)  # value at t = 1 (time grids accumulate rounding)
            if TRACK == "importance":
                status[t][iid] = ("ok", w, v)
                continue
            if ref:
                ok = abs(v - ref[0]) <= tol * max(abs(ref[0]), 1e-300)
                status[t][iid] = ("ok" if ok else "wrong", w, v)
            else:
                others = [values[o] for o in values if o != t]
                agree = [o for o in others if abs(o - v) <= max(5e-6, tol) * max(abs(v), 1e-300)]
                status[t][iid] = ("ok" if agree or not others else "disagree", w, v)
        rows.append(i)
    # summary
    title = {"cold": "cold exact probability", "curve": "unavailability curve, 1000 time points",
             "importance": "importance measures of all basic events"}[TRACK]
    lines = [f"# Benchmark `{args.name}` — {title}, 1 thread", "",
             f"Timeout {T} s, cpuset {meta['cpuset']}, memory {meta['memory']}. Wall-clock per process "
             "(container start-up excluded). Correctness checked against independent references "
             "(GPMC/Storm logs from the Coyan artifact, Aralia table) or cross-tool consensus.", ""]
    fams = sorted({i["family"] for i in instances})
    header = "| family | n | " + " | ".join(f"{label(t)} solved | {label(t)} median s" for t in tools) + " |"
    lines += [header, "|" + "---|" * (2 + 2 * len(tools))]
    for fam in fams + ["ALL"]:
        ids = [i["id"] for i in instances if fam == "ALL" or i["family"] == fam]
        cells = []
        for t in tools:
            st = [status[t][x] for x in ids]
            applicable = [s for s in st if s[0] != "n/a"]
            solved = [s for s in applicable if s[0] == "ok"]
            med = statistics.median([s[1] for s in solved]) if solved else float("nan")
            cells.append(f"{len(solved)}/{len(applicable)}" if applicable else "–")
            cells.append(f"{med:.3f}" if solved else "–")
        lines.append(f"| {fam} | {len(ids)} | " + " | ".join(cells) + " |")
    # outcomes (applicability, correctness) separately from timing
    lines += ["", "## Outcomes per tool (all runs)", "",
              "correct = answer agrees with the reference / consensus; skipped = known Storm failure (not run, "
              "counted as timeout); out of memory = exceeded the 6 GB memory limit (killed, or the tool reported a "
              "failed allocation); node limit = VibeFTA stopped at its BDD node budget (50M nodes); error = any "
              "other failure. PAR-2 (s) is given for comparison "
              "with the literature only (unsolved runs count 2 × timeout).", "",
              "| tool | engine | runs | correct | wrong | disagree | timeout | skipped | out of memory | node limit | error | correct / runs | PAR-2 (s) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in tools:
        st = [s for s in status[t].values() if s[0] != "n/a"]
        c = collections.Counter(s[0] for s in st)
        par2 = sum((s[1] if s[0] == "ok" else 2 * T) for s in st) / max(1, len(st))
        lines.append(f"| {label(t)} | {ENGINE.get(t, '?')} | {len(st)} | {c['ok']} | {c['wrong']} | {c['disagree']} | {c['timeout']} | {c['skipped']} | "
                     f"{c['killed']} | {c['nodelimit']} | {c['error']} | {c['ok']}/{len(st)} | {par2:.2f} s |")
    # scalability: correct/runs per size class and the largest tree solved
    sizes = {i["id"]: instance_size(i) for i in instances}
    if instance_size.__defaults__[0].get("_dirty"):
        c = {k: v for k, v in instance_size.__defaults__[0].items() if k != "_dirty"}
        os.makedirs(CONV, exist_ok=True)
        json.dump(c, open(os.path.join(CONV, "sizes.json"), "w"))
    present = [b for b in SIZE_BINS if any(sz[0] is not None and b[0] <= sz[0] <= b[1] for sz in sizes.values())]
    if present:
        lines += ["", "## Scalability (basic events per tree; correct / runs per size class)", "",
                  "| tool | " + " | ".join(f"{lo}–{hi if hi < 10 ** 9 else '∞'} BE" for lo, hi in present) +
                  " | largest solved (BE / gates) |", "|---|" + "---|" * (len(present) + 1)]
        for t in tools:
            cells = []
            for lo, hi in present:
                ids = [x for x, sz in sizes.items() if sz[0] is not None and lo <= sz[0] <= hi and status[t].get(x, ("n/a",))[0] != "n/a"]
                ok = sum(status[t][x][0] == "ok" for x in ids)
                cells.append(f"{ok}/{len(ids)}" if ids else "–")
            solved = [sizes[x] for x in status[t] if status[t][x][0] == "ok" and sizes.get(x, (None,))[0] is not None]
            big = max(solved) if solved else None
            lines.append(f"| {label(t)} | " + " | ".join(cells) + f" | {f'{big[0]} / {big[1]}' if big else '–'} |")
    # timing: correct runs only (tools' own timers; see phases())
    ph = {t: {x: phases(t, data[t][x], data[t]) for x in status[t] if status[t][x][0] == "ok" and x in data[t]}
          for t in tools}
    reps = max((p.get("n_reps") or 1) for t in tools for p in ph[t].values()) if any(ph.values()) else 1
    lines += ["", "## Timing of correct runs", "",
              f"Only runs with a correct answer. Times per tree are medians over {reps} repetition(s). compute = the "
              "analysis itself (each tool's own timers); wall = the whole process.", "",
              "| tool | correct runs | compute median (ms) | compute geo-mean (ms) | compute sum (s) | wall median (ms) | "
              "wall sum (s) | median CV of compute over repetitions |", "|---|---|---|---|---|---|---|---|"]
    for t in tools:
        P = [p for p in ph[t].values() if p.get("compute") is not None]
        if not P:
            lines.append(f"| {label(t)} | {len(ph[t])} | – | – | – | – | – | – |")
            continue
        cv = sorted(p["compute"] for p in P)
        geo = math.exp(statistics.mean(math.log(max(x, 1e-6)) for x in cv))
        w = sorted(p["wall"] for p in ph[t].values())
        cvs = [p["compute_cv"] for p in P if p.get("compute_cv") is not None]
        lines.append(f"| {label(t)} | {len(ph[t])} | {1e3 * cv[len(cv) // 2]:.2f} ms | {1e3 * geo:.2f} ms | {sum(cv):.3f} s | "
                     f"{1e3 * w[len(w) // 2]:.2f} ms | {sum(w):.3f} s | "
                     f"{(f'{statistics.median(cvs):.3f}' if cvs else '–')} |")
    # what the total consists of
    keys = ("wall",) + PHASES + ("unattributed", "compute")
    lines += ["", "## What the time consists of (correct runs; sum in s / median per tree in ms; '–' = not reported)", ""]
    lines += [f"- **{k}**: {PHASE_DOC[k]}" for k in PHASES]
    lines += ["- **unattributed**: wall time not covered by the reported phases",
              "- **compute** (= analysis): setup + preprocessing + compilation + evaluation; used for the tool comparison", "",
              "| tool | n | " + " | ".join(keys) + " |", "|---|---|" + "---|" * len(keys)]
    for t in tools:
        P = list(ph[t].values())
        if not P:
            continue
        cells = []
        for k in keys:
            v = sorted(p[k] for p in P if p.get(k) is not None)
            cells.append("–" if not v else f"{sum(v):.3f} s / {1e3 * v[len(v) // 2]:.2f} ms" +
                         ("" if len(v) == len(P) else f" (n={len(v)})"))
        lines.append(f"| {label(t)} | {len(P)} | " + " | ".join(cells) + " |")
    # pairwise computation-time ratios with bootstrap confidence intervals
    import random as _random
    lines += ["", "## Computation-time ratio tool / VibeFTA (trees both solved correctly, > 20 ms for either)", "",
              "Geometric mean of per-tree ratios with a 95 % bootstrap interval over trees (2000 resamples, seed 1). "
              "> 1: VibeFTA needs less computation time; < 1: the tool needs less.", "",
              "| tool | trees | ratio tool/VibeFTA | 95 % CI | trees VibeFTA faster | trees tool faster |", "|---|---|---|---|---|---|"]
    for t in tools:
        if t == "fta" or "fta" not in tools:
            continue
        com = [x for x in ph["fta"] if x in ph[t] and ph["fta"][x].get("compute") is not None
               and ph[t][x].get("compute") is not None and max(ph["fta"][x]["compute"], ph[t][x]["compute"]) > 0.02]
        if not com:
            continue
        lr = [math.log(max(ph[t][x]["compute"], 1e-6) / max(ph["fta"][x]["compute"], 1e-6)) for x in com]
        rng = _random.Random(1)
        boots = sorted(statistics.mean(rng.choice(lr) for _ in lr) for _ in range(2000))
        lo, hi = math.exp(boots[50]), math.exp(boots[1949])
        f = sum(v > 0 for v in lr)
        lines.append(f"| {label(t)} | {len(com)} | {math.exp(statistics.mean(lr)):.2f} | [{lo:.2f}, {hi:.2f}] | {f} | {len(com) - f} |")
    json.dump(ph, open(os.path.join(outdir, "phases.json"), "w"))
    # problems
    probs = [(t, x, s) for t in tools for x, s in status[t].items() if s[0] in ("wrong", "disagree", "error")]
    if probs:
        lines += ["", "## Wrong answers / errors", ""]
        for t, x, s in probs[:60]:
            ref = refs.get(x)
            lines.append(f"- {t} {x}: {s[0]} value={s[2]} ref={ref[0] if ref else '-'} ({ref[1] if ref else 'consensus'})")
    # per-instance table
    if any(s[0] == "skipped" for t in tools for s in status[t].values()):
        lines += ["", "Storm is not run on the 58 trees where it gives no answer in the Coyan authors' published "
                  "run (16 threads, 300 s, 32 GB) and in our cold run; they count as timeouts (S).",
                  "", f"DFTCalc is not run on trees with more than {DFTCALC_MAX_BE} basic events (it solved none above 51 "
                  "in the cold run); they count as not solved (S)."]
    lines += ["", "## Per instance (wall s; T = timeout, S = skipped (known Storm failure, DFTCalc size limit), K = out of memory, N = node limit, E = error, W = wrong)", "",
              "| instance | ref | " + " | ".join(label(t) for t in tools) + " |", "|---|---|" + "---|" * len(tools)]
    for i in instances:
        cells = []
        for t in tools:
            s = status[t][i["id"]]
            cells.append({"ok": f"{s[1]:.3f}" if s[1] is not None else "", "timeout": "T", "skipped": "S", "killed": "K", "nodelimit": "N", "error": "E", "n/a": "–",
                          "wrong": "W", "disagree": "D"}.get(s[0], "?"))
        ref = refs.get(i["id"])
        lines.append(f"| {i['id']} | {ref[1] if ref else ''} | " + " | ".join(cells) + " |")
    text = "\n".join(lines) + "\n"
    open(os.path.join(outdir, "report.md"), "w").write(text)
    json.dump({t: status[t] for t in tools}, open(os.path.join(outdir, "status.json"), "w"))
    print("\n".join(lines[: 30 + len(fams)]))
    cactus(outdir, tools, status, T)


def cactus(outdir, tools, status, T):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for t in tools:
        times = sorted(s[1] for s in status[t].values() if s[0] == "ok")
        ax.plot(range(1, len(times) + 1), times, marker=".", label=t)
    ax.set_yscale("log")
    ax.set_xlabel("instances solved")
    ax.set_ylabel("wall time per instance [s]")
    ax.set_title(f"Cactus plot (timeout {T} s, 1 thread)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(outdir, "cactus.png"), dpi=130)


def validate(args):
    """vibefta validate on every input of a corpus (the file the tools read, the original if it differs, and the
    Galileo version), one process at a time on the pinned core. Prints the failures with their messages."""
    instances = corpus(args.corpus)
    if args.families:
        fams = set(args.families.split(","))
        instances = [i for i in instances if i["family"] in fams]
    prepare(instances)
    outdir = os.path.join(RESULTS, args.name)
    os.makedirs(os.path.join(outdir, "raw"), exist_ok=True)
    jobs = []
    for i in instances:
        for kind in ("xml", "src", "dft"):
            p = i.get(kind)
            if p and not p.endswith(".gz") and (kind != "src" or p != i.get("xml")):
                jobs.append({"id": f"{i['id']}#{kind}", "cmd": ["/work/build/release/vibefta", "validate", f"/work/{p}"],
                             "cwd": "/tmp", "timeout": args.timeout, "mem_mb": args.mem_mb})
    jobfile = os.path.join(outdir, "raw", "validate.jobs.json")
    out = os.path.join(outdir, "raw", "validate.jsonl")
    json.dump(jobs, open(jobfile, "w"))
    json.dump(instances, open(os.path.join(outdir, "instances.json"), "w"), indent=1)
    if os.path.exists(out) and not args.resume:
        os.remove(out)
    subprocess.run(["docker", "run", "--rm", f"--cpuset-cpus={args.cpuset}", f"--memory={args.memory}", *mounts(),
                    "fta-dev", "python3", "/work/bench/runner.py", f"/work/{rel(jobfile)}", f"/work/{rel(out)}"],
                   check=True)
    recs = [json.loads(l) for l in open(out)]
    bad = [r for r in recs if r["returncode"] != 0 or r["timeout"]]
    lines = [f"# vibefta validate, corpus {args.corpus}", "", f"{len(recs) - len(bad)}/{len(recs)} files valid "
             "(#xml = file the tools read, #src = original when it differs, #dft = Galileo version)", ""]
    for r in bad:
        msg = (r["stderr"].strip().splitlines() or [r["stdout"].strip()])[0][:300]
        lines.append(f"- INVALID {r['id']}: {'timeout' if r['timeout'] else msg}")
    for i in instances:
        if "no_dft" in i:
            lines.append(f"- no Galileo version {i['id']}: {i['no_dft']}")
    open(os.path.join(outdir, "validate.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report", "validate"])
    ap.add_argument("--corpus", default="core", choices=CORPORA)
    ap.add_argument("--name", default="first")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--tools", default="fta,scram,storm,coyan")
    ap.add_argument("--families", default="")
    ap.add_argument("--track", default="cold", choices=["cold", "curve", "importance"])
    ap.add_argument("--note", default="", help="reason for rerunning tools into an existing run")
    ap.add_argument("--resume", action="store_true", help="continue an interrupted run (skip finished jobs)")
    ap.add_argument("--reps", type=int, default=1, help="repetitions per job (median reported), run in rounds")
    ap.add_argument("--rerun-killed", action="store_true", help="rerun jobs killed by the system (not timeouts)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--cpuset", default="2")
    ap.add_argument("--memory", default="7g")
    ap.add_argument("--mem-mb", type=int, default=6000)
    args = ap.parse_args()
    if args.cmd == "run":
        run(args)
    elif args.cmd == "validate":
        validate(args)
    else:
        report(args)


if __name__ == "__main__":
    main()
