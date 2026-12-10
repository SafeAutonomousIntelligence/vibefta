#!/usr/bin/env python3
"""Check of the CCF-expanded models (bench/gen/ccf_expand.py; research/rerun_plan.md, item 8), on the server in
~/fta (not timed, not results of the benchmark).

usage: ccf_check.py OUT.json [--cpus "5 6 7 13 14 15"] [--timeout 60] [--mem 6g]

For every tree of bench/samples/rerun-ccfx.tsv: SCRAM 0.16.2 on the original with its own CCF handling
(--ccf 1) and on the expanded model (no CCF groups left); VibeFTA (the frozen binary of the run) on both.
SCRAM prints 6 significant digits, so its two values can only be compared at that precision (same printed
string); VibeFTA prints 17 digits (relative difference <= 1e-9 required). One job per tree and tool, cold
process, `docker run --rm` pinned to one CPU of --cpus, --memory = --memory-swap. Output: one record per tree.
"""
import argparse
import concurrent.futures as cf
import json
import os
import queue
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BIN = "/work/bench/bin/fta-340697b-x86"


def run(image, cmd, cpu, a, out_file=None):
    job = {"cmd": cmd, "env": {}, "timeout": a.timeout}
    if out_file:
        job["out_file"] = out_file
    p = subprocess.run(["docker", "run", "-i", "--rm", "--network", "none", "--user", "%d:%d" % (os.getuid(), os.getgid()),
                        "-e", "HOME=/tmp", "--cpuset-cpus", str(cpu), "--memory", a.mem, "--memory-swap", a.mem,
                        "-v", ROOT + ":/work:ro", "-w", "/tmp", "--entrypoint", "python3", image,
                        "/work/bench/server/run1.py"], input=json.dumps(job), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"error": p.stderr[-300:]}


def vib(r):
    m = re.search(r'"probability": \{"value": ([\d.eE+-]+)', r.get("stdout", ""))
    return float(m.group(1)) if m and r.get("returncode") == 0 else None


def scram(r):
    m = re.findall(r'<sum-of-products name="([^"]+)"[^>]*probability="([^"]+)"', r.get("out_file_text", ""))
    return m[0][1] if len(m) == 1 and r.get("returncode") == 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--cpus", default="5 6 7 13 14 15")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--mem", default="6g")
    a = ap.parse_args()
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, "bench/samples/rerun-ccfx.tsv"))
            if l.strip() and not l.startswith("#")]
    head = rows[0]
    trees = [dict(zip(head, r)) for r in rows[1:]]
    cpus = queue.Queue()
    for c in a.cpus.split():
        cpus.put(int(c))

    def one(job):
        t, kind = job
        cpu = cpus.get()
        try:
            orig, exp = "/work/" + t["orig_path"], "/work/" + t["path"]
            if kind == "vib-orig":
                return t["id"], kind, vib(run("fta-dev-next", [BIN, "analyze", orig, "--mission", "1"], cpu, a))
            if kind == "vib-exp":
                return t["id"], kind, vib(run("fta-dev-next", [BIN, "analyze", exp, "--mission", "1"], cpu, a))
            if kind == "scram-orig":
                return t["id"], kind, scram(run("fta-bench-scram", ["scram", "--ccf", "1", "-l", "0", "--probability", "1",
                                                                   "--mission-time", "1", "--bdd", orig, "-o", "r.xml"],
                                                cpu, a, "r.xml"))
            return t["id"], kind, scram(run("fta-bench-scram", ["scram", "-l", "0", "--probability", "1", "--mission-time",
                                                               "1", "--bdd", exp, "-o", "r.xml"], cpu, a, "r.xml"))
        finally:
            cpus.put(cpu)

    jobs = [(t, k) for t in trees for k in ("vib-orig", "vib-exp", "scram-orig", "scram-exp")]
    res = {t["id"]: {} for t in trees}
    with cf.ThreadPoolExecutor(len(a.cpus.split())) as ex:
        for tid, kind, v in ex.map(one, jobs):
            res[tid][kind] = v
    out = []
    n_v = n_s = ok_v = ok_s = 0
    for t in trees:
        r = res[t["id"]]
        rec = {"id": t["id"], **r}
        if r["vib-orig"] is not None and r["vib-exp"] is not None:
            n_v += 1
            d = abs(r["vib-orig"] - r["vib-exp"]) / max(abs(r["vib-orig"]), 1e-300)
            rec["vib_rel_diff"] = d
            ok_v += d <= 1e-9
        if r["scram-orig"] is not None and r["scram-exp"] is not None:
            n_s += 1
            rec["scram_same_string"] = r["scram-orig"] == r["scram-exp"]
            ok_s += rec["scram_same_string"]
            if r["vib-orig"] is not None:
                rec["scram_vs_vib_rel"] = abs(float(r["scram-exp"]) - r["vib-orig"]) / r["vib-orig"]
        out.append(rec)
    summary = {"trees": len(trees), "vibefta_both_solved": n_v, "vibefta_rel_diff_le_1e-9": ok_v,
               "scram_both_solved": n_s, "scram_identical_6_digit_value": ok_s,
               "settings": {"timeout_s": a.timeout, "mem": a.mem, "cpus": a.cpus, "vibefta": BIN,
                            "scram": "fta-bench-scram (SCRAM 0.16.2)"}}
    json.dump({"summary": summary, "trees": out}, open(a.out, "w"), indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
