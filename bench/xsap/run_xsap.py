#!/usr/bin/env python3
"""Run xSAP 1.5.0 (black box) on an Open-PSA MEF fault tree; print one JSON object (stdlib only).

Runs inside the fta-bench-xsap image, e.g. (repo mounted at /work):

  docker run --rm --cpuset-cpus 4-9 --memory 3g -v "$PWD":/work -w /work fta-bench-xsap \\
      python3 bench/xsap/run_xsap.py bench/converted/aralia__baobab1.xml --engine bdd

Steps
  1. bench/xsap/ft2smv.py: MEF -> model.smv + fms.xml in a scratch dir (timed as "convert_s";
     this is our preprocessing, not xSAP work).
  2. xSAP-linux64 -sa_compass -sa_compass_task fms.xml -source cmd.txt model.smv, where cmd.txt is
         set sa_print_probability_digits 17      (default prints only 3 significant digits)
         time                                    (xSAP's own CPU clock -> "t_start")
         <build commands of the engine>          read_model; flatten_hierarchy; encode_variables;
                                                 build_model  (+ go_bmc / go_msat for SAT engines)
         time                                    -> "build" phase
         <fault tree command> -t -Q -p -o <file> -x ft_ "TOP"
         time                                    -> "analysis" phase
         quit
     -t is required: without it xSAP computes no probability; -Q restricts the probability to the
     top event and skips FT ordering (documented speed-up); -o sends the cut-set listing to a file
     instead of stdout.
  3. Parse stdout:  "Probability = <float>"            -> probability
                    "Order Number Cumul" table           -> mcs_count (last Cumul), per-order counts
                    "elapse: X seconds, total: Y seconds" after each `time` -> phase CPU seconds
     and the `-o` file ("-- minimal cut sets" / "-- prime implicants" header) as a fallback.

Engines (documented xSAP shell commands, manual App. D.5/D.6; compute_ft.py names):
  bdd      go                     compute_fault_tree                    (monotonic, BDD)
  bmc      go_bmc                 compute_fault_tree_bmc_inc -k K       (SAT/BMC)
  bddbmc   go + go_bmc            compute_fault_tree_bmc_inc_bdd -k K
  msat     go_msat                compute_fault_tree_msat_bmc -k K      (SMT/BMC)
  ic3      go_bmc + go_msat       compute_fault_tree_param              (IC3 + parameter synthesis)
  bmc_ic3  go_bmc + go_msat       compute_fault_tree_param -k K
  pi       go                     compute_prime_implicants              (non-monotonic, BDD)
--engine auto (default): bdd for coherent trees, pi when a negation is reachable.
The combinational model needs one step, so BMC length K defaults to 1.
"""
import argparse
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ft2smv  # noqa: E402

XSAP = os.environ.get("XSAP_BIN", "/opt/xsap/xSAP/bin/xSAP-linux64")

ENGINES = {
    "bdd": (["go"], "compute_fault_tree", False, "static"),
    "bmc": (["go_bmc"], "compute_fault_tree_bmc_inc", True, "static"),
    "bddbmc": (["go", "go_bmc"], "compute_fault_tree_bmc_inc_bdd", True, "static"),
    "msat": (["go_msat"], "compute_fault_tree_msat_bmc", True, "static"),
    "ic3": (["go_bmc", "go_msat"], "compute_fault_tree_param", False, "dynamic"),
    "bmc_ic3": (["go_bmc", "go_msat"], "compute_fault_tree_param", True, "dynamic"),
    "pi": (["go"], "compute_prime_implicants", False, "static"),
}

RE_PROB = re.compile(r"^Probability\s*=\s*([-+0-9.eE]+|nan|inf)\s*$", re.M)
RE_TIME = re.compile(r"elapse:\s*(-?[0-9.]+) seconds, total:\s*(-?[0-9.]+) seconds")
RE_ORDER_ROW = re.compile(r"^\s+(\d+)\s+(\d+)\s+(\d+)\s*$")


def parse_output(text):
    """Parse xSAP stdout (and/or the -o listing). Returns dict with probability, MCS counts, times."""
    r = {}
    probs = RE_PROB.findall(text)
    if probs:
        r["probability"] = float(probs[-1])
    # last "Order Number Cumul" table
    idx = text.rfind("Order          Number           Cumul")
    if idx < 0:
        m = list(re.finditer(r"Order\s+Number\s+Cumul", text))
        idx = m[-1].start() if m else -1
    if idx >= 0:
        per = {}
        cumul = None
        for line in text[idx:].splitlines()[1:]:
            m = RE_ORDER_ROW.match(line)
            if not m:
                if per:
                    break
                continue
            per[int(m.group(1))] = int(m.group(2))
            cumul = int(m.group(3))
        if cumul is not None:
            r["mcs_count"] = cumul
            r["mcs_per_order"] = {str(k): v for k, v in per.items() if v}
    if "-- prime implicants for specification" in text:
        r["sets_kind"] = "prime_implicants"
    elif "-- minimal cut sets for specification" in text:
        r["sets_kind"] = "minimal_cut_sets"
    r["xsap_time_marks"] = [(float(a), float(b)) for a, b in RE_TIME.findall(text)]
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("--engine", default="auto", choices=["auto"] + sorted(ENGINES))
    ap.add_argument("--mission", type=float, default=1.0)
    ap.add_argument("--order", choices=("dfs", "file"), default="dfs",
                    help="initial BDD variable order = SMV declaration order (default dfs)")
    ap.add_argument("--reorder", action="store_true",
                    help="enable CUDD dynamic reordering (xSAP -dynamic; off by default in xSAP, "
                         "on in scripts/compute_ft.py)")
    ap.add_argument("--top", default=None, help="top gate (default: first unreferenced gate)")
    ap.add_argument("--bmc-length", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=None, help="seconds (kills xSAP)")
    ap.add_argument("--workdir", default=None, help="keep generated files here (default: temp, deleted)")
    ap.add_argument("--keep-stdout", action="store_true", help="include raw xSAP stdout in the JSON")
    a = ap.parse_args()
    sys.setrecursionlimit(100000)

    work = a.workdir or tempfile.mkdtemp(prefix="xsap_")
    os.makedirs(work, exist_ok=True)
    res = {"tool": "xsap-1.5.0", "model": a.model}
    try:
        engine = a.engine
        # the converter is run once with the encoding the engine needs
        t0 = time.perf_counter()
        enc = ENGINES[engine][3] if engine != "auto" else "static"
        try:
            meta = ft2smv.convert(a.model, work, a.mission, a.order, enc, a.top)
        except (ft2smv.ConvError, Exception) as e:  # noqa: BLE001
            res.update(status="convert_error", error=str(e))
            print(json.dumps(res))
            return 2
        res["convert_s"] = time.perf_counter() - t0
        if engine == "auto":
            engine = "bdd" if meta["coherent"] else "pi"
        res.update(engine=engine, top=meta["top_gate"], coherent=meta["coherent"], basic_events=meta["basic_events"],
                   smv_defines=meta["defines"], encoding=enc)
        build, cmd, takes_k, _ = ENGINES[engine]
        listing = "sets.txt"
        flags = "-t -p" if engine == "pi" else "-t -Q -p"
        k = " -k %d" % a.bmc_length if takes_k else ""
        lines = ["set sa_print_probability_digits 17", "time",
                 "read_model", "flatten_hierarchy", "encode_variables", "build_model"]
        lines += [b for b in build if b != "go"]
        lines += ["time",
                  '%s%s %s -o %s -x ft_ "TOP"' % (cmd, k, flags, listing),
                  "time", "quit"]
        with open(os.path.join(work, "cmd.txt"), "w") as f:
            f.write("\n".join(lines) + "\n")
        argv = [XSAP, "-sa_compass", "-sa_compass_task", "fms.xml"]
        if engine == "bddbmc":
            argv.append("-sa_ft_layering")  # required by compute_fault_tree_bmc_inc_bdd
        if a.reorder:
            argv.append("-dynamic")
        argv += ["-source", "cmd.txt", "model.smv"]
        res["argv"] = " ".join(argv)
        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        t0 = time.perf_counter()
        try:
            p = subprocess.run(argv, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=a.timeout)
            out = p.stdout.decode("utf-8", "replace")
            res["exit_code"] = p.returncode
            status = "ok"
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode("utf-8", "replace")
            status = "timeout"
        wall = time.perf_counter() - t0
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        res["xsap_wall_s"] = wall
        res["xsap_cpu_s"] = (ru1.ru_utime - ru0.ru_utime) + (ru1.ru_stime - ru0.ru_stime)
        res["xsap_maxrss_kb"] = ru1.ru_maxrss
        lst = ""
        lp = os.path.join(work, listing)
        if os.path.exists(lp):
            with open(lp, errors="replace") as f:
                lst = f.read(1 << 20) if os.path.getsize(lp) > (64 << 20) else f.read()
            res["listing_bytes"] = os.path.getsize(lp)
        parsed = parse_output(out)
        if "mcs_count" not in parsed and lst:
            for key, v in parse_output(lst).items():
                parsed.setdefault(key, v)
        marks = parsed.pop("xsap_time_marks")
        if len(marks) >= 2:
            res["build_cpu_s"] = marks[1][1] - marks[0][1]   # read+flatten+encode+build (+go_bmc/msat)
        if len(marks) >= 3:
            res["analysis_cpu_s"] = marks[2][1] - marks[1][1]  # cut sets / implicants + probability
            res["xsap_total_cpu_s"] = marks[2][1]
        if status == "ok" and p.returncode != 0:
            # killed (e.g. SIGKILL by the container OOM killer: -9) -> listing/stdout truncated
            status = "killed" if p.returncode < 0 else "error"
            parsed = {k: v for k, v in parsed.items() if k == "sets_kind"}
        res.update(parsed)
        if status == "ok" and "probability" not in res:
            status = "error"
            lines = [l for l in out.splitlines() if l.strip() and not l.startswith("***")
                     and "Use \"quit\"" not in l and l.strip() != "xSAP >"]
            errs = [l for l in lines if re.search(r"error|abort|cannot|not |invalid|exceed", l, re.I)]
            res["error"] = "\n".join((errs or lines)[-15:])
        if status == "killed":
            res["error"] = "xSAP killed by signal %d (OOM under --memory?)" % -p.returncode
        res["status"] = status
        if a.keep_stdout:
            res["stdout"] = out
    finally:
        if not a.workdir:
            shutil.rmtree(work, ignore_errors=True)
    print(json.dumps(res))
    return 0 if res.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
