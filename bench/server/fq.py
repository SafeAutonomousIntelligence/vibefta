#!/usr/bin/env python3
"""Work-queue runner of the final benchmark on the server (research/final_run_plan.md, research/final_run_launch.md).
Host side, Python 3.8, stdlib only; run in ~/fta.

usage:
  fq.py run PART OUT [--reps 3] [--timeout 60] [--mem 6g] [--cpus "1 2 3 4 9 10 11 12"] [--seed 20261125]
                     [--dry N] [--trees ID,ID] [--trees-file F] [--corpora core,...] [--configs F]
                     [--act-lists F] [--name-prefix final-] [--warmup-ref 3.64]
  fq.py status OUT              progress: records per configuration, repetition and status; ETA
  fq.py manifest OUT            (re)write OUT/manifest.json from the files in OUT
  fq.py act-lists OUT.json [--ref bench/results/final-srv/a/V2.jsonl] [--sample 30]
                                per-switch tree lists of the ablation (part b: run b ... --act-lists OUT.json)
  fq.py xfta-gen                write the XFTA model + script of every tree (bench/converted/xfta/prob; not timed)
PART: a (VibeFTA versions), b (ablation), c (competitors); configurations bench/server/configs/final-PART.json
(or --configs). The rerun (research/rerun_plan.md, bench/server/rerun.sh) uses PART main and check with its own
configuration files, the extra tree lists rerun-ccfx and rerun-fresh (bench/samples/<name>.tsv; --corpora) and
--name-prefix rerun-.

Rerun additions (2026-12-02; the final run's behaviour is unchanged): a configuration may have "reps": [1, ...]
(it runs only in those repetitions; scram-size) and "exclude_prefix": "ccfx-" (no job on trees whose id starts
with it); tool "scram-size" = SCRAM with --verbosity 7 (BDD sizes from its log: "# of BDD vertices created",
"# of ITE in BDD"; not a timed configuration); act lists made with --corpora record their tree universe, and
trees outside it (the fresh trees) run every switch in every repetition. A competitor configuration may have
"extra_args" (appended to the tool command; rerun check part: Storm --sylvan:maxmem 28672, non-default).

How a part runs:
- Trees: the five corpora of the Phase 1 final runs (bench/samples/final-<corpus>.tsv, with the Phase 1 instance
  records final-<corpus>.instances.json for the competitors' inputs, as in bench/bench.py).
- Jobs: one per (configuration, tree, repetition). A unit = all configurations of one tree in one repetition, run
  back to back in the same slot, the first configuration rotating from unit to unit. Repetition r is the list of
  all trees in the order random.Random(seed + r); the queue holds repetition 1, then 2, then 3 (a slot takes the
  next unit whose tree is not running in another slot).
- Slots: one per CPU in --cpus (one physical core each, SMT siblings idle). Every slot has its own worker
  containers (one per image, started once, `sleep infinity`), pinned with --cpuset-cpus, --memory = --memory-swap,
  our uid, --rm, no network, /work read-only. Jobs run in them with `docker exec ... run1.py` (one at a time per
  slot; bench/server/run1.py times the process as bench/runner.py did in Phase 1, SIGKILL at the limit).
- Load: at the start every slot runs a warm-up (wang/ft28, V2 default; OUT/warmup.jsonl; calibration median at
  8 jobs 3.64 s); when the queue is empty, idle slots run the same tree as an unrecorded filler (OUT/filler.jsonl,
  times only) until the last recorded job has ended, so every recorded job runs under 8-job load.
  bench/server/loadlog.sh: snapshot before (OUT/load-before-<k>.txt), one line per 30 s (OUT/load.tsv).
  Pause: if a foreign process (> 20 % CPU) is in every load sample of 10 min, no new unit starts until 2 min
  without one (OUT/pauses.tsv); records made under foreign load are found later from load.tsv (plan section 5).
- Output: OUT/<config>.jsonl, one record per job (status solved|timeout|memory|error, probability, compute time
  from the tool's own clocks, wall, CPU, peak RSS, CPUs of the job, start time, VibeFTA counters);
  OUT/raw/<config>.jsonl.gz the tool output (truncated tails); OUT/jobs.json the job list; OUT/fq.log progress;
  OUT/manifest.json (written at start and end, copy in bench/server/results/manifests/).
- Resumable: run the same command again; jobs with a record are skipped, an interrupted job is run again.
"""
import argparse
import collections
import datetime
import gzip
import hashlib
import json
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import bench  # noqa: E402  (Phase 1 tool adapters, parsers and phase clocks)

bench.TRACK = "cold"
CORPORA = ["core", "wang200", "ncsu", "openpra", "robotics"]
V2_BIN = "/work/bench/p2/bin/fta-f927f98-x86"
FILLER_TREE = "benchmarks/external/wang-fault-tree-statistic/converted/openpsa/ft28.xml"
WARMUP_REF_S = 3.64  # calibration median of wang/ft28 at 8 jobs (bench/server/results/calib-tables.md)
XFTA_DIR = "bench/converted/xfta/prob"
TOOL_VERSIONS = {
    "vibefta": "see binary commit", "scram": "SCRAM 0.16.2-3 (Debian)", "scram-cpp": "SCRAM-CPP b7eaeb3",
    "praxis": "PRAXIS b7eaeb3 (Rust 1.93.0, Cargo.lock of the Mac build)", "praxis-best": "PRAXIS b7eaeb3",
    "storm-t": "Storm 2.0.0 (storm-timed twin of storm-dft, bench/storm_timed)",
    "coyan": "Coyan 089c79b + GPMC e747b54", "coyan-d4": "Coyan 089c79b + d4v2 15eff31",
    "coyan-n": "Coyan 089c79b + GPMC e747b54, --negate-or",
    "coyan-sstd": "Coyan 089c79b (its SharpSAT-TD driver) + SharpSAT-TD 0c234c1 (FlowCutter bundled)",
    "xfta": "XFTA 2.0.2", "scram-size": "SCRAM 0.16.2-3 (Debian), --verbosity 7 (BDD sizes; not timed)",
}
STARTUP = {  # empty invocations per image (bench/bench.py STARTUP_CMD): process start, loading, runtime init
    "scram": ("fta-bench-scram", ["scram", "--version"]),
    "scram-cpp": ("fta-bench-scram-cpp", ["scram-cli", "--version"]),
    "praxis": ("fta-bench-praxis", ["praxis-cli", "--help"]),
    "storm-t": ("fta-bench-storm-timed", ["storm-timed", "--version"]),
    "coyan": ("fta-bench-coyan", ["/opt/coyan/target/release/coyan-cli", "--help"]),
    "coyan-d4": ("fta-bench-coyan-d4", ["/opt/coyan/target/release/coyan-cli", "--help"]),
    "coyan-n": ("fta-bench-coyan", ["/opt/coyan/target/release/coyan-cli", "--help"]),
    "coyan-sstd": ("fta-bench-coyan-sstd", ["/opt/sharpsat-td/coyan-sstd-run", "--help"]),
    "xfta": ("fta-bench-xfta", ["sh", "-c", "echo | /opt/xfta/2.0.2/xftar"]),
}
STATUS = ("solved", "timeout", "memory", "error")


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha_file(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None


# ------------------------------------------------------------------ trees and jobs
def list_file(c):
    """Tree list of a corpus: the final run's bench/samples/final-<c>.tsv, or bench/samples/<c>.tsv for the
    rerun's extra sets (rerun-ccfx, rerun-fresh)."""
    return "bench/samples/%s.tsv" % c if c.startswith("rerun-") else "bench/samples/final-%s.tsv" % c


def load_trees(corpora):
    trees = []
    for c in corpora:
        rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, list_file(c)))
                if l.strip() and not l.startswith("#")]
        head = rows[0]
        inst = {i["id"]: i for i in json.load(open(os.path.join(ROOT, list_file(c)[:-4] + ".instances.json")))}
        for r in rows[1:]:
            d = dict(zip(head, r))
            trees.append({"id": d["id"], "corpus": c, "path": d["path"], "inst": inst[d["id"]],
                          "baseline_ms": float(d["baseline_ms"]) if d["baseline_ms"] else None})
    ids = [t["id"] for t in trees]
    assert len(ids) == len(set(ids)), "tree ids not unique"
    return trees


def xfta_spec(t, version):
    xml = t["inst"].get("xml") or t["inst"].get("xml_conv")
    if not xml:
        return None
    d = "%s/%s" % (XFTA_DIR, t["id"].replace("/", "__"))
    if not os.path.exists(os.path.join(ROOT, d, "run.xfta")):
        return None  # make_script.py could not translate the model (recorded by xfta-gen)
    # model and script are made beforehand (not timed); the job directory gets a link to the model and the
    # script with `set option verbose true` first (XFTA then prints its own running time per command)
    sh = ("ln -s /work/{d}/model.xml model.xml && (echo 'set option verbose true;'; cat /work/{d}/run.xfta) > run.xfta"
          " && exec /opt/xfta/{v}/xftar run.xfta").format(d=d, v=version)
    return {"image": "fta-bench-xfta", "cmd": ["sh", "-c", sh], "out_file": "result.tsv"}


def job_spec(cfg, t, timeout):
    tool = cfg["tool"]
    if tool == "vibefta":
        return {"image": cfg["image"], "cmd": [cfg["bin"], "analyze", "/work/" + t["path"], "--mission", "1"] +
                cfg.get("args", []), "env": cfg.get("env", {})}
    if tool == "xfta":
        return xfta_spec(t, cfg.get("version", "2.0.2"))
    if tool == "scram-size":  # SCRAM with its debug log (BDD sizes); not timed
        s = job_spec(dict(cfg, tool="scram"), t, timeout)
        if s is not None:
            assert s["cmd"][1:3] == ["--verbosity", "4"], s["cmd"]
            s["cmd"] = s["cmd"][:2] + ["7"] + s["cmd"][3:]
        return s
    i = dict(t["inst"])
    spec = bench.TOOLS[tool][0](i, timeout)
    if spec is None:
        return None
    spec = bench.instrument(tool, spec, i)
    out = {"image": spec["image"], "cmd": spec["cmd"] + list(cfg.get("extra_args", [])), "env": {}}
    if "out_file" in spec:
        out["out_file"] = spec["out_file"]
    if tool.startswith("scram"):
        out["top"] = bench.top_of(i)
    for p in (i.get("xml") or i.get("xml_conv"), i.get("dft")):
        if p and p in " ".join(spec["cmd"]) and not os.path.exists(os.path.join(ROOT, p)):
            raise SystemExit("missing input %s" % p)
    return out


def make_act_lists(ref_file, configs_file, out, seed, sample, corpora=CORPORA):
    """Per-switch tree lists of the ablation (user decision 7, 2026-11-25), from V2's deterministic counters in
    a recorded V2 run (part a: bench/results/final-srv/a/V2.jsonl, all repetitions). A configuration with
    "acts_if": {"stat": NAME, "gt": X} acts on a tree if some V2 record of the tree has stats[NAME] > X, or if
    no V2 record of the tree has counters (V2 without output: kept, conservative). With "acts_if":
    {"differs_from_reference": true} (P6: no counter of its own) the switch acts where its own records in the
    same counter pass (<dir of ref>/<name>.jsonl) have counters (the whole stats object) different from V2's,
    or where either has none (kept, conservative). Of the other trees
    ("excluded"), `sample` per switch (random.Random(seed + k), k = position of the configuration in the file)
    form the verification sample: one pass (repetition 1) of the switch, to check that probability (bit for
    bit) and counters equal V2's. Configurations without acts_if run on every tree."""
    configs = json.load(open(os.path.join(ROOT, configs_file)))
    ref = collections.defaultdict(list)
    for l in open(ref_file):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        ref[r["tree"]].append(r.get("stats"))
    ids = [t["id"] for t in load_trees(corpora)]
    acts, verify, excluded = {}, {}, {}
    for k, c in enumerate(configs):
        cond = c.get("acts_if")
        if not cond:
            continue
        yes, no = [], []
        own = collections.defaultdict(list)
        if "differs_from_reference" in cond:  # the switch's own records next to the reference file
            for l in open(os.path.join(os.path.dirname(ref_file), c["name"] + ".jsonl")):
                try:
                    r = json.loads(l)
                except ValueError:
                    continue
                own[r["tree"]].append(r.get("stats"))
        for tid in ids:
            st = [x for x in ref.get(tid, []) if x]
            if "differs_from_reference" in cond:
                mine = [x for x in own.get(tid, []) if x]
                on = not st or not mine or any(x != y for x in st for y in mine)
            else:
                on = not st or any((x.get(cond["stat"]) or 0) > cond.get("gt", 0) for x in st)
            (yes if on else no).append(tid)
        acts[c["name"]] = yes
        excluded[c["name"]] = len(no)
        verify[c["name"]] = sorted(random.Random(seed + k).sample(no, min(sample, len(no))))
    res = {"rule": make_act_lists.__doc__.strip(), "reference_file": ref_file, "reference_sha256": sha_file(ref_file),
           "reference_records": sum(len(v) for v in ref.values()), "configs_file": configs_file,
           "conditions": {c["name"]: c.get("acts_if") for c in configs}, "seed": seed, "sample_per_switch": sample,
           "trees_total": len(ids), "corpora": list(corpora), "universe": ids, "acts": acts, "excluded_count": excluded, "verify": verify, "created": now()}
    json.dump(res, open(out, "w"), indent=1)
    for n in acts:
        print("%-8s acts on %4d trees, excluded %4d, verification sample %d" % (n, len(acts[n]), excluded[n],
                                                                              len(verify[n])))


def apply_act_lists(path, configs, specs):
    """Jobs of part (b) per the committed lists: a switch with acts_if runs (all repetitions) on its acting trees
    and in repetition 1 only on its verification trees; the reference (V2) runs wherever another configuration
    runs in that unit (build_jobs)."""
    L = json.load(open(path))
    universe = set(L["universe"]) if "universe" in L else None  # trees outside it: every switch, every rep
    rep1_only = {}
    for c in configs:
        n = c["name"]
        if n not in L["acts"]:
            continue
        keep, ver = set(L["acts"][n]), set(L["verify"][n])
        rep1_only[n] = sorted(ver - keep)
        for tid in specs:
            if universe is not None and tid not in universe:
                continue
            if tid not in keep and tid not in ver:
                specs[tid][n] = None
    return {"lists_file": path, "lists_sha256": sha_file(path), "rep1_only": rep1_only}


def build_jobs(a, configs):
    trees = load_trees(a.corpora.split(","))
    if a.trees_file:
        want = {l.strip() for l in open(os.path.join(ROOT, a.trees_file)) if l.strip() and not l.startswith("#")}
        missing = want - {t["id"] for t in trees}
        if missing:
            raise SystemExit("--trees-file: %d ids not in the lists, e.g. %s" % (len(missing), sorted(missing)[:3]))
        trees = [t for t in trees if t["id"] in want]
    if a.trees:
        want = a.trees.split(",")
        trees = [t for t in trees if t["id"] in want] if not a.dry else trees
    if a.dry:  # a few trees per corpus, spread over the Phase 1 VibeFTA times (unsolved last), plus --trees
        pick = []
        for c in a.corpora.split(","):
            ts = sorted([t for t in trees if t["corpus"] == c], key=lambda t: t["baseline_ms"] or 1e12)
            n = len(ts)
            if n == 0:
                continue
            pick += [ts[min(n - 1, int(round((k + 1) * (n - 1) / (a.dry + 1))))] for k in range(a.dry)]
        extra = a.trees.split(",") if a.trees else []
        trees = [t for t in trees if t in pick or t["id"] in extra]
    specs = {t["id"]: {c["name"]: (None if c.get("exclude_prefix") and t["id"].startswith(c["exclude_prefix"])
                                   else job_spec(c, t, a.timeout)) for c in configs} for t in trees}
    only = {c["name"]: set(c["reps"]) for c in configs if c.get("reps")}
    rule = apply_act_lists(a.act_lists, configs, specs) if a.act_lists else None
    r1 = {n: set(v) for n, v in (rule or {}).get("rep1_only", {}).items()}
    refs = [c["name"] for c in configs if c.get("reference")]
    units = []
    names = [c["name"] for c in configs]
    for r in range(1, a.reps + 1):
        order = [t["id"] for t in trees]
        random.Random(a.seed + r).shuffle(order)
        for pos, tid in enumerate(order):
            k = (pos + r) % len(names)
            rot = names[k:] + names[:k]
            order = [n for n in rot if specs[tid][n] is not None and not (r > 1 and tid in r1.get(n, ()))
                     and (n not in only or r in only[n])]
            if rule and all(n in refs for n in order):  # the reference runs only next to a switch
                order = []
            if order:
                units.append({"rep": r, "pos": pos, "tree": tid, "order": order})
    return {"part": a.part, "configs_file": a.configs, "configs": configs, "reps": a.reps, "seed": a.seed,
            "timeout": a.timeout, "mem": a.mem, "cpus": a.cpus, "dry": a.dry, "adaptive": a.adaptive,
            "corpora": a.corpora, "trees_file": a.trees_file, "name_prefix": a.name_prefix,
            "warmup_ref_s": a.warmup_ref,
            "solved_need": 2, "act_rule": rule, "note": os.environ.get("FQ_NOTE", ""),
            "trees": [{"id": t["id"], "corpus": t["corpus"], "path": t["path"]} for t in trees],
            "specs": specs, "units": units, "created": now()}


# ------------------------------------------------------------------ classification
def classify(cfg, spec, raw):
    """Summary record of one run: status, probability, compute time from the tool's own clocks (bench.py)."""
    tool = cfg["tool"]
    s = {"wall_s": raw["wall_s"], "cpu_s": raw["cpu_s"], "maxrss_kb": raw["maxrss_kb"], "rc": raw["returncode"],
         "timeout": raw["timeout"], "cpus_allowed": raw.get("cpus_allowed"), "mem_limit": raw.get("mem_limit"),
         "memsw_limit": raw.get("memsw_limit")}
    oom = (raw.get("oom_kills_after") or 0) > (raw.get("oom_kills_before") or 0)
    s["oom_kill"] = oom
    ok_run = not raw["timeout"] and raw["returncode"] == 0
    v, compute = None, None
    if tool == "vibefta":
        out = raw.get("stdout_head", "") + raw["stdout"] if raw.get("stdout_head") else raw["stdout"]
        m = re.search(r'"probability": \{"value": ([\d.eE+-]+)', out)
        v = float(m.group(1)) if m and ok_run else None
        try:
            d = json.loads(raw["stdout"])
            s["t"] = {x: y for x, y in d["timingMs"].items() if isinstance(y, (int, float))}
            s["stats"] = d.get("stats")
            if s["t"].get("analysis") is not None:
                compute = s["t"]["analysis"] / 1e3
        except Exception:
            pass
    elif tool == "xfta":
        v = bench.parse_xfta(raw) if ok_run else None
        rt = [float(x) for x in re.findall(r"running-time\t([\d.eE+-]+)", raw["stdout"])]
        compute = sum(rt) if rt else None
        s["xfta_running_times"] = re.findall(r"^(.*)\trunning-time\t([\d.eE+-]+)", raw["stdout"], re.M)
    else:
        bt = "scram" if tool == "scram-size" else tool
        if ok_run:
            v = bench.TOOLS[bt][1](raw, spec.get("top")) if bt.startswith("scram") else bench.TOOLS[bt][1](raw)
        if tool == "scram-size":
            log = (raw.get("stderr") or "") + (raw.get("stdout") or "")
            for key, pat in (("bdd_vertices_created", r"# of BDD vertices created: (\d+)"),
                             ("bdd_ite", r"# of ITE in BDD: (\d+)"),
                             ("bdd_unique_table", r"# of entries in unique table: (\d+)")):
                m = re.findall(pat, log)
                s[key] = int(m[0]) if m else None
        try:
            ph = bench.phases_one(bt, dict(raw, id="x"), {})
            s["phases"] = {k: x for k, x in ph.items() if x is not None}
            compute = ph.get("compute")
        except Exception as e:
            s["phases_error"] = repr(e)[:200]
    if raw["timeout"]:
        st, why = "timeout", None
    elif raw["returncode"] == -9 or oom:
        st, why = "memory", "SIGKILL by the cgroup memory limit" if oom else "SIGKILL (rc -9)"
    elif v is None and bench.out_of_memory(raw):
        st, why = "memory", "allocation failure reported by the tool"
    elif v is None:
        st = "error"
        if bench.node_limit(raw):
            why = "node budget (VibeFTA's own limit)"
        else:
            why = (raw.get("stderr") or "")[-300:] + (raw.get("stdout") or "")[-200:]
    else:
        st, why = "solved", None
    s.update(status=st, reason=why, prob=v, compute_s=compute if st == "solved" else None,
             compute_s_any=compute)
    return s


def trim_raw(raw):
    r = {k: v for k, v in raw.items() if k not in ("stdout", "stderr", "stdout_head", "out_file_text", "out_file_head")}
    r["stdout"] = raw.get("stdout", "")[-100000:]
    r["stderr"] = raw.get("stderr", "")[-100000:]
    if raw.get("stdout_head"):
        r["stdout_head"] = raw["stdout_head"][:20000]
    if raw.get("out_file_text"):
        r["out_file_text"] = raw["out_file_text"][-100000:]
    if raw.get("out_file_head"):
        r["out_file_head"] = raw["out_file_head"][:20000]
    return r


# ------------------------------------------------------------------ runner
class Runner:
    def __init__(self, a, J, out):
        self.a, self.J, self.out = a, J, out
        self.tag = os.path.basename(os.path.normpath(out))
        self.cfg = {c["name"]: c for c in J["configs"]}
        self.cpus = [int(c) for c in J["cpus"].split()]
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.paused = False
        self.uid = "%d:%d" % (os.getuid(), os.getgid())
        self.done = {n: set() for n in self.cfg}
        self.stat = {}  # (config, tree, rep) -> status
        for n in self.cfg:
            p = os.path.join(out, n + ".jsonl")
            if os.path.exists(p):
                for l in open(p):
                    if l.strip():
                        try:
                            r = json.loads(l)
                        except ValueError:
                            continue  # a line cut by an interruption: the job runs again
                        self.done[n].add((r["tree"], r["rep"]))
                        self.stat[(n, r["tree"], r["rep"])] = r["status"]
        p = os.path.join(out, "adaptive-skipped.jsonl")
        if os.path.exists(p):
            for l in open(p):
                try:
                    r = json.loads(l)
                except ValueError:
                    continue
                self.done[r["config"]].add((r["tree"], r["rep"]))
        self.pending = [u for u in J["units"] if any((u["tree"], u["rep"]) not in self.done[n] for n in u["order"])]
        self.active = {}  # slot -> tree
        self.real_running = 0
        self.inv = 1 + sum(1 for l in open(os.path.join(out, "invocations.jsonl"))) \
            if os.path.exists(os.path.join(out, "invocations.jsonl")) else 1
        self.containers = {}
        self.n_done = 0
        self.t_begin = time.time()

    def log(self, msg):
        with self.lock:
            with open(os.path.join(self.out, "fq.log"), "a") as f:
                f.write("%s %s\n" % (now(), msg))

    # containers ------------------------------------------------------------
    def cname(self, slot, image):
        return "fq-%s-s%d-%s" % (self.tag, slot, image)

    def start_container(self, slot, image):
        n = self.cname(slot, image)
        subprocess.run(["docker", "kill", n], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):  # --rm: wait until the old one is gone
            if subprocess.run(["docker", "inspect", n], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                break
            time.sleep(1)
        cmd = ["docker", "run", "-d", "--rm", "--name", n, "--network", "none", "--user", self.uid, "-e", "HOME=/tmp",
               "--cpuset-cpus", str(self.cpus[slot]), "--memory", self.J["mem"], "--memory-swap", self.J["mem"],
               "-v", ROOT + ":/work:ro", "-w", "/tmp", "--entrypoint", "sleep", image, "infinity"]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if p.returncode:
            raise RuntimeError("docker run %s: %s" % (n, p.stderr.strip()))
        self.containers[(slot, image)] = n
        return n

    def container(self, slot, image):
        n = self.containers.get((slot, image))
        return n if n else self.start_container(slot, image)

    def exec_job(self, slot, image, job):
        """Runs one job in the slot's container; returns run1.py's record, or None (infrastructure failure)."""
        for attempt in (1, 2):
            n = self.container(slot, image)
            try:
                p = subprocess.run(["docker", "exec", "-i", n, "python3", "/work/bench/server/run1.py"],
                                   input=json.dumps(job), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   universal_newlines=True, timeout=job["timeout"] + 120, start_new_session=True)
                if p.returncode == 0:
                    return json.loads(p.stdout)
                err = "exec rc %d: %s" % (p.returncode, p.stderr.strip()[-300:])
            except subprocess.TimeoutExpired:
                err = "exec stalled > limit + 120 s"
            except ValueError as e:
                err = "bad record: %r" % e
            if self.stop.wait(2):  # a stop in progress (its signal may reach the exec client first)
                return None
            self.log("INFRA slot %d %s attempt %d: %s; container restarted" % (slot, image, attempt, err))
            with self.lock:
                with open(os.path.join(self.out, "infra.jsonl"), "a") as f:
                    f.write(json.dumps({"time": now(), "slot": slot, "image": image, "cmd": job["cmd"], "err": err}) + "\n")
            self.start_container(slot, image)
        return None

    def stop_containers(self):
        names = list(self.containers.values())
        if names:
            subprocess.run(["docker", "kill"] + names, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # extra (unrecorded) runs ------------------------------------------------
    def ft28(self, slot, kind):
        job = {"cmd": [V2_BIN, "analyze", "/work/" + FILLER_TREE, "--mission", "1"], "env": {},
               "timeout": self.J["timeout"]}
        raw = self.exec_job(slot, "fta-dev-next", job)
        if raw is None:
            return None
        try:
            c = json.loads(raw["stdout"])["timingMs"]["analysis"] / 1e3
        except Exception:
            c = None
        rec = {"kind": kind, "inv": self.inv, "slot": slot, "cpu": self.cpus[slot], "t_start": raw["t_start"],
               "start": datetime.datetime.fromtimestamp(raw["t_start"]).astimezone().isoformat(timespec="seconds"),
               "compute_s": c, "wall_s": raw["wall_s"], "rc": raw["returncode"], "cpus_allowed": raw.get("cpus_allowed")}
        with self.lock:
            with open(os.path.join(self.out, kind + ".jsonl"), "a") as f:
                f.write(json.dumps(rec) + "\n")
        return c

    def startup_runs(self, slot):
        tools = {self.cfg[n]["tool"] for n in self.cfg}
        for t, (image, cmd) in STARTUP.items():
            if t not in tools:
                continue
            for k in range(3):
                raw = self.exec_job(slot, image, {"cmd": cmd, "env": {}, "timeout": 30})
                if raw is None:
                    continue
                with self.lock:
                    with open(os.path.join(self.out, "startup.jsonl"), "a") as f:
                        f.write(json.dumps({"inv": self.inv, "tool": t, "slot": slot, "cpu": self.cpus[slot],
                                            "wall_s": raw["wall_s"], "rc": raw["returncode"],
                                            "out": (raw["stdout"] + raw["stderr"])[:300]}) + "\n")

    # one recorded job ------------------------------------------------------
    def run_job(self, slot, u, name):
        cfg = self.cfg[name]
        spec = self.J["specs"][u["tree"]][name]
        job = {"cmd": spec["cmd"], "env": spec.get("env", {}), "timeout": self.J["timeout"]}
        if spec.get("out_file"):
            job["out_file"] = spec["out_file"]
        raw = self.exec_job(slot, spec["image"], job)
        if raw is None:
            return None
        s = classify(cfg, spec, raw)
        tree = self.tree_of[u["tree"]]
        rec = {"config": name, "tool": cfg["tool"], "tree": u["tree"], "corpus": tree["corpus"], "rep": u["rep"],
               "pos": u["pos"], "slot": slot, "cpu": self.cpus[slot], "inv": self.inv, "t_start": raw["t_start"],
               "start": datetime.datetime.fromtimestamp(raw["t_start"]).astimezone().isoformat(timespec="seconds"),
               "t_end": raw["t_start"] + raw["wall_s"]}
        rec.update(s)
        r = trim_raw(raw)
        r.update(config=name, tree=u["tree"], rep=u["rep"])
        with self.lock:
            with open(os.path.join(self.out, name + ".jsonl"), "a") as f:
                f.write(json.dumps(rec) + "\n")
            with gzip.open(os.path.join(self.out, "raw", name + ".jsonl.gz"), "ab") as f:
                f.write((json.dumps(r) + "\n").encode())
            self.done[name].add((u["tree"], u["rep"]))
            self.stat[(name, u["tree"], u["rep"])] = rec["status"]
        return rec

    def adaptive_skip(self, u, name):
        """Rule "adaptive repetitions" (--adaptive): no job for a repetition whose result cannot change the
        outcome under solved = solved in >= solved_need of reps, i.e. when the repetitions before it already
        failed more than reps - solved_need times (3 reps: failed in reps 1 and 2 -> no rep 3). Missing earlier
        records (infrastructure failure) count as not failed. Skipped jobs: adaptive-skipped.jsonl."""
        if not self.J.get("adaptive"):
            return False
        prev = [self.stat.get((name, u["tree"], r)) for r in range(1, u["rep"])]
        failed = sum(1 for s in prev if s is not None and s != "solved")
        if failed <= self.J["reps"] - self.J["solved_need"]:
            return False
        with self.lock:
            with open(os.path.join(self.out, "adaptive-skipped.jsonl"), "a") as f:
                f.write(json.dumps({"config": name, "tree": u["tree"], "rep": u["rep"], "time": now(),
                                    "previous": prev}) + "\n")
            self.done[name].add((u["tree"], u["rep"]))
        return True

    # slot loop -------------------------------------------------------------
    def take(self, slot):
        with self.lock:
            if self.paused:
                return "wait"
            for k, u in enumerate(self.pending):
                if u["tree"] not in self.active.values():
                    del self.pending[k]
                    self.active[slot] = u["tree"]
                    self.real_running += 1
                    return u
            if self.pending or self.real_running:
                return "filler"
            return None

    def slot_loop(self, slot):
        try:
            c = self.ft28(slot, "warmup")
            ref = self.J.get("warmup_ref_s") or WARMUP_REF_S
            if c is not None and abs(c / ref - 1) > 0.05:
                self.log("WARN warm-up slot %d (CPU %d): ft28 %.3f s, calibration %.2f s +- 5 %%" %
                         (slot, self.cpus[slot], c, ref))
            if any(self.cfg[n]["tool"] != "vibefta" for n in self.cfg):
                self.startup_runs(slot)
            while not self.stop.is_set():
                u = self.take(slot)
                if u is None:
                    break
                if u == "wait":
                    time.sleep(10)
                    continue
                if u == "filler":
                    self.ft28(slot, "filler")
                    continue
                res = []
                try:
                    for name in u["order"]:
                        if self.stop.is_set():
                            break
                        if (u["tree"], u["rep"]) in self.done[name]:
                            continue
                        if self.adaptive_skip(u, name):
                            res.append("%s:skipped" % name)
                            continue
                        rec = self.run_job(slot, u, name)
                        res.append("%s:%s%s" % (name, rec["status"] if rec else "INFRA",
                                                ":%.2f" % rec["compute_s"] if rec and rec["compute_s"] is not None else ""))
                finally:
                    with self.lock:
                        self.active.pop(slot, None)
                        self.real_running -= 1
                        self.n_done += 1
                if not self.stop.is_set():
                    self.log("unit rep %d %s slot %d: %s" % (u["rep"], u["tree"], slot, " ".join(res)))
        except Exception as e:  # a slot must not die silently
            self.log("ERROR slot %d: %r" % (slot, e))
            raise

    def pause_monitor(self):
        """Pause rule of the plan (section 5) from the 30-s load log."""
        path = os.path.join(self.out, "load.tsv")
        while not self.stop.wait(30):
            try:
                rows = [l.rstrip("\n").split("\t") for l in open(path).readlines()[-20:]]
            except OSError:
                continue
            busy = [len(r) >= 5 and r[4].strip() != "" for r in rows]
            if not self.paused and len(busy) == 20 and all(busy):
                self.paused = True
                self.log("PAUSE: foreign load in every sample of the last 10 min: %s" % rows[-1][4])
                with open(os.path.join(self.out, "pauses.tsv"), "a") as f:
                    f.write("%s\tpause\t%s\n" % (now(), rows[-1][4]))
            elif self.paused and len(busy) >= 4 and not any(busy[-4:]):
                self.paused = False
                self.log("RESUME after pause (2 min without foreign load)")
                with open(os.path.join(self.out, "pauses.tsv"), "a") as f:
                    f.write("%s\tresume\t\n" % now())

    def run(self):
        out = self.out
        self.tree_of = {t["id"]: t for t in self.J["trees"]}
        os.makedirs(os.path.join(out, "raw"), exist_ok=True)
        start = now()
        with open(os.path.join(out, "load-before-%d.txt" % self.inv), "w") as f:
            subprocess.run(["bash", os.path.join(ROOT, "bench/server/loadlog.sh"), "snapshot"], stdout=f)
        ll = subprocess.Popen(["bash", os.path.join(ROOT, "bench/server/loadlog.sh"), "watch",
                               os.path.join(out, "load.tsv"), "30"], start_new_session=True)
        inv = {"inv": self.inv, "start": start, "pid": os.getpid(), "argv": sys.argv,
               "pending_units": len(self.pending), "host_cpus": sorted(os.sched_getaffinity(0))}
        write_manifest(out, self.J, running=inv)
        self.log("START invocation %d: %d of %d units pending, slots on CPUs %s, scheduler on CPUs %s" %
                 (self.inv, len(self.pending), len(self.J["units"]), self.cpus, inv["host_cpus"]))

        def handler(sig, frm):
            self.stop.set()
        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, handler)
        threads = [threading.Thread(target=self.slot_loop, args=(k,), daemon=True) for k in range(len(self.cpus))]
        mon = threading.Thread(target=self.pause_monitor, daemon=True)
        for t in threads:
            t.start()
        mon.start()
        while any(t.is_alive() for t in threads):
            for t in threads:
                t.join(timeout=1)
            if self.stop.is_set():
                break
        interrupted = self.stop.is_set()
        self.stop.set()
        self.stop_containers()
        try:
            os.killpg(ll.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        inv.update(end=now(), interrupted=interrupted, units_finished=self.n_done)
        with open(os.path.join(out, "invocations.jsonl"), "a") as f:
            f.write(json.dumps(inv) + "\n")
        write_manifest(out, self.J)
        self.log("END invocation %d (%s): %d units" % (self.inv, "interrupted" if interrupted else "finished",
                                                        self.n_done))
        left = sum(1 for u in self.J["units"] for n in u["order"] if (u["tree"], u["rep"]) not in self.done[n])
        return 0 if left == 0 and not interrupted else 2


# ------------------------------------------------------------------ manifest
def image_info(name):
    p = subprocess.run(["docker", "image", "inspect", name, "--format",
                        "{{.Id}} {{json .RepoDigests}} {{.Created}} {{.Architecture}}"],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    if p.returncode:
        return {"name": name}
    i, dig, created, arch = p.stdout.strip().split(" ", 3)
    return {"name": name, "id": i, "repo_digests": json.loads(dig), "created": created, "arch": arch}


def image_commits(name):
    """Tool commits recorded in the image at build time (/opt/*.commit; added 2026-12-14 for the Coyan variants)."""
    p = subprocess.run(["docker", "run", "--rm", "--network", "none", "--cpuset-cpus", "0", "--entrypoint", "sh", name,
                        "-c", "for f in /opt/*.commit; do [ -f \"$f\" ] && echo \"$(basename $f .commit) $(head -c 200 $f)\"; done"],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True, timeout=120)
    return dict(l.split(" ", 1) for l in p.stdout.splitlines() if " " in l)


def host_bin(p):
    return os.path.join(ROOT, p[len("/work/"):]) if p.startswith("/work/") else p


def write_manifest(out, J=None, running=None):
    J = J or json.load(open(os.path.join(out, "jobs.json")))
    tag = os.path.basename(os.path.normpath(out))
    invs = [json.loads(l) for l in open(os.path.join(out, "invocations.jsonl"))] \
        if os.path.exists(os.path.join(out, "invocations.jsonl")) else []
    if running:
        invs.append(dict(running, end=None, running=True))
    first = invs[0]["start"] if invs else now()
    vib = [c for c in J["configs"] if c["tool"] == "vibefta"]
    args = [sys.executable, os.path.join(ROOT, "bench/server/manifest.py"), os.path.join(out, "manifest.json"),
            "--name", J.get("name_prefix", "final-") + tag, "--kind", "final", "--cpus", J["cpus"], "--mem", J["mem"], "--memswap", J["mem"],
            "--timeout", str(J["timeout"]), "--image", "fta-dev-next", "--reps", str(J["reps"]),
            "--start", first[:19], "--loadbefore", os.path.join(out, "load-before-1.txt"),
            "--loadlog", os.path.join(out, "load.tsv"),
            "--budget", "every tool at its defaults (VibeFTA: full build 50M live BDD nodes, race budgets per policy); "
                        "Coyan --timeout-s %d (after our limit); no RLIMIT_AS (Phase 1 runner had 6000 MB)" % (J["timeout"] + 5),
            "--order", "work queue (bench/server/fq.py): repetition r = all trees in the order random.Random(seed + r), "
                       "seed %d; unit = all configurations of one tree back to back in one slot, first configuration "
                       "rotating ((position + r) mod k); repetitions 1, 2, 3 one after another in one queue; filler "
                       "runs (wang/ft28, unrecorded) on idle slots until the last recorded job ends" % J["seed"],
            "--note", "; ".join(x for x in ("dry run: not part of the results" if J.get("dry") or tag.startswith("dry")
                                            else "", J.get("note") or "") if x)]
    if vib:
        cf = os.path.join(out, "vibefta-configs.json")
        json.dump([{"name": c["name"], "bin": c["bin"], "env": c.get("env", {}), "args": c.get("args", [])} for c in vib],
                  open(cf, "w"))
        args += ["--configs", cf]
    subprocess.run(args, stdout=subprocess.DEVNULL)
    m = json.load(open(os.path.join(out, "manifest.json")))
    m["part"] = J["part"]
    m["status"] = "running" if running else ("finished" if invs and not invs[-1].get("interrupted") else "interrupted")
    m["parallelism"]["note"] = ("one slot per logical CPU listed (one physical core each, SMT siblings idle); per slot "
                                "one worker container per image, started once with --cpuset-cpus <CPU> --memory %s "
                                "--memory-swap %s --user <uid> --rm --network none, /work read-only; jobs by docker exec, "
                                "one at a time per slot; the scheduler runs on the host CPUs listed in run.invocations"
                                % (J["mem"], J["mem"]))
    m["parallelism"]["worker_container_command"] = ("docker run -d --rm --name fq-%s-s<slot>-<image> --network none "
                                                    "--user <uid>:<gid> -e HOME=/tmp --cpuset-cpus <CPU> --memory %s "
                                                    "--memory-swap %s -v ~/fta:/work:ro -w /tmp --entrypoint sleep "
                                                    "<image> infinity" % (tag, J["mem"], J["mem"]))
    images = sorted({s["image"] for t in J["specs"].values() for s in t.values() if s} | {"fta-dev-next"})
    m["images"] = [image_info(i) for i in images]
    for x in m["images"]:
        if x.get("id"):
            try:
                x["tool_commits"] = image_commits(x["name"])
            except Exception as e:
                x["tool_commits_error"] = repr(e)[:200]
    m.pop("image", None)
    confs = []
    for c in J["configs"]:
        ex = next((J["specs"][t["id"]][c["name"]] for t in J["trees"] if J["specs"][t["id"]][c["name"]]), None)
        d = {"name": c["name"], "tool": c["tool"], "what": c.get("what"), "version": TOOL_VERSIONS.get(c["tool"]),
             "image": ex["image"] if ex else None, "env": c.get("env", {}), "args": c.get("args", []),
             "example_command": ex["cmd"] if ex else None,
             "trees": sum(1 for t in J["trees"] if J["specs"][t["id"]][c["name"]]),
             "trees_not_applicable": sum(1 for t in J["trees"] if not J["specs"][t["id"]][c["name"]])}
        if c["tool"] == "vibefta":
            hp = host_bin(c["bin"])
            d["binary"] = {"path": c["bin"], "host_path": hp, "sha256": sha_file(hp),
                           "git_commit": (open(hp + ".commit").read().strip() if os.path.exists(hp + ".commit") else None)}
        confs.append(d)
    m["settings"]["configurations"] = confs
    m["settings"]["compute_time"] = ("tool's own clocks as in Phase 1 (bench/bench.py phases_one: VibeFTA "
                                     "timingMs.analysis; SCRAM/SCRAM-CPP setup+preprocessing+compilation+evaluation; "
                                     "PRAXIS sum of BDD builds; Storm-t setup+bdd_build+eval; Coyan duration); XFTA: "
                                     "sum of its verbose running times (build BDD + compute probability, 10 ms "
                                     "resolution; startup runs in startup.jsonl for wall - startup); wall per process "
                                     "(perf_counter in run1.py) recorded alongside")
    m["settings"]["status"] = ("solved = probability reported and exit code 0; timeout = SIGKILL at the limit; memory = "
                               "SIGKILL without timeout (cgroup OOM kill, also counted from memory.oom_control) or an "
                               "allocation failure reported by the tool; error = anything else (reason recorded)")
    trees = {}
    for c in sorted({t["corpus"] for t in J["trees"]}, key=lambda c: (c not in CORPORA, CORPORA.index(c) if c in CORPORA else 0, c)):
        f = list_file(c)
        fi = f[:-4] + ".instances.json"
        trees[c] = {"file": f, "sha256": sha_file(os.path.join(ROOT, f)), "instances_file": fi,
                    "instances_sha256": sha_file(os.path.join(ROOT, fi)),
                    "trees_in_run": sum(1 for t in J["trees"] if t["corpus"] == c)}
    m["trees"] = {"lists": trees, "total": len(J["trees"]), "trees_file": J.get("trees_file") and {
        "file": J["trees_file"], "sha256": sha_file(os.path.join(ROOT, J["trees_file"]))},
                  "tree_file_sha256_file": "trees.sha256 (sha256 of every input file used, in this directory)"}
    m["run"]["repetitions"] = J["reps"]
    m["run"]["seeds"] = {"shuffle": J["seed"], "per_repetition": "random.Random(seed + r)"}
    m["run"]["units"] = len(J["units"])
    m["run"]["jobs"] = sum(len(u["order"]) for u in J["units"])
    m["run"]["invocations"] = invs
    m["run"]["rules"] = {
        "solved": "solved in >= %d of %d repetitions; time = median of the solved ones (analysis)" % (
            J.get("solved_need", 2), J["reps"]),
        "adaptive_repetitions": bool(J.get("adaptive")) and
        "on: no job for a repetition after more than reps - %d failed ones (adaptive-skipped.jsonl)" % J.get("solved_need", 2),
        "ablation_tree_lists": J.get("act_rule") and {
            "file": J["act_rule"]["lists_file"], "sha256": J["act_rule"]["lists_sha256"],
            "verification_trees_repetition_1_only": {k: len(v) for k, v in J["act_rule"]["rep1_only"].items()},
            "jobs_per_configuration": {c["name"]: sum(1 for u in J["units"] if c["name"] in u["order"])
                                       for c in J["configs"]}}}
    p = os.path.join(out, "adaptive-skipped.jsonl")
    m["run"]["adaptive_skipped_jobs"] = sum(1 for _ in open(p)) if os.path.exists(p) else 0
    m["run"]["end"] = None if running else m["run"]["end"]
    counts = {}
    for c in J["configs"]:
        p = os.path.join(out, c["name"] + ".jsonl")
        cnt = collections.Counter()
        if os.path.exists(p):
            for l in open(p):
                try:
                    cnt[json.loads(l)["status"]] += 1
                except ValueError:
                    pass
        counts[c["name"]] = dict(cnt)
    m["records"] = counts
    for kind in ("warmup", "filler"):
        p = os.path.join(out, kind + ".jsonl")
        rs = [json.loads(l) for l in open(p)] if os.path.exists(p) else []
        cs = sorted(r["compute_s"] for r in rs if r.get("compute_s"))
        m["machine_load"][kind] = {"runs": len(rs), "ft28_compute_s_min_median_max":
                                   [cs[0], cs[len(cs) // 2], cs[-1]] if cs else None,
                                   "calibration_median_s": J.get("warmup_ref_s") or WARMUP_REF_S}
    for kind in ("pauses.tsv", "infra.jsonl"):
        p = os.path.join(out, kind)
        m["machine_load" if kind == "pauses.tsv" else "run"][kind.split(".")[0]] = \
            [l.rstrip("\n") for l in open(p)] if os.path.exists(p) else []
    json.dump(m, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    mdir = os.path.join(ROOT, "bench/server/results/manifests")
    os.makedirs(mdir, exist_ok=True)
    json.dump(m, open(os.path.join(mdir, "%s%s.manifest.json" % (J.get("name_prefix", "final-"), tag)), "w"), indent=1)


# ------------------------------------------------------------------ status
def status(out):
    J = json.load(open(os.path.join(out, "jobs.json")))
    total = collections.Counter()
    for u in J["units"]:
        for n in u["order"]:
            total[(n, u["rep"])] += 1
    recs = []
    for c in J["configs"]:
        p = os.path.join(out, c["name"] + ".jsonl")
        if os.path.exists(p):
            for l in open(p):
                try:
                    recs.append(json.loads(l))
                except ValueError:
                    pass
    skipped = []
    p = os.path.join(out, "adaptive-skipped.jsonl")
    if os.path.exists(p):
        skipped = [json.loads(l) for l in open(p) if l.strip()]
    print("%s: part %s, %d trees, %d reps, %d jobs, %d recorded, %d skipped (adaptive) (%.1f %% done)" % (
        out, J["part"], len(J["trees"]), J["reps"], sum(total.values()), len(recs), len(skipped),
        100.0 * (len(recs) + len(skipped)) / max(1, sum(total.values()))))
    print("%-12s %3s %6s %6s  %s" % ("config", "rep", "done", "of", "  ".join("%7s" % s for s in STATUS + ("skipped",))))
    by = collections.defaultdict(collections.Counter)
    for r in recs:
        by[(r["config"], r["rep"])][r["status"]] += 1
    for r in skipped:
        by[(r["config"], r["rep"])]["skipped"] += 1
    for c in J["configs"]:
        for rep in range(1, J["reps"] + 1):
            k = (c["name"], rep)
            if total[k]:
                cnt = by[k]
                print("%-12s %3d %6d %6d  %s" % (c["name"], rep, sum(cnt.values()), total[k],
                                                  "  ".join("%7d" % cnt[s] for s in STATUS + ("skipped",))))
    if recs:
        t1 = max(r["t_end"] for r in recs)
        recent = [r for r in recs if r["t_end"] > t1 - 3600]
        first = min(r["t_start"] for r in recs)
        span = min(3600.0, t1 - first)
        if span > 60 and recent:
            rate = len(recent) / span
            left = sum(total.values()) - len(recs) - len(skipped)
            print("rate (last hour) %.0f jobs/h; %d jobs left; ETA %s (rate-based, rough)" % (
                rate * 3600, left, datetime.datetime.fromtimestamp(t1 + left / rate).strftime("%F %H:%M")))
        print("last record %s; slots busy: %s" % (datetime.datetime.fromtimestamp(t1).strftime("%F %T"),
                                                  sorted({r["cpu"] for r in recent}) if recent else "-"))
        bad = [r for r in recs if r.get("cpus_allowed") and str(r["cpu"]) != r["cpus_allowed"]]
        print("records with CPUs other than their slot's: %d" % len(bad))
    for kind in ("warmup", "filler"):
        p = os.path.join(out, kind + ".jsonl")
        if os.path.exists(p):
            rs = [json.loads(l) for l in open(p)]
            cs = sorted(r["compute_s"] for r in rs if r.get("compute_s"))
            if cs:
                print("%s ft28: %d runs, compute %.3f / %.3f / %.3f s (min/median/max; calibration %.2f)" % (
                    kind, len(rs), cs[0], cs[len(cs) // 2], cs[-1], WARMUP_REF_S))
    for f in ("pauses.tsv", "infra.jsonl"):
        p = os.path.join(out, f)
        if os.path.exists(p):
            print("%s: %d lines" % (f, sum(1 for _ in open(p))))
    p = os.path.join(out, "load.tsv")
    if os.path.exists(p):
        rows = [l.rstrip("\n").split("\t") for l in open(p)]
        fb = [r for r in rows if len(r) >= 5 and r[4].strip()]
        print("load log: %d samples, last %s; samples with foreign busy processes: %d; users seen: %s" % (
            len(rows), "\t".join(rows[-1]) if rows else "-", len(fb),
            sorted({u for r in rows if len(r) > 2 for u in r[2].split(",") if u})))


# ------------------------------------------------------------------ XFTA inputs
def xfta_gen(corpora=CORPORA):
    """Translate every tree for XFTA once (bench/xfta/make_script.py, in a container; not timed)."""
    trees = load_trees(corpora)
    lines, n = [], 0
    for t in trees:
        xml = t["inst"].get("xml") or t["inst"].get("xml_conv")
        d = "%s/%s" % (XFTA_DIR, t["id"].replace("/", "__"))
        if not xml or os.path.exists(os.path.join(ROOT, d, "run.xfta")):
            continue
        n += 1
        lines.append("python3 -I bench/xfta/make_script.py gen /work/%s /work/%s --task prob --mission 1 >/dev/null "
                     "2>>/work/%s/_gen_errors.txt || echo '%s' >> /work/%s/_failed.txt" % (xml, d, XFTA_DIR, t["id"], XFTA_DIR))
    os.makedirs(os.path.join(ROOT, XFTA_DIR), exist_ok=True)
    script = os.path.join(ROOT, XFTA_DIR, "_gen.sh")
    open(script, "w").write("\n".join(lines) + "\n")
    print("generating %d XFTA inputs" % n)
    subprocess.run(["docker", "run", "--rm", "--user", "%d:%d" % (os.getuid(), os.getgid()), "--network", "none",
                    "--cpuset-cpus", "5,6,7", "-v", ROOT + ":/work:ro", "-v",
                    os.path.join(ROOT, XFTA_DIR) + ":/work/" + XFTA_DIR, "-w", "/work", "fta-dev-next",
                    "bash", "/work/%s/_gen.sh" % XFTA_DIR], check=True)
    f = os.path.join(ROOT, XFTA_DIR, "_failed.txt")
    print("failed: %s" % (open(f).read().split() if os.path.exists(f) else []))


def tree_hashes(out, J):
    p = os.path.join(out, "trees.sha256")
    if os.path.exists(p):
        return
    files = set()
    for t in J["trees"]:
        files.add(t["path"])
        for s in J["specs"][t["id"]].values():
            if s:
                for x in s["cmd"]:
                    for m in re.findall(r"/work/(\S+\.(?:xml|dft|xfta))", x):
                        files.add(m)
    with open(p, "w") as f:
        for x in sorted(files):
            f.write("%s  %s\n" % (sha_file(os.path.join(ROOT, x)), x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "status", "manifest", "xfta-gen", "act-lists"])
    ap.add_argument("part", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--configs")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--mem", default="6g")
    ap.add_argument("--cpus", default="1 2 3 4 9 10 11 12")
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument("--dry", type=int, default=0)
    ap.add_argument("--trees", default="")
    ap.add_argument("--trees-file", default="", help="only the tree ids listed in this file (one per line)")
    ap.add_argument("--name-prefix", default="final-", help="manifest name prefix (rerun: rerun-)")
    ap.add_argument("--warmup-ref", type=float, default=WARMUP_REF_S,
                    help="calibration median of the ft28 warm-up/filler at this parallelism (s)")
    ap.add_argument("--corpora", default=",".join(CORPORA))
    ap.add_argument("--adaptive", action="store_true",
                    help="no repetition whose result cannot change solved-in-2-of-3 (failed in reps 1 and 2 -> no rep 3)")
    ap.add_argument("--act-lists", default="", help="part b: per-switch tree lists (fq.py act-lists)")
    ap.add_argument("--ref", default="bench/results/final-srv/a/V2.jsonl", help="act-lists: V2 records")
    ap.add_argument("--sample", type=int, default=30, help="act-lists: verification trees per switch")
    a = ap.parse_args()
    if a.cmd == "xfta-gen":
        return xfta_gen(a.corpora.split(","))
    if a.cmd == "status":
        return status(a.part)
    if a.cmd == "manifest":
        return write_manifest(a.part)
    if a.cmd == "act-lists":  # fq.py act-lists OUT.json [--ref V2.jsonl] [--sample 30]; seed = --seed + 7000
        return make_act_lists(a.ref, a.configs or "bench/server/configs/final-b.json", a.part, a.seed + 7000,
                              a.sample, a.corpora.split(","))
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    a.configs = a.configs or "bench/server/configs/final-%s.json" % a.part
    configs = json.load(open(os.path.join(ROOT, a.configs)))
    jf = os.path.join(out, "jobs.json")
    if os.path.exists(jf):  # resume: the job list of the first invocation, settings must agree
        J = json.load(open(jf))
        for k in ("part", "reps", "timeout", "mem", "cpus", "seed", "adaptive", "corpora", "trees_file"):
            if J.get(k, False) != getattr(a, k):
                raise SystemExit("%s: %s differs from the first invocation (%r vs %r)" % (jf, k, J[k], getattr(a, k)))
        if (J.get("act_rule") or {}).get("lists_file", "") != a.act_lists:
            raise SystemExit("%s: --act-lists differs from the first invocation" % jf)
        if J["configs"] != configs:
            raise SystemExit("%s: configurations differ from the first invocation" % jf)
    else:
        J = build_jobs(a, configs)
        json.dump(J, open(jf, "w"))
    tree_hashes(out, J)
    sys.exit(Runner(a, J, out).run())


if __name__ == "__main__":
    main()
